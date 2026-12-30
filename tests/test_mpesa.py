from datetime import UTC, datetime, timedelta

import httpx
import pytest

from app.config import Settings, get_settings
from app.deps import get_gateway, get_now
from app.errors import AppError
from app.main import app
from app.models import MpesaEvent, Payment
from app.services.booking import BookingService
from app.services.deposits import DepositService
from app.services.mpesa import DarajaGateway, MpesaError, StkResult, normalise_phone

NOW = datetime(2030, 1, 7, 5, 0, tzinfo=UTC)
LATER = NOW + timedelta(minutes=3)


class Gateway:
    def __init__(self):
        self.pushes, self.result, self.fail = 0, None, False

    def push(self, phone, amount_kes, reference, now):
        if self.fail:
            raise MpesaError("down")
        self.pushes += 1
        return f"ws_{self.pushes}"

    def query(self, checkout_request_id, now):
        return self.result


def callback(checkout="ws_1", code=0, amount=200.0, receipt="NLJ7RT61SV"):
    cb = {"CheckoutRequestID": checkout, "ResultCode": code, "ResultDesc": "x"}
    if code == 0:
        cb["CallbackMetadata"] = {
            "Item": [
                {"Name": "Amount", "Value": amount},
                {"Name": "MpesaReceiptNumber", "Value": receipt},
                {"Name": "Balance"},
            ]
        }
    return {"Body": {"stkCallback": cb}}


@pytest.fixture
def gateway():
    return Gateway()


@pytest.fixture
def booking(session):
    return BookingService(session, get_settings())


@pytest.fixture
def appt(booking, doctor_with_schedule, patient):
    return booking.book(
        doctor_with_schedule.id, patient.id, datetime(2030, 1, 8, 6, 0, tzinfo=UTC), NOW
    )


@pytest.fixture
def deposits(session, gateway):
    return DepositService(session, gateway, 200)


def test_paid_then_repeated_callback(session, deposits, appt):
    p = deposits.request(appt, NOW)
    assert deposits.handle_callback(callback(), NOW) == "applied"
    assert deposits.handle_callback(callback(), NOW) == "duplicate"
    assert (p.status, p.receipt) == ("paid", "NLJ7RT61SV")
    assert session.query(MpesaEvent).count() == 2


def test_late_failure_cannot_undo_a_payment(deposits, appt):
    p = deposits.request(appt, NOW)
    deposits.handle_callback(callback(), NOW)
    assert deposits.handle_callback(callback(code=1032), NOW) == "duplicate"
    assert p.status == "paid"


def test_asking_twice_prompts_once(deposits, gateway, appt):
    assert deposits.request(appt, NOW).id == deposits.request(appt, NOW).id
    deposits.handle_callback(callback(), NOW)
    assert deposits.request(appt, LATER).status == "paid"
    assert gateway.pushes == 1


def test_failed_payment_can_be_retried(deposits, gateway, appt):
    first = deposits.request(appt, NOW)
    deposits.handle_callback(callback(code=1032), NOW)
    assert first.status == "failed"
    assert deposits.request(appt, NOW).id != first.id
    # The first prompt turns out to have been paid after all: don't lose the money.
    assert deposits.handle_callback(callback("ws_1"), NOW) == "review"
    assert first.status == "review"


def test_wrong_amount_goes_to_review_and_blocks_a_new_prompt(deposits, appt):
    p = deposits.request(appt, NOW)
    assert deposits.handle_callback(callback(amount=20), NOW) == "review"
    assert p.status == "review"
    with pytest.raises(AppError) as e:
        deposits.request(appt, NOW)
    assert e.value.code == "PAYMENT_IN_REVIEW"


def test_paid_after_cancelling_goes_to_review(deposits, booking, appt):
    p = deposits.request(appt, NOW)
    booking.cancel(appt.id, "x", NOW)
    assert deposits.handle_callback(callback(), NOW) == "review"
    assert p.status == "review"


def test_unknown_payment_is_recorded(session, deposits):
    assert deposits.handle_callback(callback("nope"), NOW) == "unmatched"
    assert session.query(MpesaEvent).one().receipt == "NLJ7RT61SV"


@pytest.mark.parametrize("body", [{}, {"Body": 1}, {"Body": {"stkCallback": {}}}])
def test_malformed_callback(deposits, body):
    assert deposits.handle_callback(body, NOW) == "malformed"


@pytest.mark.parametrize(
    "result,status",
    [
        (StkResult(0, ""), "paid"),
        (StkResult(1037, ""), "failed"),
        (StkResult(4999, ""), "pending"),  # unknown: never guess
        (None, "pending"),
    ],
)
def test_missing_callback_is_checked(deposits, gateway, appt, result, status):
    p = deposits.request(appt, NOW)
    gateway.result = result
    assert deposits.refresh(p, NOW).status == "pending"  # still time to enter the PIN
    assert deposits.refresh(p, LATER).status == status


def test_receipt_arrives_after_refresh(deposits, gateway, appt):
    p = deposits.request(appt, NOW)
    gateway.result = StkResult(0, "")
    deposits.refresh(p, LATER)
    deposits.handle_callback(callback(), LATER)
    assert (p.status, p.receipt) == ("paid", "NLJ7RT61SV")


def test_push_failure_leaves_nothing_blocking(session, deposits, gateway, appt):
    gateway.fail = True
    with pytest.raises(AppError):
        deposits.request(appt, NOW)
    gateway.fail = False
    assert deposits.request(appt, NOW).status == "pending"
    assert session.query(Payment).count() == 2


# ------------------------------------------------------------------------- HTTP
def test_deposit_endpoints(client, gateway, appt, auth_headers, auth_headers_second):
    app.dependency_overrides[get_now] = lambda: NOW
    app.dependency_overrides[get_gateway] = lambda: gateway
    app.dependency_overrides[get_settings] = lambda: Settings(mpesa_callback_token="s3cret")
    url = f"/appointments/{appt.id}/deposit"
    assert client.post(url).status_code == 401
    assert client.post(url, headers=auth_headers_second).status_code == 403
    pid = client.post(url, headers=auth_headers).json()["id"]
    assert client.get(f"/payments/{pid}", headers=auth_headers_second).status_code == 404
    assert client.post("/payments/mpesa/callback/wrong", json=callback()).status_code == 404
    r = client.post("/payments/mpesa/callback/s3cret", json=callback())
    assert r.json()["ResultCode"] == 0
    assert client.get(f"/payments/{pid}", headers=auth_headers).json()["status"] == "paid"


def test_payments_off_by_default(client, appt, auth_headers):
    app.dependency_overrides[get_gateway] = lambda: None
    r = client.post(f"/appointments/{appt.id}/deposit", headers=auth_headers)
    assert (r.status_code, r.json()["code"]) == (503, "PAYMENTS_DISABLED")
    assert client.post("/payments/mpesa/callback/x", json=callback()).status_code == 404


# ----------------------------------------------------------------------- Daraja
def daraja(handler, **kw):
    s = Settings(
        daraja_consumer_key="k",
        daraja_consumer_secret="s",
        daraja_passkey="p",
        public_base_url="https://x.test/",
        mpesa_callback_token="tok",
        **kw,
    )

    def route(request):
        if request.url.path == "/oauth/v1/generate":
            return httpx.Response(200, json={"access_token": "t"})
        return handler(request)

    transport = httpx.MockTransport(route)
    return DarajaGateway(s, httpx.Client(base_url=s.daraja_base_url, transport=transport))


def test_daraja_push_uses_test_phone_and_nairobi_time():
    import json

    seen = {}

    def handler(request):
        seen.update(json.loads(request.content))
        return httpx.Response(200, json={"ResponseCode": "0", "CheckoutRequestID": "ws_9"})

    assert daraja(handler).push("+254700000001", 200, "APPT1", NOW) == "ws_9"
    assert seen["PhoneNumber"] == "254708374149"
    assert seen["Timestamp"] == "20300107080000"
    assert seen["CallBackURL"] == "https://x.test/payments/mpesa/callback/tok"


def test_daraja_errors():
    down = daraja(lambda r: httpx.Response(502, text="<html>"))
    with pytest.raises(MpesaError):
        down.push("0712345678", 1, "A", NOW)
    busy = daraja(lambda r: httpx.Response(500, json={"errorCode": "500.001.1001"}))
    assert busy.query("ws", NOW) is None
    done = daraja(lambda r: httpx.Response(200, json={"ResultCode": "1032", "ResultDesc": "c"}))
    assert done.query("ws", NOW) == StkResult(1032, "c")


def test_phone_formats():
    assert {normalise_phone(p) for p in ("0712 345 678", "+254712345678")} == {"254712345678"}
    with pytest.raises(MpesaError):
        normalise_phone("")
