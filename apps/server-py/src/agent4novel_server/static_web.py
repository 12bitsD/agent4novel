from __future__ import annotations

import asyncio
import mimetypes
import os
import re
import stat
from pathlib import Path
from urllib.parse import unquote

from starlette.requests import Request
from starlette.responses import JSONResponse, Response, StreamingResponse

IMMUTABLE_ASSET = re.compile(r"/assets/.+-[A-Za-z0-9_-]{8,}\.[A-Za-z0-9.]+$")


class WebBuildError(Exception):
    code = "web-build-missing"


def validate_web_root(directory: str) -> Path:
    try:
        root = Path(directory).resolve(strict=True)
        index = (root / "index.html").resolve(strict=True)
        if not index.is_relative_to(root) or not index.is_file():
            raise WebBuildError()
        return root
    except Exception as err:
        raise WebBuildError() from err


def _raw_request_path(request: Request) -> str:
    raw = request.scope.get("raw_path")
    if isinstance(raw, (bytes, bytearray)):
        return raw.decode("ascii", errors="replace")
    return request.url.path


def _static_path(raw_path: str) -> str | None:
    if re.search(r"%2f", raw_path, re.IGNORECASE) or re.search(r"%(?![0-9a-fA-F]{2})", raw_path):
        return None
    try:
        path = unquote(raw_path, encoding="utf-8", errors="strict")
    except Exception:
        return None
    if (
        path == "/api"
        or path.startswith("/api/")
        or "\\" in path
        or "\0" in path
        or any(part.startswith(".") for part in path.split("/"))
    ):
        return None
    return path


def _parse_range(header: str | None, size: int) -> tuple[int, int, int] | None:
    if not header:
        return (0, size - 1, 200)
    match = re.fullmatch(r"bytes=(\d+)?-(\d+)?", header)
    if not match:
        return None
    end = size - 1
    if match.group(1) is None:
        suffix = int(match.group(2) or 0)
        if suffix <= 0:
            return None
        start = max(size - suffix, 0)
    else:
        start = int(match.group(1))
        if match.group(2):
            end = int(match.group(2))
    end = min(end, size - 1)
    if start < 0 or start >= size or end < start:
        return None
    return (start, end, 206)


async def serve_static(request: Request, web_root: Path) -> Response | None:
    if request.method not in ("GET", "HEAD"):
        return None
    path = _static_path(_raw_request_path(request))
    if path is None:
        return None
    candidate = web_root / ("index.html" if path == "/" else path.lstrip("/"))
    fd: int | None = None
    try:
        def _open_checked() -> tuple[int, int]:
            expected = os.stat(candidate)
            real = os.path.realpath(candidate)
            if not Path(real).is_relative_to(web_root):
                raise PermissionError("outside web root")
            opened = os.open(real, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
            info = os.fstat(opened)
            unchanged = (
                info.st_dev == expected.st_dev
                and info.st_ino == expected.st_ino
                and os.path.realpath(real) == real
            )
            if not stat.S_ISREG(info.st_mode) or not unchanged:
                os.close(opened)
                raise PermissionError("unstable or non-regular file")
            return opened, info.st_size

        fd, size = await asyncio.to_thread(_open_checked)
    except (OSError, PermissionError, ValueError):
        return None
    assert fd is not None

    byte_range = _parse_range(request.headers.get("range"), size)
    if byte_range is None:
        await asyncio.to_thread(os.close, fd)
        return JSONResponse(
            {"code": "invalid-range", "message": "requested range is not satisfiable", "retryable": False},
            status_code=416,
        )
    start, end, status = byte_range
    length = 0 if size == 0 else end - start + 1
    headers = {
        "Content-Type": mimetypes.guess_type(str(candidate))[0] or "application/octet-stream",
        "Content-Length": str(length),
    }
    if status == 206:
        headers["Accept-Ranges"] = "bytes"
        headers["Content-Range"] = f"bytes {start}-{end}/{size}"
    if path in ("/", "/index.html"):
        headers["Cache-Control"] = "no-cache"
    elif IMMUTABLE_ASSET.search(path):
        headers["Cache-Control"] = "public, max-age=31536000, immutable"

    if request.method == "HEAD" or size == 0:
        await asyncio.to_thread(os.close, fd)
        return Response(status_code=status, headers=headers)

    await asyncio.to_thread(os.lseek, fd, start, os.SEEK_SET)

    async def stream():
        try:
            remaining = length
            while remaining > 0:
                chunk = await asyncio.to_thread(os.read, fd, min(64 * 1024, remaining))
                if not chunk:
                    break
                remaining -= len(chunk)
                yield chunk
        finally:
            await asyncio.to_thread(os.close, fd)

    return StreamingResponse(stream(), status_code=status, headers=headers)
