from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.errors import register_error_handlers
from app.routers import appointments, auth, chat, doctors, meta, patients, payments, web

app = FastAPI(
    title="Clinic Booking API",
    version="0.3.0",
    description=(
        "Appointment booking for a small multi-doctor clinic.\n\n"
        'All errors share one shape: `{"detail": "...", "code": "MACHINE_CODE"}`. '
        "Times are accepted with any UTC offset and returned in clinic-local time."
    ),
)

if get_settings().cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_settings().cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )

register_error_handlers(app)
app.include_router(auth.router)
app.include_router(doctors.router)
app.include_router(appointments.router)
app.include_router(patients.router)
app.include_router(payments.router)
app.include_router(chat.router)
app.include_router(meta.router)
app.include_router(web.router)


@app.get("/health", tags=["meta"])
def health() -> dict[str, str]:
    return {"status": "ok"}
