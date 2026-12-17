from __future__ import annotations

import json
import sys
import uuid
from collections import deque
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Iterator

from .contracts import clone, iso_now

CAPACITY = 1000


def safe_log(value: Any) -> None:
    try:
        print(json.dumps(value, ensure_ascii=False, default=str), file=sys.stdout, flush=True)
    except Exception:
        pass


_current_request: ContextVar[dict[str, Any] | None] = ContextVar("a4n_request", default=None)


def current_request() -> dict[str, Any] | None:
    return _current_request.get()


@contextmanager
def request_scope(request_id: str, execution_mode: str) -> Iterator[dict[str, Any]]:
    import time

    scope: dict[str, Any] = {
        "requestId": request_id,
        "executionMode": execution_mode,
        "telemetry": [],
        "startedAt": int(time.time() * 1000),
    }
    token = _current_request.set(scope)
    try:
        yield scope
    finally:
        _current_request.reset(token)


class TelemetryLedger:
    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.seq = 0
        self.command_seq = 0
        self.process_instance_id = str(uuid.uuid4())
        self.entries: deque[dict[str, Any]] = deque(maxlen=CAPACITY)
        self.commands: deque[dict[str, Any]] = deque(maxlen=CAPACITY)

    def record_telemetry(self, work_id: str, telemetry: dict[str, Any]) -> None:
        try:
            scope = current_request()
            record = clone(telemetry)
            if scope is not None:
                record["requestId"] = scope["requestId"]
                if len(scope["telemetry"]) < CAPACITY:
                    scope["telemetry"].append(clone(record))
            self.seq += 1
            self.entries.append({"seq": self.seq, "workId": work_id, **record})
        except Exception:
            pass

    def record_command(self, work_id: str, command: dict[str, Any], code: str) -> None:
        try:
            summary = {"command": clone(command), "code": code, "recordedAt": iso_now()}
            self.command_seq += 1
            self.commands.append({"workId": work_id, "seq": self.command_seq, **summary})
            event = "prose.command" if command.get("operation", "").endswith("-prose") else "beat.command"
            safe_log({"event": event, **summary})
        except Exception:
            pass

    def telemetry_for(self, work_id: str, after_seq: int = 0) -> list[dict[str, Any]]:
        return [
            {k: clone(v) for k, v in entry.items() if k not in ("seq", "workId")}
            for entry in self.entries
            if entry["workId"] == work_id and entry["seq"] > after_seq
        ]

    def diagnostics_for(self, work_id: str, query: dict[str, Any] | None = None) -> dict[str, Any]:
        query = query or {}

        def window(items: deque[dict[str, Any]], latest: int) -> dict[str, Any]:
            return {
                "capacity": CAPACITY,
                "oldestSeq": items[0]["seq"] if items else None,
                "latestSeq": items[-1]["seq"] if items else None,
                "truncated": latest > CAPACITY,
            }

        request_id = query.get("requestId")
        attempt_id = query.get("attemptId")
        commands = [
            {k: clone(v) for k, v in item.items() if k not in ("workId", "seq")}
            for item in self.commands
            if item["workId"] == work_id
            and (not request_id or item["command"].get("requestId") == request_id)
            and (not attempt_id or attempt_id in item["command"].get("attemptIds", []))
        ]
        return {
            "workId": work_id,
            "telemetry": [
                t for t in self.telemetry_for(work_id)
                if (not request_id or t.get("requestId") == request_id) and (not attempt_id or t.get("attemptId") == attempt_id)
            ],
            "commands": commands,
            "window": {
                "processInstanceId": self.process_instance_id,
                "retention": "process-memory",
                "llm": window(self.entries, self.seq),
                "commands": window(self.commands, self.command_seq),
            },
        }


ledger = TelemetryLedger()
record_telemetry = ledger.record_telemetry
record_command = ledger.record_command
telemetry_for = ledger.telemetry_for
diagnostics_for = ledger.diagnostics_for
reset_telemetry = ledger.reset
