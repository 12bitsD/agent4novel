from __future__ import annotations

import asyncio
import json
import os
import re
import time
import uuid
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from starlette.exceptions import HTTPException as StarletteHTTPException

from .author_config import AuthorConfigService
from .contracts import (
    MAX_SAFE_INTEGER,
    UUID_RE,
    check_contract,
    fast_valid,
    normalize_contract,
    openapi_document,
    utf16_length,
)
from .errors import ContractValidationError, KnownError, StoreContractError
from .llm import ModelRuntime
from .pipeline import CommandError, Pipeline, chapter_workflow, production_definition, work_view, workflow_of
from .seed import seed_demo as seed_demo_works
from .static_web import serve_static, validate_web_root
from .steps import fake_steps, real_steps
from .store import SqliteStore
from .telemetry import diagnostics_for, record_command, request_scope, safe_log

GENERIC_STATUSES = {
    "bad-json": 400,
    "invalid-input": 400,
    "payload-too-large": 413,
    "not-found": 404,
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
    "invalid-content": 422,
    "input-budget-exceeded": 422,
    "llm-invalid-output": 502,
    "llm-unavailable": 503,
    "llm-timeout": 504,
    "internal-error": 500,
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

COMMAND_SCHEMAS = {
    "approve-beat": "beatApproveRequestSchema",
    "regenerate-beat": "beatRegenerateRequestSchema",
    "approve-prose": "proseApproveRequestSchema",
    "regenerate-prose": "proseRegenerateRequestSchema",
    "save-prose": "proseSaveRequestSchema",
}

JS_NUMBER_RE = re.compile(r"^[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?$")


def _coerce_positive_safe_int(raw: str) -> int | None:
    text = raw.strip()
    if not text:
        return None
    if re.match(r"^[+-]?0[xX][0-9a-fA-F]+$", text):
        value = int(text, 16)
    elif JS_NUMBER_RE.match(text):
        number = float(text)
        if not number.is_integer():
            return None
        value = int(number)
    else:
        return None
    return value if 1 <= value <= MAX_SAFE_INTEGER else None


def _normalize_template(path: str) -> str:
    return re.sub(r"\{[^}]+\}", "{}", path)


def _route_response_schemas() -> dict[tuple[str, str], dict[int, str]]:
    table: dict[tuple[str, str], dict[int, str]] = {}
    for path, methods in openapi_document()["paths"].items():
        for method, op in methods.items():
            statuses: dict[int, str] = {}
            for status, spec in (op.get("responses") or {}).items():
                schema = ((spec.get("content") or {}).get("application/json") or {}).get("schema") or {}
                if "$ref" in schema and 200 <= int(status) < 300:
                    statuses[int(status)] = schema["$ref"].rsplit("/", 1)[-1]
            table[(method.upper(), _normalize_template(path))] = statuses
    return table


def _error_body(err: KnownError) -> dict[str, Any]:
    body: dict[str, Any] = {"code": err.code, "message": err.message, "retryable": err.retryable}
    if err.attempt_id is not None:
        body["attemptId"] = err.attempt_id
    return body


def _format_issues(issues: list[dict[str, Any]], *, command_content: bool = False) -> dict[str, Any]:
    mapped = []
    for issue in issues[:128]:
        path = list(issue["path"])
        if command_content and (not path or path[0] not in ("content", "instructions")):
            path = ["content", *path]
        mapped.append({"path": path, "code": issue["code"], "message": "invalid field"})
    formatted: dict[str, Any] = {"issues": mapped}
    if len(issues) > 128:
        formatted["issueCount"] = len(issues)
        formatted["issuesTruncated"] = True
    return formatted


def _unavailable() -> JSONResponse:
    return JSONResponse({"code": "internal-error", "message": "response unavailable", "retryable": False}, status_code=500)


def _input_error(code: str, message: str, issues: list[dict[str, Any]] | None = None, status: int = 400) -> JSONResponse:
    body: dict[str, Any] = {"code": code, "message": message, "retryable": False}
    if issues:
        body.update(_format_issues(issues))
    return JSONResponse(body, status_code=status)


async def _read_json(request: Request, max_bytes: int | None) -> tuple[Any | None, str | None]:
    raw = await request.body()
    if max_bytes is not None and len(raw) > max_bytes:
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
    seed_demo: bool = False,
) -> FastAPI:
    os.makedirs(data_dir, mode=0o700, exist_ok=True)
    store = SqliteStore(os.path.join(data_dir, "agent4novel.sqlite"))
    if seed_demo:
        seed_demo_works(store)
    runtime = ModelRuntime(dict(os.environ if env is None else env))
    validated_web = validate_web_root(web_root) if web_root else None
    response_schemas = _route_response_schemas()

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

    @app.middleware("http")
    async def validate_outbound_contract(request: Request, call_next: Any) -> Response:
        response = await call_next(request)
        if not request.url.path.startswith("/api/"):
            return response
        if hasattr(response, "body"):
            raw_body = response.body
        else:
            chunks = [chunk async for chunk in response.body_iterator]
            raw_body = b"".join(chunks)
        if "application/json" not in response.headers.get("content-type", ""):
            return _unavailable()
        try:
            payload = json.loads(raw_body)
        except Exception:
            return _unavailable()
        if response.status_code >= 400:
            if not fast_valid("httpErrorSchema", payload):
                return _unavailable()
        else:
            route = request.scope.get("route")
            route_path = getattr(route, "path", None)
            schemas = response_schemas.get((request.method, _normalize_template(route_path))) if route_path else None
            if schemas is not None:
                schema_name = schemas.get(response.status_code)
                if schema_name is not None and not fast_valid(schema_name, payload):
                    return _unavailable()
        headers = {k: v for k, v in response.headers.items() if k.lower() not in ("content-length", "content-type")}
        return JSONResponse(payload, status_code=response.status_code, headers=headers)

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> Response:
        if exc.status_code == 404 and not request.url.path.startswith("/api/") and validated_web is not None:
            static = await serve_static(request, validated_web)
            if static is not None:
                return static
        if exc.status_code in (404, 405):
            return JSONResponse({"code": "not-found", "message": "route not found", "retryable": False}, status_code=404)
        return _unavailable()

    @app.exception_handler(KnownError)
    async def known_error_handler(_request: Request, err: KnownError) -> JSONResponse:
        if err.code not in GENERIC_STATUSES:
            return _unavailable()
        return JSONResponse(_error_body(err), status_code=GENERIC_STATUSES[err.code])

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
    def list_works() -> list[dict[str, Any]]:
        return store.list_works()

    @app.post("/api/works", status_code=201)
    async def create_work(request: Request) -> JSONResponse:
        body, parse_err = await _read_json(request, None)
        if parse_err:
            return _input_error(parse_err, parse_err)
        issues = check_contract("workCreateRequestSchema", body)
        if issues:
            return _input_error("invalid-input", "invalid input", issues)
        work = await asyncio.to_thread(store.create_work, normalize_contract("workCreateRequestSchema", body))
        return JSONResponse(work, status_code=201)

    @app.get("/api/works/{work_id}")
    def get_work(work_id: str) -> dict[str, Any]:
        return work_view(store, pipeline, work_id)

    @app.put("/api/works/{work_id}/artifacts/creative")
    async def put_creative(work_id: str, request: Request) -> Response:
        if await asyncio.to_thread(store.get_work, work_id) is None:
            return _input_error("work-not-found", "not found", status=404)
        body, parse_err = await _read_json(request, None)
        if parse_err:
            return _input_error(parse_err, parse_err)
        issues = check_contract("creativeDraftRequestSchema", body)
        if issues:
            return _input_error("invalid-content", "invalid content", issues, status=422)
        normalized = normalize_contract("creativeDraftRequestSchema", body)
        saved = await asyncio.to_thread(pipeline.save_creative_draft, work_id, normalized["content"], normalized["expectedHeadVersion"])
        return JSONResponse(saved)

    @app.post("/api/works/{work_id}/artifacts/creative/select")
    async def select_creative(work_id: str, request: Request) -> Response:
        if await asyncio.to_thread(store.get_work, work_id) is None:
            return _input_error("work-not-found", "not found", status=404)
        body, parse_err = await _read_json(request, None)
        if parse_err:
            return _input_error(parse_err, parse_err)
        issues = check_contract("selectCreativeRequestSchema", body)
        if issues:
            return _input_error("invalid-input", "invalid input", issues)
        normalized = normalize_contract("selectCreativeRequestSchema", body)
        selected = await asyncio.to_thread(pipeline.select_creative, work_id, normalized["directionId"], normalized["expectedHeadVersion"])
        return JSONResponse(selected)

    @app.post("/api/works/{work_id}/artifacts/creative/regenerate")
    async def regenerate_creative(work_id: str, request: Request) -> Response:
        body, parse_err = await _read_json(request, 1024 * 1024)
        if parse_err:
            return _input_error(parse_err, parse_err, status=413 if parse_err == "payload-too-large" else 400)
        issues = check_contract("creativeRegenerateRequestSchema", body)
        if issues:
            return _input_error("invalid-input", "invalid creative regeneration request", issues)
        with request_scope(str(uuid.uuid4()), runtime.mode):
            artifact = await pipeline.regenerate_creative(work_id, normalize_contract("creativeRegenerateRequestSchema", body))
        return JSONResponse(artifact)

    @app.put("/api/works/{work_id}/artifacts/outline")
    async def put_outline(work_id: str, request: Request) -> Response:
        if await asyncio.to_thread(store.get_work, work_id) is None:
            return _input_error("work-not-found", "not found", status=404)
        body, parse_err = await _read_json(request, None)
        if parse_err:
            return _input_error(parse_err, parse_err)
        issues = check_contract("outlineDraftRequestSchema", body)
        if issues:
            return _input_error("invalid-content", "invalid content", issues, status=422)
        normalized = normalize_contract("outlineDraftRequestSchema", body)
        saved = await asyncio.to_thread(pipeline.save_outline_draft, work_id, normalized["content"], normalized["expectedHeadVersion"])
        return JSONResponse(saved)

    @app.post("/api/works/{work_id}/artifacts/outline/approve")
    async def approve_outline(work_id: str, request: Request) -> Response:
        body, parse_err = await _read_json(request, 4096)
        if parse_err:
            return _input_error(parse_err, parse_err, status=413 if parse_err == "payload-too-large" else 400)
        issues = check_contract("outlineApprovalRequestSchema", body)
        if issues:
            return _input_error("invalid-input", "invalid outline approval request", issues)
        normalized = normalize_contract("outlineApprovalRequestSchema", body)
        approved = await asyncio.to_thread(pipeline.approve_outline, work_id, normalized["expectedArtifactId"], normalized["expectedHeadVersion"])
        return JSONResponse(approved)

    @app.post("/api/works/{work_id}/artifacts/setting/approve")
    async def approve_setting(work_id: str, request: Request) -> Response:
        body, parse_err = await _read_json(request, 2 * 1024 * 1024)
        if parse_err:
            return _input_error(parse_err, parse_err, status=413 if parse_err == "payload-too-large" else 400)
        issues = check_contract("settingApproveRequestSchema", body)
        if issues:
            content_error = all(i["path"] and i["path"][0] == "content" for i in issues)
            return _input_error("invalid-content" if content_error else "invalid-input", "invalid setting request", issues, status=422 if content_error else 400)
        normalized = normalize_contract("settingApproveRequestSchema", body)
        approved = await asyncio.to_thread(pipeline.approve_setting, work_id, normalized["expectedHeadVersion"], normalized["content"])
        return JSONResponse(approved)

    def _advance_error(err: BaseException, scope: dict[str, Any]) -> JSONResponse:
        if isinstance(err, CommandError):
            return JSONResponse(
                {"code": "internal-error", "message": "internal-error", "retryable": False, "command": err.command, "telemetry": scope["telemetry"]},
                status_code=500,
            )
        if isinstance(err, KnownError):
            return JSONResponse(_error_body(err), status_code=GENERIC_STATUSES.get(err.code, 500))
        if isinstance(err, ContractValidationError):
            return _input_error("invalid-input", "invalid-input", err.issues)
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
            return _input_error(parse_err, parse_err, status=413 if parse_err == "payload-too-large" else 400)
        if check_contract("startChapterRequestSchema", body):
            return _input_error("invalid-input", "invalid chapter start request")
        with request_scope(str(uuid.uuid4()), runtime.mode) as scope:
            try:
                outcome = await pipeline.start_chapter(work_id, normalize_contract("startChapterRequestSchema", body))
            except BaseException as err:
                return _advance_error(err, scope)
            return JSONResponse({**outcome, "telemetry": scope["telemetry"]})

    @app.get("/api/works/{work_id}/telemetry")
    async def get_telemetry(work_id: str, request: Request) -> Response:
        if await asyncio.to_thread(store.get_work, work_id) is None:
            return _input_error("work-not-found", "not found", status=404)
        keys = list(request.query_params.keys())
        if any(len(request.query_params.getlist(key)) != 1 for key in keys):
            return _input_error("invalid-input", "invalid diagnostic query")
        params = dict(request.query_params)
        if check_contract("diagnosticQuerySchema", params):
            return _input_error("invalid-input", "invalid diagnostic query")
        return JSONResponse(diagnostics_for(work_id, params))

    @app.post("/api/works/{work_id}/approve")
    async def generic_approve(work_id: str, request: Request) -> Response:
        body, parse_err = await _read_json(request, None)
        if parse_err:
            return _input_error(parse_err, parse_err)
        issues = check_contract("approveRequestSchema", body)
        if issues:
            return _input_error("invalid-input", "invalid input", issues)
        assert isinstance(body, dict)
        if body["kind"] == "creative":
            return _input_error("direction-not-selected", "creative must be approved via POST .../artifacts/creative/select", status=409)

        def _approve_sync() -> dict[str, Any]:
            pipeline.approve(work_id, body["kind"], body.get("chapter"))
            return pipeline.get_state(work_id)

        return JSONResponse(await asyncio.to_thread(_approve_sync))

    @app.get("/api/works/{work_id}/artifacts/{kind}/{chapter}/versions/{version}")
    async def get_historical_artifact(work_id: str, kind: str, chapter: str, version: str, request: Request) -> Response:
        chapter_num = _coerce_positive_safe_int(chapter)
        version_num = _coerce_positive_safe_int(version)
        artifact_id = request.query_params.get("artifactId")
        if (
            kind not in ("beat", "prose")
            or chapter_num is None
            or version_num is None
            or not artifact_id
            or utf16_length(artifact_id) > 128
        ):
            return _input_error("invalid-input", "invalid historical artifact reference")
        if await asyncio.to_thread(store.get_work, work_id) is None:
            return _input_error("work-not-found", "work not found", status=404)
        artifact = await asyncio.to_thread(store.get_artifact_version, work_id, kind, chapter_num, artifact_id, version_num)
        if artifact is None:
            return _input_error("artifact-not-found", "artifact version not found", status=404)
        return JSONResponse(artifact)

    def _reject_command(operation: str, scope: dict[str, Any], code: str, work_id: str) -> JSONResponse:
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

    def _command_error_response(err: CommandError, scope: dict[str, Any]) -> JSONResponse:
        before_response = err.command.get("failureStage") != "response"
        known = err.cause if before_response and isinstance(err.cause, KnownError) else None
        code = err.code if before_response or err.code != "invalid-content" else "internal-error"
        payload: dict[str, Any] = {
            "code": code,
            "message": code,
            "retryable": known.retryable if known else False,
            "command": err.command,
            "telemetry": scope["telemetry"],
        }
        if known and known.input_budget:
            payload["inputBudget"] = known.input_budget
        if before_response and isinstance(err.cause, ContractValidationError) and code == "invalid-content":
            payload.update(_format_issues(err.cause.issues, command_content=True))
        status = COMMAND_STATUSES.get(code, 409 if known is not None else 500)
        return JSONResponse(payload, status_code=status)

    async def _handle_domain_command(kind: str, operation: str, work_id: str, request: Request) -> Response:
        with request_scope(str(uuid.uuid4()), runtime.mode) as scope:
            body, parse_err = await _read_json(request, 1024 * 1024)
            if parse_err:
                return _reject_command(operation, scope, parse_err, work_id)
            head_schema = "proseSaveRequestHeadSchema" if operation == "save-prose" else f"{kind}RequestHeadSchema"
            head_subset = (
                {k: v for k, v in body.items() if k in ("chapter", "expectedArtifactId", "expectedHeadVersion", "expectedHumanStatus")}
                if isinstance(body, dict)
                else body
            )
            head_issues = check_contract(head_schema, head_subset)
            if head_issues:
                unsupported = any(i["path"] and i["path"][0] == "chapter" for i in head_issues)
                return _reject_command(operation, scope, "unsupported-chapter" if unsupported else "invalid-input", work_id)
            assert isinstance(body, dict)
            chapter = body["chapter"]
            schema_name = COMMAND_SCHEMAS[operation]
            issues = check_contract(schema_name, body)
            if any(not i["path"] or i["path"][0] not in ("content", "instructions") for i in issues):
                return _reject_command(operation, scope, "invalid-input", work_id)
            expected_head: dict[str, Any] = {"artifactId": body["expectedArtifactId"], "version": body["expectedHeadVersion"]}
            if operation == "save-prose":
                expected_head["humanStatus"] = body["expectedHumanStatus"]
            try:
                if issues:
                    await pipeline.observe_invalid_command(kind, operation, work_id, chapter, expected_head, issues, body.get("regeneration"))
                    raise RuntimeError("unreachable")
                normalized = normalize_contract(schema_name, body)
                if operation == "approve-beat":
                    result = await pipeline.approve_beat(work_id, chapter, normalized["expectedArtifactId"], normalized["expectedHeadVersion"], normalized["content"])
                elif operation == "regenerate-beat":
                    result = await pipeline.regenerate_beat(work_id, normalized)
                elif operation == "approve-prose":
                    result = await pipeline.approve_prose(work_id, chapter, normalized["expectedArtifactId"], normalized["expectedHeadVersion"], normalized["content"])
                elif operation == "save-prose":
                    result = await pipeline.save_prose(work_id, normalized)
                else:
                    result = await pipeline.regenerate_prose(work_id, normalized)
                return JSONResponse(
                    {
                        **result,
                        "workflow": _command_workflow(kind, work_id, chapter, operation.startswith("regenerate")),
                        "telemetry": scope["telemetry"],
                    }
                )
            except CommandError as err:
                return _command_error_response(err, scope)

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
            return _input_error(parse_err, parse_err, status=413 if parse_err == "payload-too-large" else 400)
        issues = check_contract("beatVariantSelectionRequestSchema", body)
        if issues:
            return _input_error("invalid-input", "invalid beat variant selection", issues)
        return JSONResponse(await pipeline.select_beat_variant(work_id, normalize_contract("beatVariantSelectionRequestSchema", body)))

    def _config_error(err: BaseException) -> JSONResponse:
        if isinstance(err, KnownError):
            status = 409 if err.code == "version-conflict" else (404 if err.code in ("work-not-found", "agent-file-unavailable") else 400)
            return JSONResponse({"code": err.code, "message": err.message, "retryable": False}, status_code=status)
        return _unavailable()

    @app.get("/api/works/{work_id}/agent-config")
    def get_agent_config(work_id: str) -> Response:
        try:
            return JSONResponse(author_config.get(work_id))
        except BaseException as err:
            return _config_error(err)

    @app.put("/api/works/{work_id}/agent-config")
    async def put_agent_config(work_id: str, request: Request) -> Response:
        try:
            raw = await request.body()
            if len(raw) > 196_608:
                return _input_error("payload-too-large", "configuration request exceeds byte limit", status=413)
            try:
                body = json.loads(raw.decode("utf-8"))
            except Exception as err:
                raise KnownError("config-invalid", "invalid configuration request") from err
            saved = await asyncio.to_thread(author_config.save, work_id, body)
            return JSONResponse(saved)
        except BaseException as err:
            return _config_error(err)

    @app.post("/api/works/{work_id}/agent-files")
    async def post_agent_file(work_id: str, request: Request) -> Response:
        try:
            raw = await request.body()
            if len(raw) > 196_608:
                return _input_error("payload-too-large", "configuration request exceeds byte limit", status=413)
            try:
                body = json.loads(raw.decode("utf-8"))
            except Exception as err:
                raise KnownError("config-invalid", "invalid configuration request") from err
            uploaded = await asyncio.to_thread(author_config.upload, work_id, body)
            return JSONResponse(uploaded)
        except BaseException as err:
            return _config_error(err)

    @app.get("/api/works/{work_id}/agent-files/{file_id}")
    def get_agent_file(work_id: str, file_id: str) -> Response:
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
                return _input_error("payload-too-large", "selection request exceeds byte limit", status=413)
            try:
                body = json.loads(raw.decode("utf-8"))
            except Exception as err:
                raise KnownError("bad-example-invalid", "invalid selection request") from err
            marked = await asyncio.to_thread(store.mark_bad_example, work_id, body)
            return JSONResponse(marked)
        except BaseException as err:
            return _bad_example_error(err)

    @app.get("/api/works/{work_id}/bad-examples")
    def list_bad_examples(work_id: str, request: Request) -> Response:
        try:
            query: dict[str, int] = {}
            for key, value in request.query_params.items():
                if key not in ("chapter", "after") or len(request.query_params.getlist(key)) != 1 or not re.fullmatch(r"[1-9][0-9]*", value):
                    raise KnownError("bad-example-invalid", "invalid selection query")
                parsed = int(value)
                if parsed > MAX_SAFE_INTEGER:
                    raise KnownError("bad-example-invalid", "invalid selection query")
                query[key] = parsed
            return JSONResponse(store.list_bad_examples(work_id, query))
        except BaseException as err:
            return _bad_example_error(err)

    @app.get("/api/works/{work_id}/bad-examples/{sample_id}")
    def get_bad_example(work_id: str, sample_id: str) -> Response:
        try:
            record = store.get_bad_example(work_id, sample_id)
            if record is None:
                raise KnownError("bad-example-not-found", "bad example not found")
            return JSONResponse(record)
        except BaseException as err:
            return _bad_example_error(err)

    def _extension_error(err: BaseException) -> JSONResponse:
        if isinstance(err, KnownError) and err.code in EXTENSION_STATUSES:
            return JSONResponse({"code": err.code, "message": err.code, "retryable": False}, status_code=EXTENSION_STATUSES[err.code])
        return _unavailable()

    @app.get("/api/works/{work_id}/setting-extensions/{request_id}")
    def get_setting_extension(work_id: str, request_id: str) -> Response:
        if not UUID_RE.match(request_id):
            return _input_error("invalid-input", "invalid setting extension request")
        try:
            return JSONResponse(store.get_setting_extension(work_id, request_id))
        except BaseException as err:
            return _extension_error(err)

    async def _post_extension(operation: str, work_id: str, request: Request, request_id: str | None = None) -> Response:
        if request_id is not None and not UUID_RE.match(request_id):
            return _input_error("invalid-input", "invalid setting extension request")
        raw = await request.body()
        if len(raw) > 2 * 1024 * 1024:
            return _input_error("payload-too-large", "setting extension body exceeds limit", status=413)
        try:
            body = json.loads(raw.decode("utf-8"))
        except Exception:
            return _input_error("invalid-input", "invalid setting extension request")
        schema = "settingExtensionProposeRequestSchema" if operation == "propose" else "settingExtensionActionRequestSchema"
        issues = check_contract(schema, body)
        if issues:
            logical = operation == "propose" and all(i["path"] and i["path"][0] == "extension" and i["code"] == "too_big" for i in issues)
            if logical:
                return JSONResponse(
                    {"code": "setting-extension-limit", "message": "setting extension exceeds logical limits", "retryable": False, **_format_issues(issues)},
                    status_code=422,
                )
            return _input_error("invalid-input", "invalid setting extension request", issues)
        normalized = normalize_contract(schema, body)
        if request_id is not None and request_id != normalized["requestId"]:
            return _input_error("invalid-input", "invalid setting extension request")
        try:
            action = {
                "propose": store.propose_setting_extension,
                "approve": store.approve_setting_extension,
                "cancel": store.cancel_setting_extension,
            }[operation]
            receipt = await asyncio.to_thread(action, work_id, normalized)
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
