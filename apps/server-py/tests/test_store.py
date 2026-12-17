from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import uuid

import pytest

from agent4novel_server.errors import KnownError, StoreContractError, UnsupportedDatabaseError
from agent4novel_server.store import SqliteStore


def make_caption() -> dict:
    return {"inputStage": "脑洞", "summary": "提炼", "elements": [{"kind": "冲突", "content": "矛盾"}], "gaps": []}


def make_creative(work_id: str) -> dict:
    return {
        "directions": [
            {
                "directionId": f"{work_id}-dir-{i}",
                "title": f"方向{i}",
                "hook": "钩子",
                "tags": [],
                "synopsis": "概要",
                "characters": [],
                "setting": [],
                "payoffs": [],
                "outline": [],
            }
            for i in (1, 2)
        ]
    }


def make_setting() -> dict:
    return {
        "overview": "世界观概要",
        "world": [{"itemId": "w1", "title": "世界", "content": "规则"}],
        "characters": [{"itemId": "p1", "title": "主角", "content": "成长"}],
        "factions": [],
        "relationships": [],
        "extensions": [],
    }


def test_create_work_and_single_query_list_summary(tmp_path) -> None:
    store = SqliteStore(str(tmp_path / "db.sqlite"))
    work = store.create_work({"seed": "雨夜旧桥发现线索，" * 10, "title": "  "})
    assert work["title"] == "雨夜旧桥发现线索，雨夜旧桥发现线索，雨夜"[0:20]
    assert work["config"] == {}
    store.append_artifact(work["id"], "caption", make_caption(), human_status="approved")
    store.append_artifact(work["id"], "prose", {"text": "第一章正文"}, chapter=1)
    assert store.list_works()[0]["chapterCount"] == 0
    assert store.list_works()[0]["seedPreview"].endswith("…")
    assert len(store.list_works()[0]["seedPreview"]) == 41


def test_append_finalize_and_late_pending_save_protection(tmp_path) -> None:
    store = SqliteStore(":memory:")
    work = store.create_work({"seed": "测试"})
    wid = work["id"]
    prose = store.append_artifact(wid, "prose", {"text": "初稿"}, chapter=1)
    approved = store.finalize_artifact(
        work_id=wid, kind="prose", chapter=1, expected_artifact_id=prose["id"], expected_head_version=1, content={"text": "定稿"}
    )
    assert approved["id"] == prose["id"] and approved["version"] == 1 and approved["humanStatus"] == "approved"
    with pytest.raises(KnownError) as exc:
        store.save_artifact(
            work_id=wid, kind="prose", chapter=1, expected_artifact_id=prose["id"], expected_head_version=1,
            expected_human_status="pending", content={"text": "迟到草稿"},
        )
    assert exc.value.code == "version-conflict"
    assert store.get_artifact_version(wid, "prose", 1, prose["id"], 1)["content"] == {"text": "定稿"}


def test_precondition_distinguishes_self_conflict_and_upstream_change(tmp_path) -> None:
    store = SqliteStore(":memory:")
    wid = store.create_work({"seed": "测试"})["id"]
    cap = store.append_artifact(wid, "caption", make_caption(), human_status="approved")
    with pytest.raises(KnownError) as exc:
        store.append_artifact(
            wid, "creative", make_creative(wid),
            preconditions=[{"kind": "caption", "head": {"artifactId": cap["id"], "version": 99, "humanStatus": "approved"}}],
        )
    assert exc.value.code == "upstream-changed"
    with pytest.raises(KnownError) as exc:
        store.append_artifact(wid, "caption", make_caption(), preconditions=[{"kind": "caption", "head": None}])
    assert exc.value.code == "version-conflict"


def test_direct_status_rejected_for_setting_beat_prose(tmp_path) -> None:
    store = SqliteStore(":memory:")
    wid = store.create_work({"seed": "测试"})["id"]
    for kind, chapter in (("setting", None), ("beat", 1), ("prose", 1)):
        with pytest.raises(KnownError) as exc:
            store.set_status(wid, kind, "approved", chapter=chapter)
        assert exc.value.code == f"{kind}-approval-required"


def test_v1_migration_and_unknown_schema_rejected(tmp_path) -> None:
    path = str(tmp_path / "v1.sqlite")
    from agent4novel_server.sqlite_schema import SCHEMA_V1

    conn = sqlite3.connect(path)
    for _, _, ddl in SCHEMA_V1:
        conn.execute(ddl)
    conn.execute("PRAGMA user_version = 1")
    conn.execute("INSERT INTO works VALUES ('w1', '旧作品', '种子', '{}', '2026-01-01T00:00:00.000Z')")
    conn.commit()
    conn.close()
    store = SqliteStore(path)
    assert store.get_work("w1")["title"] == "旧作品"
    assert store.conn.execute("PRAGMA user_version").fetchone()[0] == 5
    store.close()

    bad = str(tmp_path / "bad.sqlite")
    conn = sqlite3.connect(bad)
    conn.execute("CREATE TABLE unexpected (id TEXT)")
    conn.execute("PRAGMA user_version = 99")
    conn.commit()
    conn.close()
    with pytest.raises(UnsupportedDatabaseError):
        SqliteStore(bad)


def test_corrupted_head_fails_closed(tmp_path) -> None:
    store = SqliteStore(":memory:")
    wid = store.create_work({"seed": "测试"})["id"]
    store.append_artifact(wid, "caption", make_caption(), human_status="approved")
    store.conn.execute("UPDATE artifacts SET content = '\"corrupted\"'")
    with pytest.raises(StoreContractError):
        store.get_work(wid)
    with pytest.raises(StoreContractError):
        store.list_works()


def test_setting_extension_atomic_approval_and_replay(tmp_path) -> None:
    store = SqliteStore(":memory:")
    wid = store.create_work({"seed": "扩展"})["id"]
    setting = store.append_artifact(wid, "setting", make_setting())
    store.finalize_artifact(work_id=wid, kind="setting", expected_artifact_id=setting["id"], expected_head_version=1, content=setting["content"])
    base = {"artifactId": setting["id"], "version": 1}
    req = {
        "requestId": str(uuid.uuid4()),
        "expectedBase": base,
        "extension": {"title": "补充", "items": [{"title": "旧桥", "content": "雨夜显现"}]},
    }
    proposed = store.propose_setting_extension(wid, req)
    assert proposed["outcome"] == "success"
    approved = store.approve_setting_extension(wid, {"requestId": req["requestId"], "expectedBase": base})
    assert approved["candidate"]["version"] == 2
    replay = store.approve_setting_extension(wid, {"requestId": req["requestId"], "expectedBase": base})
    assert replay == approved
    assert store.get_work(wid)["artifacts"][-1]["version"] == 2
    # Tampering with the persisted candidate must be detected on readback.
    record = json.loads(store.conn.execute("SELECT record FROM setting_extension_proposals").fetchone()[0])
    record["candidate"]["version"] = 1
    store.conn.execute("UPDATE setting_extension_proposals SET record = ?", (json.dumps(record),))
    with pytest.raises(StoreContractError):
        store.get_setting_extension(wid, req["requestId"])


def test_bad_example_source_and_replay(tmp_path) -> None:
    store = SqliteStore(":memory:")
    wid = store.create_work({"seed": "坏例"})["id"]
    prose = store.append_artifact(wid, "prose", {"text": "仿佛夜色却更深了"}, chapter=1)
    text = prose["content"]["text"]
    req = {
        "requestId": str(uuid.uuid4()),
        "chapter": 1,
        "sourceArtifactId": prose["id"],
        "sourceVersion": 1,
        "sourceHash": hashlib.sha256(text.encode()).hexdigest(),
        "start": 0,
        "end": 4,
        "text": text[0:4],
        "note": "AI味",
    }
    sample = store.mark_bad_example(wid, req)
    assert store.mark_bad_example(wid, req) == sample
    assert store.list_bad_examples(wid, {"chapter": 1})["items"] == [sample]


def test_concurrent_first_open_initialization(tmp_path) -> None:
    path = str(tmp_path / "concurrent.sqlite")
    errors: list[BaseException] = []

    def opener() -> None:
        try:
            SqliteStore(path).close()
        except BaseException as err:
            errors.append(err)

    threads = [threading.Thread(target=opener) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
    store = SqliteStore(path)
    assert store.conn.execute("PRAGMA user_version").fetchone()[0] == 5
    store.close()
