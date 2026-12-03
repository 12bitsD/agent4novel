from __future__ import annotations

import asyncio
import json
import os
import stat
import sys
import uuid
from contextvars import ContextVar
from pathlib import Path
from typing import Any

from .contracts import check_contract, iso_now, utf16_length
from .errors import KnownError
from .llm import ModelConfigError, ModelRuntime
from .pipeline import _guard_ok
from .steps import real_steps
from .telemetry import safe_log, telemetry_for

CONSUMES = {
    "caption": (),
    "creative": ("caption",),
    "outline": ("creative",),
    "setting": ("caption", "creative", "outline"),
    "beat": ("outline", "setting"),
    "prose": ("beat", "setting"),
}
FILES = {"input": "input.json", "invocation": "invocation.json", "result": "result.json", "meta": "meta.json"}


class StepRecordError(Exception):
    code = "recording-failed"

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def _ensure_private_directory(directory: str) -> None:
    try:
        info = os.lstat(directory)
    except FileNotFoundError as err:
        raise StepRecordError("record-directory-missing") from err
    except OSError as err:
        raise StepRecordError("record-directory-unreadable") from err
    if not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode):
        raise StepRecordError("record-directory-not-private")
    if info.st_mode & 0o077:
        raise StepRecordError("record-directory-permissions")


def _write_json_exclusive(directory: str, name: str, value: Any) -> None:
    target = os.path.join(directory, name)
    temporary = os.path.join(directory, f".{name}.{uuid.uuid4()}.tmp")
    try:
        if os.path.lexists(target):
            raise StepRecordError(f"record-file-collision:{name}")
        fd = os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        try:
            os.write(fd, (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
            os.fsync(fd)
        finally:
            os.close(fd)
        os.chmod(temporary, 0o600)
        os.link(temporary, target)
        os.unlink(temporary)
        os.chmod(target, 0o600)
    except StepRecordError:
        raise
    except FileExistsError as err:
        raise StepRecordError(f"record-file-collision:{name}") from err
    except OSError as err:
        raise StepRecordError(f"record-write-failed:{name}") from err
    finally:
        if os.path.lexists(temporary):
            try:
                os.unlink(temporary)
            except OSError:
                pass


def _replace_json(directory: str, name: str, value: Any) -> None:
    target = os.path.join(directory, name)
    temporary = os.path.join(directory, f".{name}.{uuid.uuid4()}.tmp")
    try:
        info = os.lstat(target)
        if not stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode):
            raise StepRecordError(f"record-file-not-regular:{name}")
        fd = os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        try:
            os.write(fd, (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
            os.fsync(fd)
        finally:
            os.close(fd)
        os.chmod(temporary, 0o600)
        os.replace(temporary, target)
        os.chmod(target, 0o600)
    except StepRecordError:
        raise
    except FileNotFoundError as err:
        raise StepRecordError(f"record-file-missing:{name}") from err
    except OSError as err:
        raise StepRecordError(f"record-write-failed:{name}") from err


class StepRecorder:
    def __init__(self, request: dict[str, Any], run_id: str, step_id: str, model: str) -> None:
        _ensure_private_directory(request["dir"])
        self.request = request
        self.run_id = run_id
        self.step_id = step_id
        self.model = model
        self.started_at = iso_now()

    @classmethod
    def start(cls, request: dict[str, Any], step_input: dict[str, Any], run_id: str, step_id: str, model: str) -> StepRecorder:
        recorder = cls(request, run_id, step_id, model)
        directory = request["dir"]
        _write_json_exclusive(directory, FILES["input"], {"formatVersion": 1, "input": step_input, "sources": request["sources"]})
        _write_json_exclusive(
            directory,
            FILES["invocation"],
            {
                "formatVersion": 1, "captured": False, "capturedAt": None, "system": None, "prompt": None, "model": None,
                "attemptId": None, "effectiveConfig": None, "generation": None, "sdkOptions": None,
                "maxOutputTokens": None, "maxRetries": None, "requestTimeoutMs": None,
            },
        )
        _write_json_exclusive(directory, FILES["meta"], recorder._meta(False, "in-progress", None))
        return recorder

    def _meta(self, complete: bool, status: str, finished_at: str | None) -> dict[str, Any]:
        return {
            "formatVersion": 1,
            "complete": complete,
            "status": status,
            "runId": self.run_id,
            "stepId": self.step_id,
            "executionMode": "live",
            "model": self.model,
            "startedAt": self.started_at,
            "finishedAt": finished_at,
            "gitCommit": self.request["version"].get("gitCommit"),
            "gitDirty": self.request["version"].get("gitDirty"),
            "sources": self.request["sources"],
            "files": FILES,
        }

    def capture_invocation(self, value: dict[str, Any]) -> None:
        invocation = {"formatVersion": 1, "captured": True, "capturedAt": iso_now(), **value}
        _replace_json(self.request["dir"], FILES["invocation"], invocation)

    def finish(self, status: str, content: Any, code: str | None, retryable: bool | None, telemetry: list[dict[str, Any]]) -> dict[str, Any]:
        try:
            result = {
                "formatVersion": 1,
                "status": status,
                "content": content,
                "diagnostic": {"code": code, "retryable": retryable, "error": None, "telemetry": telemetry},
            }
            _write_json_exclusive(self.request["dir"], FILES["result"], result)
            _replace_json(self.request["dir"], FILES["meta"], self._meta(True, "complete", iso_now()))
            return {"status": "complete", "dir": self.request["dir"], "error": None}
        except StepRecordError as err:
            return {"status": "failed", "dir": self.request["dir"], "error": err.reason}
        except Exception:
            return {"status": "failed", "dir": self.request["dir"], "error": "record-write-failed"}


def _validate_experiment_request(request: Any) -> str | None:
    if not isinstance(request, dict) or check_contract("stepExperimentRequestSchema", request):
        return "invalid-input"
    step_id = request.get("stepId")
    step_input = request.get("input") or {}
    chapter_step = step_id in ("beat", "prose")
    regen = step_input.get("regeneration")
    if chapter_step != (step_input.get("chapter") is not None):
        return "invalid-input"
    if not chapter_step and regen is not None and step_id != "creative":
        return "invalid-input"
    if regen is not None:
        schema = {"creative": "creativeContentSchema", "beat": "beatEditDraftSchema", "prose": "proseEditDraftSchema"}[step_id]
        content = regen.get("content")
        if step_id == "creative" and content is None:
            return None
        if check_contract(schema, content):
            return "invalid-input"
    return None


async def run_isolated_step(request: dict[str, Any], *, env: dict[str, str] | None = None) -> dict[str, Any]:
    run_id = f"experiment-{uuid.uuid4()}"
    env_map = dict(os.environ if env is None else env)
    if isinstance(request, dict) and isinstance(request.get("config"), dict) and request["config"].get("model"):
        env_map["A4N_MODEL"] = request["config"]["model"]
    selected_model = (request.get("config") or {}).get("model") if isinstance(request, dict) else None
    step_id = request.get("stepId") if isinstance(request, dict) else "caption"
    base = {"runId": run_id, "stepId": step_id, "executionMode": "live", "model": selected_model or "deepseek:deepseek-chat"}
    recorder: StepRecorder | None = None
    parsed_ok = False
    try:
        validation_error = _validate_experiment_request(request)
        if validation_error:
            raise KnownError("invalid-input", "invalid step experiment request")
        parsed_ok = True
        runtime = ModelRuntime(env_map)
        base["model"] = selected_model or runtime.default_model_id
        if request.get("record"):
            recorder = StepRecorder.start(request["record"], request["input"], run_id, step_id, base["model"])
        upstream = request["input"].get("upstream") or {}
        for kind in CONSUMES[step_id]:
            if kind not in upstream or not _guard_ok(kind, upstream[kind]):
                raise KnownError("invalid-input", f"invalid upstream {kind}")
        chapter = request["input"].get("chapter")
        previous = upstream.get("previousChapter")
        if step_id in ("beat", "prose"):
            if (chapter == 1 and previous is not None) or (chapter > 1 and (not isinstance(previous, dict) or previous.get("chapter") != chapter - 1)):
                raise KnownError("invalid-input", "previousChapter must match chapter - 1")
        if runtime.mode != "live":
            raise KnownError("llm-unavailable", "Live model configuration required")
        if recorder is not None:
            original_call = runtime.call_llm

            async def recording_call(**kwargs: Any) -> Any:
                settings = runtime.generation_settings(kwargs["config"])["parameters"]
                recorder.capture_invocation(
                    {
                        "system": kwargs["system"],
                        "prompt": kwargs["prompt"],
                        "model": kwargs["config"].get("model") or runtime.default_model_id,
                        "attemptId": kwargs["attempt_id"],
                        "effectiveConfig": {
                            "model": kwargs["config"].get("model") or runtime.default_model_id,
                            "directionCount": (kwargs.get("effective_config") or {}).get("directionCount"),
                            "thinking": settings.get("thinking"),
                            "temperature": settings.get("temperature"),
                            "topP": settings.get("topP"),
                        },
                        "generation": {
                            "thinking": settings.get("thinking"),
                            "temperature": settings.get("temperature"),
                            "topP": settings.get("topP"),
                        },
                        "sdkOptions": {
                            "temperature": settings.get("temperature"),
                            "topP": settings.get("topP"),
                            "providerOptions": {"longcat": {"thinking": {"type": settings["thinking"]}}} if settings.get("thinking") else None,
                        },
                        "maxOutputTokens": kwargs.get("max_output_tokens") or 8000,
                        "maxRetries": 0 if step_id in ("setting", "beat", "prose") else None,
                        "requestTimeoutMs": runtime.request_timeout_ms,
                    }
                )
                return await original_call(**kwargs)

            runtime.call_llm = recording_call  # type: ignore[method-assign]
        if request.get("systemPrompt"):
            original_system_for = runtime.system_for
            sp_override = request["systemPrompt"]
            runtime.system_for = lambda sid, cfg, override=None: original_system_for(sid, cfg, override or sp_override)  # type: ignore[method-assign]
        step_fn = real_steps(runtime)[step_id]
        step_input = {**request["input"], "upstream": upstream, "workId": run_id}
        output = await step_fn(step_input, request.get("config") or {})
        telemetry = telemetry_for(run_id)
        recording = recorder.finish("succeeded", output["content"], None, None, telemetry) if recorder else None
        return {**base, "kind": "succeeded", "content": output["content"], "telemetry": telemetry, **({"recording": recording} if recording else {})}
    except BaseException as err:
        if isinstance(err, StepRecordError):
            code, retryable = "recording-failed", False
        elif isinstance(err, KnownError):
            code, retryable = err.code, err.retryable
        elif isinstance(err, ModelConfigError):
            code, retryable = "llm-config-invalid", False
        else:
            code, retryable = "step-failed", False
        telemetry = telemetry_for(run_id)
        recording = None
        if recorder is not None:
            recording = recorder.finish("failed", None, code, retryable, telemetry)
        elif parsed_ok and request.get("record"):
            recording = {
                "status": "failed",
                "dir": request["record"]["dir"],
                "error": err.reason if isinstance(err, StepRecordError) else "recording-not-prepared",
            }
        return {**base, "kind": "failed", "code": code, "retryable": retryable, "telemetry": telemetry, **({"recording": recording} if recording else {})}


def _load_local_env() -> None:
    for parent in Path(__file__).resolve().parents:
        candidate = parent / ".env.local"
        if candidate.is_file():
            for line in candidate.read_text(encoding="utf-8").splitlines():
                stripped = line.strip()
                if not stripped or stripped.startswith("#") or "=" not in stripped:
                    continue
                key, value = stripped.split("=", 1)
                key = key.strip()
                if key and key not in os.environ:
                    os.environ[key] = value.strip().strip('"').strip("'")
            return


def _redirect_logs_to_stderr() -> None:
    from . import llm as llm_module
    from . import pipeline as pipeline_module
    from . import telemetry as telemetry_module

    def stderr_log(value: Any) -> None:
        try:
            print(json.dumps(value, ensure_ascii=False, default=str), file=sys.stderr, flush=True)
        except Exception:
            pass

    telemetry_module.safe_log = stderr_log
    llm_module.safe_log = stderr_log
    pipeline_module.safe_log = stderr_log


def main() -> int:
    raw = sys.stdin.buffer.read(1024 * 1024 + 1)
    if len(raw) > 1024 * 1024:
        print(json.dumps({"code": "payload-too-large"}), file=sys.stderr)
        return 1
    try:
        request = json.loads(raw.decode("utf-8"))
    except Exception:
        print(json.dumps({"code": "invalid-input"}), file=sys.stderr)
        return 1
    if _validate_experiment_request(request):
        print(json.dumps({"code": "invalid-input"}), file=sys.stderr)
        return 1
    _redirect_logs_to_stderr()
    _load_local_env()
    if request.get("config", {}).get("model"):
        os.environ["A4N_MODEL"] = request["config"]["model"]
    result = asyncio.run(run_isolated_step(request))
    sys.stdout.write(json.dumps(result, ensure_ascii=False, separators=(",", ":")) + "\n")
    sys.stdout.flush()
    return 1 if result["kind"] == "failed" else 0


if __name__ == "__main__":
    raise SystemExit(main())
