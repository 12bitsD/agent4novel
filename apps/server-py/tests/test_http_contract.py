from __future__ import annotations

import hashlib
import uuid

import httpx
import pytest

from agent4novel_server.app import create_app


@pytest.fixture
def server(tmp_path):
    web_root = tmp_path / "web"
    (web_root / "assets").mkdir(parents=True)
    (web_root / "index.html").write_text('<div id="root"></div><script src="/assets/app-abcdef12.js"></script>')
    (web_root / "assets" / "app-abcdef12.js").write_text("console.log(1)")
    secret = tmp_path / "secret.txt"
    secret.write_text("TOP_SECRET")
    (web_root / "leak.txt").symlink_to(secret)
    return create_app(data_dir=str(tmp_path / "data"), web_root=str(web_root), env={})


@pytest.mark.asyncio
async def test_all_33_routes_contract_and_static_security(server) -> None:
    transport = httpx.ASGITransport(app=server)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        assert (await client.get("/api/config")).json() == {"demo": True}
        assert (await client.get("/api/health")).json() == {"status": "ok"}
        assert (await client.get("/openapi.json")).status_code == 200
        assert (await client.get("/api/works")).json() == []

        work = (await client.post("/api/works", json={"seed": "雨夜旧桥"})).json()
        wid = work["id"]
        base = f"/api/works/{wid}"
        assert (await client.get("/api/works/missing")).status_code == 404
        bad = await client.post("/api/works", content="{bad", headers={"content-type": "application/json"})
        assert bad.status_code == 400 and bad.json()["code"] == "bad-json"

        out = (await client.post(f"{base}/advance", json={})).json()
        assert out["stepId"] == "creative"
        view = (await client.get(base)).json()
        creative = next(a for a in view["artifacts"] if a["kind"] == "creative")
        creative = (await client.put(f"{base}/artifacts/creative", json={"content": creative["content"], "expectedHeadVersion": 1})).json()
        creative = (await client.post(f"{base}/artifacts/creative/regenerate", json={"expectedArtifactId": creative["id"], "expectedHeadVersion": 2, "instructions": "加强冲突"})).json()
        creative = (await client.post(f"{base}/artifacts/creative/select", json={"directionId": creative["content"]["directions"][0]["directionId"], "expectedHeadVersion": 3})).json()
        assert creative["humanStatus"] == "approved"

        assert (await client.post(f"{base}/advance", json={})).json()["stepId"] == "outline"
        view = (await client.get(base)).json()
        outline = next(a for a in view["artifacts"] if a["kind"] == "outline")
        outline = (await client.put(f"{base}/artifacts/outline", json={"content": outline["content"], "expectedHeadVersion": 1})).json()
        assert (await client.post(f"{base}/artifacts/outline/approve", json={"expectedArtifactId": outline["id"], "expectedHeadVersion": 2})).json()["humanStatus"] == "approved"

        assert (await client.post(f"{base}/advance", json={})).json()["stepId"] == "setting"
        view = (await client.get(base)).json()
        setting = next(a for a in view["artifacts"] if a["kind"] == "setting")
        assert (await client.post(f"{base}/artifacts/setting/approve", json={"content": setting["content"], "expectedHeadVersion": 1})).json()["humanStatus"] == "approved"

        assert (await client.post(f"{base}/advance", json={})).json()["stepId"] == "beat"
        view = (await client.get(base)).json()
        beat = next(a for a in view["artifacts"] if a["kind"] == "beat" and a["chapter"] == 1)
        regen = (await client.post(f"{base}/artifacts/beat/regenerate", json={"chapter": 1, "expectedArtifactId": beat["id"], "expectedHeadVersion": 1, "content": beat["content"], "instructions": "加速"})).json()
        assert "workflow" in regen and "telemetry" in regen and "comparison" in regen
        sel = (await client.post(f"{base}/artifacts/beat/select", json={
            "chapter": 1, "expectedArtifactId": regen["artifact"]["id"], "expectedHeadVersion": 2,
            "originalArtifactId": beat["id"], "originalVersion": 1, "originalContent": beat["content"], "choice": "original",
        })).json()
        approved_beat = (await client.post(f"{base}/artifacts/beat/approve", json={"chapter": 1, "expectedArtifactId": sel["artifact"]["id"], "expectedHeadVersion": 3, "content": sel["artifact"]["content"]})).json()
        assert approved_beat["artifact"]["humanStatus"] == "approved"

        assert (await client.post(f"{base}/advance", json={})).json()["stepId"] == "prose"
        view = (await client.get(base)).json()
        prose = next(a for a in view["artifacts"] if a["kind"] == "prose" and a["chapter"] == 1)
        empty = await client.post(f"{base}/artifacts/prose/approve", json={"chapter": 1, "expectedArtifactId": prose["id"], "expectedHeadVersion": 1, "content": {"text": "  "}})
        assert empty.status_code == 422 and empty.json()["code"] == "invalid-content"
        saved = (await client.post(f"{base}/artifacts/prose/save", json={"chapter": 1, "expectedArtifactId": prose["id"], "expectedHeadVersion": 1, "expectedHumanStatus": "pending", "content": {"text": "草稿正文"}})).json()
        rewritten = (await client.post(f"{base}/artifacts/prose/regenerate", json={"chapter": 1, "expectedArtifactId": saved["artifact"]["id"], "expectedHeadVersion": 2, "content": saved["artifact"]["content"], "instructions": "润色"})).json()
        final_prose = (await client.post(f"{base}/artifacts/prose/approve", json={"chapter": 1, "expectedArtifactId": rewritten["artifact"]["id"], "expectedHeadVersion": 3, "content": {"text": "最终定稿正文"}})).json()
        late = await client.post(f"{base}/artifacts/prose/save", json={"chapter": 1, "expectedArtifactId": final_prose["artifact"]["id"], "expectedHeadVersion": 3, "expectedHumanStatus": "pending", "content": {"text": "迟到"}})
        assert late.status_code == 409 and late.json()["code"] == "version-conflict"
        hist = (await client.get(f"{base}/artifacts/prose/1/versions/2", params={"artifactId": saved["artifact"]["id"]})).json()
        assert hist["content"] == {"text": "草稿正文"}
        assert (await client.post(f"{base}/approve", json={"kind": "prose", "chapter": 1})).status_code == 409
        assert "telemetry" in (await client.get(f"{base}/telemetry")).json()

        edited = (await client.post(f"{base}/artifacts/prose/save", json={"chapter": 1, "expectedArtifactId": final_prose["artifact"]["id"], "expectedHeadVersion": 3, "expectedHumanStatus": "approved", "content": {"text": "最终定稿正文\n补记"}})).json()
        assert (await client.post(f"{base}/chapters/start", json={"chapter": 2, "expectedPreviousProseId": edited["artifact"]["id"], "expectedPreviousProseVersion": 4})).json()["stepId"] == "beat"

        prompt = (await client.post(f"{base}/agent-files", json={"requestId": str(uuid.uuid4()), "kind": "prompt", "text": "保持克制。"})).json()
        read_prompt = (await client.get(f"{base}/agent-files/{prompt['id']}")).json()
        wrapped = "---\nname: author-prompt\ndescription: Author writing guidance\n---\n保持克制。"
        assert read_prompt["text"] == wrapped
        assert prompt["sha256"] == hashlib.sha256(wrapped.encode()).hexdigest()
        skill = (await client.post(f"{base}/agent-files", json={"requestId": str(uuid.uuid4()), "kind": "skill", "text": "---\nname: plain\ndescription: Clear prose\n---\nUse concrete verbs."})).json()
        assert skill["name"] == "plain"
        assert (await client.get(f"{base}/agent-config")).json()["revision"] == 0
        saved_cfg = (await client.put(f"{base}/agent-config", json={
            "requestId": str(uuid.uuid4()), "expectedRevision": 0,
            "document": {"preferences": {"genre": "悬疑"}, "defaults": {"systemPromptRef": prompt["id"], "skills": [skill["id"]]}, "steps": {}},
        })).json()
        assert saved_cfg["revision"] == 1

        text = edited["artifact"]["content"]["text"]
        sample_req = {
            "requestId": str(uuid.uuid4()), "chapter": 1, "sourceArtifactId": edited["artifact"]["id"], "sourceVersion": 4,
            "sourceHash": hashlib.sha256(text.encode()).hexdigest(), "start": 0, "end": 4, "text": text[:4], "note": "坏例",
        }
        sample = (await client.post(f"{base}/bad-examples", json=sample_req)).json()
        assert (await client.get(f"{base}/bad-examples", params={"chapter": 1})).json()["items"] == [sample]
        assert (await client.get(f"{base}/bad-examples/{sample['id']}")).json() == sample

        # Setting extensions on a work without pending chapters.
        w2 = (await client.post("/api/works", json={"seed": "扩展作品"})).json()
        b2 = f"/api/works/{w2['id']}"
        await client.post(f"{b2}/advance", json={})
        c2 = next(a for a in (await client.get(b2)).json()["artifacts"] if a["kind"] == "creative")
        await client.post(f"{b2}/artifacts/creative/select", json={"directionId": c2["content"]["directions"][0]["directionId"], "expectedHeadVersion": 1})
        await client.post(f"{b2}/advance", json={})
        o2 = next(a for a in (await client.get(b2)).json()["artifacts"] if a["kind"] == "outline")
        await client.post(f"{b2}/artifacts/outline/approve", json={"expectedArtifactId": o2["id"], "expectedHeadVersion": 1})
        await client.post(f"{b2}/advance", json={})
        s2 = next(a for a in (await client.get(b2)).json()["artifacts"] if a["kind"] == "setting")
        await client.post(f"{b2}/artifacts/setting/approve", json={"content": s2["content"], "expectedHeadVersion": 1})
        ext_base = {"artifactId": s2["id"], "version": 1}
        rid = str(uuid.uuid4())
        proposed = await client.post(f"{b2}/setting-extensions", json={"requestId": rid, "expectedBase": ext_base, "extension": {"title": "补充", "items": [{"title": "旧桥", "content": "雨夜"}]}})
        assert proposed.status_code == 201
        assert (await client.get(f"{b2}/setting-extensions/{rid}")).json()["status"] == "pending"
        approved_ext = (await client.post(f"{b2}/setting-extensions/{rid}/approve", json={"requestId": rid, "expectedBase": ext_base})).json()
        assert approved_ext["candidate"]["version"] == 2
        rid2 = str(uuid.uuid4())
        await client.post(f"{b2}/setting-extensions", json={"requestId": rid2, "expectedBase": approved_ext["candidate"], "extension": {"title": "取消", "items": [{"title": "临时", "content": "不采用"}]}})
        cancelled = (await client.post(f"{b2}/setting-extensions/{rid2}/cancel", json={"requestId": rid2, "expectedBase": approved_ext["candidate"]})).json()
        assert cancelled["candidate"] is None

        assert len((await client.get("/api/works")).json()) == 2
        index = await client.get("/")
        assert index.status_code == 200 and index.headers["cache-control"] == "no-cache"
        asset = await client.get("/assets/app-abcdef12.js")
        assert asset.status_code == 200 and asset.headers["cache-control"] == "public, max-age=31536000, immutable"
        assert (await client.get("/leak.txt")).status_code == 404
        assert (await client.get("/.env.local")).status_code == 404
        assert (await client.get("/%2e%2e/secret.txt")).status_code == 404
        partial = await client.get("/assets/app-abcdef12.js", headers={"range": "bytes=0-6"})
        assert partial.status_code == 206 and partial.text == "console"
        assert (await client.get("/assets/app-abcdef12.js", headers={"range": "bytes=99-120"})).status_code == 416
