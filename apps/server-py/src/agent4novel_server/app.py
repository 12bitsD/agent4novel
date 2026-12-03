from __future__ import annotations

import json
import os
import re
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response

from .author_config import AuthorConfigService
from .contracts import check_contract, openapi_document, parse_contract
from .errors import ContractValidationError, KnownError, StoreContractError
from .llm import ModelRuntime
from .pipeline import CommandError, Pipeline, chapter_workflow, production_definition, work_view, workflow_of
from .setting_extension import pending_chapter
from .static_web import serve_static, validate_web_root
from .steps import fake_steps, real_steps
from .store import SqliteStore
from .telemetry import current_request, diagnostics_for, record_command, request_scope, safe_log

GENERIC_STATUSES = {
    "invalid-input": 400,
    "work-not-found": 404,
    "artifact-not-found": 404,
    "chapter-not-ready": 409,
    "advance-in-progress": 409,
    "version-conflict": 409,
    "upstream-changed": 409,
    "artifact-already-approved": 409,
    "setting-gate-not-ready": 409,
    "setting-approval-required": 409,
    "beat-approval-required": 409,
    "beat-gate-not-ready": 409,
    "prose-approval-required": 409,
    "prose-gate-not-ready": 409,
    "direction-not-selected": 409,
    "input-budget-exceeded": 422,
    "llm-invalid-output": 502,
    "llm-unavailable": 503,
    "llm-timeout": 504,
}
EXTENSION_STATUSES = {
    "invalid-input": 400,
    "work-not-found": 404,
    "setting-extension-not-found": 404,
    "setting-extension-base-conflict": 409,
    "setting-extension-request-conflict": 409,
    "setting-extension-stale": 409,
    "setting-extension-chapter-pending": 409,
    "setting-extension-state-conflict": 409,
    "setting-extension-limit": 422,
    "setting-extension-invalid": 422,
}
COMMAND_STATUSES = {
    "invalid-content": 422,
    "input-budget-exceeded": 422,
    "work-not-found": 404,
    "artifact-not-found": 404,
    "llm-invalid-output": 502,
    "llm-unavailable": 503,
    "llm-timeout": 504,
}


def _error_body(err: KnownError) -> dict[str, Any]:
    body: dict[str, Any] = {"code": err.code, "message": err.message, "retryable": err.retryable}
    if err.attempt_id is not None:
        body["attemptId"] = err.attempt_id
    return body


def _format_issues(issues: list[dict[str, Any]]) -> dict[str, Any]:
    formatted: dict[str, Any] = {"issues": [{"path": i["path"], "code": i["code"], "message": "invalid field"} for i in issues[:128]]}
    if len(issues) > 128:
        formatted["issueCount"] = len(issues)
        formatted["issuesTruncated"] = True
    return formatted


def _unavailable() -> JSONResponse:
    return JSONResponse({"code": "internal-error", "message": "response unavailable", "retryable": False}, status_code=500)


async def _read_json(request: Request, max_bytes: int) -> tuple[Any | None, str | None]:
    raw = await request.body()
    if len(raw) > max_bytes:
        return None, "payload-too-large"
    try:
        return json.loads(raw.decode("utf-8")), None
    except Exception:
        return None, "bad-json"


def create_app(
    *,
    data_dir: str,
    web_root: str | None = None,
    env: dict[str, str] | None = None,
) -> FastAPI:
    os.makedirs(data_dir, mode=0o700, exist_ok=True)
    store = SqliteStore(os.path.join(data_dir, "agent4novel.sqlite"))
    runtime = ModelRuntime(dict(os.environ if env is None else env))
    validated_web = validate_web_root(web_root) if web_root else None

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        yield
        store.close()
        await runtime.aclose()

    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None, lifespan=lifespan)
    app.state.demo = runtime.mode == "demo"
    app.state.store = store
    app.state.runtime = runtime

    author_config = AuthorConfigService(store, data_dir, runtime)
    pipeline = Pipeline(
        store=store,
        steps=fake_steps() if runtime.mode == "demo" else real_steps(runtime),
        definition=production_definition(),
        repeat_chapters=True,
        snapshot_config=author_config.snapshot,
    )
    author_config.on_saved = pipeline.clear_failure
    app.state.pipeline = pipeline
    app.state.author_config = author_config

    @app.exception_handler(404)
    async def not_found_handler(request: Request, _exc: Any) -> Response:
        if validated_web is not None:
            static = await serve_static(request, validated_web)
            if static is not None:
                return static
        return JSONResponse({"code": "not-found", "message": "route not found", "retryable": False}, status_code=404)

    @app.exception_handler(KnownError)
    async def known_error_handler(_request: Request, err: KnownError) -> JSONResponse:
        return JSONResponse(_error_body(err), status_code=GENERIC_STATUSES.get(err.code, 500))

    @app.exception_handler(ContractValidationError)
    async def validation_handler(_request: Request, err: ContractValidationError) -> JSONResponse:
        code = "invalid-content" if err.content_error else "invalid-input"
        return JSONResponse({"code": code, "message": code, "retryable": False, **_format_issues(err.issues)}, status_code=422 if err.content_error else 400)

    @app.exception_handler(StoreContractError)
    async def store_error_handler(_request: Request, _err: StoreContractError) -> JSONResponse:
        return _unavailable()

    @app.exception_handler(Exception)
    async def unexpected_handler(_request: Request, _err: Exception) -> JSONResponse:
        return _unavailable()

    @app.get("/openapi.json")
    async def get_openapi() -> dict[str, Any]:
        return openapi_document()

    @app.get("/api/config")
    async def get_config() -> dict[str, Any]:
        return {"demo": app.state.demo}

    @app.get("/api/health")
    async def get_health() -> dict[str, Any]:
        return {"status": "ok"}

    @app.get("/api/works")
    async def list_works() -> list[dict[str, Any]]:
        return store.list_works()

    @app.post("/api/works", status_code=201)
    async def create_work(request: Request) -> JSONResponse:
        body, parse_err = await _read_json(request, 2 * 1024 * 1024)
        if parse_err:
            return JSONResponse({"code": parse_err, "message": parse_err, "retryable": False}, status_code=413 if parse_err == "payload-too-large" else 400)
        issues = check_contract("workCreateRequestSchema", body)
        if issues:
            return JSONResponse({"code": "invalid-input", "message": "invalid input", "retryable": False, **_format_issues(issues)}, status_code=400)
        return JSONResponse(store.create_work(body), status_code=201)

    @app.get("/api/works/{work_id}")
    async def get_work(work_id: str) -> dict[str, Any]:
        return work_view(store, pipeline, work_id)

    @app.put("/api/works/{work_id}/artifacts/creative")
    async def put_creative(work_id: str, request: Request) -> Response:
        body, parse_err = await _read_json(request, 1024 * 1024)
        if parse_err:
            return JSONResponse({"code": parse_err, "message": parse_err, "retryable": False}, status_code=413 if parse_err == "payload-too-large" else 400)
        if not isinstance(body, dict) or not isinstance(body.get("content"), dict):
            return JSONResponse({"code": "invalid-content", "message": "invalid content", "retryable": False}, status_code=422)
        return JSONResponse(pipeline.save_creative_draft(work_id, body["content"], body.get("expectedHeadVersion")))

    @app.post("/api/works/{work_id}/artifacts/creative/select")
    async def select_creative(work_id: str, request: Request) -> Response:
        body, parse_err = await _read_json(request, 1024 * 1024)
        if parse_err:
            return JSONResponse({"code": parse_err, "message": parse_err, "retryable": False}, status_code=413 if parse_err == "payload-too-large" else 400)
        issues = check_contract("selectCreativeRequestSchema", body)
        if issues:
            return JSONResponse({"code": "invalid-input", "message": "invalid input", "retryable": False, **_format_issues(issues)}, status_code=400)
        return JSONResponse(pipeline.select_creative(work_id, body["directionId"], body["expectedHeadVersion"]))

    @app.post("/api/works/{work_id}/artifacts/creative/regenerate")
    async def regenerate_creative(work_id: str, request: Request) -> Response:
        body, parse_err = await _read_json(request, 1024 * 1024)
        if parse_err:
            return JSONResponse({"code": parse_err, "message": parse_err, "retryable": False}, status_code=413 if parse_err == "payload-too-large" else 400)
        issues = check_contract("creativeRegenerateRequestSchema", body)
        if issues:
            content_only = all(i["path"] and i["path"][0] in ("instructions",) for i in issues)
            return JSONResponse({"code": "invalid-content" if content_only else "invalid-input", "message": "invalid request", "retryable": False, **_format_issues(issues)}, status_code=422 if content_only else 400)
        with request_scope(str(uuid.uuid4()), runtime.mode) as scope:
            artifact = await pipeline.regenerate_creative(work_id, body)
            _ = scope
        return JSONResponse(artifact)

    @app.put("/api/works/{work_id}/artifacts/outline")
    async def put_outline(work_id: str, request: Request) -> Response:
        body, parse_err = await _read_json(request, 1024 * 1024)
        if parse_err:
            return JSONResponse({"code": parse_err, "message": parse_err, "retryable": False}, status_code=413 if parse_err == "payload-too-large" else 400)
        if not isinstance(body, dict) or not isinstance(body.get("content"), dict):
            return JSONResponse({"code": "invalid-content", "message": "invalid content", "retryable": False}, status_code=422)
        return JSONResponse(pipeline.save_outline_draft(work_id, body["content"], body.get("expectedHeadVersion")))

    @app.post("/api/works/{work_id}/artifacts/outline/approve")
    async def approve_outline(work_id: str, request: Request) -> Response:
        body, parse_err = await _read_json(request, 4096)
        if parse_err:
            return JSONResponse({"code": parse_err, "message": parse_err, "retryable": False}, status_code=413 if parse_err == "payload-too-large" else 400)
        issues = check_contract("outlineApprovalRequestSchema", body)
        if issues:
            return JSONResponse({"code": "invalid-input", "message": "invalid outline approval request", "retryable": False, **_format_issues(issues)}, status_code=400)
        return JSONResponse(pipeline.approve_outline(work_id, body["expectedArtifactId"], body["expectedHeadVersion"]))

    @app.post("/api/works/{work_id}/artifacts/setting/approve")
    async def approve_setting(work_id: str, request: Request) -> Response:
        body, parse_err = await _read_json(request, 2 * 1024 * 1024)
        if parse_err:
            return JSONResponse({"code": parse_err, "message": parse_err, "retryable": False}, status_code=413 if parse_err == "payload-too-large" else 400)
        if not isinstance(body, dict):
            return JSONResponse({"code": "invalid-input", "message": "invalid setting request", "retryable": False}, status_code=400)
        issues = check_contract("settingApproveRequestSchema", body)
        if issues:
            content_error = all(i["path"] and i["path"][0] == "content" for i in issues)
            return JSONResponse({"code": "invalid-content" if content_error else "invalid-input", "message": "invalid setting request", "retryable": False, **_format_issues(issues)}, status_code=422 if content_error else 400)
        return JSONResponse(pipeline.approve_setting(work_id, body["expectedHeadVersion"], body["content"]))

    def _advance_error(err: BaseException, scope: dict[str, Any]) -> JSONResponse:
        if isinstance(err, CommandError):
            return JSONResponse(
                {"code": "internal-error", "message": "internal-error", "retryable": False, "command": err.command, "telemetry": scope["telemetry"]},
                status_code=500,
            )
        if isinstance(err, KnownError):
            return JSONResponse(_error_body(err), status_code=GENERIC_STATUSES.get(err.code, 500))
        if isinstance(err, ContractValidationError):
            return JSONResponse({"code": "invalid-input", "message": "invalid-input", "retryable": False, **_format_issues(err.issues)}, status_code=400)
        return _unavailable()

    @app.post("/api/works/{work_id}/advance")
    async def advance(work_id: str) -> Response:
        request_id = str(uuid.uuid4())
        started = int(time.time() * 1000)
        with request_scope(request_id, runtime.mode) as scope:
            try:
                outcome = await pipeline.advance(work_id)
            except BaseException as err:
                return _advance_error(err, scope)
            safe_log({"event": "pipeline.advance", "requestId": request_id, "workId": work_id, "outcome": outcome["kind"], "latencyMs": int(time.time() * 1000) - started})
            return JSONResponse({**outcome, "telemetry": scope["telemetry"]})

    @app.post("/api/works/{work_id}/chapters/start")
    async def start_chapter(work_id: str, request: Request) -> Response:
        body, parse_err = await _read_json(request, 4096)
        if parse_err:
            return JSONResponse({"code": parse_err, "message": parse_err, "retryable": False}, status_code=413 if parse_err == "payload-too-large" else 400)
        if check_contract("startChapterRequestSchema", body):
            return JSONResponse({"code": "invalid-input", "message": "invalid chapter start request", "retryable": False}, status_code=400)
        with request_scope(str(uuid.uuid4()), runtime.mode) as scope:
            try:
                outcome = await pipeline.start_chapter(work_id, body)
            except BaseException as err:
                return _advance_error(err, scope)
            return JSONResponse({**outcome, "telemetry": scope["telemetry"]})

    @app.get("/api/works/{work_id}/telemetry")
    async def get_telemetry(work_id: str, request: Request) -> Response:
        params = dict(request.query_params)
        if any(k not in ("requestId", "attemptId") for k in params):
            return JSONResponse({"code": "invalid-input", "message": "invalid query", "retryable": False}, status_code=400)
        if store.get_work(work_id) is None:
            return JSONResponse({"code": "work-not-found", "message": "work not found", "retryable": False}, status_code=404)
        return JSONResponse(diagnostics_for(work_id, params))

    @app.post("/api/works/{work_id}/approve")
    async def generic_approve(work_id: str, request: Request) -> Response:
        body, parse_err = await _read_json(request, 4096)
        if parse_err:
            return JSONResponse({"code": parse_err, "message": parse_err, "retryable": False}, status_code=413 if parse_err == "payload-too-large" else 400)
        if check_contract("approveRequestSchema", body):
            return JSONResponse({"code": "invalid-input", "message": "invalid input", "retryable": False}, status_code=400)
        if body["kind"] == "creative":
            return JSONResponse({"code": "direction-not-selected", "message": "creative must be approved via select", "retryable": False}, status_code=409)
        pipeline.approve(work_id, body["kind"], body.get("chapter"))
        return JSONResponse(pipeline.get_state(work_id))

    @app.get("/api/works/{work_id}/artifacts/{kind}/{chapter}/versions/{version}")
    async def get_historical_artifact(work_id: str, kind: str, chapter: int, version: int, request: Request) -> Response:
        if kind not in ("beat", "prose") or chapter < 1 or version < 1:
            return JSONResponse({"code": "invalid-input", "message": "invalid history query", "retryable": False}, status_code=400)
        artifact_id = request.query_params.get("artifactId")
        if not artifact_id:
            return JSONResponse({"code": "invalid-input", "message": "missing artifactId", "retryable": False}, status_code=400)
        if store.get_work(work_id) is None:
            return JSONResponse({"code": "work-not-found", "message": "work not found", "retryable": False}, status_code=404)
        artifact = store.get_artifact_version(work_id, kind, chapter, artifact_id, version)
        if artifact is None:
            return JSONResponse({"code": "artifact-not-found", "message": "artifact version not found", "retryable": False}, status_code=404)
        return JSONResponse(artifact)

    def _reject_command(kind: str, operation: str, scope: dict[str, Any], code: str, work_id: str) -> JSONResponse:
        command = {
            "kind": "request-rejected",
            "requestId": scope["requestId"],
            "operation": operation,
            "executionMode": scope["executionMode"],
            "latencyMs": int(time.time() * 1000) - scope["startedAt"],
            "writeOutcome": "not-committed",
            "failureStage": "request",
            "attemptIds": [],
        }
        record_command(work_id, command, code)
        return JSONResponse({"code": code, "message": code, "retryable": False, "command": command}, status_code=413 if code == "payload-too-large" else 400)

    def _command_workflow(kind: str, work_id: str, chapter: int, is_regenerate: bool) -> dict[str, Any]:
        state = pipeline.get_state(work_id)
        if is_regenerate:
            work = store.get_work(work_id)
            target = chapter_workflow(work, chapter, "start-next-chapter" if pipeline.repeat_chapters else None) if work else None
            if target is not None:
                return target
        return {
            **workflow_of(state, pipeline.failure_of(work_id, state.get("nextStepId")), pipeline.completion_kind),
            "nextStepId": state.get("nextStepId"),
        }

    async def _handle_domain_command(kind: str, operation: str, work_id: str, request: Request) -> Response:
        with request_scope(str(uuid.uuid4()), runtime.mode) as scope:
            body, parse_err = await _read_json(request, 1024 * 1024)
            if parse_err:
                return _reject_command(kind, operation, scope, parse_err, work_id)
            if not isinstance(body, dict):
                return _reject_command(kind, operation, scope, "bad-json", work_id)
            chapter = body.get("chapter")
            if not isinstance(chapter, int) or isinstance(chapter, bool) or chapter < 1:
                return _reject_command(kind, operation, scope, "unsupported-chapter", work_id)
            head_schema = "proseSaveRequestHeadSchema" if operation == "save-prose" else f"{kind}RequestHeadSchema"
            head_issues = check_contract(head_schema, {k: v for k, v in body.items() if k in ("chapter", "expectedArtifactId", "expectedHeadVersion", "expectedHumanStatus")})
            if head_issues:
                return _reject_command(kind, operation, scope, "invalid-input", work_id)
            schema_name = {
                "approve-beat": "beatApproveRequestSchema",
                "regenerate-beat": "beatRegenerateRequestSchema",
                "approve-prose": "proseApproveRequestSchema",
                "regenerate-prose": "proseRegenerateRequestSchema",
                "save-prose": "proseSaveRequestSchema",
            }[operation]
            issues = check_contract(schema_name, body)
            if issues and any(not i["path"] or i["path"][0] not in ("content", "instructions", "regeneration") for i in issues):
                if any(i["path"] and i["path"][0] == "regeneration" for i in issues) and not any(
                    not i["path"] or i["path"][0] not in ("content", "instructions", "regeneration") for i in issues
                ):
                    pass
                else:
                    return _reject_command(kind, operation, scope, "invalid-input", work_id)
            try:
                if issues:
                    raise ContractValidationError(issues)
                if operation == "approve-beat":
                    result = await pipeline.approve_beat(work_id, chapter, body["expectedArtifactId"], body["expectedHeadVersion"], body["content"])
                elif operation == "regenerate-beat":
                    result = await pipeline.regenerate_beat(work_id, body)
                elif operation == "approve-prose":
                    result = await pipeline.approve_prose(work_id, chapter, body["expectedArtifactId"], body["expectedHeadVersion"], body["content"])
                elif operation == "save-prose":
                    result = await pipeline.save_prose(work_id, body)
                else:
                    result = await pipeline.regenerate_prose(work_id, body)
                return JSONResponse(
                    {
                        **result,
                        "workflow": _command_workflow(kind, work_id, chapter, operation.startswith("regenerate")),
                        "telemetry": scope["telemetry"],
                    }
                )
            except CommandError as err:
                before_response = err.command.get("failureStage") != "response"
                known = err.cause if before_response and isinstance(err.cause, KnownError) else None
                payload: dict[str, Any] = {
                    "code": err.code,
                    "message": err.code,
                    "retryable": known.retryable if known else False,
                    "command": err.command,
                    "telemetry": scope["telemetry"],
                }
                if known and known.input_budget:
                    payload["inputBudget"] = known.input_budget
                if before_response and isinstance(err.cause, ContractValidationError) and err.code == "invalid-content":
                    payload.update(_format_issues(err.cause.issues))
                status = COMMAND_STATUSES.get(err.code, 409 if known is not None else (422 if isinstance(err.cause, ContractValidationError) and err.code == "invalid-content" else 500))
                return JSONResponse(payload, status_code=status)
            except ContractValidationError as err:
                return JSONResponse(
                    {"code": "invalid-content", "message": "invalid-content", "retryable": False, **_format_issues(err.issues), "telemetry": scope["telemetry"]},
                    status_code=422,
                )

    @app.post("/api/works/{work_id}/artifacts/beat/approve")
    async def beat_approve(work_id: str, request: Request) -> Response:
        return await _handle_domain_command("beat", "approve-beat", work_id, request)

    @app.post("/api/works/{work_id}/artifacts/beat/regenerate")
    async def beat_regenerate(work_id: str, request: Request) -> Response:
        return await _handle_domain_command("beat", "regenerate-beat", work_id, request)

    @app.post("/api/works/{work_id}/artifacts/prose/approve")
    async def prose_approve(work_id: str, request: Request) -> Response:
        return await _handle_domain_command("prose", "approve-prose", work_id, request)

    @app.post("/api/works/{work_id}/artifacts/prose/regenerate")
    async def prose_regenerate(work_id: str, request: Request) -> Response:
        return await _handle_domain_command("prose", "regenerate-prose", work_id, request)

    @app.post("/api/works/{work_id}/artifacts/prose/save")
    async def prose_save(work_id: str, request: Request) -> Response:
        return await _handle_domain_command("prose", "save-prose", work_id, request)

    @app.post("/api/works/{work_id}/artifacts/beat/select")
    async def beat_select(work_id: str, request: Request) -> Response:
        body, parse_err = await _read_json(request, 1024 * 1024)
        if parse_err:
            return JSONResponse({"code": parse_err, "message": parse_err, "retryable": False}, status_code=413 if parse_err == "payload-too-large" else 400)
        issues = check_contract("beatVariantSelectionRequestSchema", body)
        if issues:
            return JSONResponse({"code": "invalid-input", "message": "invalid input", "retryable": False, **_format_issues(issues)}, status_code=400)
        return JSONResponse(await pipeline.select_beat_variant(work_id, body))

    def _config_error(err: BaseException) -> JSONResponse:
        if isinstance(err, KnownError):
            status = 409 if err.code == "version-conflict" else (404 if err.code in ("work-not-found", "agent-file-unavailable") else 400)
            return JSONResponse({"code": err.code, "message": err.message, "retryable": False}, status_code=status)
        return _unavailable()

    @app.get("/api/works/{work_id}/agent-config")
    async def get_agent_config(work_id: str) -> Response:
        try:
            return JSONResponse(author_config.get(work_id))
        except BaseException as err:
            return _config_error(err)

    @app.put("/api/works/{work_id}/agent-config")
    async def put_agent_config(work_id: str, request: Request) -> Response:
        try:
            raw = await request.body()
            if len(raw) > 196_608:
                return JSONResponse({"code": "payload-too-large", "message": "configuration request exceeds byte limit", "retryable": False}, status_code=413)
            try:
                body = json.loads(raw.decode("utf-8"))
            except Exception as err:
                raise KnownError("config-invalid", "invalid configuration request") from err
            return JSONResponse(author_config.save(work_id, body))
        except BaseException as err:
            return _config_error(err)

    @app.post("/api/works/{work_id}/agent-files")
    async def post_agent_file(work_id: str, request: Request) -> Response:
        try:
            raw = await request.body()
            if len(raw) > 196_608:
                return JSONResponse({"code": "payload-too-large", "message": "configuration request exceeds byte limit", "retryable": False}, status_code=413)
            try:
                body = json.loads(raw.decode("utf-8"))
            except Exception as err:
                raise KnownError("config-invalid", "invalid configuration request") from err
            return JSONResponse(author_config.upload(work_id, body))
        except BaseException as err:
            return _config_error(err)

    @app.get("/api/works/{work_id}/agent-files/{file_id}")
    async def get_agent_file(work_id: str, file_id: str) -> Response:
        try:
            return JSONResponse(author_config.read_file(work_id, file_id))
        except BaseException as err:
            return _config_error(err)

    def _bad_example_error(err: BaseException) -> JSONResponse:
        if isinstance(err, KnownError):
            status = 409 if err.code == "version-conflict" else (404 if err.code in ("work-not-found", "bad-example-not-found") else 400)
            return JSONResponse({"code": err.code, "message": err.message, "retryable": False}, status_code=status)
        return _unavailable()

    @app.post("/api/works/{work_id}/bad-examples")
    async def post_bad_example(work_id: str, request: Request) -> Response:
        try:
            raw = await request.body()
            if len(raw) > 196_608:
                return JSONResponse({"code": "payload-too-large", "message": "selection request exceeds byte limit", "retryable": False}, status_code=413)
            try:
                body = json.loads(raw.decode("utf-8"))
            except Exception as err:
                raise KnownError("bad-example-invalid", "invalid selection request") from err
            return JSONResponse(store.mark_bad_example(work_id, body))
        except BaseException as err:
            return _bad_example_error(err)

    @app.get("/api/works/{work_id}/bad-examples")
    async def list_bad_examples(work_id: str, request: Request) -> Response:
        try:
            query: dict[str, int] = {}
            for key, value in request.query_params.items():
                if key not in ("chapter", "after") or len(request.query_params.getlist(key)) != 1 or not re.fullmatch(r"[1-9][0-9]*", value):
                    raise KnownError("bad-example-invalid", "invalid selection query")
                query[key] = int(value)
            return JSONResponse(store.list_bad_examples(work_id, query))
        except BaseException as err:
            return _bad_example_error(err)

    @app.get("/api/works/{work_id}/bad-examples/{sample_id}")
    async def get_bad_example(work_id: str, sample_id: str) -> Response:
        try:
            record = store.get_bad_example(work_id, sample_id)
            if record is None:
                raise KnownError("bad-example-not-found", "bad example not found")
            return JSONResponse(record)
        except BaseException as err:
            return _bad_example_error(err)

    UUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")

    def _extension_error(err: BaseException) -> JSONResponse:
        if isinstance(err, KnownError) and err.code in EXTENSION_STATUSES:
            return JSONResponse({"code": err.code, "message": err.code, "retryable": False}, status_code=EXTENSION_STATUSES[err.code])
        return _unavailable()

    @app.get("/api/works/{work_id}/setting-extensions/{request_id}")
    async def get_setting_extension(work_id: str, request_id: str) -> Response:
        if not UUID_RE.match(request_id):
            return JSONResponse({"code": "invalid-input", "message": "invalid setting extension request", "retryable": False}, status_code=400)
        try:
            return JSONResponse(store.get_setting_extension(work_id, request_id))
        except BaseException as err:
            return _extension_error(err)

    async def _post_extension(operation: str, work_id: str, request: Request, request_id: str | None = None) -> Response:
        invalid = {"code": "invalid-input", "message": "invalid setting extension request", "retryable": False}
        if request_id is not None and not UUID_RE.match(request_id):
            return JSONResponse(invalid, status_code=400)
        raw = await request.body()
        if len(raw) > 2 * 1024 * 1024:
            return JSONResponse({"code": "payload-too-large", "message": "setting extension body exceeds limit", "retryable": False}, status_code=413)
        try:
            body = json.loads(raw.decode("utf-8"))
        except Exception:
            return JSONResponse(invalid, status_code=400)
        schema = "settingExtensionProposeRequestSchema" if operation == "propose" else "settingExtensionActionRequestSchema"
        issues = check_contract(schema, body)
        if issues:
            logical = operation == "propose" and all(i["path"] and i["path"][0] == "extension" and i["code"] == "too_big" for i in issues)
            return JSONResponse(
                {
                    **({"code": "setting-extension-limit", "message": "setting extension exceeds logical limits", "retryable": False} if logical else invalid),
                    **_format_issues(issues),
                },
                status_code=422 if logical else 400,
            )
        if request_id is not None and request_id != body["requestId"]:
            return JSONResponse(invalid, status_code=400)
        try:
            if operation == "propose":
                receipt = store.propose_setting_extension(work_id, body)
            elif operation == "approve":
                receipt = store.approve_setting_extension(work_id, body)
            else:
                receipt = store.cancel_setting_extension(work_id, body)
            return JSONResponse(receipt, status_code=201 if operation == "propose" else 200)
        except BaseException as err:
            return _extension_error(err)

    @app.post("/api/works/{work_id}/setting-extensions")
    async def propose_setting_extension(work_id: str, request: Request) -> Response:
        return await _post_extension("propose", work_id, request)

    @app.post("/api/works/{work_id}/setting-extensions/{request_id}/approve")
    async def approve_setting_extension(work_id: str, request_id: str, request: Request) -> Response:
        return await _post_extension("approve", work_id, request, request_id)

    @app.post("/api/works/{work_id}/setting-extensions/{request_id}/cancel")
    async def cancel_setting_extension(work_id: str, request_id: str, request: Request) -> Response:
        return await _post_extension("cancel", work_id, request, request_id)

    @app.get("/{full_path:path}")
    @app.head("/{full_path:path}")
    async def static_fallback(request: Request, full_path: str) -> Response:
        _ = full_path
        if validated_web is not None:
            static = await serve_static(request, validated_web)
            if static is not None:
                return static
        return JSONResponse({"code": "not-found", "message": "route not found", "retryable": False}, status_code=404)

    return app
