from __future__ import annotations

from hypothesis import HealthCheck, settings, strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, rule

from agent4novel_server.errors import KnownError, StoreContractError
from agent4novel_server.store import SqliteStore
from formal.model_check import ReferenceModel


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


@settings(max_examples=30, stateful_step_count=15, suppress_health_check=[HealthCheck.too_slow], deadline=None)
class StoreDifferentialMachine(RuleBasedStateMachine):
    def __init__(self) -> None:
        super().__init__()
        self.store = SqliteStore(":memory:")
        self.model = ReferenceModel(boundary="store")
        self.work_id = self.store.create_work({"seed": "属性测试作品"})["id"]
        _bootstrap_prose_pending(self.store, self.work_id)
        self.state = dict(self.model.frontier_states())["prose-pending"]

    def teardown(self) -> None:
        self.store.close()

    def _heads(self) -> dict[str, list[object]]:
        work = self.store.get_work(self.work_id)
        assert work is not None
        return {art["kind"]: [art["version"], art["humanStatus"]] for art in work["artifacts"]}

    def _apply_both(self, command: tuple) -> None:
        expected_state, expected_outcome = self.model.step(self.state, command)
        op = command[0]
        actual_outcome = "ok"
        try:
            if op == "finalize":
                _, kind, _req_id, version, non_empty = command
                target = next((a for a in self.store.get_work(self.work_id)["artifacts"] if a["kind"] == kind), None)
                real_id = target["id"] if target else "missing"
                content = dict(target["content"]) if target else {}
                if kind == "prose":
                    content = {"text": "定稿正文" if non_empty else "  "}
                self.store.finalize_artifact(
                    work_id=self.work_id, kind=kind, chapter=1 if kind in ("beat", "prose") else None,
                    expected_artifact_id=real_id if _req_id == "*" else _req_id, expected_head_version=version, content=content,
                )
            elif op == "save_prose":
                _, _req_id, version, expected_status, non_empty = command
                target = next((a for a in self.store.get_work(self.work_id)["artifacts"] if a["kind"] == "prose"), None)
                self.store.save_artifact(
                    work_id=self.work_id, kind="prose", chapter=1,
                    expected_artifact_id=(target["id"] if target else "missing") if _req_id == "*" else _req_id,
                    expected_head_version=version, expected_human_status=expected_status,
                    content={"text": "编辑正文" if non_empty else ""},
                )
            elif op == "generic_set_status":
                self.store.set_status(self.work_id, command[1], "approved", chapter=1 if command[1] in ("beat", "prose") else None)
            else:
                raise AssertionError(f"unknown op {op}")
        except KnownError as err:
            actual_outcome = err.code
        except StoreContractError:
            actual_outcome = "invalid-content"

        assert actual_outcome == expected_outcome, f"{command}: {actual_outcome} != {expected_outcome}"
        if actual_outcome == "ok":
            self.state = expected_state
        assert self._heads() == {kind: [head[1], head[2]] for kind, head in self.state.heads}

    @rule(kind=st.sampled_from(["setting", "beat", "prose"]), req_id=st.sampled_from(["*", "wrong-id"]), version=st.integers(min_value=1, max_value=3), non_empty=st.booleans())
    def finalize(self, kind: str, req_id: str, version: int, non_empty: bool) -> None:
        self._apply_both(("finalize", kind, req_id, version, non_empty))

    @rule(req_id=st.sampled_from(["*", "wrong-id"]), version=st.integers(min_value=1, max_value=3), expected_status=st.sampled_from(["pending", "approved"]), non_empty=st.booleans())
    def save_prose(self, req_id: str, version: int, expected_status: str, non_empty: bool) -> None:
        self._apply_both(("save_prose", req_id, version, expected_status, non_empty))

    @rule(kind=st.sampled_from(["setting", "beat", "prose"]))
    def generic_approve(self, kind: str) -> None:
        self._apply_both(("generic_set_status", kind, "approved"))

    @invariant()
    def versions_are_monotonic_and_history_immutable(self) -> None:
        work = self.store.get_work(self.work_id)
        assert work is not None
        for art in work["artifacts"]:
            stored = self.store.get_artifact_version(self.work_id, art["kind"], art.get("chapter"), art["id"], art["version"])
            assert stored == art


TestStoreDifferential = StoreDifferentialMachine.TestCase
