from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.auth import create_access_token
from app.config import Settings, get_settings
from app.deps import CurrentPatient, Login, Now
from app.models import Patient
from app.schemas import CodeOut, CodeRequest, LoginRequest, PatientOut, TokenOut

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/code", response_model=CodeOut, summary="Email a one-time sign-in code")
def send_code(
    body: CodeRequest,
    request: Request,
    login: Login,
    now: Now,
) -> CodeOut:
    """Answers the same way whether or not the email is registered."""
    ip = request.client.host if request.client else "unknown"
    code = login.send_code(body.email, ip, now)
    return CodeOut(expires_in_seconds=login.settings.login_code_ttl_minutes * 60, dev_code=code)


@router.post("/token", response_model=TokenOut, summary="Exchange a code for a bearer token")
def sign_in(
    body: LoginRequest,
    login: Login,
    settings: Annotated[Settings, Depends(get_settings)],
    now: Now,
) -> TokenOut:
    """A first-time patient gets `PROFILE_REQUIRED` until `name` is sent with the code."""
    patient = login.sign_in(body.email, body.code, body.name, body.phone, now)
    token = create_access_token(patient.id, patient.email, settings)
    return TokenOut(access_token=token, patient_id=patient.id, email=patient.email)


@router.get(
    "/me",
    response_model=PatientOut,
    summary="Get profile of the authenticated patient",
    responses={401: {"description": "Missing or invalid token"}},
)
def get_me(current_patient: CurrentPatient) -> Patient:
    return current_patient
