from __future__ import annotations

import uuid
from typing import Any

import httpx
import pytest

from agent4novel_server.app import create_app
from agent4novel_server.contracts import check_contract, fast_valid, parse_contract
from agent4novel_server.errors import ContractValidationError


def _pack(**overrides: Any) -> dict[str, Any]:
    pack = {
        "directionId": "d1",
        "title": "方向",
        "hook": "钩子",
        "tags": ["a"],
        "synopsis": "概要",
        "characters": [],
        "setting": [],
        "payoffs": [],
        "outline": [],
    }
    pack.update(overrides)
    return pack


def _setting() -> dict[str, Any]:
    return {
        "overview": "总览",
        "world": [{"itemId": "w1", "title": "世界", "content": "规则"}],
        "characters": [{"itemId": "c1", "title": "主角", "content": "成长"}],
        "factions": [],
        "relationships": [],
        "extensions": [],
    }


def _agent_file(**overrides: Any) -> dict[str, Any]:
    file = {
        "id": str(uuid.uuid4()),
        "workId": "w1",
        "kind": "prompt",
        "name": "author-prompt",
        "description": "guidance",
        "sha256": "a" * 64,
        "byteLength": 16,
        "createdAt": "2026-12-04T05:00:00.123Z",
    }
    file.update(overrides)
    return file


def test_payoffs_uses_tightest_zod_max_matching_ts() -> None:
    # Zod v3 evaluates every check in [trim, min:1, max:100, max:120], so 100 wins in TS too.
    assert check_contract("creativePackSchema", _pack(payoffs=["a" * 100])) == []
    assert check_contract("creativePackSchema", _pack(payoffs=["a" * 101])) != []
    assert fast_valid("creativePackSchema", _pack(payoffs=["a" * 100])) is True


def test_zod_trim_before_and_after_semantics() -> None:
    assert check_contract("creativePackSchema", _pack(title="   ")) != []
    parsed = parse_contract("creativePackSchema", _pack(title="  " + "a" * 99 + "  "))
    assert parsed["title"] == "a" * 99
    assert parse_contract("creativePackSchema", _pack(title="  " + "a" * 100 + "  "))["title"] == "a" * 100
    assert check_contract("creativePackSchema", _pack(title="  " + "a" * 101)) != []

    draft = {"title": "  新节  ", "items": [{"title": "  条目 ", "content": " 内容 "}]}
    parsed_ext = parse_contract("settingExtensionDraftSchema", draft)
    assert parsed_ext == {"title": "新节", "items": [{"title": "条目", "content": "内容"}]}
    assert check_contract("settingExtensionDraftSchema", {"title": "   ", "items": [{"title": "t", "content": "c"}]}) != []
    assert check_contract("settingExtensionDraftSchema", {"title": "t", "items": [{"title": "t", "content": "  "}]}) != []
    assert check_contract("settingExtensionDraftSchema", {"title": " " + "a" * 256 + " ", "items": [{"title": "t", "content": "c"}]}) != []

    setting = _setting()
    setting["world"][0]["title"] = "  世界  "
    parsed_setting = parse_contract("settingContentSchema", setting)
    assert parsed_setting["world"][0]["title"] == "世界"
    assert parsed_setting["world"][0]["content"] == "规则"
    setting_blank = _setting()
    setting_blank["world"][0]["title"] = "   "
    assert check_contract("settingContentSchema", setting_blank) != []

    beat = {"title": "  第一章  ", "goal": " 目标 ", "writingPlan": [{"itemId": "b1", "title": " 卡 ", "content": " 安排 "}], "ending": "结尾"}
    parsed_beat = parse_contract("beatContentSchema", beat)
    assert parsed_beat["title"] == "第一章"
    assert parsed_beat["goal"] == " 目标 "
    assert parsed_beat["writingPlan"][0]["title"] == "卡"
    assert check_contract("beatContentSchema", {**beat, "title": "   "}) != []


def test_utf16_emoji_length_never_passes_check_contract_into_store() -> None:
    emoji_title = "😀" * 51
    assert fast_valid("creativePackSchema", _pack(title=emoji_title)) is False
    assert check_contract("creativePackSchema", _pack(title=emoji_title)) != []
    with pytest.raises(ContractValidationError):
        parse_contract("creativeContentSchema", {"directions": [_pack(title=emoji_title)]})
    assert fast_valid("creativePackSchema", _pack(title="😀" * 50)) is True
    assert check_contract("creativePackSchema", _pack(title="😀" * 50)) == []


def test_anchored_regex_rejects_trailing_newline_and_invalid_dates() -> None:
    setting = _setting()
    setting["world"][0]["itemId"] = "abc\n"
    assert check_contract("settingContentSchema", setting) != []
    assert check_contract("agentFileSchema", _agent_file(createdAt="not-a-date")) != []
    assert check_contract("agentFileSchema", _agent_file(createdAt="2026-02-30T00:00:00Z")) != []
    assert check_contract("agentFileSchema", _agent_file(createdAt="2026-12-04T05:00:00.123Z")) == []


def test_bad_example_lone_surrogate_is_rejected_without_500() -> None:
    req = {
        "requestId": str(uuid.uuid4()),
        "chapter": 1,
        "sourceArtifactId": "a1",
        "sourceVersion": 1,
        "sourceHash": "b" * 64,
        "start": 0,
        "end": 1,
        "text": "\ud800",
        "note": "",
    }
    assert check_contract("badExampleRequestSchema", req) != []
    assert check_contract("badExampleRequestSchema", {**req, "text": "😀", "end": 2}) == []


def test_cross_field_super_refines_restored() -> None:
    assert check_contract("artifactInputSchema", {"kind": "beat", "artifactId": "a", "version": 1}) != []
    assert check_contract("artifactInputSchema", {"kind": "setting", "chapter": 1, "artifactId": "a", "version": 1}) != []
    assert check_contract("artifactInputSchema", {"kind": "beat", "chapter": 1, "artifactId": "a", "version": 1}) == []
    assert check_contract("approveRequestSchema", {"kind": "caption", "chapter": 1}) != []
    assert check_contract("approveRequestSchema", {"kind": "beat"}) != []
    assert check_contract("creativeRegenerateRequestSchema", {"expectedArtifactId": "a", "expectedHeadVersion": None, "instructions": ""}) != []

    regen = {
        "chapter": 1,
        "expectedArtifactId": "b1",
        "expectedHeadVersion": 2,
        "content": {"title": "", "goal": "", "writingPlan": [], "ending": ""},
        "instructions": "",
        "regeneration": {
            "mode": "chapter-regeneration",
            "expectedBeat": {"artifactId": "other", "version": 2},
            "expectedProse": {"artifactId": "p1", "version": 1},
        },
    }
    issues = check_contract("beatRegenerateRequestSchema", regen)
    assert any(issue["path"] == ["regeneration"] for issue in issues)

    rid = str(uuid.uuid4())
    base = {"artifactId": "s1", "version": 1}
    record = {
        "workId": "w1",
        "requestId": rid,
        "expectedBase": base,
        "request": {
            "workId": "w1",
            "requestId": rid,
            "expectedBase": base,
            "extension": {"title": "扩展", "items": [{"title": "t", "content": "c"}]},
        },
        "extension": {"sectionId": "s-ext", "title": "扩展", "items": [{"itemId": "i-ext", "title": "t", "content": "c"}]},
        "status": "pending",
        "candidate": None,
        "createdAt": "2026-12-04T05:00:00Z",
        "updatedAt": "2026-12-04T05:00:00Z",
    }
    assert check_contract("settingExtensionProposalRecordSchema", record) == []
    assert check_contract("settingExtensionProposalRecordSchema", {**record, "candidate": base}) != []
    assert check_contract("settingExtensionProposalRecordSchema", {**record, "request": {**record["request"], "requestId": str(uuid.uuid4())}}) != []
    tampered_ext = {**record["extension"], "title": "篡改"}
    assert check_contract("settingExtensionProposalRecordSchema", {**record, "extension": tampered_ext}) != []


@pytest.mark.asyncio
async def test_route_error_priority_and_command_observation_parity(tmp_path) -> None:
    app = create_app(data_dir=str(tmp_path / "data"), env={})
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        hist = await client.get("/api/works/missing/artifacts/prose/abc/versions/1", params={"artifactId": "a"})
        assert hist.status_code == 400 and hist.json()["code"] == "invalid-input"
        long_id = await client.get("/api/works/missing/artifacts/prose/1/versions/1", params={"artifactId": "a" * 129})
        assert long_id.status_code == 400 and long_id.json()["code"] == "invalid-input"

        for method, path in (
            ("PUT", "/api/works/missing/artifacts/creative"),
            ("PUT", "/api/works/missing/artifacts/outline"),
            ("POST", "/api/works/missing/artifacts/creative/select"),
        ):
            res = await client.request(method, path, json={})
            assert res.status_code == 404 and res.json()["code"] == "work-not-found", (method, path, res.text)

        tel_missing = await client.get("/api/works/missing/telemetry?bogus=1")
        assert tel_missing.status_code == 404

        work = (await client.post("/api/works", json={"seed": "雨夜旧桥"})).json()
        base = f"/api/works/{work['id']}"
        tel_bad_uuid = await client.get(f"{base}/telemetry?requestId=not-a-uuid")
        assert tel_bad_uuid.status_code == 400 and tel_bad_uuid.json()["code"] == "invalid-input"
        tel_dup = await client.get(f"{base}/telemetry?attemptId=a&attemptId=b")
        assert tel_dup.status_code == 400 and tel_dup.json()["code"] == "invalid-input"

        regen_long = await client.post(f"{base}/artifacts/creative/regenerate", json={
            "expectedArtifactId": None, "expectedHeadVersion": None, "instructions": "x" * 4001,
        })
        assert regen_long.status_code == 400 and regen_long.json()["code"] == "invalid-input"
        regen_half = await client.post(f"{base}/artifacts/creative/regenerate", json={
            "expectedArtifactId": "a", "expectedHeadVersion": None, "instructions": "",
        })
        assert regen_half.status_code == 400 and regen_half.json()["code"] == "invalid-input"
        approve_mismatch = await client.post(f"{base}/approve", json={"kind": "caption", "chapter": 1})
        assert approve_mismatch.status_code == 400 and approve_mismatch.json()["code"] == "invalid-input"

        for path in (f"{base}/artifacts/beat/approve", f"{base}/artifacts/prose/save"):
            null_body = await client.post(path, content="null", headers={"content-type": "application/json"})
            assert null_body.status_code == 400 and null_body.json()["code"] == "invalid-input"
            huge_chapter = await client.post(path, json={"chapter": 2**53, "expectedArtifactId": "a", "expectedHeadVersion": 1})
            assert huge_chapter.status_code == 400 and huge_chapter.json()["code"] == "unsupported-chapter"

        # Drive demo pipeline to pending beat.
        await client.post(f"{base}/advance", json={})
        view = (await client.get(base)).json()
        creative = next(a for a in view["artifacts"] if a["kind"] == "creative")
        await client.post(f"{base}/artifacts/creative/select", json={"directionId": creative["content"]["directions"][0]["directionId"], "expectedHeadVersion": 1})
        await client.post(f"{base}/advance", json={})
        view = (await client.get(base)).json()
        outline = next(a for a in view["artifacts"] if a["kind"] == "outline")
        await client.post(f"{base}/artifacts/outline/approve", json={"expectedArtifactId": outline["id"], "expectedHeadVersion": 1})
        await client.post(f"{base}/advance", json={})
        view = (await client.get(base)).json()
        setting = next(a for a in view["artifacts"] if a["kind"] == "setting")
        await client.post(f"{base}/artifacts/setting/approve", json={"content": setting["content"], "expectedHeadVersion": 1})
        await client.post(f"{base}/advance", json={})
        view = (await client.get(base)).json()
        beat = next(a for a in view["artifacts"] if a["kind"] == "beat")

        incomplete_regen = await client.post(f"{base}/artifacts/beat/regenerate", json={
            "chapter": 1, "expectedArtifactId": beat["id"], "expectedHeadVersion": 1,
            "content": {"title": "", "goal": "", "writingPlan": [], "ending": ""}, "instructions": "重写全部",
        })
        assert incomplete_regen.status_code == 200, incomplete_regen.text
        beat2 = incomplete_regen.json()["artifact"]

        bad_approve = await client.post(f"{base}/artifacts/beat/approve", json={
            "chapter": 1, "expectedArtifactId": beat2["id"], "expectedHeadVersion": beat2["version"],
            "content": {**beat2["content"], "title": "   "},
        })
        assert bad_approve.status_code == 422 and bad_approve.json()["code"] == "invalid-content"
        cmd = bad_approve.json().get("command")
        assert cmd is not None and cmd["kind"] == "execution-result"
        assert cmd["writeOutcome"] == "not-committed" and cmd["failureStage"] == "input"
        assert isinstance(bad_approve.json().get("telemetry"), list)

        mismatch_regen = await client.post(f"{base}/artifacts/beat/regenerate", json={
            "chapter": 1, "expectedArtifactId": beat2["id"], "expectedHeadVersion": beat2["version"],
            "content": beat2["content"], "instructions": "",
            "regeneration": {
                "mode": "chapter-regeneration",
                "expectedBeat": {"artifactId": "other", "version": beat2["version"]},
                "expectedProse": {"artifactId": "p", "version": 1},
            },
        })
        assert mismatch_regen.status_code == 400 and mismatch_regen.json()["code"] == "invalid-input"
        assert mismatch_regen.json()["command"]["kind"] == "request-rejected"

        # Lock conflict inside observation boundary must include command receipt.
        app.state.pipeline._advancing.add(work["id"])
        try:
            locked = await client.post(f"{base}/artifacts/beat/regenerate", json={
                "chapter": 1, "expectedArtifactId": beat2["id"], "expectedHeadVersion": beat2["version"],
                "content": beat2["content"], "instructions": "",
            })
            assert locked.status_code == 409 and locked.json()["code"] == "advance-in-progress"
            assert locked.json()["command"]["writeOutcome"] == "not-committed"
            assert locked.json()["command"]["failureStage"] == "precondition"
        finally:
            app.state.pipeline._advancing.discard(work["id"])

        approved_beat = (await client.post(f"{base}/artifacts/beat/approve", json={
            "chapter": 1, "expectedArtifactId": beat2["id"], "expectedHeadVersion": beat2["version"], "content": beat2["content"],
        })).json()["artifact"]
        assert approved_beat["humanStatus"] == "approved"
        await client.post(f"{base}/advance", json={})
        view = (await client.get(base)).json()
        prose = next(a for a in view["artifacts"] if a["kind"] == "prose")

        empty_prose = await client.post(f"{base}/artifacts/prose/approve", json={
            "chapter": 1, "expectedArtifactId": prose["id"], "expectedHeadVersion": 1, "content": {"text": "   "},
        })
        assert empty_prose.status_code == 422
        assert empty_prose.json()["command"]["failureStage"] == "input"
        assert empty_prose.json()["command"]["writeOutcome"] == "not-committed"

        blank_approved_save = await client.post(f"{base}/artifacts/prose/save", json={
            "chapter": 1, "expectedArtifactId": prose["id"], "expectedHeadVersion": 1,
            "expectedHumanStatus": "approved", "content": {"text": "  \n "},
        })
        assert blank_approved_save.status_code == 422
        assert blank_approved_save.json()["command"]["failureStage"] == "input"

        # Corrupt stored setting row: commands reading it must fail 500, never 422.
        app.state.store.conn.execute("UPDATE artifacts SET content = '{\"broken\":1}' WHERE kind = 'setting'")
        corrupted = await client.post(f"{base}/artifacts/prose/save", json={
            "chapter": 1, "expectedArtifactId": prose["id"], "expectedHeadVersion": 1,
            "expectedHumanStatus": "pending", "content": {"text": "草稿"},
        })
        assert corrupted.status_code == 500 and corrupted.json()["code"] == "internal-error"
        assert corrupted.json()["command"]["writeOutcome"] == "not-committed"

        surrogate = await client.post(
            f"{base}/bad-examples",
            content=(
                '{"requestId":"' + str(uuid.uuid4()) + '","chapter":1,"sourceArtifactId":"a","sourceVersion":1,'
                '"sourceHash":"' + "b" * 64 + '","start":0,"end":1,"text":"\\ud800","note":""}'
            ),
            headers={"content-type": "application/json"},
        )
        assert surrogate.status_code == 400 and surrogate.json()["code"] == "bad-example-invalid"


@pytest.mark.asyncio
async def test_outbound_middleware_matches_all_parameterized_routes_and_fails_closed(tmp_path, monkeypatch) -> None:
    import re

    from agent4novel_server import app as app_module
    from agent4novel_server.app import _route_response_schemas

    app = create_app(data_dir=str(tmp_path / "data"), env={})
    table = _route_response_schemas()
    assert len(table) == 33
    matched = 0
    for route in app.routes:
        path = getattr(route, "path", "")
        if not path.startswith("/api/"):
            continue
        normalized = re.sub(r"\{[^}]+\}", "{}", path)
        for method in getattr(route, "methods", ()):
            assert (method, normalized) in table, f"unmatched route {method} {path}"
            matched += 1
    assert matched == 33

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        work = (await client.post("/api/works", json={"seed": "出口校验"})).json()
        wid = work["id"]
        monkeypatch.setattr(app_module, "work_view", lambda *_a, **_k: {"id": wid, "bogus": True})
        bad_view = await client.get(f"/api/works/{wid}")
        assert bad_view.status_code == 500 and bad_view.json()["code"] == "internal-error"

        def broken_error(*_a, **_k):
            raise KnownError("unexpected-unmapped-code", "x")

        from agent4novel_server.errors import KnownError

        monkeypatch.setattr(app.state.pipeline, "approve", broken_error)
        bad_err = await client.post(f"/api/works/{wid}/approve", json={"kind": "caption"})
        assert bad_err.status_code == 500 and bad_err.json()["code"] == "internal-error"


@pytest.mark.asyncio
async def test_missing_chapter_wrong_method_and_prose_artifact_semantics(tmp_path) -> None:
    app = create_app(data_dir=str(tmp_path / "data"), env={})
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        work = (await client.post("/api/works", json={"seed": "边界"})).json()
        base = f"/api/works/{work['id']}"
        for path in (f"{base}/artifacts/beat/approve", f"{base}/artifacts/prose/save"):
            missing_chapter = await client.post(path, json={"expectedArtifactId": "a", "expectedHeadVersion": 1})
            assert missing_chapter.status_code == 400 and missing_chapter.json()["code"] == "unsupported-chapter", missing_chapter.text

        wrong_method = await client.request("DELETE", base)
        assert wrong_method.status_code == 404 and wrong_method.json()["code"] == "not-found"
        assert "detail" not in wrong_method.json()

    blank_prose_artifact = {
        "id": "p1", "workId": "w1", "kind": "prose", "chapter": 1, "version": 1,
        "content": {"text": "   "}, "humanStatus": "approved", "createdAt": "2026-12-04T05:00:00Z",
    }
    assert check_contract("proseArtifactSchema", blank_prose_artifact) != []
    assert check_contract("proseArtifactSchema", {**blank_prose_artifact, "content": {"text": "正文"}}) == []
