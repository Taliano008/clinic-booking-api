from fastapi import APIRouter

from app.deps import CurrentPatient, Now, ReceptionistDep
from app.schemas import ChatIn, ChatOut

router = APIRouter(tags=["receptionist"])


@router.post("/chat", response_model=ChatOut)
def chat(
    body: ChatIn, current_patient: CurrentPatient, receptionist: ReceptionistDep, now: Now
) -> ChatOut:
    """Talk to the AI receptionist in English, Swahili or both. Omit `conversation_id` to
    start a conversation, then send it back with each message."""
    answer = receptionist.respond(current_patient, body.message, body.conversation_id, now)
    return ChatOut(
        conversation_id=answer.conversation.id,
        reply=answer.text,
        awaiting_confirmation=answer.awaiting_confirmation,
        handed_off=answer.conversation.handoff_reason is not None,
    )
