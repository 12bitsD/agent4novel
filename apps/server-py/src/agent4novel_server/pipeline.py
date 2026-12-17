from __future__ import annotations

import asyncio
import time
import uuid
from typing import Any, Awaitable, Callable

from .contracts import PER_CHAPTER_KINDS, check_contract, clone, json_equal, parse_contract, utf16_length
from .errors import ContractValidationError, KnownError, StoreContractError
from .steps import StepFn, assert_beat_ids, assign_beat_ids, assign_setting_ids
from .store import SqliteStore
from .telemetry import current_request, record_command, safe_log


def production_definition() -> list[dict[str, Any]]:
    return [
        {"stepId": "caption", "outputKind": "caption"},
        {"stepId": "creative", "outputKind": "creative", "consumes": ["caption"], "gateAfter": {"kind": "creative"}},
        {"stepId": "outline", "outputKind": "outline", "consumes": ["creative"], "gateAfter": {"kind": "outline"}},
        {"stepId": "setting", "outputKind": "setting", "consumes": ["caption", "creative", "outline"], "gateAfter": {"kind": "setting"}},
        {"stepId": "beat", "outputKind": "beat", "chapter": 1, "consumes": ["outline", "setting"], "gateAfter": {"kind": "beat", "chapter": 1}},
        {"stepId": "prose", "outputKind": "prose", "chapter": 1, "consumes": ["beat", "setting"], "gateAfter": {"kind": "prose", "chapter": 1}},
    ]


def _guard_ok(kind: str, content: Any) -> bool:
    schema = "proseEditDraftSchema" if kind == "prose" else f"{kind}ContentSchema"
    if check_contract(schema, content):
        return False
    if kind == "creative" and len(content.get("directions") or []) != 1:
        return False
    return True


def current_chapter_of(work: dict[str, Any]) -> int:
    return max([a.get("chapter") or 1 for a in work["artifacts"]] + [1])


def _head_of(work: dict[str, Any], kind: str, chapter: int | None = None) -> dict[str, Any] | None:
    return next((a for a in work["artifacts"] if a["kind"] == kind and a.get("chapter") == chapter), None)


def _is_stale(work: dict[str, Any], artifact: dict[str, Any] | None) -> bool:
    for ref in (artifact or {}).get("inputs") or []:
        actual = _head_of(work, ref["kind"], ref.get("chapter"))
        if actual is None or actual["id"] != ref["artifactId"] or actual["version"] != ref["version"] or actual["humanStatus"] != "approved":
            return True
    return False


def _follows_beat(beat: dict[str, Any] | None, ref: dict[str, Any] | None) -> bool:
    return bool(beat and ref and ref["artifactId"] == beat["id"] and ref["version"] == beat["version"])


def chapter_summaries(work: dict[str, Any], start_action: str | None) -> list[dict[str, Any]]:
    current = current_chapter_of(work)
    numbers = sorted({a["chapter"] for a in work["artifacts"] if a.get("chapter") is not None})
    previous_needs_review = False
    summaries = []
    for chapter in numbers:
        beat = _head_of(work, "beat", chapter)
        prose = _head_of(work, "prose", chapter)
        needs_review = previous_needs_review or _is_stale(work, beat) or _is_stale(work, prose)
        previous_needs_review = needs_review
        beat_input = next((ref for ref in (prose or {}).get("inputs") or [] if ref["kind"] == "beat" and ref.get("chapter") == chapter), None)
        approved_pair = bool(beat and beat["humanStatus"] == "approved" and prose and prose["humanStatus"] == "approved")
        replanned = approved_pair and beat_input is not None and not _follows_beat(beat, beat_input)
        if beat and beat["humanStatus"] == "pending":
            actions = ["approve", "regenerate"]
        elif prose and prose["humanStatus"] == "pending":
            actions = ["save-draft", "approve", "regenerate"]
        elif replanned:
            actions = ["save-draft", "regenerate-chapter-prose"]
        elif approved_pair:
            actions = ["save-draft", "regenerate-chapter"]
        elif prose and prose["humanStatus"] == "approved":
            actions = ["save-draft"]
        elif chapter == current and beat and beat["humanStatus"] == "approved":
            actions = ["generate"]
        else:
            actions = []
        if start_action == "start-next-chapter" and chapter == current and approved_pair and _follows_beat(beat, beat_input):
            actions.append("start-next-chapter")
        title = (beat or {}).get("content", {}).get("title") or f"第{chapter}章"
        summaries.append(
            {
                "chapter": chapter,
                "title": title,
                "beatStatus": beat["humanStatus"] if beat else None,
                "proseStatus": prose["humanStatus"] if prose else None,
                "allowedActions": actions,
                "needsContinuityReview": needs_review,
            }
        )
    return summaries


def chapter_workflow(work: dict[str, Any], chapter: int, start_action: str | None) -> dict[str, Any] | None:
    summary = next((s for s in chapter_summaries(work, start_action) if s["chapter"] == chapter), None)
    if summary is None:
        return None
    if summary["beatStatus"] == "pending":
        state = "awaiting-beat-review"
    elif summary["proseStatus"] == "pending":
        state = "awaiting-prose-review"
    elif summary["proseStatus"] == "approved":
        state = "prose-approved"
    elif summary["beatStatus"] == "approved":
        state = "beat-approved"
    else:
        state = "ready-to-generate"
    return {"workflowState": state, "nextStepId": None, "allowedActions": list(summary["allowedActions"])}


class CommandError(Exception):
    def __init__(self, cause: BaseException, command: dict[str, Any], code: str) -> None:
        super().__init__("command failed")
        self.cause = cause
        self.command = command
        self.code = code


def _failure_code(cause: BaseException, stage: str) -> str:
    if stage == "response" or isinstance(cause, StoreContractError):
        return "internal-error"
    if isinstance(cause, KnownError):
        return cause.code
    if isinstance(cause, ContractValidationError):
        return "llm-invalid-output" if stage in ("output", "model") else "invalid-content"
    return "internal-error"


class Pipeline:
    def __init__(
        self,
        *,
        store: SqliteStore,
        steps: dict[str, StepFn],
        definition: list[dict[str, Any]],
        repeat_chapters: bool = False,
        resolve_config: Callable[[dict[str, Any], dict[str, Any]], dict[str, Any]] | None = None,
        snapshot_config: Callable[[dict[str, Any]], dict[str, dict[str, Any]]] | None = None,
    ) -> None:
        self.store = store
        self.steps = steps
        self.definition = definition
        self.repeat_chapters = repeat_chapters
        self.resolve_config = resolve_config or (lambda work, entry: clone(work.get("config") or {}))
        self.snapshot_config = snapshot_config
        self._advancing: set[str] = set()
        self._last_failure: dict[str, dict[str, Any]] = {}

    @property
    def completion_kind(self) -> str | None:
        return self.definition[-1]["outputKind"] if self.definition else None

    def _require_work(self, work_id: str) -> dict[str, Any]:
        work = self.store.get_work(work_id)
        if work is None:
            raise KnownError("work-not-found", f"work not found: {work_id}")
        return work

    def _definition_for(self, chapter: int) -> list[dict[str, Any]]:
        if not self.repeat_chapters:
            return self.definition
        result = []
        for entry in self.definition:
            if entry["outputKind"] not in PER_CHAPTER_KINDS:
                result.append(entry)
                continue
            updated = {**entry, "chapter": chapter}
            if "gateAfter" in entry:
                updated["gateAfter"] = {**entry["gateAfter"], "chapter": chapter}
            result.append(updated)
        return result

    def _dependency_chapter(self, entry: dict[str, Any], kind: str) -> int | None:
        if self.repeat_chapters and kind in PER_CHAPTER_KINDS:
            return entry.get("chapter")
        return next((d.get("chapter") for d in self.definition if d["outputKind"] == kind), None)

    def _previous_chapter(self, work: dict[str, Any], chapter: int) -> list[dict[str, Any]]:
        if not self.repeat_chapters or chapter <= 1:
            return []
        pair = []
        for kind in ("beat", "prose"):
            artifact = _head_of(work, kind, chapter - 1)
            if artifact is None or artifact["humanStatus"] != "approved" or not _guard_ok(kind, artifact["content"]):
                raise KnownError("chapter-not-ready", "previous chapter must be approved")
            pair.append(artifact)
        return pair

    def _inputs_for(self, work: dict[str, Any], entry: dict[str, Any]) -> dict[str, Any]:
        upstream: dict[str, Any] = {}
        sources: list[dict[str, Any]] = []
        for kind in entry.get("consumes") or []:
            chapter = self._dependency_chapter(entry, kind)
            artifact = _head_of(work, kind, chapter)
            if artifact is None or artifact["humanStatus"] != "approved":
                raise KnownError("upstream-changed", "input is no longer approved")
            if not _guard_ok(kind, artifact["content"]):
                raise KnownError("direction-not-selected" if kind == "creative" else "upstream-changed", "consume guard failed")
            sources.append(artifact)
            upstream[kind] = clone(artifact["content"])
        chapter = entry.get("chapter") or 1
        previous = self._previous_chapter(work, chapter)
        if previous:
            upstream["previousChapter"] = {
                "chapter": chapter - 1,
                "beat": clone(previous[0]["content"]),
                "prose": clone(previous[1]["content"]),
            }
            sources.extend(previous)
        inputs = [
            {"kind": a["kind"], **({"chapter": a["chapter"]} if a.get("chapter") is not None else {}), "artifactId": a["id"], "version": a["version"]}
            for a in sources
        ]
        preconditions = [
            {"kind": a["kind"], **({"chapter": a["chapter"]} if a.get("chapter") is not None else {}), "head": {"artifactId": a["id"], "version": a["version"], "humanStatus": "approved"}}
            for a in sources
        ]
        return {"upstream": upstream, "inputs": inputs, "preconditions": preconditions}

    def get_state(self, work_id: str) -> dict[str, Any]:
        return self.get_state_from_work(self._require_work(work_id))

    def get_state_from_work(self, work: dict[str, Any]) -> dict[str, Any]:
        latest: dict[tuple[str, Any], dict[str, Any]] = {(a["kind"], a.get("chapter")): a for a in work["artifacts"]}
        for entry in self._definition_for(current_chapter_of(work)):
            chapter = entry.get("chapter")
            out = latest.get((entry["outputKind"], chapter))
            if out is None:
                if self.repeat_chapters and chapter and chapter > 1:
                    for kind in ("beat", "prose"):
                        prev = latest.get((kind, chapter - 1))
                        if prev is None or prev["humanStatus"] != "approved" or not _guard_ok(kind, prev["content"]):
                            return {"workId": work["id"], "stage": "blocked", "nextStepId": entry["stepId"], "pendingGate": {"kind": kind, "chapter": chapter - 1}}
                for dep in entry.get("consumes") or []:
                    dep_chapter = self._dependency_chapter(entry, dep)
                    upstream = latest.get((dep, dep_chapter))
                    if upstream is None or upstream["humanStatus"] != "approved" or not _guard_ok(dep, upstream["content"]):
                        gate = {"kind": dep, **({"chapter": dep_chapter} if dep_chapter is not None else {})}
                        return {"workId": work["id"], "stage": "blocked", "nextStepId": entry["stepId"], "pendingGate": gate}
                return {"workId": work["id"], "stage": "ready", "nextStepId": entry["stepId"]}
            if out["humanStatus"] == "pending":
                gate = {"kind": out["kind"], **({"chapter": out["chapter"]} if out.get("chapter") is not None else {})}
                return {"workId": work["id"], "stage": "awaiting-approval", "nextStepId": None, "pendingGate": gate}
            if not _guard_ok(entry["outputKind"], out["content"]):
                gate = {"kind": out["kind"], **({"chapter": out["chapter"]} if out.get("chapter") is not None else {})}
                return {"workId": work["id"], "stage": "blocked", "nextStepId": entry["stepId"], "pendingGate": gate}
        return {"workId": work["id"], "stage": "complete", "nextStepId": None}

    def clear_failure(self, work_id: str) -> None:
        self._last_failure.pop(work_id, None)

    def failure_of(self, work_id: str, next_step_id: str | None) -> dict[str, Any] | None:
        failure = self._last_failure.get(work_id)
        if failure is None:
            return None
        if failure["stepId"] != next_step_id:
            self.clear_failure(work_id)
            return None
        return clone(failure)

    def _record_failure(self, work_id: str, failure: dict[str, Any]) -> None:
        self._last_failure.pop(work_id, None)
        if len(self._last_failure) >= 1000:
            self._last_failure.pop(next(iter(self._last_failure)))
        self._last_failure[work_id] = failure

    def _operation_configs(self, work: dict[str, Any]) -> dict[str, dict[str, Any]]:
        if self.snapshot_config is not None:
            return self.snapshot_config(work)
        return {entry["stepId"]: self.resolve_config(work, entry) for entry in self.definition}

    async def _observe(
        self,
        kind: str,
        target: dict[str, Any],
        operation: str,
        expected_head: dict[str, Any] | None,
        run: Callable[[dict[str, str]], Awaitable[dict[str, Any]]],
    ) -> dict[str, Any]:
        request = current_request()
        started = int(time.time() * 1000)
        cursor = len(request["telemetry"]) if request else 0
        execution = {"stage": "precondition"}

        def base() -> dict[str, Any]:
            attempt_ids = [
                item["attemptId"]
                for item in (request["telemetry"][cursor:] if request else [])
                if item["stepId"] == kind
            ]
            return {
                "kind": "execution-result",
                "requestId": request["requestId"] if request else str(uuid.uuid4()),
                "operation": operation,
                "target": {"workId": target["workId"], "kind": kind, "chapter": target.get("chapter") or 1},
                "expectedHead": clone(expected_head),
                **({"regeneration": clone(target["regeneration"])} if target.get("regeneration") else {}),
                "executionMode": request["executionMode"] if request else "demo",
                "latencyMs": int(time.time() * 1000) - started,
                "attemptIds": attempt_ids,
            }

        try:
            artifact = await run(execution)
            execution["stage"] = "response"
            command = {
                **base(),
                "writeOutcome": "committed",
                "resultHead": {"artifactId": artifact["id"], "version": artifact["version"], "humanStatus": artifact["humanStatus"]},
            }
            parse_contract("beatCommandObservationSchema" if kind == "beat" else "proseCommandObservationSchema", command)
            record_command(target["workId"], command, "ok")
            return {"artifact": artifact, "command": command}
        except asyncio.CancelledError:
            raise
        except BaseException as cause:
            if isinstance(cause, KnownError) and cause.code == "input-budget-exceeded":
                execution["stage"] = "input"
            if _failure_code(cause, execution["stage"]) == "llm-invalid-output":
                execution["stage"] = "output"
            code = _failure_code(cause, execution["stage"])
            prewrite = isinstance(cause, KnownError) and cause.code in ("version-conflict", "upstream-changed", "artifact-already-approved", "work-not-found")
            stage = execution["stage"]
            write_outcome = "unknown" if stage == "response" or (stage == "commit" and not prewrite) else "not-committed"
            command = {**base(), "writeOutcome": write_outcome, "failureStage": stage}
            record_command(target["workId"], command, code)
            raise CommandError(cause, command, code) from cause

    async def _run_entry(
        self,
        work_id: str,
        entry: dict[str, Any],
        config: dict[str, Any],
        *,
        execution: dict[str, str] | None = None,
        required_input: dict[str, Any] | None = None,
        observed_work: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        work = observed_work if observed_work is not None else await asyncio.to_thread(self._require_work, work_id)
        prepared = self._inputs_for(work, entry)
        if required_input is not None:
            matched = any(
                inp["kind"] == required_input["kind"]
                and inp.get("chapter") == required_input.get("chapter")
                and inp["artifactId"] == required_input["artifactId"]
                and inp["version"] == required_input["version"]
                for inp in prepared["inputs"]
            )
            if not matched:
                raise KnownError("upstream-changed", "requested input has changed")
        preconditions = [{"kind": entry["outputKind"], **({"chapter": entry["chapter"]} if entry.get("chapter") is not None else {}), "head": None}, *prepared["preconditions"]]
        if required_input is not None:
            preconditions.append(
                {
                    "kind": required_input["kind"],
                    **({"chapter": required_input["chapter"]} if required_input.get("chapter") is not None else {}),
                    "head": {"artifactId": required_input["artifactId"], "version": required_input["version"], "humanStatus": "approved"},
                }
            )
        if entry["outputKind"] in ("beat", "prose"):
            entry_index = next(i for i, item in enumerate(self.definition) if item["stepId"] == entry["stepId"])
            for prior in self._definition_for(entry.get("chapter") or 1)[:entry_index]:
                head = _head_of(work, prior["outputKind"], prior.get("chapter"))
                if head is None or head["humanStatus"] != "approved" or not _guard_ok(head["kind"], head["content"]):
                    raise KnownError("prose-gate-not-ready" if entry["outputKind"] == "prose" else "beat-gate-not-ready", "earlier gate not ready")
                if not any(c["kind"] == head["kind"] and c.get("chapter") == head.get("chapter") for c in preconditions):
                    preconditions.append(
                        {"kind": head["kind"], **({"chapter": head["chapter"]} if head.get("chapter") is not None else {}), "head": {"artifactId": head["id"], "version": head["version"], "humanStatus": "approved"}}
                    )
        if execution is not None:
            execution["stage"] = "model"
        output = await self.steps[entry["stepId"]](
            {
                "workId": work_id,
                "seed": work["seed"],
                "upstream": prepared["upstream"],
                **({"chapter": entry["chapter"]} if entry.get("chapter") is not None else {}),
            },
            config,
        )
        if execution is not None:
            execution["stage"] = "output"
        if entry["outputKind"] in ("beat", "prose") and check_contract(f"{entry['outputKind']}ContentSchema", output["content"]):
            raise KnownError("llm-invalid-output", f"invalid {entry['outputKind']} output", retryable=True)
        if execution is not None:
            execution["stage"] = "commit"
        artifact = await asyncio.to_thread(
            self.store.append_artifact,
            work_id,
            entry["outputKind"],
            output["content"],
            chapter=entry.get("chapter"),
            human_status="pending" if entry.get("gateAfter") else "approved",
            preconditions=preconditions,
            inputs=prepared["inputs"],
        )
        consumed = {
            dep: next((c["head"]["version"] for c in preconditions if c["kind"] == dep and c.get("head")), None)
            for dep in entry.get("consumes") or []
        }
        safe_log(
            {
                "event": "pipeline.step",
                "workId": work_id,
                "stepId": entry["stepId"],
                "outputKind": entry["outputKind"],
                **({"chapter": entry["chapter"]} if entry.get("chapter") is not None else {}),
                "outputVersion": artifact["version"],
                "consumed": {k: v for k, v in consumed.items() if v is not None},
                "seedChars": utf16_length(work["seed"]),
            }
        )
        return artifact

    async def _execute_entry(
        self,
        work_id: str,
        entry: dict[str, Any],
        *,
        configs: dict[str, dict[str, Any]] | None = None,
        required_input: dict[str, Any] | None = None,
        observed_work: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        commands: dict[str, Any] = {}

        def _resolve_configs() -> dict[str, dict[str, Any]]:
            return self._operation_configs(self._require_work(work_id))

        try:
            resolved = configs if configs is not None else await asyncio.to_thread(_resolve_configs)
            config = clone(resolved.get(entry["stepId"]))
            if config is None:
                raise KnownError("config-invalid", "step configuration is unavailable")
            kind = entry["outputKind"]
            chapter = entry.get("chapter") or 1
            if kind == "beat":
                observed = await self._observe(
                    "beat", {"workId": work_id, "chapter": chapter}, "generate-beat", None,
                    lambda execution: self._run_entry(work_id, entry, config, execution=execution, required_input=required_input, observed_work=observed_work),
                )
                commands["beatCommand"] = observed["command"]
            elif kind == "prose":
                observed = await self._observe(
                    "prose", {"workId": work_id, "chapter": chapter}, "generate-prose", None,
                    lambda execution: self._run_entry(work_id, entry, config, execution=execution, required_input=required_input, observed_work=observed_work),
                )
                commands["proseCommand"] = observed["command"]
            else:
                await self._run_entry(work_id, entry, config, required_input=required_input, observed_work=observed_work)
        except asyncio.CancelledError:
            raise
        except BaseException as err:
            if isinstance(err, CommandError):
                cause = err.cause
                code = err.code
            else:
                cause = err
                code = err.code if isinstance(err, KnownError) else "llm-unavailable"
            retryable = (cause.code == "upstream-changed" or cause.retryable) if isinstance(cause, KnownError) else True
            attempt_id = cause.attempt_id if isinstance(cause, KnownError) else None
            self._record_failure(work_id, {"stepId": entry["stepId"], "code": code, "retryable": retryable})
            failure: dict[str, Any] = {
                "kind": "failed",
                "stepId": entry["stepId"],
                "code": code,
                "retryable": retryable,
                **({"attemptId": attempt_id} if attempt_id else {}),
                "state": await asyncio.to_thread(self.get_state, work_id),
            }
            if isinstance(cause, KnownError) and cause.input_budget:
                failure["inputBudget"] = cause.input_budget
            if isinstance(err, CommandError):
                failure["beatCommand" if entry["outputKind"] == "beat" else "proseCommand"] = err.command
            return failure
        self.clear_failure(work_id)
        return {"kind": "advanced", "stepId": entry["stepId"], "state": await asyncio.to_thread(self.get_state, work_id), **commands}

    def _acquire(self, work_id: str) -> None:
        if work_id in self._advancing:
            raise KnownError("advance-in-progress", "generation already running", retryable=True)
        self._advancing.add(work_id)

    async def advance(self, work_id: str) -> dict[str, Any]:
        self._acquire(work_id)
        try:
            last_step_id: str | None = None
            snapshot: dict[str, dict[str, Any]] | None = None
            for _ in range(len(self.definition) + 1):
                work = await asyncio.to_thread(self._require_work, work_id)
                state = self.get_state_from_work(work)
                if state["stage"] == "complete":
                    return {"kind": "complete", "state": state}
                if state["stage"] != "ready" or state.get("nextStepId") is None:
                    if last_step_id:
                        return {"kind": "advanced", "stepId": last_step_id, "state": state}
                    return {"kind": "awaiting-approval", "state": state}
                entry = next(d for d in self._definition_for(current_chapter_of(work)) if d["stepId"] == state["nextStepId"])
                if snapshot is None:
                    snapshot = await asyncio.to_thread(self._operation_configs, work)
                outcome = await self._execute_entry(work_id, entry, configs=snapshot, observed_work=work)
                if outcome["kind"] == "failed" or entry.get("gateAfter"):
                    return outcome
                last_step_id = entry["stepId"]
            raise RuntimeError("advance loop exceeded definition length")
        finally:
            self._advancing.discard(work_id)

    async def start_chapter(self, work_id: str, request: dict[str, Any]) -> dict[str, Any]:
        parsed = parse_contract("startChapterRequestSchema", request, content_error=False)
        self._acquire(work_id)
        try:
            work = await asyncio.to_thread(self._require_work, work_id)
            if not self.repeat_chapters:
                raise KnownError("chapter-not-ready", "continuation is not configured")
            state = self.get_state_from_work(work)
            if _head_of(work, "beat", parsed["chapter"]) is not None:
                return {"kind": "complete" if state["stage"] == "complete" else "awaiting-approval", "state": state}
            if parsed["chapter"] != current_chapter_of(work) + 1 or state["stage"] != "complete":
                raise KnownError("chapter-not-ready", "finish the current chapter before starting the next")
            prev_beat, prev_prose = self._previous_chapter(work, parsed["chapter"])
            consumes_beat = any(
                ref["kind"] == "beat" and ref.get("chapter") == parsed["chapter"] - 1 and ref["artifactId"] == prev_beat["id"] and ref["version"] == prev_beat["version"]
                for ref in prev_prose.get("inputs") or []
            )
            if not consumes_beat:
                raise KnownError("chapter-not-ready", "previous chapter prose must consume the current approved beat")
            if prev_prose["id"] != parsed["expectedPreviousProseId"] or prev_prose["version"] != parsed["expectedPreviousProseVersion"]:
                raise KnownError("version-conflict", "previous chapter has changed")
            required_input = {
                "kind": "prose",
                "chapter": parsed["chapter"] - 1,
                "artifactId": parsed["expectedPreviousProseId"],
                "version": parsed["expectedPreviousProseVersion"],
            }
            entry = next(d for d in self._definition_for(parsed["chapter"]) if d["outputKind"] == "beat")
            return await self._execute_entry(work_id, entry, required_input=required_input)
        finally:
            self._advancing.discard(work_id)

    def _upstream_preconditions(self, work: dict[str, Any], kinds: list[tuple[str, int | None]], code: str) -> list[dict[str, Any]]:
        preconditions = []
        for kind, chapter in kinds:
            upstream = _head_of(work, kind, chapter)
            if upstream is None or upstream["humanStatus"] != "approved" or not _guard_ok(kind, upstream["content"]):
                raise KnownError(code, "approve the earlier valid gate first")
            preconditions.append(
                {"kind": kind, **({"chapter": chapter} if chapter is not None else {}), "head": {"artifactId": upstream["id"], "version": upstream["version"], "humanStatus": "approved"}}
            )
        return preconditions

    def select_creative(self, work_id: str, direction_id: str, expected_version: int) -> dict[str, Any]:
        work = self._require_work(work_id)
        current = _head_of(work, "creative")
        if current is None or current["version"] != expected_version:
            raise KnownError("version-conflict", "artifact head changed")
        pack = next((d for d in current["content"]["directions"] if d["directionId"] == direction_id), None)
        if pack is None:
            raise KnownError("direction-not-selected", "direction not found")
        return self.store.append_artifact(
            work_id, "creative", {"directions": [pack]}, human_status="approved",
            preconditions=[{"kind": "creative", "head": {"artifactId": current["id"], "version": current["version"], "humanStatus": current["humanStatus"]}}],
        )

    def save_creative_draft(self, work_id: str, content: dict[str, Any], expected_version: int) -> dict[str, Any]:
        parsed = parse_contract("creativeDraftRequestSchema", {"content": content, "expectedHeadVersion": expected_version})
        work = self._require_work(work_id)
        current = _head_of(work, "creative")
        if current is None or current["version"] != expected_version:
            raise KnownError("version-conflict", "artifact head changed")
        old_ids = sorted(d["directionId"] for d in current["content"]["directions"])
        new_ids = sorted(d["directionId"] for d in parsed["content"]["directions"])
        if old_ids != new_ids:
            raise ContractValidationError([{"path": ["content", "directions"], "code": "custom", "message": "invalid field"}])
        return self.store.append_artifact(
            work_id, "creative", parsed["content"], human_status="pending",
            preconditions=[{"kind": "creative", "head": {"artifactId": current["id"], "version": current["version"], "humanStatus": current["humanStatus"]}}],
        )

    @staticmethod
    def normalize_outline_ids(work_id: str, draft: dict[str, Any]) -> dict[str, Any]:
        arc_ids = [arc.get("arcId") or "" for arc in draft["arcs"]]
        used_segment_ids = {seg.get("segmentId") or "" for arc in draft["arcs"] for seg in arc["segments"]}

        def next_id(prefix: str, existing: list[str]) -> str:
            import re

            max_value = 0
            for item in existing:
                match = re.search(r"(\d+)$", item)
                if match:
                    max_value = max(max_value, int(match.group(1)))
            return f"{prefix}{max_value + 1}"

        arcs = []
        for arc in draft["arcs"]:
            arc_id = arc.get("arcId") or next_id(f"{work_id}-arc-", arc_ids)
            arc_ids.append(arc_id)
            segment_ids = [seg.get("segmentId") or "" for seg in arc["segments"]]
            segments = []
            for seg in arc["segments"]:
                segment_id = seg.get("segmentId")
                if not segment_id:
                    segment_id = next_id(f"{arc_id}-seg-", segment_ids)
                    segment_ids.append(segment_id)
                    while segment_id in used_segment_ids:
                        segment_id = next_id(f"{arc_id}-seg-", segment_ids)
                        segment_ids.append(segment_id)
                    used_segment_ids.add(segment_id)
                segments.append({**seg, "segmentId": segment_id})
            arcs.append({**arc, "arcId": arc_id, "segments": segments})
        return parse_contract("outlineContentSchema", {"arcs": arcs})

    def save_outline_draft(self, work_id: str, draft: dict[str, Any], expected_version: int) -> dict[str, Any]:
        parsed = parse_contract("outlineDraftRequestSchema", {"content": draft, "expectedHeadVersion": expected_version})
        content = self.normalize_outline_ids(work_id, parsed["content"])
        work = self._require_work(work_id)
        current = _head_of(work, "outline")
        if current is None or current["version"] != expected_version:
            raise KnownError("version-conflict", "artifact head changed")
        return self.store.append_artifact(
            work_id, "outline", content, human_status="pending",
            preconditions=[{"kind": "outline", "head": {"artifactId": current["id"], "version": current["version"], "humanStatus": current["humanStatus"]}}],
        )

    def approve_outline(self, work_id: str, expected_id: str, expected_version: int) -> dict[str, Any]:
        work = self._require_work(work_id)
        head = _head_of(work, "outline")
        if head is None:
            raise KnownError("artifact-not-found", "outline not found")
        if head["id"] != expected_id or head["version"] != expected_version:
            raise KnownError("version-conflict", "outline head changed")
        self.store.set_status(
            work_id, "outline", "approved",
            preconditions=[{"kind": "outline", "head": {"artifactId": head["id"], "version": head["version"], "humanStatus": head["humanStatus"]}}],
        )
        if head["humanStatus"] == "pending":
            self.clear_failure(work_id)
        return parse_contract("outlineApprovalResponseSchema", {**head, "humanStatus": "approved"})

    def approve_setting(self, work_id: str, expected_version: int, draft: dict[str, Any]) -> dict[str, Any]:
        request = parse_contract("settingApproveRequestSchema", {"content": draft, "expectedHeadVersion": expected_version})
        work = self._require_work(work_id)
        target = _head_of(work, "setting")
        if target is None:
            raise KnownError("artifact-not-found", "setting not found")
        if target["version"] != expected_version:
            raise KnownError("version-conflict", "setting version changed")
        if target["humanStatus"] != "pending":
            raise KnownError("artifact-already-approved", "setting already approved")
        preconditions = self._upstream_preconditions(work, [("caption", None), ("creative", None), ("outline", None)], "setting-gate-not-ready")
        content = assign_setting_ids(request["content"], target["content"])
        artifact = self.store.finalize_artifact(
            work_id=work_id, kind="setting", expected_artifact_id=target["id"], expected_head_version=expected_version,
            content=content, preconditions=preconditions,
        )
        self.clear_failure(work_id)
        return parse_contract("settingApproveResponseSchema", artifact)

    def _prepare_beat_review(self, work_id: str, chapter: int, expected_id: str, expected_version: int) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]:
        work = self._require_work(work_id)
        target = _head_of(work, "beat", chapter)
        if target is None:
            raise KnownError("beat-gate-not-ready", "beat gate not ready")
        if target["id"] != expected_id or target["version"] != expected_version:
            raise KnownError("version-conflict", "beat head changed")
        if target["humanStatus"] != "pending":
            raise KnownError("artifact-already-approved", "beat already approved")
        preconditions = self._upstream_preconditions(work, [("caption", None), ("creative", None), ("outline", None), ("setting", None)], "beat-gate-not-ready")
        return work, target, preconditions

    async def observe_invalid_command(
        self,
        kind: str,
        operation: str,
        work_id: str,
        chapter: int,
        expected_head: dict[str, Any],
        issues: list[dict[str, Any]],
        regeneration: dict[str, Any] | None = None,
    ) -> None:
        async def reject(execution: dict[str, str]) -> dict[str, Any]:
            execution["stage"] = "input"
            raise ContractValidationError(issues)

        await self._observe(
            kind,
            {"workId": work_id, "chapter": chapter, **({"regeneration": regeneration} if regeneration else {})},
            operation,
            expected_head,
            reject,
        )

    async def approve_beat(self, work_id: str, chapter: int, expected_id: str, expected_version: int, draft: dict[str, Any]) -> dict[str, Any]:
        async def commit(execution: dict[str, str]) -> dict[str, Any]:
            execution["stage"] = "input"
            request = parse_contract("beatApproveRequestSchema", {"chapter": chapter, "expectedArtifactId": expected_id, "expectedHeadVersion": expected_version, "content": draft})
            execution["stage"] = "precondition"
            _work, baseline, preconditions = await asyncio.to_thread(
                self._prepare_beat_review, work_id, request["chapter"], request["expectedArtifactId"], request["expectedHeadVersion"]
            )
            execution["stage"] = "commit"
            content = assign_beat_ids(request["content"], baseline["content"])
            artifact = await asyncio.to_thread(
                self.store.finalize_artifact,
                work_id=work_id, kind="beat", chapter=request["chapter"], expected_artifact_id=baseline["id"],
                expected_head_version=baseline["version"], content=content, preconditions=preconditions,
            )
            self.clear_failure(work_id)
            return artifact

        return await self._run_beat_command(
            work_id, chapter, "approve-beat", {"artifactId": expected_id, "version": expected_version}, None, commit,
        )

    async def _run_beat_command(
        self, work_id: str, chapter: int, operation: str, expected_head: dict[str, Any], regeneration: dict[str, Any] | None,
        run: Callable[[dict[str, str]], Awaitable[dict[str, Any]]], comparison: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        observed = await self._observe("beat", {"workId": work_id, "chapter": chapter, **({"regeneration": regeneration} if regeneration else {})}, operation, expected_head, run)
        if comparison is not None:
            observed["comparison"] = comparison
        return observed

    def _prepare_prose_review(
        self, work_id: str, chapter: int, expected_id: str, expected_version: int, expected_status: str | None = None
    ) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]:
        work = self._require_work(work_id)
        target = _head_of(work, "prose", chapter)
        if target is None:
            raise KnownError("artifact-not-found", "prose not found")
        if target["id"] != expected_id or target["version"] != expected_version:
            raise KnownError("version-conflict", "prose head changed")
        if expected_status is not None and target["humanStatus"] != expected_status:
            raise KnownError("version-conflict", "prose review state changed")
        if expected_status is None and target["humanStatus"] != "pending":
            raise KnownError("artifact-already-approved", "prose already approved")
        preconditions = self._upstream_preconditions(
            work, [("caption", None), ("creative", None), ("outline", None), ("setting", None), ("beat", chapter)], "prose-gate-not-ready"
        )
        return work, target, preconditions

    async def save_prose(self, work_id: str, request: dict[str, Any]) -> dict[str, Any]:
        async def commit(execution: dict[str, str]) -> dict[str, Any]:
            execution["stage"] = "input"
            parsed = parse_contract("proseSaveRequestSchema", request)
            execution["stage"] = "precondition"
            _work, baseline, preconditions = await asyncio.to_thread(
                self._prepare_prose_review, work_id, parsed["chapter"], parsed["expectedArtifactId"], parsed["expectedHeadVersion"], parsed["expectedHumanStatus"]
            )
            execution["stage"] = "commit"
            return await asyncio.to_thread(
                self.store.save_artifact,
                work_id=work_id, kind="prose", chapter=parsed["chapter"], expected_artifact_id=baseline["id"],
                expected_head_version=baseline["version"], expected_human_status=parsed["expectedHumanStatus"],
                content=parsed["content"], preconditions=preconditions,
            )

        return await self._observe(
            "prose", {"workId": work_id, "chapter": request["chapter"]}, "save-prose",
            {"artifactId": request["expectedArtifactId"], "version": request["expectedHeadVersion"], "humanStatus": request["expectedHumanStatus"]},
            commit,
        )

    async def approve_prose(self, work_id: str, chapter: int, expected_id: str, expected_version: int, content: dict[str, Any]) -> dict[str, Any]:
        async def commit(execution: dict[str, str]) -> dict[str, Any]:
            execution["stage"] = "input"
            parsed = parse_contract("proseApproveRequestSchema", {"chapter": chapter, "expectedArtifactId": expected_id, "expectedHeadVersion": expected_version, "content": content})
            execution["stage"] = "precondition"
            _work, baseline, preconditions = await asyncio.to_thread(self._prepare_prose_review, work_id, chapter, expected_id, expected_version)
            execution["stage"] = "commit"
            artifact = await asyncio.to_thread(
                self.store.finalize_artifact,
                work_id=work_id, kind="prose", chapter=chapter, expected_artifact_id=baseline["id"],
                expected_head_version=baseline["version"], content=parsed["content"], preconditions=preconditions,
            )
            self.clear_failure(work_id)
            return artifact

        return await self._observe(
            "prose", {"workId": work_id, "chapter": chapter}, "approve-prose",
            {"artifactId": expected_id, "version": expected_version}, commit,
        )

    async def regenerate_beat(self, work_id: str, request: dict[str, Any]) -> dict[str, Any]:
        comparison: dict[str, Any] | None = None
        chapter = request["chapter"]
        regeneration = request.get("regeneration")

        async def execute(execution: dict[str, str]) -> dict[str, Any]:
            nonlocal comparison
            self._acquire(work_id)
            try:
                execution["stage"] = "input"
                parsed = parse_contract("beatRegenerateRequestSchema", request)
                execution["stage"] = "precondition"
                work = await asyncio.to_thread(self._require_work, work_id)
                entry = next((d for d in self._definition_for(chapter) if d["outputKind"] == "beat" and d.get("chapter") == chapter), None)
                if entry is None:
                    raise KnownError("beat-gate-not-ready", "beat step not configured")
                if parsed.get("regeneration"):
                    regen = parsed["regeneration"]
                    beat = _head_of(work, "beat", chapter)
                    prose = _head_of(work, "prose", chapter)
                    if (
                        beat is None or prose is None
                        or beat["id"] != regen["expectedBeat"]["artifactId"] or beat["version"] != regen["expectedBeat"]["version"]
                        or prose["id"] != regen["expectedProse"]["artifactId"] or prose["version"] != regen["expectedProse"]["version"]
                    ):
                        raise KnownError("version-conflict", "chapter regeneration head changed")
                    if beat["humanStatus"] != "approved" or prose["humanStatus"] != "approved":
                        raise KnownError("beat-gate-not-ready", "chapter regeneration requires approved beat and prose")
                    baseline = beat
                    review_preconditions: list[dict[str, Any]] = [
                        {"kind": "beat", "chapter": chapter, "head": {"artifactId": beat["id"], "version": beat["version"], "humanStatus": "approved"}},
                        {"kind": "prose", "chapter": chapter, "head": {"artifactId": prose["id"], "version": prose["version"], "humanStatus": "approved"}},
                    ]
                    config = (await asyncio.to_thread(self._operation_configs, work))[entry["stepId"]]
                else:
                    _w, baseline, gate_preconditions = await asyncio.to_thread(
                        self._prepare_beat_review, work_id, chapter, parsed["expectedArtifactId"], parsed["expectedHeadVersion"]
                    )
                    workflow = chapter_workflow(work, chapter, "start-next-chapter" if self.repeat_chapters else None)
                    if workflow is None or workflow["workflowState"] != "awaiting-beat-review":
                        raise KnownError("beat-gate-not-ready", "beat gate not ready")
                    review_preconditions = [
                        *gate_preconditions,
                        {"kind": "beat", "chapter": chapter, "head": {"artifactId": baseline["id"], "version": baseline["version"], "humanStatus": "pending"}},
                    ]
                    config = (await asyncio.to_thread(self._operation_configs, work))[entry["stepId"]]

                execution["stage"] = "input"
                assert_beat_ids(parsed["content"], baseline["content"])
                input_data = self._inputs_for(work, entry)
                execution["stage"] = "model"
                stripped = {
                    **parsed["content"],
                    "writingPlan": [{"title": c["title"], "content": c["content"]} for c in parsed["content"]["writingPlan"]],
                }
                output = await self.steps[entry["stepId"]](
                    {
                        "workId": work_id, "seed": work["seed"], "upstream": input_data["upstream"], "chapter": chapter,
                        "regeneration": {"content": stripped, "instructions": parsed["instructions"]},
                    },
                    config,
                )
                execution["stage"] = "output"
                generated = parse_contract("beatContentSchema", output["content"])
                candidate = assign_beat_ids(
                    {**generated, "writingPlan": [{"title": c["title"], "content": c["content"]} for c in generated["writingPlan"]]},
                    baseline["content"],
                )
                execution["stage"] = "commit"
                artifact = await asyncio.to_thread(
                    self.store.append_artifact,
                    work_id, "beat", candidate, chapter=chapter, inputs=input_data["inputs"],
                    preconditions=[*input_data["preconditions"], *review_preconditions],
                )
                comparison = {"original": baseline, "candidate": artifact}
                return artifact
            finally:
                self._advancing.discard(work_id)

        observed = await self._run_beat_command(
            work_id, chapter, "regenerate-beat",
            {"artifactId": request["expectedArtifactId"], "version": request["expectedHeadVersion"]},
            regeneration, execute,
        )
        return {**observed, "comparison": comparison}

    async def select_beat_variant(self, work_id: str, request: dict[str, Any]) -> dict[str, Any]:
        parsed = parse_contract("beatVariantSelectionRequestSchema", request)
        self._acquire(work_id)
        try:
            work = await asyncio.to_thread(self._require_work, work_id)
            state = self.get_state_from_work(work)
            gate = state.get("pendingGate") or {}
            if state["stage"] != "awaiting-approval" or gate.get("kind") != "beat" or gate.get("chapter") != parsed["chapter"]:
                raise KnownError("beat-gate-not-ready", "beat gate not ready")
            current = _head_of(work, "beat", parsed["chapter"])
            if current is None or current["id"] != parsed["expectedArtifactId"] or current["version"] != parsed["expectedHeadVersion"]:
                raise KnownError("version-conflict", "beat head changed")
            if current["humanStatus"] != "pending":
                raise KnownError("artifact-already-approved", "beat already approved")
            original = await asyncio.to_thread(
                self.store.get_artifact_version, work_id, "beat", parsed["chapter"], parsed["originalArtifactId"], parsed["originalVersion"]
            )
            if original is None or not json_equal(original["content"], parsed["originalContent"]):
                raise KnownError("version-conflict", "original beat version is not the requested history")
            if original["version"] != current["version"] - 1 or original["id"] == current["id"] or original["humanStatus"] != "pending":
                raise KnownError("version-conflict", "original beat must be the pending immediate predecessor")
            if parsed["choice"] == "new":
                artifact, write_outcome = current, "not-committed"
            else:
                artifact = await asyncio.to_thread(
                    self.store.append_artifact,
                    work_id, "beat", original["content"], chapter=parsed["chapter"], inputs=original.get("inputs"),
                    preconditions=[{"kind": "beat", "chapter": parsed["chapter"], "head": {"artifactId": current["id"], "version": current["version"], "humanStatus": "pending"}}],
                )
                write_outcome = "committed"
            return {
                "artifact": artifact,
                "comparison": {"original": original, "candidate": current},
                "choice": parsed["choice"],
                "selection": {
                    "operation": "select-beat-variant",
                    "workId": work_id,
                    "chapter": parsed["chapter"],
                    "expectedHead": {"artifactId": current["id"], "version": current["version"]},
                    "originalHead": {"artifactId": original["id"], "version": original["version"]},
                    "choice": parsed["choice"],
                    "writeOutcome": write_outcome,
                    "resultHead": {"artifactId": artifact["id"], "version": artifact["version"], "humanStatus": artifact["humanStatus"]},
                },
            }
        finally:
            self._advancing.discard(work_id)

    async def regenerate_creative(self, work_id: str, request: dict[str, Any]) -> dict[str, Any]:
        parsed = parse_contract("creativeRegenerateRequestSchema", request)
        self._acquire(work_id)
        try:
            work = await asyncio.to_thread(self._require_work, work_id)
            baseline = _head_of(work, "creative")
            has_target = parsed.get("expectedArtifactId") is not None and parsed.get("expectedHeadVersion") is not None
            if baseline is None and has_target:
                raise KnownError("version-conflict", "creative target does not exist")
            if baseline is not None and (not has_target or baseline["id"] != parsed["expectedArtifactId"] or baseline["version"] != parsed["expectedHeadVersion"]):
                raise KnownError("version-conflict", "creative head changed")
            if baseline is not None and baseline["humanStatus"] == "approved":
                raise KnownError("artifact-already-approved", "creative is already approved")
            entry = next(d for d in self._definition_for(current_chapter_of(work)) if d["outputKind"] == "creative")
            input_data = self._inputs_for(work, entry)
            config = (await asyncio.to_thread(self._operation_configs, work))[entry["stepId"]]
            output = await self.steps[entry["stepId"]](
                {
                    "workId": work_id, "seed": work["seed"], "upstream": input_data["upstream"],
                    "regeneration": {"content": baseline["content"] if baseline else None, "instructions": parsed["instructions"]},
                },
                config,
            )
            candidate = parse_contract("creativeContentSchema", output["content"])
            return await asyncio.to_thread(
                self.store.append_artifact,
                work_id, "creative", candidate, human_status="pending", inputs=input_data["inputs"],
                preconditions=[
                    *input_data["preconditions"],
                    {"kind": "creative", "head": {"artifactId": baseline["id"], "version": baseline["version"], "humanStatus": "pending"} if baseline else None},
                ],
            )
        finally:
            self._advancing.discard(work_id)

    async def regenerate_prose(self, work_id: str, request: dict[str, Any]) -> dict[str, Any]:
        chapter = request["chapter"]
        regeneration = request.get("regeneration")

        async def execute(execution: dict[str, str]) -> dict[str, Any]:
            self._acquire(work_id)
            try:
                execution["stage"] = "input"
                parsed = parse_contract("proseRegenerateRequestSchema", request)
                execution["stage"] = "precondition"
                work = await asyncio.to_thread(self._require_work, work_id)
                entry = next((d for d in self._definition_for(chapter) if d["outputKind"] == "prose" and d.get("chapter") == chapter), None)
                if entry is None:
                    raise KnownError("prose-gate-not-ready", "prose step not configured")
                if parsed.get("regeneration"):
                    regen = parsed["regeneration"]
                    beat = _head_of(work, "beat", chapter)
                    prose = _head_of(work, "prose", chapter)
                    if (
                        beat is None or prose is None
                        or beat["id"] != regen["expectedBeat"]["artifactId"] or beat["version"] != regen["expectedBeat"]["version"]
                        or prose["id"] != regen["expectedProse"]["artifactId"] or prose["version"] != regen["expectedProse"]["version"]
                    ):
                        raise KnownError("version-conflict", "chapter regeneration head changed")
                    if beat["humanStatus"] != "approved" or prose["humanStatus"] != "approved":
                        raise KnownError("prose-gate-not-ready", "chapter regeneration requires an approved beat and prose")
                    prior_beat_input = next((ref for ref in prose.get("inputs") or [] if ref["kind"] == "beat" and ref.get("chapter") == chapter), None)
                    if prior_beat_input is None or _follows_beat(beat, prior_beat_input):
                        raise KnownError("prose-gate-not-ready", "chapter beat has not been replanned or its source is unavailable")
                    review_preconditions = [{"kind": "prose", "chapter": chapter, "head": {"artifactId": prose["id"], "version": prose["version"], "humanStatus": "approved"}}]
                else:
                    _w, _baseline, gate_preconditions = await asyncio.to_thread(
                        self._prepare_prose_review, work_id, chapter, parsed["expectedArtifactId"], parsed["expectedHeadVersion"]
                    )
                    workflow = chapter_workflow(work, chapter, "start-next-chapter" if self.repeat_chapters else None)
                    if workflow is None or workflow["workflowState"] != "awaiting-prose-review":
                        raise KnownError("prose-gate-not-ready", "prose gate not ready")
                    review_preconditions = [
                        *gate_preconditions,
                        {"kind": "prose", "chapter": chapter, "head": {"artifactId": parsed["expectedArtifactId"], "version": parsed["expectedHeadVersion"], "humanStatus": "pending"}},
                    ]
                execution["stage"] = "input"
                input_data = self._inputs_for(work, entry)
                execution["stage"] = "model"
                config = (await asyncio.to_thread(self._operation_configs, work))[entry["stepId"]]
                output = await self.steps[entry["stepId"]](
                    {
                        "workId": work_id, "seed": work["seed"], "upstream": input_data["upstream"], "chapter": chapter,
                        "regeneration": {"content": parsed["content"], "instructions": parsed["instructions"]},
                    },
                    config,
                )
                execution["stage"] = "output"
                candidate = parse_contract("proseContentSchema", output["content"])
                execution["stage"] = "commit"
                return await asyncio.to_thread(
                    self.store.append_artifact,
                    work_id, "prose", candidate, chapter=chapter, inputs=input_data["inputs"],
                    preconditions=[*input_data["preconditions"], *review_preconditions],
                )
            finally:
                self._advancing.discard(work_id)

        return await self._observe(
            "prose",
            {"workId": work_id, "chapter": chapter, **({"regeneration": regeneration} if regeneration else {})},
            "regenerate-prose",
            {"artifactId": request["expectedArtifactId"], "version": request["expectedHeadVersion"]},
            execute,
        )

    def approve(self, work_id: str, kind: str, chapter: int | None = None) -> None:
        if kind in ("prose", "beat", "setting"):
            raise KnownError(f"{kind}-approval-required", f"{kind} must use its full-content approval command")
        head = _head_of(self._require_work(work_id), kind, chapter)
        if head is None:
            raise KnownError("artifact-not-found", "artifact not found")
        self.store.set_status(
            work_id, kind, "approved", chapter=chapter,
            preconditions=[{"kind": kind, **({"chapter": chapter} if chapter is not None else {}), "head": {"artifactId": head["id"], "version": head["version"], "humanStatus": head["humanStatus"]}}],
        )
        self.clear_failure(work_id)


APPROVAL_VIEWS = {
    "creative": {"workflowState": "awaiting-selection", "allowedActions": ["save-draft", "select", "generate"]},
    "outline": {"workflowState": "awaiting-outline-review", "allowedActions": ["save-draft", "approve"]},
    "setting": {"workflowState": "awaiting-setting-review", "allowedActions": ["approve"]},
    "beat": {"workflowState": "awaiting-beat-review", "allowedActions": ["approve", "regenerate"]},
    "prose": {"workflowState": "awaiting-prose-review", "allowedActions": ["save-draft", "approve", "regenerate"]},
}


def workflow_of(state: dict[str, Any], failure: dict[str, Any] | None, completion_kind: str | None) -> dict[str, Any]:
    stage = state["stage"]
    if stage == "ready":
        if failure:
            return {"workflowState": "failed", "allowedActions": ["generate"] if failure["retryable"] else []}
        return {"workflowState": "ready-to-generate", "allowedActions": ["generate"]}
    if stage == "awaiting-approval":
        return clone(APPROVAL_VIEWS[state["pendingGate"]["kind"]])
    if stage == "complete":
        if completion_kind == "prose":
            return {"workflowState": "prose-approved", "allowedActions": ["save-draft"]}
        if completion_kind == "beat":
            return {"workflowState": "beat-approved", "allowedActions": []}
        if completion_kind == "setting":
            return {"workflowState": "setting-approved", "allowedActions": []}
        return {"workflowState": "outline-approved", "allowedActions": []}
    return {"workflowState": "ready-to-generate", "allowedActions": []}


def work_view(store: SqliteStore, pipeline: Pipeline, work_id: str) -> dict[str, Any]:
    work = store.get_work(work_id)
    if work is None:
        raise KnownError("work-not-found", "work not found")
    state = pipeline.get_state_from_work(work)
    failure = pipeline.failure_of(work_id, state.get("nextStepId"))
    workflow = workflow_of(state, failure, pipeline.completion_kind)
    chapters = chapter_summaries(work, "start-next-chapter" if pipeline.repeat_chapters else None)
    return {
        **work,
        "currentChapter": current_chapter_of(work),
        "chapters": chapters,
        "workflowState": workflow["workflowState"],
        "allowedActions": workflow["allowedActions"],
        "nextStepId": state.get("nextStepId"),
    }
