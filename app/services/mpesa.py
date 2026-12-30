"""Thin Daraja (M-Pesa) client. It only speaks HTTP; the money rules live in deposits.py."""

import base64
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol

import httpx

from app.config import Settings
from app.timeutils import get_zone

# Results that mean the prompt is over and no money moved. Anything we don't recognise is
# left pending, because guessing "failed" could make a patient pay twice.
FINAL_FAILURES = {
    1: "Insufficient M-Pesa balance",
    1019: "The M-Pesa prompt expired",
    1025: "The M-Pesa prompt could not be sent",
    1032: "The payment was cancelled on the phone",
    1037: "The phone could not be reached",
    2001: "Wrong M-Pesa PIN",
}


class MpesaError(Exception):
    """Daraja refused the request or could not be reached."""


@dataclass(frozen=True)
class StkResult:
    result_code: int
    description: str


class PaymentGateway(Protocol):
    def push(self, phone: str, amount_kes: int, reference: str, now: datetime) -> str:
        """Send the prompt; return Daraja's CheckoutRequestID."""
        ...

    def query(self, checkout_request_id: str, now: datetime) -> StkResult | None:
        """Return the result, or None while it is still being processed."""
        ...


def normalise_phone(phone: str) -> str:
    """0712…, +254712…, 254712… -> 254712…"""
    digits = "".join(c for c in phone if c.isdigit())
    if digits.startswith("0") and len(digits) == 10:
        digits = "254" + digits[1:]
    if len(digits) != 12 or not digits.startswith("254"):
        raise MpesaError("Not a Kenyan mobile number")
    return digits


class DarajaGateway:
    def __init__(self, settings: Settings, client: httpx.Client | None = None) -> None:
        self.settings = settings
        self.client = client or httpx.Client(base_url=settings.daraja_base_url, timeout=15)

    @staticmethod
    def configured(s: Settings) -> bool:
        return all(
            (
                s.daraja_consumer_key,
                s.daraja_consumer_secret,
                s.daraja_passkey,
                s.public_base_url,
                s.mpesa_callback_token,
            )
        )

    def _token(self) -> str:
        s = self.settings
        r = self.client.get(
            "/oauth/v1/generate",
            params={"grant_type": "client_credentials"},
            auth=(s.daraja_consumer_key or "", s.daraja_consumer_secret or ""),
        )
        r.raise_for_status()
        return str(r.json()["access_token"])

    def _signed(self, now: datetime) -> dict[str, str]:
        s = self.settings
        stamp = now.astimezone(get_zone("Africa/Nairobi")).strftime("%Y%m%d%H%M%S")
        password = f"{s.daraja_shortcode}{s.daraja_passkey}{stamp}".encode()
        return {
            "BusinessShortCode": s.daraja_shortcode,
            "Password": base64.b64encode(password).decode(),
            "Timestamp": stamp,
        }

    def _post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        try:
            r = self.client.post(
                path, json=body, headers={"Authorization": f"Bearer {self._token()}"}
            )
            data = r.json()
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            raise MpesaError(f"Could not reach M-Pesa ({type(exc).__name__})") from exc
        if not isinstance(data, dict):
            raise MpesaError("Unexpected reply from M-Pesa")
        return data

    def push(self, phone: str, amount_kes: int, reference: str, now: datetime) -> str:
        s = self.settings
        msisdn = normalise_phone(s.daraja_test_phone or phone)
        data = self._post(
            "/mpesa/stkpush/v1/processrequest",
            {
                **self._signed(now),
                "TransactionType": "CustomerPayBillOnline",
                "Amount": amount_kes,
                "PartyA": msisdn,
                "PartyB": s.daraja_shortcode,
                "PhoneNumber": msisdn,
                "CallBackURL": f"{(s.public_base_url or '').rstrip('/')}"
                f"/payments/mpesa/callback/{s.mpesa_callback_token}",
                "AccountReference": reference[:12],
                "TransactionDesc": "Deposit",
            },
        )
        if str(data.get("ResponseCode")) != "0" or not data.get("CheckoutRequestID"):
            raise MpesaError(str(data.get("errorMessage") or "M-Pesa rejected the request"))
        return str(data["CheckoutRequestID"])

    def query(self, checkout_request_id: str, now: datetime) -> StkResult | None:
        data = self._post(
            "/mpesa/stkpushquery/v1/query",
            {**self._signed(now), "CheckoutRequestID": checkout_request_id},
        )
        try:
            code = int(data["ResultCode"])
        except (KeyError, TypeError, ValueError):
            return None  # Daraja answers with an errorCode while the prompt is still open
        return StkResult(code, str(data.get("ResultDesc", "")))
