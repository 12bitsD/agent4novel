from __future__ import annotations

import asyncio
import hashlib
import json
import re
import time
from pathlib import Path
from typing import Any, Awaitable, Callable
from urllib.parse import urlparse

import httpx

from .contracts import check_contract, utf16_length
from .errors import KnownError
from .telemetry import current_request, record_telemetry, safe_log

DEFAULT_MODELS = {
    "deepseek": "deepseek:deepseek-chat",
    "longcat": "longcat:LongCat-2.0",
    "kimi": "kimi:kimi-k2.8-highspeed",
}
DEFAULT_BASE_URLS = {
    "deepseek": "https://api.deepseek.com",
    "longcat": "https://api.longcat.chat/openai/v1",
    "kimi": "https://api.moonshot.cn/v1",
}
MODEL_PATTERN = re.compile(r"^(deepseek|kimi):[a-zA-Z0-9_.-]{1,96}$|^longcat:LongCat-2\.0$")
SAFE_FINISH_REASONS = frozenset({"stop", "length", "content-filter", "tool-calls", "error", "other", "unknown"})


class ModelConfigError(Exception):
    code = "llm-config-invalid"


def _hash12(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


FENCE_RE = re.compile(r"^```(?:json|JSON)?[ \t]*\r?\n([\s\S]*?)\r?\n?```$")


def _strip_code_fence(text: str) -> str:
    stripped = text.strip()
    match = FENCE_RE.match(stripped)
    return match.group(1).strip() if match else stripped


async def _read_bounded(response: httpx.Response, limit: int = 8192) -> bytes:
    chunks: list[bytes] = []
    total = 0
    async for chunk in response.aiter_bytes():
        chunks.append(chunk)
        total += len(chunk)
        if total >= limit:
            break
    return b"".join(chunks)[:limit]


def _trim(env: dict[str, str], name: str) -> str | None:
    value = (env.get(name) or "").strip()
    return value or None


def parse_model_id(raw: str) -> tuple[str, str]:
    if not MODEL_PATTERN.match(raw):
        raise ModelConfigError("unsupported model id")
    provider, model = raw.split(":", 1)
    return provider, model


def _parse_base_url(raw: str, name: str) -> str:
    parsed = urlparse(raw)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ModelConfigError(f"{name} must be an absolute http(s) URL")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ModelConfigError(f"{name} must not contain credentials, query parameters, or a hash")
    loopback = parsed.hostname == "localhost" or parsed.hostname == "::1" or parsed.hostname.startswith("127.")
    if parsed.scheme == "http" and not loopback:
        raise ModelConfigError(f"{name} must use https unless it targets a loopback host")
    return raw.rstrip("/")


def _skills_root() -> Path:
    return Path(__file__).resolve().parent / "skills"


class ModelRuntime:
    def __init__(self, env: dict[str, str], *, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.keys = {
            "deepseek": _trim(env, "DEEPSEEK_API_KEY"),
            "longcat": _trim(env, "LONGCAT_API_KEY"),
            "kimi": _trim(env, "KIMI_API_KEY") or _trim(env, "MOONSHOT_API_KEY"),
        }
        self.base_urls = {
            provider: _parse_base_url(_trim(env, f"{provider.upper()}_BASE_URL") or DEFAULT_BASE_URLS[provider], f"{provider.upper()}_BASE_URL")
            for provider in DEFAULT_BASE_URLS
        }
        explicit = _trim(env, "A4N_MODEL")
        if explicit:
            provider, _ = parse_model_id(explicit)
            if not self.keys.get(provider):
                raise ModelConfigError(f"A4N_MODEL selects provider {provider} but its API key is missing")
            self.default_model_id = explicit
        else:
            self.default_model_id = next(
                (DEFAULT_MODELS[p] for p in ("deepseek", "longcat", "kimi") if self.keys.get(p)),
                DEFAULT_MODELS["deepseek"],
            )
        raw_timeout = _trim(env, "A4N_LLM_TIMEOUT_MS")
        if raw_timeout:
            if not raw_timeout.isdigit() or not (1000 <= int(raw_timeout) <= 900_000):
                raise ModelConfigError("A4N_LLM_TIMEOUT_MS must be an integer between 1000 and 900000")
            self.request_timeout_ms = int(raw_timeout)
        else:
            self.request_timeout_ms = 120_000
        provider, _ = parse_model_id(self.default_model_id)
        self.mode = "live" if self.keys.get(provider) else "demo"
        self._client = httpx.AsyncClient(transport=transport, timeout=self.request_timeout_ms / 1000)
        self._skill_cache: dict[str, str] = {}

    async def aclose(self) -> None:
        await self._client.aclose()

    def load_skill(self, step_id: str) -> str:
        if step_id not in self._skill_cache:
            self._skill_cache[step_id] = (_skills_root() / step_id / "SKILL.md").read_text(encoding="utf-8")
        return self._skill_cache[step_id]

    def system_for(self, step_id: str, config: dict[str, Any], override: str | None = None) -> str:
        base = override if override is not None else self.load_skill(step_id)
        guidance = config.get("systemPrompt")
        system = f"{base}\n\nAuthor writing guidance (output contracts still apply):\n{guidance}" if guidance else base
        if config.get("configRevision") is not None and utf16_length(system) > 48_000:
            raise KnownError("config-invalid", "assembled author system context exceeds budget")
        return system

    def resolve_endpoint(self, model_override: str | None) -> tuple[str, str, str, str]:
        model_id = model_override or self.default_model_id
        try:
            provider, model = parse_model_id(model_id)
        except ModelConfigError as err:
            raise KnownError("llm-unavailable", "invalid model configuration", retryable=False) from err
        api_key = self.keys.get(provider)
        if not api_key:
            raise KnownError("llm-unavailable", f'LLM provider "{provider}" is not configured', retryable=False)
        return provider, model, api_key, f"{self.base_urls[provider]}/chat/completions"

    def generation_settings(self, config: dict[str, Any] | None = None) -> dict[str, Any]:
        config = config or {}
        if "topK" in config or "top_k" in config or check_contract("agentConfigSchema", config):
            raise KnownError("llm-unavailable", "invalid or unsupported generation parameters", retryable=False)
        selected = config.get("model") or self.default_model_id
        provider, _ = parse_model_id(selected)
        is_longcat = provider == "longcat"
        if config.get("thinking") is not None and not is_longcat:
            raise KnownError("llm-unavailable", "thinking control requires LongCat-2.0", retryable=False)
        parameters: dict[str, Any] = {"thinking": "disabled", "temperature": 0.9, "topP": 0.95} if is_longcat else {}
        for key in ("thinking", "temperature", "topP"):
            if config.get(key) is not None:
                parameters[key] = config[key]
        return {"parameters": parameters}

    async def call_llm(
        self,
        *,
        schema_name: str,
        system: str,
        prompt: str,
        config: dict[str, Any],
        work_id: str,
        step_id: str,
        attempt_id: str,
        chapter: int | None = None,
        max_output_tokens: int = 8000,
        effective_config: dict[str, Any] | None = None,
        on_delta: Callable[[str], Awaitable[None]] | None = None,
    ) -> Any:
        started = int(time.time() * 1000)
        request = current_request()
        model_id = config.get("model") or self.default_model_id
        base: dict[str, Any] = {
            "stepId": step_id,
            **({"chapter": chapter} if chapter is not None else {}),
            "attemptId": attempt_id,
            "model": model_id if MODEL_PATTERN.match(model_id) else "unrecognized-model",
            **({"requestId": request["requestId"]} if request else {}),
            "promptChars": utf16_length(prompt),
            "promptHash": _hash12(prompt),
            "systemHash": _hash12(system),
        }
        for key in ("configRevision", "configFiles"):
            if config.get(key) is not None:
                base[key] = config[key]

        raw_text = ""
        finish_reason = "unknown"
        usage: dict[str, Any] = {}
        try:
            provider, model, api_key, url = self.resolve_endpoint(config.get("model"))
            settings = self.generation_settings(config)["parameters"]
            base["generation"] = settings
            payload: dict[str, Any] = {
                "model": model,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
                "response_format": {"type": "json_object"},
                "max_tokens": max_output_tokens,
                "stream": True,
            }
            if "temperature" in settings:
                payload["temperature"] = settings["temperature"]
            if "topP" in settings:
                payload["top_p"] = settings["topP"]
            if provider == "longcat" and "thinking" in settings:
                payload["thinking"] = {"type": settings["thinking"]}

            async with asyncio.timeout(self.request_timeout_ms / 1000):
                async with self._client.stream(
                    "POST", url, json=payload, headers={"Authorization": f"Bearer {api_key}"}
                ) as response:
                    if response.status_code >= 400:
                        error_body = await _read_bounded(response)
                        error_code = None
                        try:
                            error_code = json.loads(error_body).get("error", {}).get("code")
                        except Exception:
                            pass
                        if error_code in ("context_length_exceeded", "max_context_length"):
                            raise _ClassifiedLlmError("context-limit")
                        raise _ClassifiedLlmError("network")
                    content_type = response.headers.get("content-type", "")
                    if "text/event-stream" in content_type:
                        chunks: list[str] = []
                        async for line in response.aiter_lines():
                            if not line.startswith("data:"):
                                continue
                            data = line[5:].strip()
                            if not data or data == "[DONE]":
                                continue
                            event = json.loads(data)
                            if event.get("usage"):
                                usage = event["usage"]
                            choices = event.get("choices") or []
                            if choices:
                                delta = (choices[0].get("delta") or {}).get("content")
                                if delta:
                                    chunks.append(delta)
                                    if on_delta is not None:
                                        await on_delta(delta)
                                if choices[0].get("finish_reason"):
                                    finish_reason = choices[0]["finish_reason"]
                        raw_text = "".join(chunks)
                    else:
                        body = await response.aread()
                        parsed_body = json.loads(body)
                        choice = (parsed_body.get("choices") or [{}])[0]
                        raw_text = (choice.get("message") or {}).get("content") or ""
                        finish_reason = choice.get("finish_reason") or "unknown"
                        usage = parsed_body.get("usage") or {}

                if finish_reason == "length":
                    raise _ClassifiedLlmError("output-truncated")
                parsed = json.loads(_strip_code_fence(raw_text))
                issues = check_contract(schema_name, parsed)
                if issues:
                    raise _ClassifiedLlmError("output-schema")
            if finish_reason not in SAFE_FINISH_REASONS:
                finish_reason = "unknown"
            telemetry = {
                **base,
                "ok": True,
                "latencyMs": int(time.time() * 1000) - started,
                **({"inputTokens": usage["prompt_tokens"]} if isinstance(usage.get("prompt_tokens"), int) else {}),
                **({"outputTokens": usage["completion_tokens"]} if isinstance(usage.get("completion_tokens"), int) else {}),
                "finishReason": finish_reason,
            }
            record_telemetry(work_id, telemetry)
            safe_log({"event": "llm.call", **telemetry})
            return parsed
        except asyncio.CancelledError:
            raise
        except Exception as err:
            if isinstance(err, KnownError) and err.code == "config-invalid":
                raise
            category = self._classify(err)
            telemetry = {
                **base,
                "ok": False,
                "latencyMs": int(time.time() * 1000) - started,
                "error": category,
                **({"outputTokens": usage["completion_tokens"]} if isinstance(usage.get("completion_tokens"), int) else {}),
                "finishReason": finish_reason if finish_reason in SAFE_FINISH_REASONS else "unknown",
            }
            record_telemetry(work_id, telemetry)
            safe_log({"event": "llm.error", **telemetry, "textChars": utf16_length(raw_text)})
            if category == "timeout":
                raise KnownError("llm-timeout", "llm request timed out", retryable=True, attempt_id=attempt_id) from err
            if category in ("output-schema", "output-truncated"):
                raise KnownError("llm-invalid-output", "llm output failed schema validation", retryable=True, attempt_id=attempt_id) from err
            retryable = not isinstance(err, KnownError) or err.retryable
            raise KnownError("llm-unavailable", "llm request unavailable", retryable=retryable, attempt_id=attempt_id) from err

    @staticmethod
    def _classify(err: BaseException) -> str:
        if isinstance(err, _ClassifiedLlmError):
            return err.category
        if isinstance(err, (httpx.TimeoutException, TimeoutError)):
            return "timeout"
        if isinstance(err, KnownError) and not err.retryable:
            return "configuration"
        if isinstance(err, json.JSONDecodeError):
            return "output-schema"
        return "network"


class _ClassifiedLlmError(Exception):
    def __init__(self, category: str) -> None:
        super().__init__(category)
        self.category = category
