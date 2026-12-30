from datetime import UTC, datetime, timedelta

import pytest

from app.config import Settings, get_settings
from app.deps import get_mailer, get_now
from app.main import app

NOW = datetime(2030, 1, 7, 6, 0, tzinfo=UTC)


class Outbox:
    def __init__(self):
        self.sent = []

    def send(self, to, subject, body):
        self.sent.append((to, body))

    def code(self):
        return self.sent[-1][1].split("Your code is ")[1][:6]


@pytest.fixture
def outbox(client):
    box = Outbox()
    app.dependency_overrides[get_mailer] = lambda: box
    app.dependency_overrides[get_now] = lambda: NOW
    return box


def request_code(client, email):
    return client.post("/auth/code", json={"email": email})


def sign_in(client, email, code, **extra):
    return client.post("/auth/token", json={"email": email, "code": code, **extra})


def wrong(code):
    return f"{(int(code) + 1) % 1_000_000:06d}"


def test_email_alone_gets_no_token(client, patient):
    assert client.post("/auth/token", json={"email": patient.email}).status_code == 422


def test_emailed_code_signs_in_once(client, outbox, patient):
    res = request_code(client, patient.email)
    assert res.json() == {"expires_in_seconds": 600, "dev_code": None}
    code = outbox.code()
    ok = sign_in(client, patient.email.upper(), code)
    assert ok.status_code == 200 and ok.json()["patient_id"] == patient.id
    assert sign_in(client, patient.email, code).json()["code"] == "INVALID_CODE"


def test_attempts_run_out(client, outbox, patient):
    request_code(client, patient.email)
    code = outbox.code()
    for _ in range(5):
        assert sign_in(client, patient.email, wrong(code)).status_code == 401
    assert sign_in(client, patient.email, code).status_code == 401


def test_code_expires(client, outbox, patient):
    request_code(client, patient.email)
    app.dependency_overrides[get_now] = lambda: NOW + timedelta(minutes=10)
    assert sign_in(client, patient.email, outbox.code()).status_code == 401


def test_only_a_few_codes_per_email(client, outbox):
    for _ in range(3):
        assert request_code(client, "a@example.com").status_code == 200
    assert request_code(client, "a@example.com").json()["code"] == "TOO_MANY_CODES"


def test_first_sign_in_asks_for_a_name(client, outbox):
    request_code(client, "new@example.com")
    code = outbox.code()
    for _ in range(7):  # asking for details does not use up attempts
        assert sign_in(client, "new@example.com", code).json()["code"] == "PROFILE_REQUIRED"
    bad = sign_in(client, "new@example.com", code, name="New", phone="12")
    assert bad.json()["code"] == "INVALID_PHONE"
    res = sign_in(client, "new@example.com", code, name="New", phone="0712345678")
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {res.json()['access_token']}"})
    assert me.json()["phone"] == "+254712345678"


def test_off_without_email_settings(client):
    app.dependency_overrides[get_settings] = lambda: Settings(smtp_host=None, auth_dev_codes=False)
    assert request_code(client, "a@example.com").json()["code"] == "EMAIL_DISABLED"


def test_config_and_history(client, doctor_with_schedule, auth_headers):
    app.dependency_overrides[get_now] = lambda: NOW
    assert client.get("/config").json()["timezone"] == "Africa/Nairobi"
    body = {"doctor_id": doctor_with_schedule.id, "start_time": "2030-01-08T10:00:00+03:00"}
    appt = client.post("/appointments", json=body, headers=auth_headers).json()
    url = f"/appointments/{appt['id']}"
    assert client.get(f"{url}/deposit", headers=auth_headers).json() is None
    client.patch(f"{url}/cancel", json={"reason": "x"}, headers=auth_headers)
    assert client.get("/patients/me/appointments", headers=auth_headers).json() == []
    all_ = client.get("/patients/me/appointments?include=all", headers=auth_headers).json()
    assert [a["status"] for a in all_] == ["cancelled"]


def test_deposit_is_private(client, doctor_with_schedule, auth_headers, auth_headers_second):
    app.dependency_overrides[get_now] = lambda: NOW
    body = {"doctor_id": doctor_with_schedule.id, "start_time": "2030-01-08T10:00:00+03:00"}
    appt = client.post("/appointments", json=body, headers=auth_headers).json()
    res = client.get(f"/appointments/{appt['id']}/deposit", headers=auth_headers_second)
    assert res.status_code == 403
