from typing import Annotated

from fastapi import APIRouter, Depends

from app.config import Settings, get_settings
from app.deps import get_gateway
from app.schemas import ConfigOut
from app.services.mpesa import PaymentGateway

router = APIRouter(tags=["meta"])


@router.get("/config", response_model=ConfigOut)
def client_config(
    settings: Annotated[Settings, Depends(get_settings)],
    gateway: Annotated[PaymentGateway | None, Depends(get_gateway)],
) -> ConfigOut:
    """What the web app needs to know. Nothing secret."""
    return ConfigOut(
        timezone=settings.clinic_timezone,
        slot_minutes=settings.slot_minutes,
        min_lead_minutes=settings.min_lead_minutes,
        deposit_amount_kes=settings.deposit_amount_kes,
        payments_enabled=gateway is not None,
        demo_payments=bool(settings.daraja_test_phone),
        chat_enabled=bool(settings.openrouter_api_key or settings.anthropic_api_key),
    )
