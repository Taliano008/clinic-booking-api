"""What the model is allowed to do.

Two rules are enforced here in code, not in the prompt:
1. No tool accepts a patient id. The patient comes from the verified token.
2. Writes take two steps in two different patient messages: propose, then confirm. The model
   cannot propose and confirm in one go, however it is persuaded.
"""

import logging
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any

from app.errors import AppError, NotFoundError
from app.models import Appointment, Conversation, Patient
from app.receptionist.clock import describe
from app.services.booking import WEEKDAYS, BookingService
from app.services.deposits import DepositService

logger = logging.getLogger("clinic.receptionist")

HANDOFF_REASONS = ["emergency", "medical_question", "patient_request", "payment", "other"]


def _tool(name: str, description: str, **props: dict[str, Any]) -> dict[str, Any]:
    return {
        "name": name,
        "description": description,
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": props,
            "required": list(props),
            "additionalProperties": False,
        },
    }


_DOCTOR = {"type": "integer", "description": "Doctor id from list_doctors"}
_APPT = {"type": "integer", "description": "Appointment id from my_appointments"}
_START = {
    "type": "string",
    "description": "Clinic-local start on the 24-hour clock, YYYY-MM-DDTHH:MM, e.g. "
    "2030-01-08T14:30. Must be a start_time returned by find_slots.",
}

TOOLS: list[dict[str, Any]] = [
    _tool("list_doctors", "List the clinic's doctors with id, specialty and weekly hours."),
    _tool(
        "find_slots",
        "List every free 30-minute slot for one doctor on one date. An empty list means nothing "
        "is free that day; check list_doctors to see whether the doctor works then.",
        doctor_id=_DOCTOR,
        date={"type": "string", "description": "Clinic-local date, YYYY-MM-DD"},
    ),
    _tool(
        "my_appointments",
        "List this patient's upcoming appointments with ids and deposit status.",
    ),
    _tool(
        "propose_booking",
        "Prepare a new booking and check it is possible. Books nothing: the patient must agree "
        "in their next message, then call confirm_change.",
        doctor_id=_DOCTOR,
        start_time=_START,
    ),
    _tool(
        "propose_reschedule",
        "Prepare moving an appointment to a new time with the same doctor. Changes nothing until "
        "confirm_change.",
        appointment_id=_APPT,
        new_start_time=_START,
    ),
    _tool(
        "propose_cancellation",
        "Prepare cancelling an appointment. Changes nothing until confirm_change.",
        appointment_id=_APPT,
        reason={
            "type": "string",
            "description": "The patient's reason in a few words, or 'Not given'",
        },
    ),
    _tool(
        "confirm_change",
        "Carry out the change proposed in your previous reply. Call it only when the patient's "
        "latest message clearly agrees.",
    ),
    _tool(
        "request_deposit",
        "Send an M-Pesa prompt to the patient's phone for an appointment's deposit, or return the "
        "status of one already sent. Call it only when the patient agreed to pay or asks about it.",
        appointment_id=_APPT,
    ),
    _tool(
        "handoff_to_staff",
        "Flag this conversation for clinic staff to follow up.",
        reason={"type": "string", "enum": HANDOFF_REASONS},
        summary={"type": "string", "description": "One sentence for staff, no diagnosis"},
    ),
]


_TYPES = {"integer": int, "string": str}


def _well_typed(name: str, args: dict[str, Any]) -> bool:
    props = next(t for t in TOOLS if t["name"] == name)["input_schema"]["properties"]
    return set(args) == set(props) and all(
        type(value) is _TYPES[props[key]["type"]] for key, value in args.items()
    )


class BadInput(AppError):
    pass


@dataclass
class Toolbox:
    conversation: Conversation
    patient: Patient
    booking: BookingService
    deposits: DepositService
    now: datetime
    completed: list[str] = field(default_factory=list)  # changes made during this turn

    def run(self, name: str, args: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        """Run one tool call. Returns (result, is_error); never raises for a bad call."""
        if name not in {t["name"] for t in TOOLS}:
            return {"error": "UNKNOWN_TOOL"}, True
        if not _well_typed(name, args):  # not every model enforces the schema itself
            return {"error": "BAD_INPUT", "detail": "Wrong arguments for this tool"}, True
        try:
            return getattr(self, f"_{name}")(**args), False
        except AppError as exc:
            return {"error": exc.code, "detail": exc.detail}, True
        except TypeError:
            return {"error": "BAD_INPUT", "detail": "Wrong arguments for this tool"}, True

    # --------------------------------------------------------------------- reads
    def _list_doctors(self) -> dict[str, Any]:
        doctors = []
        for d in self.booking.list_doctors():
            hours: dict[str, list[str]] = {}
            for w in sorted(d.working_hours, key=lambda w: (w.weekday, w.start_time)):
                block = f"{w.start_time:%H:%M}-{w.end_time:%H:%M}"
                hours.setdefault(WEEKDAYS[w.weekday], []).append(block)
            doctors.append({"id": d.id, "name": d.name, "specialty": d.specialty, "hours": hours})
        return {"doctors": doctors}

    def _find_slots(self, doctor_id: int, date: str) -> dict[str, Any]:
        slots = self.booking.availability(doctor_id, _parse_date(date), self.now)
        return {"slots": [describe(s.start.astimezone(self.booking.tz)) for s in slots]}

    def _my_appointments(self) -> dict[str, Any]:
        rows = self.booking.upcoming_for_patient(self.patient.id, self.now)
        return {"appointments": [self._appointment(a) for a in rows]}

    # -------------------------------------------------------------------- writes
    def _propose_booking(self, doctor_id: int, start_time: str) -> dict[str, Any]:
        start = self._parse_start(start_time)
        doctor = self.booking.ensure_bookable(doctor_id, start, self.now)
        return self._propose(
            {"action": "book", "doctor_id": doctor.id, "start": start.isoformat()},
            {"doctor": doctor.name, **describe(start)},
        )

    def _propose_reschedule(self, appointment_id: int, new_start_time: str) -> dict[str, Any]:
        appt = self._own(appointment_id)
        start = self._parse_start(new_start_time)
        doctor = self.booking.ensure_bookable(appt.doctor_id, start, self.now)
        return self._propose(
            {"action": "reschedule", "appointment_id": appt.id, "start": start.isoformat()},
            {"doctor": doctor.name, "from": self._when(appt), "to": describe(start)},
        )

    def _propose_cancellation(self, appointment_id: int, reason: str) -> dict[str, Any]:
        appt = self._own(appointment_id)
        reason = reason.strip()[:500] or "Not given"
        return self._propose(
            {"action": "cancel", "appointment_id": appt.id, "reason": reason},
            {"doctor": appt.doctor.name, **self._when(appt)},
        )

    def _confirm_change(self) -> dict[str, Any]:
        pending = self.conversation.pending
        # Only the message right after the proposal can confirm it. That blocks both
        # "propose and confirm in one go" and a stray "ok" confirming something long forgotten.
        if pending is None or pending["turn"] != self.conversation.turn - 1:
            raise BadInput(
                "NOT_CONFIRMED",
                "There is no change the patient has just agreed to. Propose it, ask them, and "
                "wait for their next message.",
            )
        self.conversation.pending = None
        self.booking.db.commit()  # spend it first: the booking service may roll back

        action = pending["action"]
        if action == "book":
            start = datetime.fromisoformat(pending["start"])
            appt = self.booking.book(pending["doctor_id"], self.patient.id, start, self.now)
        elif action == "reschedule":
            start = datetime.fromisoformat(pending["start"])
            appt = self._own(pending["appointment_id"])
            appt = self.booking.reschedule(appt.id, start, self.now)
        else:
            appt = self._own(pending["appointment_id"])
            appt = self.booking.cancel(appt.id, pending["reason"], self.now)
        self.completed.append(action)
        result = {"done": action, "appointment": self._appointment(appt)}
        if action == "cancel" and self.deposits.active(appt.id):
            result["note"] = "A deposit was paid or is pending. Hand off to staff about it."
        return result

    def _request_deposit(self, appointment_id: int) -> dict[str, Any]:
        payment = self.deposits.request(self._own(appointment_id), self.now)
        return {
            "status": payment.status,
            "amount_kes": payment.amount_kes,
            "receipt": payment.receipt,
        }

    def _handoff_to_staff(self, reason: str, summary: str) -> dict[str, Any]:
        if reason not in HANDOFF_REASONS:
            raise BadInput("BAD_INPUT", f"reason must be one of {HANDOFF_REASONS}")
        # An emergency is never downgraded by a later, milder handoff.
        if self.conversation.handoff_reason != "emergency":
            self.conversation.handoff_reason = reason
            self.conversation.handoff_summary = summary[:500]
        self.booking.db.commit()
        logger.warning("handoff conversation=%s reason=%s", self.conversation.id, reason)
        return {"flagged_for_staff": True}

    # ------------------------------------------------------------------- helpers
    def _propose(self, change: dict[str, Any], summary: dict[str, Any]) -> dict[str, Any]:
        self.conversation.pending = {**change, "turn": self.conversation.turn}
        self.booking.db.commit()
        return {"proposed": change["action"], **summary, "next": "Ask the patient to confirm."}

    def _own(self, appointment_id: int) -> Appointment:
        appt = self.booking.get_appointment(appointment_id)
        if appt.patient_id != self.patient.id:  # same answer as "doesn't exist": no probing
            raise NotFoundError("APPOINTMENT_NOT_FOUND", f"Appointment {appointment_id} not found")
        return appt

    def _when(self, appt: Appointment) -> dict[str, str]:
        return describe(appt.start_time.astimezone(self.booking.tz))

    def _appointment(self, appt: Appointment) -> dict[str, Any]:
        deposit = self.deposits.latest(appt.id)
        return {
            "id": appt.id,
            "doctor": appt.doctor.name,
            **self._when(appt),
            "status": appt.status,
            "deposit": deposit.status if deposit else "none",
        }

    def _parse_start(self, value: str) -> datetime:
        try:
            start = datetime.fromisoformat(value)
        except (TypeError, ValueError):
            raise BadInput("BAD_INPUT", "start_time must look like 2030-01-08T14:30") from None
        if start.tzinfo is None:
            start = start.replace(tzinfo=self.booking.tz)
        return start.astimezone(UTC).astimezone(self.booking.tz)


def _parse_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        raise BadInput("BAD_INPUT", "date must look like 2030-01-08") from None
