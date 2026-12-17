# 性能基线与代码量审计（固定点 `1173a5d` ↔ Python FastAPI 评审后候选）

## 测量方法

- 工具：`node scripts/bench-baseline.mjs [--impl python|ts|ts-prod] [--url <baseUrl>] [--works 20] [--iterations 200] [--cold-starts 15] --label <name> --out <file>`（Node 标准库，无额外依赖）。
- 对照口径：**生产对生产**。TS 基线在固定点 `1173a5d` 临时 worktree 中执行 `pnpm --filter @agent4novel/server build` 后以 `node apps/server/dist/start.js` 运行；Python 在当前候选以 `uv run --directory apps/server-py python -m agent4novel_server.main` 运行。两侧均使用 demo（FakeStep）模式、临时 SQLite 目录、已构建的 `apps/web/dist`。
- 环境：macOS arm64，Node v24.22.1，Python 3.13；20 个作品，每项 200 次迭代（选定/大纲审批/正文保存 60 次，`advanceDemo` 100 次，冷启动 15 次）。
- 边界：只测本地 HTTP + SQLite + 序列化/状态机 + 进程冷启动；不含远程 LLM 网络与吐字耗时。

## 生产对生产实测对账（2026-12-04，`ts-1173a5d-prod` vs `py-reviewed`）

| 场景 | TS 生产基线 p50 | Python p50 | 提速倍数（p50） | TS p95 → Python p95 |
|---|---:|---:|---:|---:|
| `GET /api/works`（20 作品书架） | 8.360 ms | **1.884 ms** | **4.44x** | 10.454 → 2.581 ms |
| `POST .../artifacts/outline/approve` | 1.929 ms | **1.057 ms** | **1.83x** | 2.408 → 1.702 ms |
| `PUT .../artifacts/outline`（CAS 保存） | 2.415 ms | **1.474 ms** | **1.64x** | 3.098 → 2.116 ms |
| `POST .../artifacts/prose/save`（CAS 保存） | 3.472 ms | **2.219 ms** | **1.56x** | 4.650 → 2.902 ms |
| `POST .../artifacts/creative/select` | 1.457 ms | **1.094 ms** | **1.33x** | 2.008 → 1.821 ms |
| `PUT .../artifacts/creative`（CAS 保存） | 1.762 ms | **1.452 ms** | **1.21x** | 2.397 → 2.015 ms |
| `GET /api/works/:id` | 0.822 ms | **0.708 ms** | **1.16x** | 1.192 → 1.063 ms |
| `run-step` worker 冷启动（进程启动至响应） | 132.900 ms | **116.274 ms** | **1.14x** | 172.551 → 120.211 ms |
| `a4n --help` CLI 冷启动 | 82.973 ms | **76.568 ms** | **1.08x** | 142.310 → 84.451 ms |
| `POST .../advance`（caption→creative） | 1.689 ms | **1.635 ms** | **1.03x** | 2.671 → 2.533 ms |
| `GET /api/health`（无 DB 空路由） | 0.160 ms | 0.349 ms | 0.46x（略慢） | 0.222 → 0.446 ms |
| `GET /`（静态 `index.html`） | 0.335 ms | 0.701 ms | 0.48x（略慢） | 0.462 → 0.810 ms |

补充说明：
- 在 Task 9 初步迁移（未恢复完整递归 `jsonValueSchema`、无出口中间件、同步调用未卸载线程池）时，`listWorks` p50 曾达 1.099 ms；双轴 review 要求恢复严格损坏行拒绝、消除事件循环阻塞并真正启用全部 33 路由的出口响应校验（修复 Starlette `_StreamingResponse` 包装与路径参数名归一化）后，通过将 `jsonValueSchema` 编译为单遍谓词 `_is_json_value`、对象单遍校验与消除生成器分配，最终在完整出口校验开启下稳定在 **1.884 ms**。
- 空 `health` 与静态首页在 Python 侧略慢，原因是 ASGI 中间件与 `asyncio.to_thread` 打开文件的固定调度成本；在毫秒以下量级不影响创作主链路。
- 远程 LLM 端到端生成墙钟受上游供应商吐字速度限制，换语言不可能提速 100x；`ModelRuntime` 改用 `httpx` 连接池、SSE 流式传输与总墙钟超时，并复用作者配置快照。

## 热点归因与关键优化

1. **`listWorks` 读放大**：#68 已将 SQL 降为常数次，但 TS 仍在 `SqliteStore.listWorks()` 对每个 head 做完整 Zod 深校验，路由再做二次摘要校验。Python 以单次 SQL 聚合 approved 章节数 + 编译谓词单遍校验，消除通用校验器递归下降开销。
2. **多层重复校验**：Python 在启动期将 `openapi.json` 编译为原生布尔谓词（`fast_valid`），仅在失败时回退扩展 `jsonschema` 生成 `issues`；跨字段 `superRefine` 通过传递闭包剪枝（`_has_semantics`）只在相关 schema 上执行。
3. **CLI/worker 冷启动**：`run-step` 移除 `node --import tsx` TS 转译层，改为 Python stdio worker（生产容器内直接 `python -m agent4novel_server.runner`；本机开发默认 `uv run`，支持 `A4N_STEP_WORKER` 以可执行路径或 JSON argv 覆盖，不使用 shell）。

## 代码量审计（2026-12-04 评审后实测）

统计非测试生产文件（排除 `*.test.*`、`test/`、`tests/`、`node_modules/`、`.venv/`、`dist/`、锁文件与 `.ryugi/`）。独立 reviewer 指出 Task 9 的「-53.3%」未计入运行时加载的 `packages/contracts/openapi.json`，且恢复全部 Zod `.trim()`/`superRefine`、出口校验与类型标注后后端代码有所增加。以下同时列出手写代码与派生产物两种口径，不做隐瞒：

| 口径 | 固定点 `1173a5d`（TS） | Python 评审后候选 | 净变化 |
|---|---:|---:|---:|
| 仅后端实现代码（`apps/server-py/src/**/*.py`，不含 Skills 文档、测试；TS 基线含 `apps/server` 下 TS/JS 与构建脚本） | 13,623 行 | **5,838 行** | **-57.1%** |
| 后端 + 共享契约手写代码（含 197 行 Skills 与 1,981 行 `packages/contracts` 非测试 TS，不含 `openapi.json` 与 `generated/api.ts`） | 15,471 行 | **8,016 行** | **-48.2%** |
| 派生契约产物：`packages/contracts/openapi.json` | 0 行（未独立落盘） | 9,380 行（由 Zod 经 `pnpm openapi` 确定性生成；Task 9 内联版曾为 26,304 行，已通过 `$ref` 去重减少 64.3%） | +9,380 行 |
| 派生契约产物：`packages/contracts/src/generated/api.ts` | 0 行 | 286 行 | +286 行 |
| 后端 + 契约（含上述派生产物物理行） | 15,471 行 | 17,682 行 | +14.3% |
| 后端 + 契约 + 脚本 + CLI（手写，不含派生产物） | 19,794 行 | 13,074 行 | -34.0% |

口径结论：
1. **后端实现本身净删减 57.1%**，「后端代码减半」成立；**后端 + 契约手写代码净删减 48.2%**（不含 Skills 文档计为 -48.7%），接近但未硬凑 50%。
2. `packages/contracts/src/*.ts`（1,981 行）未删除的原因：Web 与 CLI 仍为 TypeScript，需要 Zod 做浏览器表单/提交恢复校验，且 Zod 是 `openapi.json` 的单一导出源头；若在 Python 手写第二套 129 schema，反而会制造跨语言漂移。
3. `openapi.json` 是机器可再生的契约产物（类似锁文件或构建产物，提交入库以使 Python 运行时零 Node 依赖）。若把 2 空格缩进的 JSON 物理行当作代码行计入，总物理行数会增加；本报告明确披露这一事实，不靠压缩 JSON 缩进凑行数指标。
4. **未删减任何测试或未知写入恢复分支来凑数**：服务端测试从原 TS 单测迁移并扩充为 Python pytest 70 项（含 23 项历史属性与 9 规则状态机差分）、TS `fast-check` 跨语言差分套件、契约/CLI/Web 测试，覆盖度较迁移前提升。
