"""Passwordless sign-in: request a code by email, then exchange it for a token.

A code is short, so what protects it is that it expires, allows few attempts, and that only a
few can be requested. The counters are updated in the database so parallel guesses can't slip by.
"""

import hashlib
import hmac
import logging
import secrets
import smtplib
from datetime import datetime, timedelta

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.config import Settings
from app.errors import (
    RateLimitedError,
    UnauthorizedError,
    UnavailableError,
    UnprocessableError,
)
from app.models import LoginCode, Patient
from app.services.mailer import Mailer
from app.services.mpesa import MpesaError, normalise_phone

logger = logging.getLogger("clinic.login")

WINDOW = timedelta(minutes=15)


class LoginService:
    def __init__(self, db: Session, settings: Settings, mailer: Mailer | None) -> None:
        self.db = db
        self.settings = settings
        self.mailer = mailer

    def _hash(self, email: str, code: str) -> str:
        key = self.settings.jwt_secret_key.encode()
        return hmac.new(key, f"{email}:{code}".encode(), hashlib.sha256).hexdigest()

    def send_code(self, email: str, ip: str, now: datetime) -> str | None:
        """Send a code. Returns it only when the dev setting is on."""
        s = self.settings
        if self.mailer is None and not s.auth_dev_codes:
            raise UnavailableError("EMAIL_DISABLED", "Sign-in email is not configured")
        recent = select(func.count()).select_from(LoginCode)
        recent = recent.where(LoginCode.created_at > now - WINDOW)
        by_email = self.db.scalar(recent.where(LoginCode.email == email)) or 0
        by_ip = self.db.scalar(recent.where(LoginCode.ip == ip)) or 0
        if by_email >= s.login_codes_per_email or by_ip >= s.login_codes_per_ip:
            raise RateLimitedError(
                "TOO_MANY_CODES", "Too many codes requested. Try again in 15 minutes."
            )

        code = f"{secrets.randbelow(1_000_000):06d}"
        self.db.execute(delete(LoginCode).where(LoginCode.created_at < now - timedelta(days=1)))
        self.db.add(
            LoginCode(
                email=email,
                code_hash=self._hash(email, code),
                ip=ip,
                created_at=now,
                expires_at=now + timedelta(minutes=s.login_code_ttl_minutes),
            )
        )
        self.db.commit()

        if s.auth_dev_codes:
            return code
        assert self.mailer is not None
        try:
            self.mailer.send(
                email,
                "Your clinic sign-in code",
                f"Your code is {code}. It expires in {s.login_code_ttl_minutes} minutes.",
            )
        except (OSError, smtplib.SMTPException) as exc:
            logger.warning("login_email_failed error=%s", type(exc).__name__)
            raise UnavailableError("EMAIL_NOT_SENT", "We could not send the email") from exc
        return None

    def sign_in(
        self, email: str, code: str, name: str | None, phone: str | None, now: datetime
    ) -> Patient:
        """Check the code and return the patient, creating them on first sign-in."""
        row = self.db.scalar(
            select(LoginCode).where(LoginCode.email == email).order_by(LoginCode.id.desc()).limit(1)
        )
        invalid = UnauthorizedError("INVALID_CODE", "That code is wrong or has expired")
        if row is None or row.consumed_at is not None or row.expires_at <= now:
            raise invalid
        # Spend an attempt before comparing.
        spent = self.db.execute(
            update(LoginCode)
            .where(
                LoginCode.id == row.id,
                LoginCode.attempts < self.settings.login_code_max_attempts,
            )
            .values(attempts=LoginCode.attempts + 1)
        )
        self.db.commit()
        if spent.rowcount != 1 or not hmac.compare_digest(row.code_hash, self._hash(email, code)):
            raise invalid

        patient = self.db.scalar(select(Patient).where(func.lower(Patient.email) == email))
        if patient is None:
            if not name:
                # The code was right; give the attempt back and ask for details.
                self.db.execute(
                    update(LoginCode)
                    .where(LoginCode.id == row.id)
                    .values(attempts=LoginCode.attempts - 1)
                )
                self.db.commit()
                raise UnprocessableError("PROFILE_REQUIRED", "Tell us your name to finish")
            patient = Patient(name=name, email=email, phone=_phone(phone))

        claimed = self.db.execute(
            update(LoginCode)
            .where(LoginCode.id == row.id, LoginCode.consumed_at.is_(None))
            .values(consumed_at=now)
        )
        if claimed.rowcount != 1:
            self.db.rollback()
            raise invalid
        self.db.add(patient)
        self.db.commit()
        return patient


def _phone(phone: str | None) -> str | None:
    if not phone:
        return None
    try:
        return f"+{normalise_phone(phone)}"
    except MpesaError as exc:
        raise UnprocessableError("INVALID_PHONE", "Enter a Kenyan mobile number") from exc
