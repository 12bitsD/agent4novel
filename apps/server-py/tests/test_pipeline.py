from __future__ import annotations

import asyncio

import pytest

from agent4novel_server.errors import KnownError
from agent4novel_server.llm import ModelRuntime
from agent4novel_server.pipeline import Pipeline, production_definition, work_view
from agent4novel_server.steps import fake_steps
from agent4novel_server.store import SqliteStore


def make_pipeline(store: SqliteStore) -> Pipeline:
    return Pipeline(store=store, steps=fake_steps(), definition=production_definition(), repeat_chapters=True)


def head(view: dict, kind: str, chapter: int | None = None) -> dict:
    return next(a for a in view["artifacts"] if a["kind"] == kind and a.get("chapter") == chapter)


@pytest.mark.asyncio
async def test_full_demo_pipeline_two_chapters_and_read_model() -> None:
    store = SqliteStore(":memory:")
    pipeline = make_pipeline(store)
    work = store.create_work({"seed": "雨夜旧桥发现线索"})
    wid = work["id"]

    out = await pipeline.advance(wid)
    assert out["kind"] == "advanced" and out["stepId"] == "creative"
    view = work_view(store, pipeline, wid)
    assert view["workflowState"] == "awaiting-selection"
    assert view["allowedActions"] == ["save-draft", "select", "generate"]

    creative = head(view, "creative")
    pipeline.select_creative(wid, creative["content"]["directions"][0]["directionId"], creative["version"])
    out = await pipeline.advance(wid)
    assert out["stepId"] == "outline"
    outline = head(work_view(store, pipeline, wid), "outline")
    pipeline.approve_outline(wid, outline["id"], outline["version"])

    out = await pipeline.advance(wid)
    assert out["stepId"] == "setting"
    setting = head(work_view(store, pipeline, wid), "setting")
    pipeline.approve_setting(wid, setting["version"], setting["content"])

    out = await pipeline.advance(wid)
    assert out["stepId"] == "beat"
    beat = head(work_view(store, pipeline, wid), "beat", 1)
    regen = await pipeline.regenerate_beat(wid, {"chapter": 1, "expectedArtifactId": beat["id"], "expectedHeadVersion": 1, "content": beat["content"], "instructions": "加快节奏"})
    assert regen["artifact"]["version"] == 2
    selected = await pipeline.select_beat_variant(wid, {
        "chapter": 1, "expectedArtifactId": regen["artifact"]["id"], "expectedHeadVersion": 2,
        "originalArtifactId": beat["id"], "originalVersion": 1, "originalContent": beat["content"], "choice": "original",
    })
    assert selected["artifact"]["version"] == 3 and selected["selection"]["writeOutcome"] == "committed"
    await pipeline.approve_beat(wid, 1, selected["artifact"]["id"], 3, selected["artifact"]["content"])

    out = await pipeline.advance(wid)
    assert out["stepId"] == "prose"
    prose = head(work_view(store, pipeline, wid), "prose", 1)
    saved = await pipeline.save_prose(wid, {"chapter": 1, "expectedArtifactId": prose["id"], "expectedHeadVersion": 1, "expectedHumanStatus": "pending", "content": {"text": "第一章草稿"}})
    approved = await pipeline.approve_prose(wid, 1, saved["artifact"]["id"], 2, {"text": "第一章定稿正文"})
    assert approved["artifact"]["humanStatus"] == "approved"
    view = work_view(store, pipeline, wid)
    assert view["workflowState"] == "prose-approved"
    assert "start-next-chapter" in view["chapters"][0]["allowedActions"]

    out = await pipeline.start_chapter(wid, {"chapter": 2, "expectedPreviousProseId": approved["artifact"]["id"], "expectedPreviousProseVersion": 2})
    assert out["stepId"] == "beat"
    view = work_view(store, pipeline, wid)
    assert view["currentChapter"] == 2 and view["workflowState"] == "awaiting-beat-review"


@pytest.mark.asyncio
async def test_creative_regeneration_and_two_phase_chapter_regeneration() -> None:
    store = SqliteStore(":memory:")
    pipeline = make_pipeline(store)
    wid = store.create_work({"seed": "再生测试"})["id"]
    await pipeline.advance(wid)
    creative = head(work_view(store, pipeline, wid), "creative")
    regenerated = await pipeline.regenerate_creative(wid, {"expectedArtifactId": creative["id"], "expectedHeadVersion": 1, "instructions": "换个方向"})
    assert regenerated["version"] == 2 and regenerated["humanStatus"] == "pending"

    pipeline.select_creative(wid, regenerated["content"]["directions"][0]["directionId"], 2)
    await pipeline.advance(wid)
    outline = head(work_view(store, pipeline, wid), "outline")
    pipeline.approve_outline(wid, outline["id"], 1)
    await pipeline.advance(wid)
    setting = head(work_view(store, pipeline, wid), "setting")
    pipeline.approve_setting(wid, 1, setting["content"])
    await pipeline.advance(wid)
    beat = head(work_view(store, pipeline, wid), "beat", 1)
    await pipeline.approve_beat(wid, 1, beat["id"], 1, beat["content"])
    await pipeline.advance(wid)
    prose = head(work_view(store, pipeline, wid), "prose", 1)
    await pipeline.approve_prose(wid, 1, prose["id"], 1, prose["content"])

    binding = {
        "mode": "chapter-regeneration",
        "expectedBeat": {"artifactId": beat["id"], "version": 1},
        "expectedProse": {"artifactId": prose["id"], "version": 1},
    }
    replanned = await pipeline.regenerate_beat(wid, {
        "chapter": 1, "expectedArtifactId": beat["id"], "expectedHeadVersion": 1, "content": beat["content"],
        "instructions": "重排第一章", "regeneration": binding,
    })
    new_beat = replanned["artifact"]
    assert new_beat["version"] == 2 and new_beat["humanStatus"] == "pending"
    await pipeline.approve_beat(wid, 1, new_beat["id"], 2, new_beat["content"])
    view = work_view(store, pipeline, wid)
    assert "regenerate-chapter-prose" in view["chapters"][0]["allowedActions"]

    rewritten = await pipeline.regenerate_prose(wid, {
        "chapter": 1, "expectedArtifactId": prose["id"], "expectedHeadVersion": 1, "content": prose["content"],
        "instructions": "按新章纲重写",
        "regeneration": {**binding, "expectedBeat": {"artifactId": new_beat["id"], "version": new_beat["version"]}},
    })
    assert rewritten["artifact"]["version"] == 2 and rewritten["artifact"]["humanStatus"] == "pending"
    await pipeline.approve_prose(wid, 1, rewritten["artifact"]["id"], 2, rewritten["artifact"]["content"])
    final_view = work_view(store, pipeline, wid)
    assert final_view["workflowState"] == "prose-approved"
    assert final_view["chapters"][0]["needsContinuityReview"] is False


@pytest.mark.asyncio
async def test_advance_lock_conflict_and_release() -> None:
    store = SqliteStore(":memory:")
    pipeline = make_pipeline(store)
    wid = store.create_work({"seed": "锁测试"})["id"]
    entered = asyncio.Event()
    release = asyncio.Event()

    async def slow_caption(step_input, config):
        entered.set()
        await release.wait()
        return {"content": {"inputStage": "脑洞", "summary": "提炼", "elements": [{"kind": "冲突", "content": "矛盾"}], "gaps": []}}

    steps = fake_steps()
    steps["caption"] = slow_caption
    slow_pipeline = Pipeline(store=store, steps=steps, definition=production_definition(), repeat_chapters=True)
    task = asyncio.create_task(slow_pipeline.advance(wid))
    await entered.wait()
    with pytest.raises(KnownError) as exc:
        await slow_pipeline.advance(wid)
    assert exc.value.code == "advance-in-progress" and exc.value.retryable is True
    release.set()
    out = await task
    assert out["kind"] == "advanced"
    again = await slow_pipeline.advance(wid)
    assert again["kind"] == "awaiting-approval"


@pytest.mark.asyncio
async def test_failed_step_projects_failed_state_and_recovers() -> None:
    store = SqliteStore(":memory:")
    calls = 0

    async def flaky_caption(step_input, config):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise KnownError("llm-timeout", "timeout", retryable=True, attempt_id="attempt-1")
        return await fake_steps()["caption"](step_input, config)

    steps = fake_steps()
    steps["caption"] = flaky_caption
    pipeline = Pipeline(store=store, steps=steps, definition=production_definition(), repeat_chapters=True)
    wid = store.create_work({"seed": "失败恢复"})["id"]
    failed = await pipeline.advance(wid)
    assert failed["kind"] == "failed" and failed["code"] == "llm-timeout" and failed["attemptId"] == "attempt-1"
    view = work_view(store, pipeline, wid)
    assert view["workflowState"] == "failed" and view["allowedActions"] == ["generate"]
    recovered = await pipeline.advance(wid)
    assert recovered["kind"] == "advanced"
    assert work_view(store, pipeline, wid)["workflowState"] == "awaiting-selection"
