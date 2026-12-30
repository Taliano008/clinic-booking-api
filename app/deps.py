from datetime import UTC, datetime
from functools import lru_cache
from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.auth import decode_access_token
from app.config import Settings, get_settings
from app.database import get_db
from app.errors import UnauthorizedError, UnavailableError
from app.models import Patient
from app.receptionist.llm import LLM, ClaudeLLM, OpenRouterLLM
from app.receptionist.service import Receptionist
from app.services.booking import BookingService
from app.services.deposits import DepositService
from app.services.login import LoginService
from app.services.mailer import Mailer, SmtpMailer
from app.services.mpesa import DarajaGateway, PaymentGateway

_bearer_security = HTTPBearer(auto_error=False)


def get_now() -> datetime:
    """The clock is a dependency so tests can freeze time (no sleeping, no flaky 'now')."""
    return datetime.now(UTC)


def get_service(
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> BookingService:
    return BookingService(db, settings)


def get_mailer(settings: Annotated[Settings, Depends(get_settings)]) -> Mailer | None:
    return SmtpMailer(settings) if SmtpMailer.configured(settings) else None


def get_login_service(
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    mailer: Annotated[Mailer | None, Depends(get_mailer)],
) -> LoginService:
    return LoginService(db, settings, mailer)


def get_current_patient(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_security)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Patient:
    if not credentials or not credentials.credentials:
        raise UnauthorizedError("UNAUTHORIZED", "Missing Bearer authentication token")

    payload = decode_access_token(credentials.credentials, settings)
    sub = payload.get("sub")
    if not sub:
        raise UnauthorizedError("INVALID_TOKEN", "Token payload missing subject")

    try:
        patient_id = int(sub)
    except (ValueError, TypeError) as exc:
        raise UnauthorizedError("INVALID_TOKEN", "Malformed subject in token") from exc

    patient = db.get(Patient, patient_id)
    if not patient:
        raise UnauthorizedError("PATIENT_NOT_FOUND", "Authenticated patient no longer exists")

    return patient


@lru_cache
def _openrouter(api_key: str, model: str) -> OpenRouterLLM:
    return OpenRouterLLM(api_key, model)


@lru_cache
def _claude(api_key: str, model: str) -> ClaudeLLM:
    return ClaudeLLM(api_key, model)  # reuse one connection pool


def get_llm(settings: Annotated[Settings, Depends(get_settings)]) -> LLM:
    if settings.openrouter_api_key:
        return _openrouter(settings.openrouter_api_key, settings.openrouter_model)
    if settings.anthropic_api_key:
        return _claude(settings.anthropic_api_key, settings.receptionist_model)
    raise UnavailableError("ASSISTANT_DISABLED", "The AI receptionist is not configured")


def get_gateway(settings: Annotated[Settings, Depends(get_settings)]) -> PaymentGateway | None:
    return DarajaGateway(settings) if DarajaGateway.configured(settings) else None


def get_deposits(
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    gateway: Annotated[PaymentGateway | None, Depends(get_gateway)],
) -> DepositService:
    return DepositService(db, gateway, settings.deposit_amount_kes)


def get_receptionist(
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    llm: Annotated[LLM, Depends(get_llm)],
    booking: Annotated[BookingService, Depends(get_service)],
    deposits: Annotated[DepositService, Depends(get_deposits)],
) -> Receptionist:
    return Receptionist(db, settings, llm, booking, deposits)


Now = Annotated[datetime, Depends(get_now)]
Login = Annotated[LoginService, Depends(get_login_service)]
Service = Annotated[BookingService, Depends(get_service)]
CurrentPatient = Annotated[Patient, Depends(get_current_patient)]
Deposits = Annotated[DepositService, Depends(get_deposits)]
ReceptionistDep = Annotated[Receptionist, Depends(get_receptionist)]
