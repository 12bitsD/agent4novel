from __future__ import annotations

import asyncio
import json
import os
import signal
import sqlite3
import subprocess
import sys
import time
import urllib.request
import uuid
from typing import Any

import httpx
import pytest

from agent4novel_server.app import create_app
from agent4novel_server.errors import KnownError
from agent4novel_server.llm import ModelRuntime
from agent4novel_server.pipeline import Pipeline, production_definition
from agent4novel_server.steps import fake_steps
from agent4novel_server.store import SqliteStore
from test_lifecycle_and_guidance import _clean_env, _free_port


@pytest.mark.asyncio
async def test_static_single_percent_decoding_and_416_json(tmp_path) -> None:
    web = tmp_path / "web"
    (web / "assets").mkdir(parents=True)
    (web / "index.html").write_text("<div>ok</div>")
    (web / "assets" / "literal%2Fname.txt").write_text("encoded-slash")
    (web / "assets" / "100%20.txt").write_text("encoded-percent")
    app = create_app(data_dir=str(tmp_path / "data"), web_root=str(web), env={})
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        slash = await client.get("/assets/literal%252Fname.txt")
        assert slash.status_code == 200 and slash.text == "encoded-slash"
        pct = await client.get("/assets/100%2520.txt")
        assert pct.status_code == 200 and pct.text == "encoded-percent"
        bad_pct = await client.get("/assets/100%zz.txt")
        assert bad_pct.status_code == 404
        ranged = await client.get("/assets/100%2520.txt", headers={"range": "bytes=999-1000"})
        assert ranged.status_code == 416
        assert ranged.json() == {"code": "invalid-range", "message": "requested range is not satisfiable", "retryable": False}


@pytest.mark.asyncio
async def test_author_skill_rejects_duplicate_yaml_keys(tmp_path) -> None:
    app = create_app(data_dir=str(tmp_path / "data"), env={})
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        work = (await client.post("/api/works", json={"seed": "dup"})).json()
        res = await client.post(
            f"/api/works/{work['id']}/agent-files",
            json={"requestId": str(uuid.uuid4()), "kind": "skill", "text": "---\nname: first\nname: second\ndescription: d\n---\nbody"},
        )
        assert res.status_code == 400 and res.json()["code"] == "config-invalid"


def _wait_listening(proc: subprocess.Popen[str], port: int) -> list[dict[str, Any]]:
    deadline = time.time() + 10
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/works", timeout=0.5) as res:
                return json.loads(res.read())
        except Exception as err:
            if proc.poll() is not None:
                raise AssertionError(f"server exited early: {proc.stderr.read() if proc.stderr else ''}") from err
            time.sleep(0.1)
    raise AssertionError("server did not start in time")


def test_seed_demo_seeds_only_empty_database_and_validates_flag(tmp_path) -> None:
    data_dir = str(tmp_path / "seed-data")
    port = _free_port()
    env = {**_clean_env(data_dir, port), "A4N_SEED_DEMO": "1"}
    proc = subprocess.Popen([sys.executable, "-m", "agent4novel_server.main"], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        works = _wait_listening(proc, port)
        assert [w["title"] for w in works] == ["都市异能：读心校草", "玄界九境", "迷雾镇"]
        proc.send_signal(signal.SIGTERM)
        assert proc.wait(timeout=10) == 0
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()

    port2 = _free_port()
    env2 = {**_clean_env(data_dir, port2), "A4N_SEED_DEMO": "1"}
    proc2 = subprocess.Popen([sys.executable, "-m", "agent4novel_server.main"], env=env2, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        assert len(_wait_listening(proc2, port2)) == 3
        proc2.send_signal(signal.SIGTERM)
        assert proc2.wait(timeout=10) == 0
    finally:
        if proc2.poll() is None:
            proc2.kill()
            proc2.wait()

    bad_env = {**_clean_env(str(tmp_path / "bad"), _free_port()), "A4N_SEED_DEMO": "true"}
    bad = subprocess.run([sys.executable, "-m", "agent4novel_server.main"], env=bad_env, capture_output=True, timeout=10)
    assert bad.returncode == 1


@pytest.mark.asyncio
async def test_llm_wall_clock_timeout_bounds_trickling_stream() -> None:
    class TrickleStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            while True:
                await asyncio.sleep(0.2)
                yield b'data: {"choices":[{"delta":{"content":" "}}]}\n\n'

    async def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=TrickleStream())

    runtime = ModelRuntime(
        {"KIMI_API_KEY": "k", "A4N_MODEL": "kimi:m", "A4N_LLM_TIMEOUT_MS": "1000"},
        transport=httpx.MockTransport(handler),
    )
    started = time.monotonic()
    with pytest.raises(KnownError) as exc:
        await asyncio.wait_for(
            runtime.call_llm(
                schema_name="proseContentSchema", system="s", prompt="p", config={}, work_id="w1", step_id="prose", attempt_id="a1",
            ),
            timeout=3.0,
        )
    assert exc.value.code == "llm-timeout"
    assert time.monotonic() - started < 2.0
    await runtime.aclose()


@pytest.mark.asyncio
async def test_llm_strips_markdown_json_code_fences() -> None:
    async def handler(_request: httpx.Request) -> httpx.Response:
        fenced = '```json\n{"text": "带围栏的合法正文"}\n```'
        return httpx.Response(200, json={"choices": [{"message": {"content": fenced}, "finish_reason": "stop"}]})

    runtime = ModelRuntime({"KIMI_API_KEY": "k", "A4N_MODEL": "kimi:m"}, transport=httpx.MockTransport(handler))
    result = await runtime.call_llm(
        schema_name="proseContentSchema", system="s", prompt="p", config={}, work_id="w1", step_id="prose", attempt_id="a1",
    )
    assert result == {"text": "带围栏的合法正文"}
    await runtime.aclose()


@pytest.mark.asyncio
async def test_pipeline_cancellation_propagates_and_releases_work_lock(tmp_path) -> None:
    store = SqliteStore(str(tmp_path / "cancel.sqlite"))
    wid = store.create_work({"seed": "取消传播"})["id"]
    entered = asyncio.Event()

    async def hanging_caption(_inp: dict[str, Any], _cfg: dict[str, Any]) -> dict[str, Any]:
        entered.set()
        await asyncio.sleep(60)
        return {"content": {}}

    steps = {**fake_steps(), "caption": hanging_caption}
    pipeline = Pipeline(store=store, steps=steps, definition=production_definition(), repeat_chapters=True)
    task = asyncio.create_task(pipeline.advance(wid))
    await asyncio.wait_for(entered.wait(), timeout=2)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert wid not in pipeline._advancing
    store.close()


def test_second_exit_signal_triggers_force_exit() -> None:
    from agent4novel_server.main import AppServer
    import uvicorn

    server = AppServer(uvicorn.Config(create_app(data_dir=os.devnull if False else "/tmp/a4n-sig-test", env={})))
    assert server.should_exit is False and server.force_exit is False
    server.handle_exit(signal.SIGINT, None)
    assert server.should_exit is True and server.force_exit is False
    server.handle_exit(signal.SIGINT, None)
    assert server.force_exit is True


@pytest.mark.asyncio
async def test_external_sqlite_write_lock_does_not_freeze_event_loop(tmp_path) -> None:
    data_dir = str(tmp_path / "data")
    app = create_app(data_dir=data_dir, env={})
    blocker = sqlite3.connect(os.path.join(data_dir, "agent4novel.sqlite"), isolation_level=None)
    blocker.execute("BEGIN IMMEDIATE")
    blocker.execute("INSERT INTO works (id, title, seed, config, created_at) VALUES ('lock-holder', 't', 's', '{}', '2026-01-01T00:00:00Z')")
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            async def release_later() -> None:
                await asyncio.sleep(0.8)
                blocker.execute("ROLLBACK")

            releaser = asyncio.create_task(release_later())
            t0 = time.monotonic()
            res = await asyncio.wait_for(client.post("/api/works", json={"seed": "blocked writer"}), timeout=6)
            elapsed = time.monotonic() - t0
            await releaser
            assert res.status_code == 201, f"writer failed because loop froze during busy wait: {res.text}"
            assert elapsed < 3.0, f"event loop froze for {elapsed:.2f}s"
    finally:
        blocker.close()
