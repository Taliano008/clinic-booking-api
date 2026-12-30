from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All tunables live here so business rules are never magic numbers in code."""

    model_config = SettingsConfigDict(env_file=(".env", ".env.local"), extra="ignore")

    database_url: str = "postgresql+psycopg://clinic:clinic@localhost:5432/clinic"
    database_url_unpooled: str | None = None
    clinic_timezone: str = "Africa/Nairobi"  # working hours are expressed in this zone
    slot_minutes: int = 30
    min_lead_minutes: int = 60  # bonus rule: no bookings closer than this to "now"
    jwt_secret_key: str = "clinic-booking-dev-secret-key-change-in-production-32bytes"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440  # 24 hours

    # --- Sign-in by emailed one-time code ---
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_from: str | None = None
    # Local testing only: return the code in the API response instead of emailing it.
    # Anyone can sign in as anyone while this is on.
    auth_dev_codes: bool = False
    login_code_ttl_minutes: int = 10
    login_code_max_attempts: int = 5
    login_codes_per_email: int = 3  # per 15 minutes
    login_codes_per_ip: int = 30  # per 15 minutes
    cors_origins: list[str] = []  # the web app is same-origin and needs none

    # --- AI receptionist (off until a key is set) ---
    # OpenRouter is used when its key is set, otherwise Claude when that key is set.
    openrouter_api_key: str | None = None
    openrouter_model: str = "google/gemma-4-31b-it"
    anthropic_api_key: str | None = None
    receptionist_model: str = "claude-haiku-5-5"
    chat_max_tool_rounds: int = 8  # model calls allowed per patient message
    chat_daily_limit_per_patient: int = 40
    chat_daily_limit_total: int = 300  # caps spend on a public demo

    # --- M-Pesa deposits, Daraja STK push (off until credentials are set) ---
    daraja_base_url: str = "https://sandbox.safaricom.co.ke"
    daraja_consumer_key: str | None = None
    daraja_consumer_secret: str | None = None
    daraja_shortcode: str = "174379"  # Safaricom's public sandbox shortcode
    daraja_passkey: str | None = None
    # Public base URL of this API; Safaricom must be able to reach it.
    public_base_url: str | None = None
    # Daraja does not sign callbacks, so the URL carries a secret only we and Safaricom know.
    mpesa_callback_token: str | None = None
    # While set, every prompt goes to this number instead of the patient's. Seeded phone
    # numbers may belong to real people, so this is only cleared for a real deployment.
    daraja_test_phone: str | None = "254708374149"
    deposit_amount_kes: int = 200


@lru_cache
def get_settings() -> Settings:
    return Settings()
