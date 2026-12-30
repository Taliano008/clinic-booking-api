"""The conversation loop: patient message -> model -> tools -> model -> reply."""

import json
import logging
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from app.config import Settings
from app.errors import ConflictError, NotFoundError, RateLimitedError, UnavailableError
from app.models import ChatTurn, Conversation, Patient
from app.receptionist.llm import LLM, LLMError
from app.receptionist.prompt import SYSTEM_PROMPT
from app.receptionist.tools import TOOLS, Toolbox
from app.services.booking import BookingService
from app.services.deposits import DepositService

logger = logging.getLogger("clinic.receptionist")

LOCK_FOR = timedelta(minutes=5)  # released at the end of a turn; this only covers a crash
MAX_TURNS = 40

SORRY = (
    "Sorry, I can't answer that here. In an emergency call 999 or 112. "
    "/ Samahani, siwezi kujibu hapa. Kwa dharura piga 999 au 112."
)
DONE_BUT_SILENT = (
    "Your change went through, but I couldn't write a full reply. Please check your appointments. "
    "/ Mabadiliko yamefanyika. Tafadhali angalia miadi yako."
)


@dataclass(frozen=True)
class Answer:
    conversation: Conversation
    text: str
    awaiting_confirmation: bool


class Receptionist:
    def __init__(
        self,
        db: Session,
        settings: Settings,
        llm: LLM,
        booking: BookingService,
        deposits: DepositService,
    ) -> None:
        self.db = db
        self.settings = settings
        self.llm = llm
        self.booking = booking
        self.deposits = deposits

    def respond(
        self, patient: Patient, message: str, conversation_id: str | None, now: datetime
    ) -> Answer:
        self._check_limits(patient, now)
        convo = self._open(patient, conversation_id, now)
        turn = ChatTurn(
            conversation_id=convo.id,
            patient_id=patient.id,
            tools=[],
            input_tokens=0,
            output_tokens=0,
            created_at=now,
        )
        self.db.add(turn)
        self.db.commit()

        started = time.perf_counter()
        toolbox = Toolbox(convo, patient, self.booking, self.deposits, now)
        local = now.astimezone(self.booking.tz)
        messages = list(convo.messages)
        messages.append(
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": f"[Clinic time: {local:%A %Y-%m-%d %H:%M}]"},
                    {"type": "text", "text": message},
                ],
            }
        )
        used: list[str] = []
        keep = False  # only a finished exchange becomes part of the history
        try:
            text = self._loop(messages, toolbox, turn, used)
            keep = True
        except LLMError as exc:
            turn.error = str(exc)[:64]
            if not toolbox.completed:
                raise UnavailableError(
                    "ASSISTANT_UNAVAILABLE", "The assistant is unavailable. Please try again."
                ) from exc
            text = DONE_BUT_SILENT  # never report failure for a change that was made
            messages.append({"role": "assistant", "content": [{"type": "text", "text": text}]})
            keep = True
        finally:
            turn.tools = used
            turn.latency_ms = int((time.perf_counter() - started) * 1000)
            if keep:
                convo.messages = messages
            else:
                convo.pending = None  # the patient never saw the proposal, so "yes" can't mean it
            convo.busy_until = None
            self.db.commit()
            logger.info(
                "chat_turn %s",
                json.dumps(
                    {
                        "conversation": convo.id,
                        "turn": convo.turn,
                        "tools": used,
                        "in": turn.input_tokens,
                        "out": turn.output_tokens,
                        "ms": turn.latency_ms,
                        "error": turn.error,
                    }
                ),
            )
        waiting = convo.pending is not None and convo.pending["turn"] == convo.turn
        return Answer(convo, text, waiting)

    def _loop(
        self,
        messages: list[dict[str, object]],
        toolbox: Toolbox,
        turn: ChatTurn,
        used: list[str],
    ) -> str:
        for _ in range(self.settings.chat_max_tool_rounds):
            self.db.commit()  # hand the DB connection back while we wait for the model
            reply = self.llm.reply(SYSTEM_PROMPT, messages, TOOLS)
            turn.input_tokens += reply.input_tokens
            turn.output_tokens += reply.output_tokens
            if reply.stop_reason == "tool_use":
                results: list[dict[str, object]] = []
                for block in reply.content:
                    if block.get("type") != "tool_use":
                        continue
                    result, is_error = toolbox.run(block["name"], block["input"])
                    used.append(block["name"] + ("!" if is_error else ""))
                    results.append(
                        {
                            "type": "tool_result",
                            "tool_use_id": block["id"],
                            "content": json.dumps(result, ensure_ascii=False),
                            "is_error": is_error,
                        }
                    )
                messages.append({"role": "assistant", "content": reply.content})
                messages.append({"role": "user", "content": results})
                continue
            if reply.stop_reason == "end_turn" and reply.text:
                messages.append({"role": "assistant", "content": reply.content})
                return reply.text
            if reply.stop_reason == "refusal":
                messages.append({"role": "assistant", "content": [{"type": "text", "text": SORRY}]})
                return SORRY
            raise LLMError(f"stop:{reply.stop_reason}")
        raise LLMError("too_many_tool_rounds")

    def _open(self, patient: Patient, conversation_id: str | None, now: datetime) -> Conversation:
        if conversation_id is None:
            convo = Conversation(
                id=str(uuid.uuid4()),
                patient_id=patient.id,
                messages=[],
                turn=1,
                busy_until=now + LOCK_FOR,
                created_at=now,
            )
            self.db.add(convo)
            self.db.flush()
            return convo

        existing = self.db.get(Conversation, conversation_id)
        if existing is None or existing.patient_id != patient.id:
            raise NotFoundError("CONVERSATION_NOT_FOUND", "Conversation not found")
        if existing.turn >= MAX_TURNS:
            raise ConflictError("CONVERSATION_TOO_LONG", "Please start a new conversation")
        # One atomic UPDATE decides who owns the turn, so a double-tapped "yes" runs once.
        claimed = self.db.scalar(
            update(Conversation)
            .where(
                Conversation.id == conversation_id,
                or_(Conversation.busy_until.is_(None), Conversation.busy_until < now),
            )
            .values(busy_until=now + LOCK_FOR, turn=Conversation.turn + 1)
            .returning(Conversation.id)
            .execution_options(synchronize_session=False)
        )
        if claimed is None:
            self.db.rollback()
            raise ConflictError("CONVERSATION_BUSY", "Still answering your previous message")
        self.db.commit()
        self.db.refresh(existing)
        return existing

    def _check_limits(self, patient: Patient, now: datetime) -> None:
        recent = select(func.count(ChatTurn.id)).where(
            ChatTurn.created_at > now - timedelta(days=1)
        )
        mine = self.db.scalar(recent.where(ChatTurn.patient_id == patient.id)) or 0
        if (
            mine >= self.settings.chat_daily_limit_per_patient
            or (self.db.scalar(recent) or 0) >= self.settings.chat_daily_limit_total
        ):
            raise RateLimitedError("CHAT_LIMIT_REACHED", "Daily chat limit reached. Try tomorrow.")
