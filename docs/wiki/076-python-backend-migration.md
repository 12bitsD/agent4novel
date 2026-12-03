---
wiki_id: "076"
ticket: 76
ticket_state: active
context_state: current
summary: "Python FastAPI 后端等价替换 TS 后端、OpenAPI 单一契约、历史 bug 属性测试与有界形式化检验"
topics: ["python", "fastapi", "openapi", "performance", "property-testing", "formal-verification", "code-reduction"]
code_paths: ["apps/server-py/src/agent4novel_server/**", "packages/contracts/openapi.json", "formal/model_check.py", "scripts/http-contract-suite.mjs", "scripts/bench-baseline.mjs"]
symbols: ["create_app", "SqliteStore", "Pipeline", "ModelRuntime", "ReferenceModel", "RpcRouteTree"]
inherits: ["068", "075", "015", "019"]
changed_by: []
read_when: ["change-backend", "debug-python-server", "update-openapi", "run-benchmarks", "check-invariants"]
last_context_reviewed: "2026-12-04"
---

# 076 — Python FastAPI 后端迁移、契约冻结与形式化治理

## Agent Context

- **读取时机**：修改后端 API、SQLite 存储、流水线、模型运行时、Web/CLI 传输类型或运行基准/形式化检验时。
- **原始目的**：用户要求优化性能、精简一半代码且不破坏行为、把历史修复转为属性测试、提炼并形式化证明隐式不变量，且后端只允许使用 Python/Rust/C++；用户在 Plan mode 选择了 **Python FastAPI 契约等价重写**。
- **实际落地**：`apps/server-py`（Python 3.13 + FastAPI + `sqlite3` + `httpx`）接管全部 33 条路由与 `run-step` worker；`apps/server` TS 包整体删除；Web 改由 OpenAPI 生成类型驱动，移除 `hono` 与 `@agent4novel/server` 依赖；建立 `formal/model_check.py` 穷尽式有界模型检验及 TS/Python 双侧差分属性测试。
- **当前价值**：公开 HTTP 协议、错误优先级、SQLite v5 schema/迁移、CAS 与卷恢复完全兼容；书架读取 p50 提速约 8x；后端+契约（不含脚本/生成物）生产代码减少 53.3%。
- **后续变化**：无。
- **代码入口**：`apps/server-py/src/agent4novel_server/{app,pipeline,store,contracts,llm,author_config,static_web,runner}.py`；`packages/contracts/openapi.json`；`formal/model_check.py`。

## 设计目的

在不改变作者可见能力与公开协议的前提下，将后端收敛到 Python，消除多层重复校验与平行实现，并用可复现的基准、属性测试和有界形式化模型防止重写回归。

## 起始上下文

固定点 `1173a5d52519e6b774dc3f6e566ba4be489736b4`（分支 `feat/frontend-integration-polish`），工作分支 `feat/python-backend-governance`（仅本地交付，未 push/建 PR/建远端 issue；`ticket: 76` 为本地预留编号）。此前 #67–#75 已做 SQLite 索引与 bits-style 简化，但 #75 引入了 2,187 处机械注释，`listWorks` 仍对每个 head 做多轮 Zod 深校验。

## 技术方案

1. **先冻结契约再重写**：从 33 条路由清单导出 OpenAPI 3.1（`packages/contracts/openapi.json`），编写语言无关黑盒套件 `scripts/http-contract-suite.mjs` 在 TS 基线上校准真实错误码（如 `bad-json`、`invalid-content`、Beat 缺失返回 `beat-gate-not-ready`、Outline 同版重放幂等）。
2. **形式化与属性测试**：`formal/model_check.py` 用标准库 BFS 穷尽有界状态空间（`max_version=2` 2,607 状态；`max_version=3` 29 万+状态），检验 INV-01..INV-10，并对 4 类注入缺陷输出最短反例；TS 用 `fast-check`、Python 用 `hypothesis` 对照同一 `ReferenceModel`（区分 `boundary="route" | "store"`）做差分测试。
3. **Python 后端**：`contracts.py` 将 OpenAPI 编译为原生谓词（热路径布尔校验，失败回退 `jsonschema` 生成 `issues`）；`store.py` 单实现兼容文件与 `:memory:`，`list_works` 单 SQL 计数 + 单遍校验；`llm.py` 使用 `httpx` 连接池并自适应 SSE 流式与普通 JSON；`author_config.py` 保留 `0600` + `fsync` + 排他硬链接原子发布；`static_web.py` 保留 `O_NOFOLLOW` + inode/realpath 复核。
4. **客户端解耦**：`scripts/generate-ts-types.mjs` 生成紧凑 `RpcRouteTree`（286 行），Web `rpc-client.ts` 用零依赖 Proxy 实现原链式签名，33 路由编译期哨兵继续生效；CLI `run-step` 调用 `agent4novel_server.runner`（支持 `A4N_STEP_WORKER` 覆盖）。

## 代码落点

- 后端：`apps/server-py/src/agent4novel_server/`、`apps/server-py/pyproject.toml`、`apps/server-py/uv.lock`。
- 契约与类型：`packages/contracts/openapi.json`、`packages/contracts/src/{route-inventory,openapi}.ts`、`packages/contracts/src/generated/api.ts`、`scripts/generate-ts-types.mjs`。
- 形式化与基准：`formal/{INVARIANTS.md,model_check.py,test_model_check.py}`、`scripts/{bench-baseline,http-contract-suite}.mjs`、`docs/research/{performance-baseline,historical-bug-inventory}.md`。
- 运行与容器：`Dockerfile`、`compose.yaml`、`.github/workflows/ci.yml`、`scripts/{production-smoke,container-smoke}.mjs`、`docs/adr/0004-python-fastapi-backend.md`。

## 测试与验证

- Python：`uv run --directory apps/server-py pytest`（27 项，含 33 路由进程内契约、`hypothesis` 状态机差分、真实子进程 EADDRINUSE/SIGTERM 退出 0/重启恢复）。
- 形式化：`python3 -m unittest formal.test_model_check -v`（4 项）与 `python3 -m formal.model_check`（0 违例，4 变异全部检出）。
- TS：`pnpm test`（contracts 144、cli 254、web 256 全绿）、`pnpm typecheck`、`pnpm build`、`pnpm lint` 全绿。
- 真实链路：真实 uvicorn 进程通过 `node scripts/http-contract-suite.mjs --url ...`（33 路由 / 117 断言）；`node scripts/production-smoke.mjs` 与 `node scripts/container-smoke.mjs`（同源 Web/API、非 root 容器、双章 CLI、容器重建与整卷备份恢复）全部 PASS。
- 性能与行数：见 [性能与代码量审计](../research/performance-baseline.md)。

### 完成审核证据

待 Task 10 冻结 T0 与独立双轴 review 后按清单填写。

## 边界与非目标

- 未做全程序无界数学证明；形式化结论限定在 `max_version` 有界状态空间内，实现一致性由差分属性测试保障。
- 远程 LLM 生成墙钟受供应商限制，不承诺 100x 端到端提速。
- CLI 恢复矩阵与前端代码未为凑行数删减；后续如需进一步压缩 CLI，可在独立票据中表驱动化 Beat/Prose 恢复分支。
- 默认仅本地分支交付，远端 issue/PR/merge 需用户显式决定。

## 上下文演进

- 2026-12-04：建立页面，记录 Python FastAPI 迁移与验证证据。

## 交接结论

下一位 Agent 修改后端时直接改 `apps/server-py`，改动公开协议须同步 `packages/contracts/openapi.json` 并重跑 `node scripts/generate-ts-types.mjs`、Python/TS 测试、`formal` 模型检验与 production/container smoke。历史 TS 后端文件仅可从固定点 `1173a5d` 追溯，不再存在于工作区。
