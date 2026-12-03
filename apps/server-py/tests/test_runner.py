from __future__ import annotations

import json
import os
import stat
import subprocess
import uuid

import pytest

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
