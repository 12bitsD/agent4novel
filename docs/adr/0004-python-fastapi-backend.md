# ADR-0004 — Python FastAPI 后端与 OpenAPI 单一契约

状态：Accepted · 2026-12-04 · 本地分支 `feat/python-backend-governance`

## 决定

后端运行时从 Node.js + Hono + AI SDK + better-sqlite3 迁移为 **Python 3.13 + FastAPI + Pydantic v2 + 标准库 `sqlite3` + `httpx`**，源码位于 `apps/server-py`，依赖由 `uv` 锁定。原 `apps/server` TypeScript 实现（含 `InMemoryStore` 平行实现）整体移除。

跨语言契约以 `packages/contracts/openapi.json`（OpenAPI 3.1）为单一冻结来源：
- Python 在启动时将其编译为原生谓词做热路径校验，失败时回退 `jsonschema` 生成与 Zod 对齐的 `issues`；
- Web（`apps/web/src/rpc-client.ts`）通过 `scripts/generate-ts-types.mjs` 生成的 `RpcRouteTree` 类型消费 API，不再依赖 `@agent4novel/server` 的 Hono `AppType` 或 `hono` 包；
- `scripts/http-contract-suite.mjs` 作为语言无关的 33 路由黑盒验收套件；
- 核心状态机不变量在 `formal/model_check.py` 中做穷尽式有界模型检验，并由 `fast-check`（TS）与 `hypothesis`（Python）做实现↔模型差分测试。

## 保留的边界

- ADR-0003 的本机单用户、同源 Web/API、loopback 绑定、非 root 容器、整个 `/data` 卷备份恢复不变；生产容器改为 `python:3.13-slim` + Node 构建 `apps/web/dist` 的多阶段镜像。
- ADR-0002 的 Prompt/Skill 文件形态不变，六个内置 `SKILL.md` 随 Python 包发布；作者上传文件仍采用 `0600` 临时写入 + `fsync` + 排他硬链接 + 目录 `fsync`。
- 公开 REST 路径（33 条）、错误码与 HTTP 状态优先级、SQLite v5 schema 与 v1–v5 严格迁移、事务 CAS、Prose `expectedHumanStatus`、Setting 扩展重放对账全部保持兼容，既有数据目录可直接打开。

## 取舍与已验证事实

- 端到端创作耗时仍受远程 LLM 吐字速度限制，换语言不会提速 100 倍；`ModelRuntime` 改用 `httpx` 连接池并支持 SSE 流式增量回调与普通 JSON 自适应。
- 本地 HTTP/SQLite 热点因消除多层重复校验与编译谓词而提升（同机 20 作品基准：`listWorks` p50 8.752ms → 1.099ms，约 8.0x；`saveCreativeCas` 约 2.2x；`getWork` 约 1.9x）。
- 非测试生产代码（后端 + 契约 + CLI）由 19,430 行（不含生成物）降至约 10,000 行级别，详见 [性能与代码量审计](../research/performance-baseline.md)。
