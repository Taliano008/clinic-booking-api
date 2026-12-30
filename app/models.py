"""Database models.

Design notes (full reasoning is in README.md):
* All instants are stored as timezone-aware UTC. Working hours are wall-clock times in the
  clinic's timezone, because "9am" means 9am in Nairobi regardless of server locale.
* Slots are NOT stored. They are derived from WorkingHours minus active Appointments.
* The no-double-booking guarantee is enforced by a PARTIAL UNIQUE INDEX, not application code.
"""

import enum
from datetime import UTC, datetime, time
from typing import Any

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    MetaData,
    String,
    Text,
    Time,
    TypeDecorator,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.engine import Dialect
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

# Deterministic constraint names => clean, reviewable Alembic migrations.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class UtcDateTime(TypeDecorator[datetime]):
    """timestamptz that ALWAYS round-trips as an aware UTC datetime.

    * refuses naive datetimes on the way in (no silent "which timezone?" bugs)
    * SQLite drops tzinfo; this puts it back, so tests on SQLite behave like PostgreSQL
    """

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("Naive datetime not allowed; use a timezone-aware datetime")
        return value.astimezone(UTC)

    def process_result_value(self, value: Any, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        result: datetime = value
        if result.tzinfo is None:
            return result.replace(tzinfo=UTC)
        return result.astimezone(UTC)


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class AppointmentStatus(enum.StrEnum):
    BOOKED = "booked"
    CANCELLED = "cancelled"


class Doctor(Base):
    __tablename__ = "doctors"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    specialty: Mapped[str | None] = mapped_column(String(120))
    is_active: Mapped[bool] = mapped_column(default=True, server_default=text("true"))

    working_hours: Mapped[list["WorkingHours"]] = relationship(
        back_populates="doctor", cascade="all, delete-orphan"
    )
    appointments: Mapped[list["Appointment"]] = relationship(back_populates="doctor")


class WorkingHours(Base):
    """One block of working time for one doctor on one weekday (0=Mon .. 6=Sun).

    Multiple blocks per weekday are allowed so a lunch break is just two rows
    (08:00-12:00, 13:00-17:00). Times are clinic-local wall-clock.
    """

    __tablename__ = "working_hours"
    __table_args__ = (
        CheckConstraint("weekday BETWEEN 0 AND 6", name="weekday_range"),
        CheckConstraint("end_time > start_time", name="end_after_start"),
        UniqueConstraint("doctor_id", "weekday", "start_time"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id", ondelete="CASCADE"))
    weekday: Mapped[int]
    start_time: Mapped[time] = mapped_column(Time)
    end_time: Mapped[time] = mapped_column(Time)

    doctor: Mapped[Doctor] = relationship(back_populates="working_hours")


class Patient(Base):
    __tablename__ = "patients"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(255), unique=True)
    phone: Mapped[str | None] = mapped_column(String(32))

    appointments: Mapped[list["Appointment"]] = relationship(back_populates="patient")


class LoginCode(Base):
    """A one-time sign-in code. Only its keyed hash is stored."""

    __tablename__ = "login_codes"
    __table_args__ = (Index("ix_login_codes_email_created", "email", "created_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255))
    code_hash: Mapped[str] = mapped_column(String(64))
    ip: Mapped[str] = mapped_column(String(64), index=True)
    attempts: Mapped[int] = mapped_column(default=0)
    consumed_at: Mapped[datetime | None] = mapped_column(UtcDateTime())
    expires_at: Mapped[datetime] = mapped_column(UtcDateTime())
    created_at: Mapped[datetime] = mapped_column(UtcDateTime())


class Appointment(Base):
    __tablename__ = "appointments"
    __table_args__ = (
        CheckConstraint("status IN ('booked', 'cancelled')", name="status_valid"),
        CheckConstraint("end_time > start_time", name="end_after_start"),
        # A cancellation must always carry a reason (spec: "cancel with a reason").
        CheckConstraint(
            "status <> 'cancelled' OR cancel_reason IS NOT NULL", name="cancel_has_reason"
        ),
        # THE core invariant: at most one *active* appointment per doctor per start time.
        # Cancelled rows are exempt, so a cancelled slot is instantly bookable again
        # while the history row is kept for audit. Works on PostgreSQL and SQLite.
        Index(
            "uq_appointments_active_slot",
            "doctor_id",
            "start_time",
            unique=True,
            postgresql_where=text("status = 'booked'"),
            sqlite_where=text("status = 'booked'"),
        ),
        # Supports GET /patients/{id}/appointments (upcoming, sorted by date).
        Index("ix_appointments_patient_start", "patient_id", "start_time"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"))
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"))
    start_time: Mapped[datetime] = mapped_column(UtcDateTime())  # UTC
    end_time: Mapped[datetime] = mapped_column(UtcDateTime())  # UTC
    status: Mapped[str] = mapped_column(
        String(16), default=AppointmentStatus.BOOKED.value, server_default="booked"
    )
    cancel_reason: Mapped[str | None] = mapped_column(Text)
    cancelled_at: Mapped[datetime | None] = mapped_column(UtcDateTime())
    created_at: Mapped[datetime] = mapped_column(UtcDateTime(), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        UtcDateTime(), server_default=func.now(), onupdate=func.now()
    )

    doctor: Mapped[Doctor] = relationship(back_populates="appointments")
    patient: Mapped[Patient] = relationship(back_populates="appointments")


class PaymentStatus(enum.StrEnum):
    PENDING = "pending"  # prompt sent, no result yet
    PAID = "paid"
    FAILED = "failed"  # declined, timed out, or never sent
    REVIEW = "review"  # money moved but something doesn't add up: a human must look


class Payment(Base):
    """A deposit for an appointment, collected with an M-Pesa STK push."""

    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'paid', 'failed', 'review')", name="status_valid"),
        CheckConstraint("amount_kes > 0", name="amount_positive"),
        # Same idea as the slot index: the database, not Python, stops a double charge.
        Index(
            "uq_payments_active_appointment",
            "appointment_id",
            unique=True,
            postgresql_where=text("status IN ('pending', 'paid')"),
            sqlite_where=text("status IN ('pending', 'paid')"),
        ),
        UniqueConstraint("checkout_request_id"),
        UniqueConstraint("receipt"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    appointment_id: Mapped[int] = mapped_column(ForeignKey("appointments.id"))
    amount_kes: Mapped[int]
    status: Mapped[str] = mapped_column(String(16), default=PaymentStatus.PENDING.value)
    checkout_request_id: Mapped[str | None] = mapped_column(String(64))
    receipt: Mapped[str | None] = mapped_column(String(32))
    detail: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime())
    updated_at: Mapped[datetime] = mapped_column(UtcDateTime())

    appointment: Mapped[Appointment] = relationship()


class MpesaEvent(Base):
    """Every callback we receive, including ones that match nothing. Phone numbers are
    deliberately not stored here."""

    __tablename__ = "mpesa_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    checkout_request_id: Mapped[str | None] = mapped_column(String(64), index=True)
    result_code: Mapped[int | None]
    amount_kes: Mapped[str | None] = mapped_column(String(32))
    receipt: Mapped[str | None] = mapped_column(String(32))
    outcome: Mapped[str] = mapped_column(String(16))  # applied|duplicate|unmatched|review
    received_at: Mapped[datetime] = mapped_column(UtcDateTime())


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), index=True)
    messages: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    # The change the patient has been asked to confirm, and the turn it was proposed in.
    pending: Mapped[dict[str, Any] | None] = mapped_column(JSON(none_as_null=True))
    turn: Mapped[int] = mapped_column(default=0)
    busy_until: Mapped[datetime | None] = mapped_column(UtcDateTime())
    handoff_reason: Mapped[str | None] = mapped_column(String(32))
    handoff_summary: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime())


class ChatTurn(Base):
    """One patient message and what it cost: the source for limits and monitoring."""

    __tablename__ = "chat_turns"
    __table_args__ = (Index("ix_chat_turns_patient_created", "patient_id", "created_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id"))
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"))
    tools: Mapped[list[str]] = mapped_column(JSON, default=list)
    input_tokens: Mapped[int] = mapped_column(default=0)
    output_tokens: Mapped[int] = mapped_column(default=0)
    latency_ms: Mapped[int] = mapped_column(default=0)
    error: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(UtcDateTime(), index=True)
