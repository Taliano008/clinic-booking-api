"""The only file that knows which model providers we use.

The rest of the app speaks Claude's block format; the OpenRouter client translates to and from it.
"""

import json
from dataclasses import dataclass
from typing import Any, Protocol, cast

import anthropic
import httpx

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


class OpenRouterLLM:
    """Any OpenRouter model that supports tool calls (OpenAI-style chat completions)."""

    def __init__(
        self, api_key: str, model: str, max_tokens: int = 4000, client: httpx.Client | None = None
    ) -> None:
        self.client = client or httpx.Client(
            base_url="https://openrouter.ai/api/v1",
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=60,
            transport=httpx.HTTPTransport(retries=2),
        )
        self.model = model
        self.max_tokens = max_tokens

    def reply(self, system: str, messages: list[Message], tools: list[dict[str, Any]]) -> LLMReply:
        body: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "messages": [{"role": "system", "content": system}, *_to_openai(messages)],
            # Only providers that don't keep or train on what patients type, and that do tools.
            "provider": {"data_collection": "deny", "require_parameters": True},
        }
        if tools:
            body["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": t["name"],
                        "description": t["description"],
                        "parameters": t["input_schema"],
                    },
                }
                for t in tools
            ]
        try:
            r = self.client.post("/chat/completions", json=body)
            r.raise_for_status()
            data = r.json()
            choice = data["choices"][0]
            message = choice["message"]
        except httpx.HTTPStatusError as exc:
            raise LLMError(f"http_{exc.response.status_code}") from exc
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as exc:
            raise LLMError(type(exc).__name__) from exc

        content: list[dict[str, Any]] = []
        if message.get("content"):
            content.append({"type": "text", "text": message["content"]})
        calls = message.get("tool_calls") or []
        for call in calls:
            content.append(
                {
                    "type": "tool_use",
                    "id": call["id"],
                    "name": call["function"]["name"],
                    "input": _arguments(call["function"].get("arguments")),
                }
            )
        finish = choice.get("finish_reason")
        reasons = {"stop": "end_turn", "length": "max_tokens", "content_filter": "refusal"}
        usage = data.get("usage") or {}
        return LLMReply(
            content=content,
            stop_reason="tool_use" if calls else reasons.get(finish, finish),
            input_tokens=usage.get("prompt_tokens", 0),
            output_tokens=usage.get("completion_tokens", 0),
        )


def _arguments(raw: str | None) -> dict[str, Any]:
    """Unreadable arguments become {}, which the tool rejects so the model can try again."""
    try:
        value = json.loads(raw or "{}")
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def _to_openai(messages: list[Message]) -> list[Message]:
    out: list[Message] = []
    for m in messages:
        blocks = m["content"]
        if isinstance(blocks, str):
            out.append({"role": m["role"], "content": blocks})
            continue
        text = "\n".join(b["text"] for b in blocks if b.get("type") == "text")
        if m["role"] == "assistant":
            item: Message = {"role": "assistant", "content": text}
            calls = [
                {
                    "id": b["id"],
                    "type": "function",
                    "function": {"name": b["name"], "arguments": json.dumps(b["input"])},
                }
                for b in blocks
                if b.get("type") == "tool_use"
            ]
            if calls:
                item["tool_calls"] = calls
            out.append(item)
            continue
        out.extend(
            {"role": "tool", "tool_call_id": b["tool_use_id"], "content": b["content"]}
            for b in blocks
            if b.get("type") == "tool_result"
        )
        if text:
            out.append({"role": "user", "content": text})
    return out
