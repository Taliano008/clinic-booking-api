"""Deposit rules. Callbacks can arrive twice, late, or not at all, so:

* a paid deposit never becomes unpaid
* an unknown result leaves the deposit pending rather than guessing
* money that doesn't match what we asked for goes to `review`, never silently to `paid`
* every callback is recorded, even if it matches nothing
"""

import logging
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.errors import ConflictError, UnavailableError
from app.models import Appointment, AppointmentStatus, MpesaEvent, Payment, PaymentStatus
from app.services.mpesa import FINAL_FAILURES, MpesaError, PaymentGateway

logger = logging.getLogger("clinic.payments")

PROMPT_LIFETIME = timedelta(minutes=2)  # customers get about a minute to enter their PIN


class DepositService:
    def __init__(self, db: Session, gateway: PaymentGateway | None, amount_kes: int) -> None:
        self.db = db
        self.gateway = gateway
        self.amount_kes = amount_kes

    def _gateway(self) -> PaymentGateway:
        if self.gateway is None:
            raise UnavailableError("PAYMENTS_DISABLED", "M-Pesa payments are not configured")
        return self.gateway

    def active(self, appointment_id: int) -> Payment | None:
        return self.db.scalar(
            select(Payment).where(
                Payment.appointment_id == appointment_id,
                Payment.status.in_([PaymentStatus.PENDING.value, PaymentStatus.PAID.value]),
            )
        )

    def latest(self, appointment_id: int) -> Payment | None:
        return self.db.scalar(
            select(Payment)
            .where(Payment.appointment_id == appointment_id)
            .order_by(Payment.id.desc())
            .limit(1)
        )

    def request(self, appt: Appointment, now: datetime) -> Payment:
        """Send a prompt, or return the existing deposit if one is already open or paid."""
        gateway = self._gateway()
        if appt.status != AppointmentStatus.BOOKED.value:
            raise ConflictError("APPOINTMENT_CANCELLED", "This appointment is cancelled")
        latest = self.latest(appt.id)
        if latest is not None and latest.status == PaymentStatus.REVIEW.value:
            raise ConflictError("PAYMENT_IN_REVIEW", "Staff are checking an earlier payment")
        current = self.active(appt.id)
        if current is not None:
            current = self.refresh(current, now)
            if current.status != PaymentStatus.FAILED.value:
                return current

        payment = Payment(
            appointment_id=appt.id, amount_kes=self.amount_kes, created_at=now, updated_at=now
        )
        self.db.add(payment)
        try:
            self.db.commit()  # claim the slot in the unique index BEFORE prompting anyone
        except IntegrityError:
            self.db.rollback()
            raise ConflictError(
                "PAYMENT_IN_PROGRESS", "A deposit for this appointment is already in progress"
            ) from None
        try:
            payment.checkout_request_id = gateway.push(
                appt.patient.phone or "", self.amount_kes, f"APPT{appt.id}", now
            )
        except MpesaError as exc:
            self._set(payment, PaymentStatus.FAILED, str(exc), now)
            self.db.commit()
            raise UnavailableError("PAYMENT_NOT_SENT", str(exc)) from exc
        self.db.commit()
        return payment

    def refresh(self, payment: Payment, now: datetime) -> Payment:
        """Ask Daraja what happened, for when the callback never arrives."""
        if payment.status != PaymentStatus.PENDING.value:
            return payment
        if now - payment.created_at < PROMPT_LIFETIME:
            return payment
        if payment.checkout_request_id is None:  # we crashed between claiming and prompting
            self._set(payment, PaymentStatus.FAILED, "The prompt was never sent", now)
            self.db.commit()
            return payment
        try:
            result = self._gateway().query(payment.checkout_request_id, now)
        except MpesaError as exc:
            logger.warning("mpesa_query_failed payment=%s error=%s", payment.id, exc)
            return payment
        locked = self._locked(payment.checkout_request_id)
        if locked is None or locked.status != PaymentStatus.PENDING.value or result is None:
            self.db.commit()
            return locked or payment
        if result.result_code == 0:
            self._mark_paid(locked, now)
        elif result.result_code in FINAL_FAILURES:
            self._set(locked, PaymentStatus.FAILED, FINAL_FAILURES[result.result_code], now)
        self.db.commit()
        return locked

    def handle_callback(self, payload: dict[str, Any], now: datetime) -> str:
        """Apply one Daraja callback. Returns the recorded outcome."""
        body = payload.get("Body")
        cb = body.get("stkCallback") if isinstance(body, dict) else None
        if not isinstance(cb, dict) or not isinstance(cb.get("CheckoutRequestID"), str):
            logger.warning("mpesa_callback_malformed")
            return "malformed"
        checkout_id = cb["CheckoutRequestID"][:64]
        try:
            code: int | None = int(cb.get("ResultCode"))  # type: ignore[arg-type]
        except (TypeError, ValueError):
            code = None
        items = _metadata(cb)
        receipt = str(items["MpesaReceiptNumber"])[:32] if "MpesaReceiptNumber" in items else None
        amount = str(items["Amount"])[:32] if "Amount" in items else None

        payment = self._locked(checkout_id)
        outcome = self._apply(payment, code, amount, receipt, now)
        self.db.add(
            MpesaEvent(
                checkout_request_id=checkout_id,
                result_code=code,
                amount_kes=amount,
                receipt=receipt,
                outcome=outcome,
                received_at=now,
            )
        )
        self.db.commit()
        log = logger.info if outcome in ("applied", "duplicate") else logger.warning
        log("mpesa_callback checkout=%s code=%s outcome=%s", checkout_id, code, outcome)
        return outcome

    # ------------------------------------------------------------------- helpers
    def _apply(
        self,
        payment: Payment | None,
        code: int | None,
        amount: str | None,
        receipt: str | None,
        now: datetime,
    ) -> str:
        if payment is None or code is None:
            return "unmatched"
        if code != 0:
            if payment.status != PaymentStatus.PENDING.value:
                return "duplicate"
            detail = FINAL_FAILURES.get(code, "The payment did not go through")
            self._set(payment, PaymentStatus.FAILED, detail, now)
            return "applied"
        if payment.status in (PaymentStatus.PAID.value, PaymentStatus.REVIEW.value):
            if payment.receipt is None and receipt is not None:
                payment.receipt = receipt  # paid via refresh(); the callback adds the receipt
            return "duplicate"
        payment.receipt = receipt
        if not _same_amount(amount, payment.amount_kes):
            detail = f"Expected KES {payment.amount_kes}, received {amount}"
            self._set(payment, PaymentStatus.REVIEW, detail, now)
            return "review"
        self._mark_paid(payment, now)
        return "applied" if payment.status == PaymentStatus.PAID.value else "review"

    def _mark_paid(self, payment: Payment, now: datetime) -> None:
        other = self.active(payment.appointment_id)
        if other is not None and other.id != payment.id:
            self._set(payment, PaymentStatus.REVIEW, "Paid after a second prompt was sent", now)
        elif payment.appointment.status != AppointmentStatus.BOOKED.value:
            self._set(payment, PaymentStatus.REVIEW, "Paid after the visit was cancelled", now)
        else:
            self._set(payment, PaymentStatus.PAID, None, now)

    @staticmethod
    def _set(payment: Payment, status: PaymentStatus, detail: str | None, now: datetime) -> None:
        payment.status = status.value
        payment.detail = detail
        payment.updated_at = now

    def _locked(self, checkout_request_id: str) -> Payment | None:
        return self.db.scalar(
            select(Payment)
            .where(Payment.checkout_request_id == checkout_request_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )


def _metadata(cb: dict[str, Any]) -> dict[str, Any]:
    meta = cb.get("CallbackMetadata")
    items = meta.get("Item") if isinstance(meta, dict) else None
    if not isinstance(items, list):
        return {}
    return {
        i["Name"]: i["Value"] for i in items if isinstance(i, dict) and "Name" in i and "Value" in i
    }


def _same_amount(received: str | None, expected: int) -> bool:
    try:
        return received is not None and Decimal(received) == expected
    except InvalidOperation:
        return False
