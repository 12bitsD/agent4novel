from __future__ import annotations

import hashlib
import json

import httpx
import pytest

from agent4novel_server.errors import KnownError
from agent4novel_server.llm import ModelRuntime
from agent4novel_server.telemetry import diagnostics_for, reset_telemetry, request_scope


def test_demo_mode_without_credentials() -> None:
    runtime = ModelRuntime({})
    assert runtime.mode == "demo"


def test_generation_parameter_guards() -> None:
    runtime = ModelRuntime({"KIMI_API_KEY": "secret", "A4N_MODEL": "kimi:kimi-k2.8-highspeed"})
    assert runtime.mode == "live"
    with pytest.raises(KnownError):
        runtime.generation_settings({"thinking": "disabled"})
    with pytest.raises(KnownError):
        runtime.generation_settings({"topK": 10})
    longcat = ModelRuntime({"LONGCAT_API_KEY": "secret"})
    settings = longcat.generation_settings({})
    assert settings["parameters"] == {"thinking": "disabled", "temperature": 0.9, "topP": 0.95}


@pytest.mark.asyncio
async def test_live_chat_completion_request_telemetry_and_redaction() -> None:
    reset_telemetry()
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["auth"] = request.headers.get("authorization")
        body = json.loads(request.content)
        seen["body"] = body
        caption = {"inputStage": "脑洞", "summary": "提炼", "elements": [{"kind": "人物", "content": "主角"}], "gaps": []}
        return httpx.Response(200, json={
            "id": "c1", "object": "chat.completion", "model": body["model"],
            "choices": [{"index": 0, "message": {"role": "assistant", "content": json.dumps(caption)}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
        })

    transport = httpx.MockTransport(handler)
    runtime = ModelRuntime(
        {"KIMI_API_KEY": "synthetic-secret", "A4N_MODEL": "kimi:kimi-k2.8-highspeed", "KIMI_BASE_URL": "http://127.0.0.1:9999"},
        transport=transport,
    )
    config = {"model": "kimi:kimi-k2.8-highspeed", "temperature": 0.25, "topP": 0.8, "systemPrompt": "AUTHOR_GUIDANCE_SENTINEL"}
    with request_scope("req-1", "live") as scope:
        result = await runtime.call_llm(
            schema_name="captionContentSchema", system="BASE_SKILL\n\n" + config["systemPrompt"], prompt="作者原始素材:\n合成",
            config=config, work_id="w1", step_id="caption", attempt_id="att-1",
        )
        assert result["summary"] == "提炼"
        assert len(scope["telemetry"]) == 1
    assert seen["path"] == "/chat/completions"
    assert seen["auth"] == "Bearer synthetic-secret"
    assert seen["body"]["model"] == "kimi-k2.8-highspeed"
    assert seen["body"]["temperature"] == 0.25 and seen["body"]["top_p"] == 0.8
    assert seen["body"]["response_format"] == {"type": "json_object"}
    entry = diagnostics_for("w1")["telemetry"][0]
    assert entry["ok"] is True and entry["inputTokens"] == 10 and entry["outputTokens"] == 5
    assert entry["systemHash"] == hashlib.sha256(b"BASE_SKILL\n\nAUTHOR_GUIDANCE_SENTINEL").hexdigest()[:12]
    assert "synthetic-secret" not in json.dumps(entry) and "AUTHOR_GUIDANCE_SENTINEL" not in json.dumps(entry)


@pytest.mark.asyncio
async def test_truncated_and_invalid_output_classification() -> None:
    def truncated(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={
            "choices": [{"message": {"role": "assistant", "content": "{\"inputStage\":"}, "finish_reason": "length"}],
        })

    runtime = ModelRuntime({"KIMI_API_KEY": "k", "A4N_MODEL": "kimi:m"}, transport=httpx.MockTransport(truncated))
    with pytest.raises(KnownError) as exc:
        await runtime.call_llm(
            schema_name="captionContentSchema", system="s", prompt="p", config={}, work_id="w1", step_id="caption", attempt_id="a1",
        )
    assert exc.value.code == "llm-invalid-output" and exc.value.retryable is True
    assert diagnostics_for("w1")["telemetry"][-1]["error"] == "output-truncated"
