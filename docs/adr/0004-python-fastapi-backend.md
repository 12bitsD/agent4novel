# ADR-0004 — Python FastAPI 后端与 OpenAPI 单一契约

状态：Accepted · 2026-12-04 · 本地分支 `feat/python-backend-governance`

## 决定

后端运行时从 Node.js + Hono + AI SDK + better-sqlite3 迁移为 **Python 3.13 + FastAPI + 标准库 `sqlite3` + `httpx`**，源码位于 `apps/server-py`，依赖由 `uv` 锁定，类型与静态检查由 `mypy` + `ruff` 接入根 `pnpm typecheck` / `pnpm lint`。原 `apps/server` TypeScript 实现（含 `InMemoryStore` 平行实现）整体移除。

跨语言契约链为：
- `packages/contracts/src/*.ts`（Zod 定义，供 Web/CLI 本地校验）由 `packages/contracts/src/openapi.ts` **确定性导出** `packages/contracts/openapi.json`（OpenAPI 3.1，129 schema / 33 操作，保留最紧边界并标注 `x-trim`、`x-non-blank`、`x-datetime-offset`；`openapi-contract.test.ts` 校验零漂移）；
- Python `contracts.py` 在启动时将其编译为原生谓词 `fast_valid`（UTF-16 长度、`\Z` 锚定、RFC3339 日期、递归 `$ref`、`jsonValueSchema` 单遍快路径），失败时回退扩展 `jsonschema` 生成 `issues`，并以 `_semantic_issues` 补齐全部跨字段 `superRefine`；
- `app.py` 的 `validate_outbound_contract` 中间件对全部 `/api/*` 成功响应按路由 schema、错误响应按 `httpErrorSchema` 做出口验证；
- Web（`apps/web/src/rpc-client.ts`）通过 `scripts/generate-ts-types.mjs` 生成的 `RpcRouteTree` 消费 API，不再依赖 `@agent4novel/server` 的 Hono `AppType` 或 `hono` 包；
- `scripts/http-contract-suite.mjs` 作为语言无关的 33 路由黑盒验收套件；
- 核心状态机不变量在 `formal/model_check.py` 中做穷尽式有界模型检验（`INV-01`..`INV-11` + 6 类变异反例），并由 `fast-check`（TS，驱动真实 Python 进程）与 `hypothesis`（Python）做实现↔模型差分测试。

## 保留的边界

- ADR-0003 的本机单用户、同源 Web/API、loopback 绑定、非 root 容器、整个 `/data` 卷备份恢复不变；生产容器改为 `python:3.13-slim` + Node 构建 `apps/web/dist` 的多阶段镜像。
- ADR-0002 的 Prompt/Skill 文件形态不变，六个内置 `SKILL.md` 随 Python 包发布；作者上传文件仍采用 `0600` 完整写入 + `fsync` + 排他硬链接 + 目录 `fsync`，YAML frontmatter 拒绝重复键与 alias。
- 公开 REST 路径（33 条）、错误码与 HTTP 状态优先级、命令 `command` 观测回执、SQLite v5 schema 与 v1–v5 严格迁移、事务 CAS、Prose `expectedHumanStatus`、Setting 扩展重放对账、`A4N_SEED_DEMO=1` 空库播种全部保持兼容，既有数据目录可直接打开。
- 阻塞的 SQLite/fsync 调用通过 `asyncio.to_thread` 卸载到工作线程（`SqliteStore` 使用可重入锁与线程局部事务深度），外部写锁等待不再冻结事件循环；LLM 调用受 `asyncio.timeout` 总墙钟限制，全部 6 步 `maxRetries=0`，取消信号向上传播并释放作品锁，二次退出信号触发 `force_exit`。

## 取舍与已验证事实

- 端到端创作耗时仍受远程 LLM 吐字速度限制，换语言不会提速 100 倍；`ModelRuntime` 改用 `httpx` 连接池并支持 SSE 流式传输与普通 JSON 自适应（渐进 UI 展示与断连自动中止上游计费请求仍留待后续票据）。
- 生产对生产（TS `node dist/start.js` vs Python FastAPI，开启全部 33 路由出口校验）同机 20 作品基准：`listWorks` p50 8.360ms → 1.884ms（4.44x）、`approveOutline` 1.83x、`saveOutlineCas` 1.64x、`saveProseCas` 1.56x；空 `health` 与静态首页因 ASGI 固定开销略慢。
- 手写后端实现代码由 13,623 行降至 5,838 行（-57.1%）；手写后端 + 契约由 15,471 行降至 8,016 行（-48.2%）；派生的 `openapi.json` 为 9,380 行，计入派生产物物理行时总量上升，完整口径见 [性能与代码量审计](../research/performance-baseline.md)。
