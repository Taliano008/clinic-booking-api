"""Run the app locally for UI testing: `python -m scripts.dev`.

Uses a local SQLite file, shows sign-in codes on screen and simulates M-Pesa, so no accounts
or keys are needed. Never use this to serve real patients.

The simulated payment result depends on how the patient's phone number ends:
  ...1111 fails (cancelled on the phone), ...2222 goes to review, anything else is paid.
"""

import os
import secrets
import threading
from datetime import UTC, datetime
from typing import Any

os.environ.setdefault("DATABASE_URL", "sqlite:///dev.db")
os.environ.setdefault("AUTH_DEV_CODES", "true")
os.environ.setdefault("LOGIN_CODES_PER_EMAIL", "50")
os.environ.setdefault("LOGIN_CODES_PER_IP", "500")

import uvicorn  # noqa: E402

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.deps import get_gateway  # noqa: E402
from app.main import app  # noqa: E402
from app.services.deposits import DepositService  # noqa: E402
from app.services.mpesa import StkResult  # noqa: E402
from scripts.seed import seed  # noqa: E402

PROMPT_SECONDS = 6


class SimulatedMpesa:
    def push(self, phone: str, amount_kes: int, reference: str, now: datetime) -> str:
        checkout_id = f"SIM-{secrets.token_hex(8)}"
        args = (checkout_id, phone, amount_kes)
        timer = threading.Timer(PROMPT_SECONDS, self._callback, args)
        timer.daemon = True
        timer.start()
        return checkout_id

    def query(self, checkout_request_id: str, now: datetime) -> StkResult | None:
        return None

    def _callback(self, checkout_id: str, phone: str, amount: int) -> None:
        cb: dict[str, Any] = {"CheckoutRequestID": checkout_id, "ResultCode": 0}
        if phone.endswith("1111"):
            cb["ResultCode"] = 1032
        else:
            received = amount - 1 if phone.endswith("2222") else amount
            cb["CallbackMetadata"] = {
                "Item": [
                    {"Name": "Amount", "Value": received},
                    {"Name": "MpesaReceiptNumber", "Value": f"SIM{secrets.token_hex(4).upper()}"},
                ]
            }
        with SessionLocal() as db:
            service = DepositService(db, self, get_settings().deposit_amount_kes)
            service.handle_callback({"Body": {"stkCallback": cb}}, datetime.now(UTC))


def main() -> None:
    command.upgrade(Config("alembic.ini"), "head")
    with SessionLocal() as db:
        seed(db)
    gateway = SimulatedMpesa()
    app.dependency_overrides[get_gateway] = lambda: gateway
    uvicorn.run(app, host="127.0.0.1", port=8000)


if __name__ == "__main__":
    main()
