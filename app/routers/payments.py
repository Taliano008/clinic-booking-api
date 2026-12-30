import hmac
from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends

from app.config import Settings, get_settings
from app.deps import CurrentPatient, Deposits, Now, Service
from app.errors import ForbiddenError, NotFoundError
from app.models import Payment
from app.schemas import PaymentOut

router = APIRouter(tags=["payments"])


@router.post("/appointments/{appointment_id}/deposit", response_model=PaymentOut)
def request_deposit(
    appointment_id: int,
    current_patient: CurrentPatient,
    service: Service,
    deposits: Deposits,
    now: Now,
) -> object:
    """Send an M-Pesa prompt for the deposit. Calling again returns the open or paid deposit
    instead of charging twice."""
    appt = service.get_appointment(appointment_id)
    if appt.patient_id != current_patient.id:
        raise ForbiddenError("FORBIDDEN", "You can only pay for your own appointments")
    return deposits.request(appt, now)


@router.get("/appointments/{appointment_id}/deposit", response_model=PaymentOut | None)
def latest_deposit(
    appointment_id: int, current_patient: CurrentPatient, service: Service, deposits: Deposits
) -> object:
    """The most recent deposit for a visit, or null. Never sends a prompt."""
    appt = service.get_appointment(appointment_id)
    if appt.patient_id != current_patient.id:
        raise ForbiddenError("FORBIDDEN", "You can only view your own appointments")
    return deposits.latest(appointment_id)


@router.get("/payments/{payment_id}", response_model=PaymentOut)
def get_payment(
    payment_id: int, current_patient: CurrentPatient, deposits: Deposits, now: Now
) -> object:
    """Deposit status. If the callback never came, this asks M-Pesa directly."""
    payment = deposits.db.get(Payment, payment_id)
    if payment is None or payment.appointment.patient_id != current_patient.id:
        raise NotFoundError("PAYMENT_NOT_FOUND", f"Payment {payment_id} not found")
    return deposits.refresh(payment, now)


@router.post("/payments/mpesa/callback/{token}", include_in_schema=False)
def mpesa_callback(
    token: str,
    payload: Annotated[dict[str, Any], Body()],
    deposits: Deposits,
    settings: Annotated[Settings, Depends(get_settings)],
    now: Now,
) -> dict[str, object]:
    expected = settings.mpesa_callback_token
    if not expected or not hmac.compare_digest(token.encode(), expected.encode()):
        raise NotFoundError("NOT_FOUND", "Not Found")
    deposits.handle_callback(payload, now)
    return {"ResultCode": 0, "ResultDesc": "Accepted"}
