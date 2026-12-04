from __future__ import annotations

import json
import sys
from collections import deque
from dataclasses import dataclass, replace
from typing import Dict, FrozenSet, Iterable, List, Mapping, Optional, Tuple

PER_WORK_KINDS = ("caption", "creative", "outline", "setting")
PER_CHAPTER_KINDS = ("beat", "prose")
DEDICATED_FINALIZE_KINDS = frozenset({"setting", "beat", "prose"})

CONSUMES: Mapping[str, Tuple[str, ...]] = {
    "caption": (),
    "creative": ("caption",),
    "outline": ("creative",),
    "setting": ("caption", "creative", "outline"),
    "beat": ("outline", "setting"),
    "prose": ("beat", "setting"),
}

GATE_UPSTREAM: Mapping[str, Tuple[str, ...]] = {
    "outline": ("creative",),
    "setting": ("caption", "creative", "outline"),
    "beat": ("outline", "setting"),
    "prose": ("caption", "creative", "outline", "setting", "beat"),
}

# (artifact_id, version, human_status, payload)
Head = Tuple[str, int, str, Tuple]
# history key (kind, version) -> (artifact_id, human_status, payload, input_refs, origin)
HistoryEntry = Tuple[str, str, Tuple, Tuple[Tuple[str, str, int], ...], str]
# extension record: request_id -> (status, base_id, base_version, ext_text, candidate_id, candidate_version)
ExtensionRecord = Tuple[str, str, int, str, Optional[str], Optional[int]]
Command = Tuple

MUTATIONS = frozenset(
    {
        "allow_late_pending_save",
        "allow_generic_approve_beat",
        "skip_commit_precondition",
        "corrupt_extension_candidate",
        "leak_lock_on_stale_commit",
        "skip_chapter_baseline_cas",
    }
)


@dataclass(frozen=True)
class ModelState:
    heads: Tuple[Tuple[str, Head], ...] = ()
    history: Tuple[Tuple[Tuple[str, int], HistoryEntry], ...] = ()
    lock: Optional[Tuple[str, Tuple[Tuple[str, str, int], ...]]] = None
    extensions: Tuple[Tuple[str, ExtensionRecord], ...] = ()
    serial: int = 0
    last_commit_stale: bool = False
    lock_leaked: bool = False
    chapter_starts: Tuple[Tuple[int, str, int], ...] = ()
    ch2_beats: Tuple[Tuple[str, int, Tuple[Tuple[str, str, int], ...]], ...] = ()
    last_start_stale: bool = False

    def head(self, kind: str) -> Optional[Head]:
        return dict(self.heads).get(kind)

    def history_map(self) -> Dict[Tuple[str, int], HistoryEntry]:
        return dict(self.history)

    def extension_map(self) -> Dict[str, ExtensionRecord]:
        return dict(self.extensions)


@dataclass(frozen=True)
class Violation:
    invariant: str
    detail: str
    trace: Tuple[str, ...]

    def __str__(self) -> str:
        steps = "\n".join(f"  {i + 1}. {step}" for i, step in enumerate(self.trace))
        return f"{self.invariant}: {self.detail}\ncounterexample trace:\n{steps}"


@dataclass(frozen=True)
class CheckResult:
    explored_states: int
    explored_transitions: int
    exhausted: bool
    violation: Optional[Violation]


def _with_head(state: ModelState, kind: str, head: Head) -> ModelState:
    heads = dict(state.heads)
    heads[kind] = head
    return replace(state, heads=tuple(sorted(heads.items())))


def _with_history(state: ModelState, kind: str, version: int, entry: HistoryEntry) -> ModelState:
    history = state.history_map()
    history[(kind, version)] = entry
    return replace(state, history=tuple(sorted(history.items())))


def _with_extension(state: ModelState, request_id: str, record: ExtensionRecord) -> ModelState:
    extensions = state.extension_map()
    extensions[request_id] = record
    return replace(state, extensions=tuple(sorted(extensions.items())))


class ReferenceModel:
    def __init__(self, mutations: FrozenSet[str] = frozenset(), boundary: str = "route") -> None:
        unknown = mutations - MUTATIONS
        if unknown:
            raise ValueError(f"unknown mutations: {sorted(unknown)}")
        if boundary not in ("route", "store"):
            raise ValueError(f"unknown boundary: {boundary}")
        self.mutations = mutations
        self.boundary = boundary

    def initial_state(self) -> ModelState:
        return ModelState()

    def _append(
        self,
        state: ModelState,
        kind: str,
        status: str,
        payload: Tuple,
        inputs: Tuple[Tuple[str, str, int], ...],
        origin: str,
    ) -> Tuple[ModelState, Head]:
        serial = state.serial + 1
        artifact_id = f"{kind}-{serial}"
        prior = state.head(kind)
        version = (prior[1] + 1) if prior else 1
        head: Head = (artifact_id, version, status, payload)
        next_state = _with_head(state, kind, head)
        next_state = _with_history(next_state, kind, version, (artifact_id, status, payload, inputs, origin))
        return replace(next_state, serial=serial), head

    def bootstrap_to_prose_pending(self) -> List[Command]:
        state = self.initial_state()
        commands: List[Command] = []
        for step in ("caption", "creative"):
            commands.append(("begin_generate", step))
            state, _ = self.step(state, commands[-1])
            commands.append(("commit_generate", step))
            state, _ = self.step(state, commands[-1])
        creative = state.head("creative")
        assert creative is not None
        commands.append(("select_creative", creative[1]))
        state, _ = self.step(state, commands[-1])
        for kind in ("outline", "setting", "beat"):
            commands.append(("begin_generate", kind))
            state, _ = self.step(state, commands[-1])
            commands.append(("commit_generate", kind))
            state, _ = self.step(state, commands[-1])
            head = state.head(kind)
            assert head is not None
            commands.append(("finalize", kind, head[0], head[1], True))
            state, _ = self.step(state, commands[-1])
        commands.append(("begin_generate", "prose"))
        state, _ = self.step(state, commands[-1])
        commands.append(("commit_generate", "prose"))
        return commands

    def frontier_states(self) -> List[Tuple[str, ModelState]]:
        frontier: List[Tuple[str, ModelState]] = [("initial", self.initial_state())]
        prose_pending = self.initial_state()
        for command in self.bootstrap_to_prose_pending():
            prose_pending, _ = self.step(prose_pending, command)
        frontier.append(("prose-pending", prose_pending))

        setting_head = prose_pending.head("setting")
        assert setting_head is not None
        setting_only = replace(prose_pending, heads=tuple((k, h) for k, h in prose_pending.heads if k not in PER_CHAPTER_KINDS))
        proposed, outcome = self.step(setting_only, ("propose_extension", "req-1", "新设定：雨夜旧桥", "*"))
        if outcome == "ok":
            frontier.append(("extension-proposed", proposed))
            approved, outcome = self.step(proposed, ("approve_extension", "req-1"))
            if outcome == "ok":
                frontier.append(("extension-approved", approved))
        prose_head = prose_pending.head("prose")
        assert prose_head is not None
        chapter1_approved, outcome = self.step(prose_pending, ("finalize", "prose", prose_head[0], prose_head[1], True))
        if outcome == "ok":
            frontier.append(("chapter1-approved", chapter1_approved))
        return frontier

    @staticmethod
    def next_step(state: ModelState) -> Optional[str]:
        for kind in ("caption", "creative", "outline", "setting", "beat", "prose"):
            head = state.head(kind)
            if head is None or head[2] != "approved":
                return kind
        return None

    def _can_generate(self, state: ModelState, step_kind: str) -> bool:
        if step_kind == self.next_step(state):
            return True
        head = state.head(step_kind)
        if step_kind == "prose" and head is not None and head[2] == "pending":
            return self._upstream_refs(state, CONSUMES["prose"]) is not None
        return False

    def _upstream_refs(self, state: ModelState, kinds: Iterable[str]) -> Optional[Tuple[Tuple[str, str, int], ...]]:
        refs: List[Tuple[str, str, int]] = []
        for kind in kinds:
            head = state.head(kind)
            if head is None or head[2] != "approved":
                return None
            if kind == "creative" and head[3][0] != 1:
                return None
            refs.append((kind, head[0], head[1]))
        return tuple(refs)

    @staticmethod
    def _resolve_id(state: ModelState, kind: str, expected_id: str) -> str:
        if expected_id != "*":
            return expected_id
        head = state.head(kind)
        return head[0] if head is not None else "missing"

    def step(self, state: ModelState, command: Command) -> Tuple[ModelState, str]:
        op = command[0]

        if op == "begin_generate":
            step_kind = command[1]
            if state.lock is not None:
                return state, "advance-in-progress"
            if not self._can_generate(state, step_kind):
                return state, f"{step_kind}-gate-not-ready"
            refs = self._upstream_refs(state, CONSUMES[step_kind])
            if refs is None:
                return state, f"{step_kind}-gate-not-ready"
            prior_head = state.head(step_kind)
            if step_kind == "prose" and prior_head is not None:
                refs = refs + (("prose", prior_head[0], prior_head[1]),)
            return replace(state, lock=(step_kind, refs)), "ok"

        if op == "abort_generate":
            if state.lock is None:
                return state, "no-generation-in-progress"
            return replace(state, lock=None), "ok"

        if op == "commit_generate":
            step_kind = command[1]
            if state.lock is None or state.lock[0] != step_kind:
                return state, "no-generation-in-progress"
            _, captured = state.lock
            current = self._upstream_refs(state, CONSUMES[step_kind])
            if step_kind == "prose" and any(ref[0] == "prose" for ref in captured):
                prose_head = state.head("prose")
                if prose_head is not None and prose_head[2] == "pending":
                    current = (current or ()) + (("prose", prose_head[0], prose_head[1]),)
            stale = current != captured
            if stale and "skip_commit_precondition" not in self.mutations:
                head_now = state.head(step_kind)
                same_bucket_stale = any(
                    ref[0] == step_kind
                    and (head_now is None or head_now[0] != ref[1] or head_now[1] != ref[2] or head_now[2] != "pending")
                    for ref in captured
                )
                code = "version-conflict" if same_bucket_stale else "upstream-changed"
                if "leak_lock_on_stale_commit" in self.mutations:
                    return replace(state, lock_leaked=True), code
                return replace(state, lock=None), code
            status = "approved" if step_kind == "caption" else "pending"
            payload: Tuple = (2,) if step_kind == "creative" else (True,)
            next_state, _ = self._append(state, step_kind, status, payload, captured, "generate")
            return replace(next_state, lock=None, last_commit_stale=stale), "ok"

        if op == "select_creative":
            _, expected_version = command
            head = state.head("creative")
            if head is None or head[1] != expected_version:
                return state, "version-conflict"
            refs = self._upstream_refs(state, ("caption",)) or ()
            next_state, _ = self._append(state, "creative", "approved", (1,), refs, "select")
            return next_state, "ok"

        if op == "save_creative_draft":
            _, expected_version = command
            head = state.head("creative")
            if head is None or head[1] != expected_version:
                return state, "version-conflict"
            refs = self._upstream_refs(state, ("caption",)) or ()
            next_state, _ = self._append(state, "creative", "pending", head[3], refs, "save-draft")
            return next_state, "ok"

        if op == "finalize":
            _, kind, expected_id, expected_version, non_empty = command
            if self.boundary == "route" and kind == "prose" and not non_empty:
                return state, "invalid-content"
            head = state.head(kind)
            if head is None:
                if self.boundary == "store":
                    return state, "version-conflict"
                return state, "beat-gate-not-ready" if kind == "beat" else "artifact-not-found"
            id_mismatch = kind != "setting" and head[0] != self._resolve_id(state, kind, expected_id)
            if id_mismatch or head[1] != expected_version:
                return state, "version-conflict"
            if head[2] != "pending" and kind != "outline":
                return state, "artifact-already-approved"
            if self._upstream_refs(state, GATE_UPSTREAM.get(kind, ())) is None:
                return state, f"{kind}-gate-not-ready"
            if kind == "outline" and head[2] == "approved":
                return state, "ok"
            if self.boundary == "store" and kind == "prose" and not non_empty:
                return state, "invalid-content"
            history = state.history_map()
            prior_entry = history[(kind, head[1])]
            refs = prior_entry[3]
            payload: Tuple = (1,) if kind == "creative" else ((non_empty,) if kind == "prose" else head[3])
            finalized: Head = (head[0], head[1], "approved", payload)
            next_state = _with_head(state, kind, finalized)
            next_state = _with_history(next_state, kind, head[1], (head[0], "approved", payload, refs, "finalize"))
            return next_state, "ok"

        if op == "save_prose":
            _, expected_id, expected_version, expected_status, non_empty = command
            if self.boundary == "route" and expected_status == "approved" and not non_empty:
                return state, "invalid-content"
            head = state.head("prose")
            if head is None:
                return state, "version-conflict" if self.boundary == "store" else "artifact-not-found"
            if head[0] != self._resolve_id(state, "prose", expected_id) or head[1] != expected_version:
                return state, "version-conflict"
            if head[2] != expected_status and "allow_late_pending_save" not in self.mutations:
                return state, "version-conflict"
            if self._upstream_refs(state, GATE_UPSTREAM["prose"]) is None:
                return state, "prose-gate-not-ready"
            if self.boundary == "store" and expected_status == "approved" and not non_empty:
                return state, "invalid-content"
            refs = self._upstream_refs(state, CONSUMES["prose"]) or ()
            next_state, _ = self._append(state, "prose", head[2], (non_empty,), refs, f"save-from-{expected_status}")
            return next_state, "ok"

        if op == "generic_set_status":
            _, kind, status = command
            if self.boundary == "route" and kind == "creative":
                return state, "direction-not-selected"
            if kind in DEDICATED_FINALIZE_KINDS:
                if not (kind == "beat" and "allow_generic_approve_beat" in self.mutations):
                    return state, f"{kind}-approval-required"
            head = state.head(kind)
            if head is None:
                return state, "artifact-not-found"
            updated: Head = (head[0], head[1], status, head[3])
            next_state = _with_head(state, kind, updated)
            history = state.history_map()
            prior_entry = history[(kind, head[1])]
            next_state = _with_history(
                next_state,
                kind,
                head[1],
                (prior_entry[0], status, prior_entry[2], prior_entry[3], "generic-set-status"),
            )
            return next_state, "ok"

        if op == "propose_extension":
            _, request_id, ext_text, expected_base = command
            existing = state.extension_map().get(request_id)
            setting = state.head("setting")
            base_version = setting[1] if expected_base == "*" and setting is not None else expected_base
            if existing is not None:
                if existing[3] != ext_text or existing[2] != base_version:
                    return state, "setting-extension-request-conflict"
                if existing[0] == "approved":
                    violation = self._check_extension(state, request_id, existing)
                    if violation is not None:
                        return state, "store-corrupted"
                return state, "ok"
            if setting is None or setting[2] != "approved" or setting[1] != base_version:
                return state, "setting-extension-base-conflict"
            if self._has_pending_chapter(state):
                return state, "setting-extension-chapter-pending"
            record: ExtensionRecord = ("pending", setting[0], setting[1], ext_text, None, None)
            return _with_extension(state, request_id, record), "ok"

        if op == "approve_extension":
            _, request_id = command
            record = state.extension_map().get(request_id)
            if record is None:
                return state, "setting-extension-not-found"
            if record[0] == "cancelled":
                return state, "setting-extension-state-conflict"
            if record[0] == "approved":
                if self._check_extension(state, request_id, record) is not None:
                    return state, "store-corrupted"
                return state, "ok"
            setting = state.head("setting")
            if setting is None or setting[2] != "approved":
                return state, "setting-extension-stale"
            if (setting[0], setting[1]) != (record[1], record[2]):
                return state, "setting-extension-stale"
            if self._has_pending_chapter(state):
                return state, "setting-extension-chapter-pending"
            base_exts = setting[3][1] if len(setting[3]) > 1 else ()
            inputs: Tuple[Tuple[str, str, int], ...] = (("setting", record[1], record[2]),)
            if "corrupt_extension_candidate" in self.mutations:
                inputs = ()
            next_state, candidate = self._append(
                state, "setting", "approved", (True, base_exts + (record[3],)), inputs, "extension-approve"
            )
            approved_record: ExtensionRecord = ("approved", record[1], record[2], record[3], candidate[0], candidate[1])
            return _with_extension(next_state, request_id, approved_record), "ok"

        if op == "cancel_extension":
            _, request_id = command
            record = state.extension_map().get(request_id)
            if record is None:
                return state, "setting-extension-not-found"
            if record[0] == "cancelled":
                return state, "ok"
            if record[0] == "approved":
                return state, "setting-extension-state-conflict"
            cancelled: ExtensionRecord = ("cancelled", record[1], record[2], record[3], None, None)
            return _with_extension(state, request_id, cancelled), "ok"

        if op == "regenerate_pending_beat":
            _, expected_version = command
            if state.lock is not None:
                return state, "advance-in-progress"
            head = state.head("beat")
            if head is None:
                return state, "beat-gate-not-ready"
            if head[1] != expected_version:
                return state, "version-conflict"
            if head[2] != "pending":
                return state, "artifact-already-approved"
            refs = self._upstream_refs(state, CONSUMES["beat"])
            if refs is None:
                return state, "beat-gate-not-ready"
            next_state, _ = self._append(state, "beat", "pending", head[3], refs, "regenerate-beat")
            return next_state, "ok"

        if op == "regenerate_chapter_beat":
            _, expected_beat_version, expected_prose_version = command
            if state.lock is not None:
                return state, "advance-in-progress"
            beat, prose = state.head("beat"), state.head("prose")
            if beat is None or prose is None:
                return state, "version-conflict"
            if beat[1] != expected_beat_version or prose[1] != expected_prose_version:
                return state, "version-conflict"
            if beat[2] != "approved" or prose[2] != "approved":
                return state, "beat-gate-not-ready"
            refs = self._upstream_refs(state, CONSUMES["beat"])
            if refs is None:
                return state, "beat-gate-not-ready"
            next_state, _ = self._append(state, "beat", "pending", beat[3], refs, "chapter-regenerate-beat")
            return next_state, "ok"

        if op == "select_beat_variant":
            _, choice, expected_version, original_version = command
            if state.lock is not None:
                return state, "advance-in-progress"
            current = state.head("beat")
            gate_ready = (
                current is not None
                and current[2] == "pending"
                and self._upstream_refs(state, ("caption", "creative", "outline", "setting")) is not None
            )
            if not gate_ready:
                return state, "beat-gate-not-ready"
            if current[1] != expected_version:
                return state, "version-conflict"
            original = state.history_map().get(("beat", original_version))
            if (
                original is None
                or original_version != current[1] - 1
                or original[0] == current[0]
                or original[1] != "pending"
            ):
                return state, "version-conflict"
            if choice == "new":
                return state, "ok"
            next_state, _ = self._append(state, "beat", "pending", original[2], original[3], "beat-variant-original")
            return next_state, "ok"

        if op == "start_next_chapter":
            _, expected_id, expected_version = command
            if state.lock is not None:
                return state, "advance-in-progress"
            if any(ch == 2 for ch, _, _ in state.chapter_starts):
                return state, "awaiting-approval"
            if self.next_step(state) is not None:
                return state, "chapter-not-ready"
            beat, prose = state.head("beat"), state.head("prose")
            assert beat is not None and prose is not None
            prior_entry = state.history_map().get(("prose", prose[1]))
            if prior_entry is None or ("beat", beat[0], beat[1]) not in prior_entry[3]:
                return state, "chapter-not-ready"
            stale = (prose[0], prose[1]) != (expected_id, expected_version)
            if stale and "skip_chapter_baseline_cas" not in self.mutations:
                return state, "version-conflict"
            serial = state.serial + 1
            starts = state.chapter_starts + ((2, prose[0], prose[1]),)
            ch2 = state.ch2_beats + ((f"beat-ch2-{serial}", 1, (("beat", beat[0], beat[1]), ("prose", prose[0], prose[1]))),)
            return replace(state, serial=serial, chapter_starts=starts, ch2_beats=ch2, last_start_stale=stale), "ok"

        raise ValueError(f"unknown command: {command}")

    @staticmethod
    def _has_pending_chapter(state: ModelState) -> bool:
        return any(state.head(kind) is not None and state.head(kind)[2] == "pending" for kind in PER_CHAPTER_KINDS)

    @staticmethod
    def _check_extension(state: ModelState, request_id: str, record: ExtensionRecord) -> Optional[Violation]:
        status, base_id, base_version, ext_text, cand_id, cand_version = record
        if status != "approved":
            if cand_id is not None or cand_version is not None:
                return Violation("INV-08", f"non-approved extension {request_id} carries candidate", ())
            return None
        history = state.history_map()
        candidate = history.get(("setting", cand_version or -1))
        base = history.get(("setting", base_version))
        if candidate is None or base is None or candidate[0] != cand_id or base[0] != base_id:
            return Violation("INV-08", f"extension {request_id} candidate/base missing or mismatched", ())
        if candidate[1] != "approved" or base[1] != "approved":
            return Violation("INV-08", f"extension {request_id} candidate/base not approved", ())
        base_exts = base[2][1] if len(base[2]) > 1 else ()
        cand_exts = candidate[2][1] if len(candidate[2]) > 1 else ()
        if cand_exts != base_exts + (ext_text,):
            return Violation("INV-08", f"extension {request_id} content mismatch", ())
        if candidate[3] != (("setting", base_id, base_version),):
            return Violation("INV-08", f"extension {request_id} missing expectedBase input", ())
        return None

    def check_invariants(self, state: ModelState) -> Optional[Tuple[str, str]]:
        heads = dict(state.heads)
        history = state.history_map()

        for kind, head in heads.items():
            if kind not in PER_WORK_KINDS + PER_CHAPTER_KINDS or not isinstance(head[1], int) or head[1] < 1:
                return "INV-01", f"invalid head address/version for {kind}: {head}"

        for kind in heads:
            versions = sorted(v for (k, v) in history if k == kind)
            if versions != list(range(1, heads[kind][1] + 1)):
                return "INV-02", f"{kind} versions {versions} do not match head v{heads[kind][1]}"

        for (kind, _version), entry in history.items():
            if kind in ("beat", "setting") and entry[4] == "save-from-pending":
                return "INV-03", f"approved {kind} mutated via save"

        for (kind, _version), entry in history.items():
            if kind == "outline" or (kind == "setting" and entry[4] == "generate"):
                creative_inputs = [ref for ref in entry[3] if ref[0] == "creative"]
                if len(creative_inputs) != 1:
                    return "INV-04", f"{kind} missing creative input reference"
                _, _cid, cver = creative_inputs[0]
                creative_version = history.get(("creative", cver))
                if creative_version is None or creative_version[1] != "approved" or creative_version[2][0] != 1:
                    return "INV-04", f"{kind} consumed non-selected creative v{cver}"

        for (kind, version), entry in history.items():
            if kind == "prose" and (entry[1] == "approved" or heads.get("prose", (None, -1, ""))[2] == "approved" and heads["prose"][1] == version):
                if not entry[2][0]:
                    return "INV-05", f"approved prose v{version} is empty"
                if entry[4] == "save-from-pending" and entry[1] == "approved":
                    return "INV-05", f"late pending save overwrote approved prose v{version}"

        for (kind, _version), entry in history.items():
            if kind in DEDICATED_FINALIZE_KINDS and entry[4] == "generic-set-status" and entry[1] == "approved":
                return "INV-06", f"{kind} approved via generic setStatus"

        if state.lock_leaked or (state.lock is not None and state.lock[0] not in CONSUMES):
            return "INV-07", "generation lock leaked after terminal transition"
        if state.lock is not None:
            for ref_kind, ref_id, ref_ver in state.lock[1]:
                entry = history.get((ref_kind, ref_ver))
                if entry is None or entry[0] != ref_id:
                    return "INV-07", f"lock captured unknown input ref {ref_kind}@{ref_ver}"

        if state.last_commit_stale:
            return "INV-10", "generation committed against stale upstream snapshot"

        if state.last_start_stale:
            return "INV-11", "next chapter started against stale previous prose head"
        for chapter, prev_id, prev_ver in state.chapter_starts:
            prev = history.get(("prose", prev_ver))
            if chapter != 2 or prev is None or prev[0] != prev_id or prev[1] != "approved":
                return "INV-11", f"chapter {chapter} started from non-approved or missing prose v{prev_ver}"

        for kind, upstreams in (("beat", ("outline", "setting")), ("prose", ("beat", "setting"))):
            if kind in heads:
                for upstream in upstreams:
                    head = heads.get(upstream)
                    if head is None:
                        return "INV-09", f"{kind} exists while {upstream} is missing"
                    if head[2] != "approved":
                        if kind == "prose" and upstream == "beat" and head[1] >= 2:
                            has_approved_beat = any(entry[1] == "approved" for (k, _v), entry in history.items() if k == "beat")
                            if has_approved_beat:
                                continue
                        return "INV-09", f"{kind} exists while {upstream} is not approved"

        for request_id, record in state.extensions:
            violation = self._check_extension(state, request_id, record)
            if violation is not None:
                return violation.invariant, violation.detail

        return None

    def actions(self, state: ModelState, max_version: int) -> List[Command]:
        commands: List[Command] = []
        if state.lock is not None:
            step_kind = state.lock[0]
            current_head = state.head(step_kind)
            if current_head is None or current_head[1] < max_version:
                commands.append(("commit_generate", step_kind))
            commands.append(("abort_generate",))
        else:
            for step_kind in CONSUMES:
                current_head = state.head(step_kind)
                if current_head is None or current_head[1] < max_version:
                    commands.append(("begin_generate", step_kind))

        creative = state.head("creative")
        if creative is not None and creative[1] < max_version:
            if creative[2] == "pending":
                commands.append(("select_creative", creative[1]))
            commands.append(("save_creative_draft", creative[1]))

        for kind in ("outline", "setting", "beat", "prose"):
            head = state.head(kind)
            if head is not None and head[2] == "pending":
                commands.append(("finalize", kind, head[0], head[1], True))
                if kind == "prose":
                    commands.append(("finalize", kind, head[0], head[1], False))

        prose = state.head("prose")
        if prose is not None and prose[1] < max_version:
            commands.append(("save_prose", prose[0], prose[1], "pending", True))
            commands.append(("save_prose", prose[0], prose[1], "pending", False))
            commands.append(("save_prose", prose[0], prose[1], "approved", True))
            commands.append(("save_prose", prose[0], prose[1], "approved", False))

        for kind in ("setting", "beat", "prose"):
            commands.append(("generic_set_status", kind, "approved"))

        beat = state.head("beat")
        if state.lock is None and beat is not None and beat[1] < max_version and self._upstream_refs(state, CONSUMES["beat"]) is not None:
            if beat[2] == "pending":
                commands.append(("regenerate_pending_beat", beat[1]))
            elif prose is not None and prose[2] == "approved":
                commands.append(("regenerate_chapter_beat", beat[1], prose[1]))
            if beat[1] >= 2 and beat[2] == "pending":
                commands.append(("select_beat_variant", "new", beat[1], beat[1] - 1))
                commands.append(("select_beat_variant", "original", beat[1], beat[1] - 1))

        if state.lock is None and prose is not None and prose[2] == "approved" and not state.chapter_starts:
            commands.append(("start_next_chapter", prose[0], prose[1]))
            if prose[1] > 1:
                commands.append(("start_next_chapter", prose[0], prose[1] - 1))

        commands.append(("propose_extension", "req-1", "新设定：雨夜旧桥", "*"))
        if "req-1" in state.extension_map():
            commands.append(("approve_extension", "req-1"))
            commands.append(("cancel_extension", "req-1"))
        return commands


def explore(model: ReferenceModel, max_version: int = 2, max_states: int = 60_000) -> CheckResult:
    visited: Dict[ModelState, Tuple[str, ...]] = {}
    queue = deque()
    for label, state in model.frontier_states():
        if state not in visited:
            visited[state] = (f"<{label}>",)
            queue.append(state)

    transitions = 0
    while queue:
        state = queue.popleft()
        trace = visited[state]
        violation = model.check_invariants(state)
        if violation is not None:
            return CheckResult(len(visited), transitions, False, Violation(violation[0], violation[1], trace))
        if len(visited) >= max_states:
            return CheckResult(len(visited), transitions, False, None)
        for command in model.actions(state, max_version):
            next_state, outcome = model.step(state, command)
            transitions += 1
            step_trace = trace + (f"{command} -> {outcome}",)
            post_violation = model.check_invariants(next_state)
            if post_violation is not None:
                return CheckResult(len(visited), transitions, False, Violation(post_violation[0], post_violation[1], step_trace))
            if outcome not in ("ok", "awaiting-approval"):
                continue
            if next_state == state:
                continue
            if next_state not in visited:
                visited[next_state] = step_trace
                queue.append(next_state)
    return CheckResult(len(visited), transitions, True, None)


def _heads_view(state: ModelState) -> Dict[str, List[object]]:
    return {kind: [head[1], head[2]] for kind, head in state.heads}


def run_stdio() -> int:
    model = ReferenceModel()
    frontiers = dict(model.frontier_states())
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        request = json.loads(line)
        state = frontiers[request.get("frontier", "initial")]
        observations = []
        for command in request["commands"]:
            state, outcome = model.step(state, tuple(command))
            observations.append({"outcome": outcome, "heads": _heads_view(state)})
        sys.stdout.write(json.dumps({"steps": observations}, ensure_ascii=False) + "\n")
        sys.stdout.flush()
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if "--stdio" in args:
        return run_stdio()
    max_version = int(args[args.index("--max-version") + 1]) if "--max-version" in args else 2
    max_states = int(args[args.index("--max-states") + 1]) if "--max-states" in args else 60_000
    report = {}
    baseline = explore(ReferenceModel(), max_version=max_version, max_states=max_states)
    report["protocol"] = {
        "exploredStates": baseline.explored_states,
        "exploredTransitions": baseline.explored_transitions,
        "exhausted": baseline.exhausted,
        "violation": str(baseline.violation) if baseline.violation else None,
    }
    report["mutations"] = {}
    for mutation in sorted(MUTATIONS):
        result = explore(ReferenceModel(mutations=frozenset({mutation})), max_version=2, max_states=max_states)
        report["mutations"][mutation] = str(result.violation) if result.violation else "UNDETECTED"
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if baseline.exhausted and baseline.violation is None else 1


if __name__ == "__main__":
    sys.exit(main())
