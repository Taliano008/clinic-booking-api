"""The only file that knows which model provider we use."""

from dataclasses import dataclass
from typing import Any, Protocol, cast

import anthropic

Message = dict[str, Any]


class LLMError(Exception):
    """The model could not be reached or refused the request."""


@dataclass(frozen=True)
class LLMReply:
    content: list[dict[str, Any]]  # stored and sent back to the model unchanged
    stop_reason: str | None
    input_tokens: int = 0
    output_tokens: int = 0

    @property
    def text(self) -> str:
        return "\n".join(b["text"] for b in self.content if b.get("type") == "text").strip()


class LLM(Protocol):
    def reply(
        self, system: str, messages: list[Message], tools: list[dict[str, Any]]
    ) -> LLMReply: ...


class ClaudeLLM:
    def __init__(self, api_key: str, model: str, max_tokens: int = 4000) -> None:
        self.client = anthropic.Anthropic(api_key=api_key, timeout=30, max_retries=2)
        self.model = model
        self.max_tokens = max_tokens  # includes any thinking the model does

    def reply(self, system: str, messages: list[Message], tools: list[dict[str, Any]]) -> LLMReply:
        extra: dict[str, Any] = {"tools": tools} if tools else {}
        try:
            r = self.client.messages.create(
                model=self.model,
                max_tokens=self.max_tokens,
                system=system,
                messages=cast(Any, messages),
                **extra,
            )
        except anthropic.AnthropicError as exc:
            raise LLMError(type(exc).__name__) from exc
        return LLMReply(
            content=[b.to_dict() for b in r.content],
            stop_reason=r.stop_reason,
            input_tokens=r.usage.input_tokens,
            output_tokens=r.usage.output_tokens,
        )
