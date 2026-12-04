from __future__ import annotations

import concurrent.futures
import io
import json
import sqlite3
import uuid
from contextlib import redirect_stdout
from typing import Any

import httpx
import pytest
from hypothesis import HealthCheck, given, settings, strategies as st

from agent4novel_server.app import _format_issues
from agent4novel_server.author_config import _parse_skill, managed_agent_file_text
from agent4novel_server.contracts import _all_schemas, check_contract, fast_valid, has_lone_surrogate, utf16_length
from agent4novel_server.errors import ContractValidationError, KnownError
from agent4novel_server.llm import ModelRuntime
from agent4novel_server.pipeline import Pipeline
from agent4novel_server.sqlite_schema import ALL_SCHEMA_OBJECTS
from agent4novel_server.static_web import IMMUTABLE_ASSET, serve_static, validate_web_root
from agent4novel_server.steps import assign_beat_ids, assign_setting_ids, truncate_seed
from agent4novel_server.store import SqliteStore
from agent4novel_server.telemetry import diagnostics_for, reset_telemetry


@settings(max_examples=200, deadline=None)
@given(st.text(max_size=600))
def test_truncate_seed_utf16_prefix_budget_and_idempotence(seed: str) -> None:
    truncated = truncate_seed(seed)
    assert utf16_length(truncated) <= 100_000
    assert seed.startswith(truncated)
    assert truncate_seed(truncated) == truncated
    assert not has_lone_surrogate(truncated) or has_lone_surrogate(seed)
    if utf16_length(seed) <= 100_000:
        assert truncated == seed


@settings(max_examples=150, deadline=None)
@given(count=st.integers(min_value=0, max_value=350), secret=st.text(min_size=1, max_size=40))
def test_format_issues_caps_128_reports_exact_count_and_strips_messages(count: int, secret: str) -> None:
    raw = [{"path": ["field", i], "code": "custom", "message": f"{secret}-{i}"} for i in range(count)]
    formatted = _format_issues(raw)
    assert len(formatted["issues"]) == min(count, 128)
    assert formatted.get("issueCount") == (count if count > 128 else None)
    assert formatted.get("issuesTruncated") == (True if count > 128 else None)
    for issue in formatted["issues"]:
        assert issue["message"] == "invalid field"


non_blank = st.text(min_size=1, max_size=40).filter(lambda s: bool(s.strip())).map(lambda s: s.strip())


@settings(max_examples=100, deadline=None)
@given(
    initial=st.lists(st.fixed_dictionaries({"title": non_blank, "content": non_blank}), min_size=1, max_size=6),
    added=st.lists(st.fixed_dictionaries({"title": non_blank, "content": non_blank}), max_size=4),
)
def test_assign_beat_ids_preserves_baseline_and_injects_unique_ids(initial: list[dict[str, str]], added: list[dict[str, str]]) -> None:
    baseline = assign_beat_ids({"title": "章", "goal": "目标", "writingPlan": initial, "ending": "落点"})
    kept = [{"title": c["title"], "content": c["content"], "itemId": c["itemId"]} for c in baseline["writingPlan"]]
    assigned = assign_beat_ids({"title": "章", "goal": "目标", "writingPlan": [*added, *kept], "ending": "落点"}, baseline)
    ids = [c["itemId"] for c in assigned["writingPlan"]]
    assert len(set(ids)) == len(ids)
    assert ids[len(added):] == [c["itemId"] for c in kept]


@settings(max_examples=80, deadline=None)
@given(forged=st.text(min_size=1, max_size=30), duplicate=st.booleans())
def test_assign_beat_ids_rejects_forged_or_duplicate_identity(forged: str, duplicate: bool) -> None:
    baseline = assign_beat_ids({"title": "章", "goal": "目标", "writingPlan": [{"title": "A", "content": "甲"}, {"title": "B", "content": "乙"}], "ending": "落点"})
    first, second = baseline["writingPlan"]
    first_id = first["itemId"]
    second_id = first["itemId"] if duplicate else second["itemId"]
    if not duplicate:
        first_id = forged if forged not in (first["itemId"], second["itemId"]) else forged + "-forged"
    draft = {
        "title": "章", "goal": "目标", "ending": "落点",
        "writingPlan": [{"title": "A", "content": "甲", "itemId": first_id}, {"title": "B", "content": "乙", "itemId": second_id}],
    }
    with pytest.raises(ContractValidationError):
        assign_beat_ids(draft, baseline)


@settings(max_examples=80, deadline=None)
@given(titles=st.lists(non_blank, min_size=1, max_size=6))
def test_assign_setting_and_outline_ids_unique_and_idempotent(titles: list[str]) -> None:
    draft = {
        "overview": "总览",
        "world": [{"title": t, "content": "规则"} for t in titles],
        "characters": [{"title": "主角", "content": "成长"}],
        "factions": [],
        "relationships": [],
        "extensions": [{"title": t, "items": [{"title": "条目", "content": "内容"}]} for t in titles[:2]],
    }
    assigned = assign_setting_ids(draft)
    ids = [i["itemId"] for i in assigned["world"] + assigned["characters"]]
    ids += [e["sectionId"] for e in assigned["extensions"]] + [i["itemId"] for e in assigned["extensions"] for i in e["items"]]
    assert len(set(ids)) == len(ids)
    assert assign_setting_ids(assigned, assigned) == assigned

    outline = {
        "arcs": [
            {
                "arcId": f"arc-{i}" if i == 0 else None,
                "title": f"弧{i}", "conflict": "冲突", "development": "发展", "resolution": "收束",
                "segments": [{"segmentId": None, "title": "点", "summary": "概要", "outcome": "落点"} for _ in range(2)],
            }
            for i in range(3)
        ]
    }
    normalized = Pipeline.normalize_outline_ids("w1", outline)
    seg_ids = [s["segmentId"] for arc in normalized["arcs"] for s in arc["segments"]]
    assert normalized["arcs"][0]["arcId"] == "arc-0"
    assert len(set(seg_ids)) == len(seg_ids)


@settings(max_examples=100, deadline=None)
@given(text=st.text(min_size=1, max_size=300))
def test_managed_prompt_wrap_and_yaml_duplicate_key_rejection(text: str) -> None:
    wrapped = managed_agent_file_text("prompt", text)
    assert wrapped.startswith("---\nname: author-prompt\ndescription: Author writing guidance\n---\n")
    assert managed_agent_file_text("skill", text) == text
    dup = "---\nname: a\nname: b\ndescription: d\n---\nbody"
    alias = "---\nname: &x a\ndescription: *x\n---\nbody"
    for bad in (dup, alias):
        with pytest.raises(KnownError) as exc:
            _parse_skill(bad)
        assert exc.value.code == "config-invalid"


@pytest.mark.asyncio
@settings(max_examples=80, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(
    hash_part=st.from_regex(r"[A-Za-z0-9_-]{1,12}", fullmatch=True),
    long_enough=st.booleans(),
    suspicious=st.sampled_from([
        "/leak.txt", "/../secret.txt", "/%2e%2e/secret.txt", "/.env.local", "/api/health",
        "/a\\b", "/%2fetc%2fpasswd", "/assets/../leak.txt", "/assets/100%zz.txt",
    ]),
)
async def test_static_containment_and_fingerprint_cache_property(tmp_path, hash_part: str, long_enough: bool, suspicious: str) -> None:
    root = tmp_path / "web"
    (root / "assets").mkdir(parents=True, exist_ok=True)
    (root / "index.html").write_text("<div id='root'></div>")
    secret = tmp_path / "secret.txt"
    secret.write_text("OUTSIDE_SECRET")
    if not (root / "leak.txt").is_symlink():
        (root / "leak.txt").symlink_to(secret)
    fingerprint = hash_part.ljust(8, "a") if long_enough else hash_part[:7]
    asset = f"/assets/app-{fingerprint}.js"
    (root / asset.lstrip("/")).write_text("console.log(1)")
    web_root = validate_web_root(str(root))
    assert bool(IMMUTABLE_ASSET.search(asset)) is long_enough

    class _FakeRequest:
        def __init__(self, raw: str) -> None:
            self.method = "GET"
            self.scope = {"raw_path": raw.encode()}
            self.headers: dict[str, str] = {}

    res = await serve_static(_FakeRequest(asset), web_root)  # type: ignore[arg-type]
    assert res is not None and res.status_code == 200
    assert res.headers.get("cache-control") == ("public, max-age=31536000, immutable" if long_enough else None)

    bad_res = await serve_static(_FakeRequest(suspicious), web_root)  # type: ignore[arg-type]
    assert bad_res is None


@pytest.mark.asyncio
@settings(max_examples=40, deadline=None)
@given(secret=st.from_regex(r"[A-Za-z0-9]{8,32}", fullmatch=True), guidance=st.from_regex(r"[A-Za-z0-9]{6,48}", fullmatch=True))
async def test_telemetry_and_logs_never_leak_key_or_prompt(secret: str, guidance: str) -> None:
    reset_telemetry()

    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"] == f"Bearer {secret}"
        return httpx.Response(401, json={"error": {"code": "invalid_api_key", "message": secret}})

    runtime = ModelRuntime(
        {"KIMI_API_KEY": secret, "A4N_MODEL": "kimi:m", "KIMI_BASE_URL": "http://127.0.0.1:9999"},
        transport=httpx.MockTransport(handler),
    )
    buf = io.StringIO()
    with redirect_stdout(buf), pytest.raises(KnownError):
        await runtime.call_llm(
            schema_name="proseContentSchema", system=guidance, prompt=guidance, config={}, work_id="w1", step_id="prose", attempt_id="a1",
        )
    diag = json.dumps(diagnostics_for("w1"), ensure_ascii=False)
    logs = buf.getvalue()
    assert secret not in diag and secret not in logs
    assert guidance not in diag and guidance not in logs
    await runtime.aclose()


@settings(max_examples=12, deadline=None)
@given(workers=st.integers(min_value=2, max_value=8))
def test_concurrent_sqlite_initialization_property(workers: int) -> None:
    import tempfile

    with tempfile.TemporaryDirectory() as folder:
        db_path = f"{folder}/concurrent.sqlite"

        def open_one(_i: int) -> int:
            store = SqliteStore(db_path)
            try:
                return int(store.conn.execute("PRAGMA user_version").fetchone()[0])
            finally:
                store.close()

        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
            versions = list(pool.map(open_one, range(workers)))
        assert versions == [5] * workers
        conn = sqlite3.connect(db_path)
        rows = conn.execute("SELECT type, name, sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY type, name").fetchall()
        expected = sorted((t, n, " ".join(sql.split())) for t, n, sql in ALL_SCHEMA_OBJECTS)
        assert sorted((r[0], r[1], " ".join(r[2].split())) for r in rows) == expected
        conn.close()


def _sample_valid(schema_name: str) -> dict[str, Any]:
    rid = str(uuid.uuid4())
    samples: dict[str, Any] = {
        "captionContentSchema": {"inputStage": "脑洞", "summary": "提炼", "elements": [{"kind": "冲突", "content": "矛盾"}], "gaps": []},
        "creativePackSchema": {"directionId": "d1", "title": "方向", "hook": "钩子", "tags": ["a"], "synopsis": "概要", "characters": [], "setting": [], "payoffs": [], "outline": []},
        "outlineContentSchema": {"arcs": [{"arcId": f"a{i}", "title": "弧", "conflict": "冲突", "development": "发展", "resolution": "收束", "segments": [{"segmentId": f"s{i}{j}", "title": "点", "summary": "概要", "outcome": "落点"} for j in range(2)]} for i in range(3)]},
        "settingContentSchema": {"overview": "总览", "world": [{"itemId": "w1", "title": "世界", "content": "规则"}], "characters": [{"itemId": "c1", "title": "主角", "content": "成长"}], "factions": [], "relationships": [], "extensions": []},
        "beatContentSchema": {"title": "章", "goal": "目标", "writingPlan": [{"itemId": "b1", "title": "卡", "content": "安排"}], "ending": "落点"},
        "beatEditDraftSchema": {"title": "", "goal": "", "writingPlan": [], "ending": ""},
        "proseContentSchema": {"text": "正文"},
        "proseEditDraftSchema": {"text": ""},
        "agentFileSchema": {"id": rid, "workId": "w1", "kind": "prompt", "name": "author-prompt", "description": "d", "sha256": "a" * 64, "byteLength": 10, "createdAt": "2026-12-04T05:00:00Z"},
        "badExampleRequestSchema": {"requestId": rid, "chapter": 1, "sourceArtifactId": "a", "sourceVersion": 1, "sourceHash": "b" * 64, "start": 0, "end": 2, "text": "😀", "note": ""},
        "creativeRegenerateRequestSchema": {"expectedArtifactId": None, "expectedHeadVersion": None, "instructions": ""},
        "approveRequestSchema": {"kind": "caption"},
        "artifactInputSchema": {"kind": "prose", "chapter": 1, "artifactId": "p1", "version": 1},
    }
    return samples[schema_name]


def _mutations(value: Any) -> list[Any]:
    out = [None, 1, True, "x", [], {}]
    if isinstance(value, dict):
        for k, v in value.items():
            out.append({**value, k: None})
            out.append({**value, k: "😀" * 300})
            out.append({kk: vv for kk, vv in value.items() if kk != k})
            if isinstance(v, dict):
                for m in _mutations(v)[:6]:
                    out.append({**value, k: m})
            elif isinstance(v, list) and v:
                out.append({**value, k: [*v, v[0]]})
                out.append({**value, k: []})
        out.append({**value, "unexpectedKey": 1})
    return out


@pytest.mark.parametrize(
    "schema_name",
    [
        "captionContentSchema", "creativePackSchema", "outlineContentSchema", "settingContentSchema",
        "beatContentSchema", "beatEditDraftSchema", "proseContentSchema", "proseEditDraftSchema",
        "agentFileSchema", "badExampleRequestSchema", "creativeRegenerateRequestSchema", "approveRequestSchema", "artifactInputSchema",
    ],
)
def test_fast_valid_and_check_contract_equivalent_across_valid_and_mutations(schema_name: str) -> None:
    valid = _sample_valid(schema_name)
    assert fast_valid(schema_name, valid) is True
    assert check_contract(schema_name, valid) == []
    for candidate in _mutations(valid):
        assert fast_valid(schema_name, candidate) == (check_contract(schema_name, candidate) == []), (schema_name, candidate)


def test_every_exported_schema_compiles_and_agrees_on_empty_and_wrong_types() -> None:
    for name in _all_schemas():
        for value in (None, {}, [], "", 0, False):
            assert fast_valid(name, value) == (check_contract(name, value) == []), (name, value)
