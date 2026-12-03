from __future__ import annotations

import os
import signal
import socket
import subprocess
import sys
import time
import urllib.request
import uuid

import pytest

from agent4novel_server.author_config import AuthorConfigService
from agent4novel_server.llm import ModelRuntime
from agent4novel_server.store import SqliteStore


def test_author_preferences_route_to_documented_steps(tmp_path) -> None:
    store = SqliteStore(":memory:")
    runtime = ModelRuntime({"A4N_MODEL": "", "KIMI_API_KEY": "", "DEEPSEEK_API_KEY": "", "LONGCAT_API_KEY": ""})
    service = AuthorConfigService(store, str(tmp_path), runtime)
    wid = store.create_work({"seed": "偏好路由"})["id"]
    service.save(
        wid,
        {
            "requestId": str(uuid.uuid4()),
            "expectedRevision": 0,
            "document": {
                "preferences": {"genre": "mock-genre", "style": "mock-style", "payoff": "mock-payoff"},
                "defaults": {},
                "steps": {},
            },
        },
    )
    configs = service.snapshot(store.get_work(wid))
    assert "mock-genre" not in configs["caption"]["systemPrompt"]
    assert "mock-genre" in configs["creative"]["systemPrompt"]
    assert "mock-genre" in configs["setting"]["systemPrompt"]
    assert "mock-style" not in configs["beat"]["systemPrompt"]
    assert "mock-style" in configs["prose"]["systemPrompt"]
    assert "mock-payoff" not in configs["caption"]["systemPrompt"]
    assert "mock-payoff" not in configs["setting"]["systemPrompt"]
    assert "mock-payoff" in configs["prose"]["systemPrompt"]


def _free_port() -> int:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def _clean_env(data_dir: str, port: int) -> dict[str, str]:
    return {
        **os.environ,
        "A4N_DATA_DIR": data_dir,
        "A4N_HOST": "127.0.0.1",
        "A4N_PORT": str(port),
        "A4N_SERVE_WEB": "0",
        "A4N_MODEL": "",
        "KIMI_API_KEY": "",
        "DEEPSEEK_API_KEY": "",
        "LONGCAT_API_KEY": "",
        "MOONSHOT_API_KEY": "",
    }


def test_real_process_shutdown_restart_and_eaddrinuse_exit_code(tmp_path) -> None:
    data_dir = str(tmp_path / "data")
    port = _free_port()
    env = _clean_env(data_dir, port)
    proc = subprocess.Popen([sys.executable, "-m", "agent4novel_server.main"], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        deadline = time.time() + 10
        while time.time() < deadline:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=0.5) as res:
                    assert res.status == 200
                    break
            except Exception:
                time.sleep(0.1)
        req = urllib.request.Request(f"http://127.0.0.1:{port}/api/works", data='{"seed":"重启恢复测试"}'.encode(), headers={"content-type": "application/json"}, method="POST")
        with urllib.request.urlopen(req) as res:
            work_id = json_loads(res.read())["id"]

        conflict = subprocess.run([sys.executable, "-m", "agent4novel_server.main"], env=env, capture_output=True, timeout=10)
        assert conflict.returncode != 0, "EADDRINUSE must exit nonzero"

        proc.send_signal(signal.SIGTERM)
        assert proc.wait(timeout=10) == 0
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()

    reopened = SqliteStore(os.path.join(data_dir, "agent4novel.sqlite"))
    assert reopened.get_work(work_id)["seed"] == "重启恢复测试"
    reopened.close()


def json_loads(raw: bytes):
    import json

    return json.loads(raw)
