import json

import httpx
import pytest

from app.receptionist.llm import LLMError, OpenRouterLLM
from app.receptionist.tools import TOOLS

HISTORY = [
    {"role": "user", "content": [{"type": "text", "text": "hi"}]},
    {
        "role": "assistant",
        "content": [{"type": "tool_use", "id": "c1", "name": "list_doctors", "input": {}}],
    },
    {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "c1", "content": "[]"}]},
]


def llm(handler):
    client = httpx.Client(base_url="https://test", transport=httpx.MockTransport(handler))
    return OpenRouterLLM("key", "some/model", client=client)


def test_translates_both_ways():
    sent = {}

    def handler(request):
        sent.update(json.loads(request.content))
        call = {"id": "c2", "function": {"name": "find_slots", "arguments": '{"doctor_id": 1}'}}
        choice = {"finish_reason": "tool_calls", "message": {"tool_calls": [call]}}
        usage = {"prompt_tokens": 7, "completion_tokens": 3}
        return httpx.Response(200, json={"choices": [choice], "usage": usage})

    reply = llm(handler).reply("be helpful", HISTORY, TOOLS)
    assert [m["role"] for m in sent["messages"]] == ["system", "user", "assistant", "tool"]
    assert sent["messages"][3]["tool_call_id"] == "c1"
    assert sent["provider"]["data_collection"] == "deny"
    assert sent["tools"][0]["function"]["name"] == "list_doctors"
    assert reply.stop_reason == "tool_use"
    assert reply.content == [
        {"type": "tool_use", "id": "c2", "name": "find_slots", "input": {"doctor_id": 1}}
    ]
    assert (reply.input_tokens, reply.output_tokens) == (7, 3)


def test_failures_become_llm_errors():
    with pytest.raises(LLMError, match="http_401"):
        llm(lambda r: httpx.Response(401)).reply("s", [], [])
    with pytest.raises(LLMError):
        llm(lambda r: httpx.Response(200, json={"error": "x"})).reply("s", [], [])
