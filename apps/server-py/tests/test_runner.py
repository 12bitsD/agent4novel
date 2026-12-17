from __future__ import annotations

import json
import os
import stat
import subprocess

import httpx
import pytest

from agent4novel_server import runner as runner_module
from agent4novel_server.llm import ModelRuntime
from agent4novel_server.runner import run_isolated_step


@pytest.mark.asyncio
async def test_isolated_step_requires_live_model_and_validates_chapter() -> None:
    env = {"KIMI_API_KEY": "", "DEEPSEEK_API_KEY": "", "LONGCAT_API_KEY": ""}
    result = await run_isolated_step({"stepId": "caption", "input": {"seed": "合成素材"}}, env=env)
    assert result["kind"] == "failed" and result["code"] == "llm-unavailable"
    bad_chapter = await run_isolated_step({"stepId": "beat", "input": {"seed": "x"}}, env=env)
    assert bad_chapter["kind"] == "failed" and bad_chapter["code"] == "invalid-input"


@pytest.mark.asyncio
async def test_record_directory_must_exist_and_be_private(tmp_path) -> None:
    missing = tmp_path / "missing"
    req = {
        "stepId": "caption",
        "input": {"seed": "x"},
        "record": {
            "dir": str(missing),
            "sources": {"input": "seed-file", "inputPath": None, "systemPromptPath": None, "configPath": None},
            "version": {"gitCommit": "abc", "gitDirty": False},
        },
    }
    result = await run_isolated_step(req, env={"KIMI_API_KEY": ""})
    assert result["kind"] == "failed" and result["code"] == "recording-failed"
    assert result["recording"]["error"] == "record-directory-missing"

    loose = tmp_path / "loose"
    loose.mkdir(mode=0o755)
    os.chmod(loose, 0o755)
    req["record"]["dir"] = str(loose)
    result = await run_isolated_step(req, env={"KIMI_API_KEY": ""})
    assert result["recording"]["error"] == "record-directory-permissions"


def test_stdio_worker_entrypoint_emits_single_json_result(tmp_path) -> None:
    payload = json.dumps({"stepId": "caption", "input": {"seed": "stdio 测试"}})
    import sys

    proc = subprocess.run(
        [sys.executable, "-m", "agent4novel_server.runner"],
        input=payload.encode(),
        capture_output=True,
        env={**os.environ, "A4N_MODEL": "", "KIMI_API_KEY": "", "DEEPSEEK_API_KEY": "", "LONGCAT_API_KEY": ""},
        timeout=20,
    )
    assert proc.returncode == 1
    result = json.loads(proc.stdout.decode())
    assert result["kind"] == "failed" and result["code"] == "llm-unavailable"
    assert len(proc.stdout.decode().strip().splitlines()) == 1


@pytest.mark.asyncio
async def test_live_recording_success_and_final_meta_replace_failure(tmp_path, monkeypatch) -> None:
    caption = {"inputStage": "脑洞", "summary": "提炼", "elements": [{"kind": "冲突", "content": "矛盾"}], "gaps": []}

    async def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={
            "choices": [{"message": {"role": "assistant", "content": json.dumps(caption)}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 5, "completion_tokens": 3},
        })

    mock_transport = httpx.MockTransport(handler)
    original_init = ModelRuntime.__init__

    def patched_init(self, env, *, transport=None):  # noqa: ANN001, ANN202
        original_init(self, env, transport=transport or mock_transport)

    monkeypatch.setattr(ModelRuntime, "__init__", patched_init)
    record_dir = tmp_path / "run-ok"
    record_dir.mkdir(mode=0o700)
    req = {
        "stepId": "caption",
        "input": {"seed": "录制成功"},
        "record": {
            "dir": str(record_dir),
            "sources": {"input": "seed-file", "inputPath": None, "systemPromptPath": None, "configPath": None},
            "version": {"gitCommit": "abc", "gitDirty": False},
        },
    }
    env = {"KIMI_API_KEY": "k", "A4N_MODEL": "kimi:m", "KIMI_BASE_URL": "http://127.0.0.1:9999"}
    ok = await run_isolated_step(req, env=env)
    assert ok["kind"] == "succeeded" and ok["recording"]["status"] == "complete", ok
    for name in ("input.json", "invocation.json", "result.json", "meta.json"):
        mode = stat.S_IMODE(os.lstat(record_dir / name).st_mode)
        assert mode == 0o600
    invocation = json.loads((record_dir / "invocation.json").read_text())
    assert invocation["captured"] is True and invocation["maxRetries"] == 0 and invocation["requestTimeoutMs"] == 120_000
    meta = json.loads((record_dir / "meta.json").read_text())
    assert meta["complete"] is True and meta["status"] == "complete"

    fail_dir = tmp_path / "run-meta-fail"
    fail_dir.mkdir(mode=0o700)
    req["record"]["dir"] = str(fail_dir)
    real_replace = os.replace

    def failing_replace(src, dst):  # noqa: ANN001, ANN202
        if str(dst).endswith("meta.json") and json.loads((fail_dir / "invocation.json").read_text())["captured"]:
            raise OSError(5, "synthetic final meta replace failure")
        return real_replace(src, dst)

    monkeypatch.setattr(runner_module.os, "replace", failing_replace)
    failed = await run_isolated_step(req, env=env)
    assert failed["kind"] == "succeeded"
    assert failed["recording"]["status"] == "failed"
    assert failed["recording"]["error"] == "record-write-failed:meta.json"
    published = json.loads((fail_dir / "result.json").read_text())
    assert published["status"] == "succeeded" and published["content"] == caption
    unfinished_meta = json.loads((fail_dir / "meta.json").read_text())
    assert unfinished_meta["complete"] is False and unfinished_meta["status"] == "in-progress"
