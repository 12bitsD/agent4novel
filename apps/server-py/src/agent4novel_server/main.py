from __future__ import annotations

import ipaddress
import os
import re
import socket
import sys
from pathlib import Path

import uvicorn

from .app import create_app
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


def main() -> int:
    env = dict(os.environ)
    root = _repo_root()
    try:
        raw_dir = (env.get("A4N_DATA_DIR") or "").strip() or ".data"
        if any(ord(ch) <= 0x1F or ord(ch) == 0x7F for ch in raw_dir):
            raise ValueError("A4N_DATA_DIR contains invalid characters")
        data_dir = str((root / raw_dir).resolve())
        container = _flag(env, "A4N_CONTAINER")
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
        if serve_web and not (Path(web_root) / "index.html").is_file():
            raise WebBuildError()
        app = create_app(data_dir=data_dir, web_root=web_root, env=env)
    except WebBuildError:
        print("agent4novel startup failed; frontend build is unavailable; run pnpm build", file=sys.stderr)
        return 1
    except Exception:
        print("agent4novel startup failed; check server, model and storage configuration", file=sys.stderr)
        return 1

    if port == 0:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.bind((host, 0))
        port = sock.getsockname()[1]
        sock.close()

    display_host = f"[{host}]" if ":" in host else host
    print(f"agent4novel server listening on http://{display_host}:{port}", flush=True)
    if app.state.demo:
        print("演示模式:未配置可用模型凭据,使用 FakeStep", flush=True)
    config = uvicorn.Config(app, host=host, port=port, log_level="warning", access_log=False, timeout_graceful_shutdown=5)
    server = uvicorn.Server(config)
    server.run()
    return 0


def _is_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


if __name__ == "__main__":
    raise SystemExit(main())
