from __future__ import annotations

from typing import Any

from hypothesis import HealthCheck, settings, strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, precondition, rule

from agent4novel_server.errors import KnownError, StoreContractError
from agent4novel_server.store import SqliteStore
from formal.model_check import CONSUMES, ReferenceModel

REQ_UUID = "11111111-1111-4111-8111-111111111111"


def _bootstrap_prose_pending(store: SqliteStore, work_id: str) -> None:
    store.append_artifact(work_id, "caption", {"inputStage": "脑洞", "summary": "提炼", "elements": [{"kind": "冲突", "content": "矛盾"}], "gaps": []}, human_status="approved")
    pack = {"directionId": f"{work_id}-dir-1", "title": "方向A", "hook": "钩子", "tags": [], "synopsis": "概要", "characters": [], "setting": [], "payoffs": [], "outline": []}
    store.append_artifact(work_id, "creative", {"directions": [pack, {**pack, "directionId": f"{work_id}-dir-2", "title": "方向B"}]})
    store.append_artifact(work_id, "creative", {"directions": [pack]}, human_status="approved")
    outline = store.append_artifact(
        work_id,
        "outline",
        {
            "arcs": [
                {
                    "arcId": f"arc-{i}",
                    "title": f"弧{i}",
                    "conflict": "冲突",
                    "development": "发展",
                    "resolution": "收束",
                    "segments": [{"segmentId": f"seg-{i}-{j}", "title": "点", "summary": "概要", "outcome": "落点"} for j in (1, 2)],
                }
                for i in (1, 2, 3)
            ]
        },
    )
    store.set_status(work_id, "outline", "approved", preconditions=[{"kind": "outline", "head": {"artifactId": outline["id"], "version": 1, "humanStatus": "pending"}}])
    setting = store.append_artifact(
        work_id,
        "setting",
        {
            "overview": "概要",
            "world": [{"itemId": "w1", "title": "世界", "content": "规则"}],
            "characters": [{"itemId": "p1", "title": "主角", "content": "成长"}],
            "factions": [],
            "relationships": [],
            "extensions": [],
        },
    )
    store.finalize_artifact(work_id=work_id, kind="setting", expected_artifact_id=setting["id"], expected_head_version=1, content=setting["content"])
    beat = store.append_artifact(work_id, "beat", {"title": "章纲", "goal": "目标", "writingPlan": [{"itemId": "b1", "title": "安排", "content": "内容"}], "ending": "落点"}, chapter=1)
    store.finalize_artifact(work_id=work_id, kind="beat", chapter=1, expected_artifact_id=beat["id"], expected_head_version=1, content=beat["content"])
    store.append_artifact(work_id, "prose", {"text": "初稿正文"}, chapter=1)


@settings(max_examples=35, stateful_step_count=20, suppress_health_check=[HealthCheck.too_slow], deadline=None)
class StoreDifferentialMachine(RuleBasedStateMachine):
    def __init__(self) -> None:
        super().__init__()
        self.store = SqliteStore(":memory:")
        self.model = ReferenceModel(boundary="store")
        self.work_id = self.store.create_work({"seed": "属性测试作品"})["id"]
        _bootstrap_prose_pending(self.store, self.work_id)
        self.state = dict(self.model.frontier_states())["prose-pending"]
        self.captured: list[tuple[str, str, int, str]] | None = None
        initial_setting = self._head("setting")
        assert initial_setting is not None
        self._initial_setting_id = initial_setting["id"]

    def teardown(self) -> None:
        self.store.close()

    def _head(self, kind: str) -> dict[str, Any] | None:
        work = self.store.get_work(self.work_id)
        assert work is not None
        return next((a for a in work["artifacts"] if a["kind"] == kind), None)

    def _heads(self) -> dict[str, list[object]]:
        work = self.store.get_work(self.work_id)
        assert work is not None
        return {art["kind"]: [art["version"], art["humanStatus"]] for art in work["artifacts"]}

    def _apply_both(self, command: tuple, run_store: Any) -> None:
        expected_state, expected_outcome = self.model.step(self.state, command)
        try:
            run_store()
            actual_outcome = "ok"
        except KnownError as err:
            actual_outcome = err.code
        except StoreContractError as err:
            actual_outcome = "store-corrupted" if err.code == "invalid-stored-data" else "invalid-content"

        assert actual_outcome == expected_outcome, f"{command}: {actual_outcome} != {expected_outcome}"
        self.state = expected_state
        assert self._heads() == {kind: [head[1], head[2]] for kind, head in self.state.heads}

    def _preconditions_for(self, refs: list[tuple[str, str, int, str]]) -> list[dict[str, Any]]:
        return [
            {
                "kind": kind,
                **({"chapter": 1} if kind in ("beat", "prose") else {}),
                "head": {"artifactId": artifact_id, "version": version, "humanStatus": status},
            }
            for kind, artifact_id, version, status in refs
        ]

    @rule(kind=st.sampled_from(["setting", "beat", "prose"]), req_id=st.sampled_from(["*", "wrong-id"]), version=st.integers(min_value=1, max_value=3), non_empty=st.booleans())
    def finalize(self, kind: str, req_id: str, version: int, non_empty: bool) -> None:
        def run() -> None:
            target = self._head(kind)
            real_id = target["id"] if target else "missing"
            if kind != "setting" and req_id != "*":
                real_id = req_id
            content = dict(target["content"]) if target else {}
            if kind == "prose":
                content = {"text": "定稿正文" if non_empty else "  "}
            self.store.finalize_artifact(
                work_id=self.work_id, kind=kind, chapter=1 if kind in ("beat", "prose") else None,
                expected_artifact_id=real_id, expected_head_version=version, content=content,
            )

        self._apply_both(("finalize", kind, req_id, version, non_empty), run)

    @rule(req_id=st.sampled_from(["*", "wrong-id"]), version=st.integers(min_value=1, max_value=3), expected_status=st.sampled_from(["pending", "approved"]), non_empty=st.booleans())
    def save_prose(self, req_id: str, version: int, expected_status: str, non_empty: bool) -> None:
        def run() -> None:
            target = self._head("prose")
            self.store.save_artifact(
                work_id=self.work_id, kind="prose", chapter=1,
                expected_artifact_id=(target["id"] if target else "missing") if req_id == "*" else req_id,
                expected_head_version=version, expected_human_status=expected_status,
                content={"text": "编辑正文" if non_empty else ""},
            )

        self._apply_both(("save_prose", req_id, version, expected_status, non_empty), run)

    @rule(kind=st.sampled_from(["setting", "beat", "prose"]))
    def generic_approve(self, kind: str) -> None:
        self._apply_both(("generic_set_status", kind, "approved"), lambda: self.store.set_status(self.work_id, kind, "approved", chapter=1 if kind in ("beat", "prose") else None))

    @rule()
    def begin_generate_prose(self) -> None:
        def run() -> None:
            if self.captured is not None:
                raise KnownError("advance-in-progress", "locked", retryable=True)
            prose_head = self._head("prose")
            if prose_head is not None and prose_head["humanStatus"] == "approved":
                raise KnownError("prose-gate-not-ready", "not ready")
            refs = []
            for kind in CONSUMES["prose"]:
                head = self._head(kind)
                if head is None or head["humanStatus"] != "approved":
                    raise KnownError("prose-gate-not-ready", "not ready")
                refs.append((kind, head["id"], head["version"], head["humanStatus"]))
            if prose_head is not None:
                refs.append(("prose", prose_head["id"], prose_head["version"], prose_head["humanStatus"]))
            self.captured = refs

        self._apply_both(("begin_generate", "prose"), run)

    @rule()
    def commit_generate_prose(self) -> None:
        def run() -> None:
            if self.captured is None:
                raise KnownError("no-generation-in-progress", "none", retryable=False)
            captured, self.captured = self.captured, None
            self.store.append_artifact(
                self.work_id, "prose", {"text": "模型重写正文"}, chapter=1, human_status="pending",
                preconditions=self._preconditions_for(captured),
            )

        self._apply_both(("commit_generate", "prose"), run)

    @rule()
    def abort_generate(self) -> None:
        def run() -> None:
            if self.captured is None:
                raise KnownError("no-generation-in-progress", "none", retryable=False)
            self.captured = None

        self._apply_both(("abort_generate",), run)

    @precondition(lambda self: self.captured is None)
    @rule(text=st.sampled_from(["新设定：雨夜旧桥", "冲突设定文本"]), base_version=st.sampled_from(["*", 1, 2, 3]))
    def propose_extension(self, text: str, base_version: Any) -> None:
        def run() -> None:
            setting = self._head("setting")
            if base_version == "*":
                ref = {"artifactId": setting["id"] if setting else "missing", "version": setting["version"] if setting else 1}
            elif base_version == 1:
                ref = {"artifactId": self._initial_setting_id, "version": 1}
            else:
                ref = {"artifactId": setting["id"] if setting else "missing", "version": base_version}
            self.store.propose_setting_extension(self.work_id, {
                "requestId": REQ_UUID,
                "expectedBase": ref,
                "extension": {"title": "补充设定", "items": [{"title": "旧桥规则", "content": text}]},
            })

        self._apply_both(("propose_extension", "req-1", text, base_version), run)

    @precondition(lambda self: self.captured is None)
    @rule()
    def approve_extension(self) -> None:
        def run() -> None:
            record = self.store._extension_record(self.work_id, REQ_UUID)
            if record is None:
                raise KnownError("setting-extension-not-found", "missing")
            self.store.approve_setting_extension(self.work_id, {"requestId": REQ_UUID, "expectedBase": record["expectedBase"]})

        self._apply_both(("approve_extension", "req-1"), run)

    @precondition(lambda self: self.captured is None)
    @rule()
    def cancel_extension(self) -> None:
        def run() -> None:
            record = self.store._extension_record(self.work_id, REQ_UUID)
            if record is None:
                raise KnownError("setting-extension-not-found", "missing")
            self.store.cancel_setting_extension(self.work_id, {"requestId": REQ_UUID, "expectedBase": record["expectedBase"]})

        self._apply_both(("cancel_extension", "req-1"), run)

    @invariant()
    def versions_are_monotonic_and_history_immutable(self) -> None:
        work = self.store.get_work(self.work_id)
        assert work is not None
        for art in work["artifacts"]:
            stored = self.store.get_artifact_version(self.work_id, art["kind"], art.get("chapter"), art["id"], art["version"])
            assert stored == art


TestStoreDifferential = StoreDifferentialMachine.TestCase


def test_concurrent_finalize_during_prose_generation_returns_version_conflict() -> None:
    machine = StoreDifferentialMachine()
    try:
        machine.begin_generate_prose()
        machine.finalize(kind="prose", req_id="*", version=1, non_empty=True)
        expected_state, expected_outcome = machine.model.step(machine.state, ("commit_generate", "prose"))
        assert expected_outcome == "version-conflict"
        assert expected_state.lock is None
        machine.commit_generate_prose()
        assert machine.captured is None
    finally:
        machine.teardown()


def test_failed_generation_commit_releases_lock_and_allows_abort() -> None:
    machine = StoreDifferentialMachine()
    try:
        machine.begin_generate_prose()
        machine.save_prose(req_id="*", version=1, expected_status="pending", non_empty=False)
        machine.commit_generate_prose()
        assert machine.captured is None
        machine.abort_generate()
        machine.begin_generate_prose()
        machine.commit_generate_prose()
    finally:
        machine.teardown()
