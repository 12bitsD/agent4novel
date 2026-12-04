from __future__ import annotations

import ipaddress
import os
import re
import socket
import sys
from collections.abc import Sequence
from pathlib import Path

import uvicorn

from .app import create_app
from .contracts import load_local_env
from .static_web import WebBuildError


def _repo_root() -> Path:
    for parent in Path(__file__).resolve().parents:
        if (parent / "apps" / "web").is_dir():
            return parent
    return Path.cwd()


def _flag(env: dict[str, str], name: str) -> str:
    value = (env.get(name) or "0").strip()
    if value not in ("0", "1"):
        raise ValueError(f"{name} must be 0 or 1")
    return value


class AppServer(uvicorn.Server):
    display_host: str = "127.0.0.1"
    fallback_port: int = 8787
    demo: bool = False

    def _log_started_message(self, listeners: Sequence[socket.SocketType]) -> None:
        bound_port = listeners[0].getsockname()[1] if listeners else self.fallback_port
        print(f"agent4novel server listening on http://{self.display_host}:{bound_port}", flush=True)
        if self.demo:
            print("演示模式:未配置可用模型凭据,使用 FakeStep", flush=True)

    def handle_exit(self, sig: int, frame: object) -> None:
        _ = sig, frame
        if self.should_exit:
            self.force_exit = True
        else:
            self.should_exit = True


def _is_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


def main() -> int:
    load_local_env()
    env = dict(os.environ)
    root = _repo_root()
    try:
        raw_dir = (env.get("A4N_DATA_DIR") or "").strip() or ".data"
        if any(ord(ch) <= 0x1F or ord(ch) == 0x7F for ch in raw_dir):
            raise ValueError("A4N_DATA_DIR contains invalid characters")
        data_dir = str((root / raw_dir).resolve())
        container = _flag(env, "A4N_CONTAINER")
        seed_demo = _flag(env, "A4N_SEED_DEMO") == "1"
        host = (env.get("A4N_HOST") or "127.0.0.1").strip()
        is_loopback = host == "localhost" or host == "::1" or (ipaddress.ip_address(host).is_loopback if _is_ip(host) else False)
        if not is_loopback and not (container == "1" and host == "0.0.0.0"):
            raise ValueError("A4N_HOST must be loopback or the explicit container listener")
        raw_port = (env.get("A4N_PORT") or "8787").strip()
        if not re.fullmatch(r"\d+", raw_port) or int(raw_port) > 65535:
            raise ValueError("A4N_PORT must be an integer in the allowed port range")
        port = int(raw_port)
        serve_web = _flag(env, "A4N_SERVE_WEB") == "1"
        web_root = str(root / "apps" / "web" / "dist") if serve_web else None
        if serve_web and web_root is not None and not (Path(web_root) / "index.html").is_file():
            raise WebBuildError()
        app = create_app(data_dir=data_dir, web_root=web_root, env=env, seed_demo=seed_demo)
    except WebBuildError:
        print("agent4novel startup failed; frontend build is unavailable; run pnpm build", file=sys.stderr)
        return 1
    except Exception:
        print("agent4novel startup failed; check server, model and storage configuration", file=sys.stderr)
        return 1

    config = uvicorn.Config(app, host=host, port=port, log_level="warning", access_log=False, timeout_graceful_shutdown=5)
    server = AppServer(config)
    server.display_host = f"[{host}]" if ":" in host else host
    server.fallback_port = port
    server.demo = app.state.demo
    server.run()
    return 0 if server.started else 1


if __name__ == "__main__":
    raise SystemExit(main())
