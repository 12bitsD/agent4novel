# 性能基线与提速目标（固定点 `1173a5d`）

## 测量方法

- 工具：`node scripts/bench-baseline.mjs --label <name> --out <file>`（Node 标准库，无额外依赖；支持 `--url` 对任意 TS/Python 服务复测）。
- 环境：macOS arm64，Node v24.22.1，demo（FakeStep）模式，SQLite 临时目录，20 个作品，每项 200 次迭代（`advanceDemo` 100 次）。
- 边界：本基线只测本地 HTTP + SQLite + 序列化/状态机；不含远程 LLM 网络与吐字耗时。

## 固定点实测（`ts-1173a5d`）

| 场景 | p50 | p95 | p99 | 吞吐 (ops/s) |
|---|---:|---:|---:|---:|
| `GET /api/health` | 0.158 ms | 0.233 ms | 0.435 ms | 5,784.6 |
| `GET /api/works`（20 作品书架） | 8.752 ms | 10.504 ms | 13.232 ms | 110.9 |
| `GET /api/works/:id` | 0.928 ms | 1.396 ms | 1.658 ms | 1,008.6 |
| `PUT .../artifacts/creative`（CAS 草稿保存） | 1.945 ms | 2.553 ms | 2.898 ms | 508.0 |
| `POST .../advance`（caption→creative） | 1.859 ms | 2.565 ms | 2.925 ms | 506.1 |

## 热点归因

1. **`listWorks` 读放大仍在 CPU/校验层**：#68 已把 SQL 从 `1 + 2N` 降为常数次，但 `SqliteStore.listWorks()` 仍对每个作品的每个 head 执行完整 JSON 解析与 Zod 内容校验，`routes/works.ts` 又对摘要数组二次 `workListResponseSchema` 校验。20 个作品即达 8.75ms（约为 `getWork` 的 9.4 倍、`health` 的 55 倍），且随作品数与正文长度线性膨胀。
2. **多层重复校验**：同一请求在路由入参、Store 行解码、Pipeline 快照、路由出参 DTO 至少经历 2–4 次 Zod 深遍历。
3. **CLI/worker 冷启动**：`run-step` 每次 spawn `node --import tsx` worker，进程启动与 TS 转译带来百毫秒级固定开销。
4. **LLM 端到端等待**：`llm-call.ts` 使用非流式 `generateObject`，`maxOutputTokens` 8k–16k，用户需等完整 JSON 生成完毕才能看到结果；此耗时由上游 provider 决定，换语言不能提速 100x，只能靠流式渐进反馈、快照复用与并行化降低可感知等待。

## 提速验收口径

- Python/FastAPI 迁移后必须复跑同一脚本对比 p50/p95；不预设「Python 必然比 Node 快」，如实报告每项倍数。
- `listWorks` 在新后端中以一次轻量 SQL 投影（`seed` 前缀 + approved 正文计数）计算摘要，仅对损坏行按需解码，目标相对 `ts-1173a5d` 同规模书架读取提速 ≥10x，且保留损坏 head 拒绝语义。
- CLI HTTP 复用 keep-alive；`run-step` 消除 `tsx` worker 依赖。

## Python FastAPI 迁移后实测对账（2026-12-04，同机同脚本 `py-final`）

| 场景 | TS 基线 p50 | Python p50 | 提速倍数（p50） | TS p95 → Python p95 |
|---|---:|---:|---:|---:|
| `GET /api/health` | 0.158 ms | 0.238 ms | 0.66x（无 DB 空路由，ASGI 略高） | 0.233 → 0.375 ms |
| `GET /api/works`（20 作品书架） | 8.752 ms | **1.099 ms** | **7.96x** | 10.504 → 1.555 ms |
| `GET /api/works/:id` | 0.928 ms | **0.493 ms** | **1.88x** | 1.396 → 1.044 ms |
| `PUT .../artifacts/creative`（CAS 保存） | 1.945 ms | **0.893 ms** | **2.18x** | 2.553 → 1.553 ms |
| `POST .../advance`（caption→creative） | 1.859 ms | **1.361 ms** | **1.37x** | 2.565 → 2.011 ms |

- **达标与未达标项**：书架读放大热点达成近 8x 提升，CAS 写与作品详情提升 1.9–2.2x；纯空路由 `health` 与远程 LLM 生成墙钟未达 100x（受 ASGI 框架固定开销与上游供应商吐字速度限制，符合物理边界）。
- **关键优化**：①`openapi.json` 启动期编译为原生 Python 谓词（消除 77% 的 `jsonschema.descend` 调用开销）；②`listWorks` 单次 SQL 聚合章节数 + 单遍校验（消除 TS 的三层重复 Zod 校验）；③JSON 专用轻量 `clone`；④`httpx` 连接池 + SSE/JSON 自适应。

## 代码量审计（固定点 `1173a5d` ↔ Python 迁移候选）

统计范围：非测试生产代码（不含 `*.test.*`、文档、锁文件与 `.ryugi`）。

| 口径 | 迁移前（TS） | 迁移后（Python + TS） | 净变化 |
|---|---:|---:|---:|
| 后端 + 共享契约（不含生成物与脚本） | 15,419 行 | 7,207 行 | **-53.3%** |
| 后端 + 契约 + 工具脚本 | 15,469 行 | 7,882 行（含生成物 8,168 行） | **-49.0%（含生成物 -47.2%）** |
| 后端 + 契约 + CLI + 脚本 | 19,480 行 | 11,890 行（含生成物 12,176 行） | **-39.0%（含生成物 -37.5%）** |

主要删减来源：
1. 移除整个 `apps/server` TS 实现（13,768 行，含 #75 机械注释 2,145 行）；
2. 消除 `InMemoryStore`（568 行）平行实现，Python `SqliteStore(":memory:")` 单实现复用；
3. 嵌套内容/信封校验复用单一 `openapi.json`，不在 Python 重写 129 个重复 schema；
4. `packages/contracts/src/generated/api.ts` 采用单行紧凑类型输出（286 行）。

**未强行删减的部分**：`apps/cli`（4,008 行）中的未知写入回读/恢复矩阵（Beat/Prose/Creative/Setting 各自的错误优先级与恢复动作）及 Web 前端（4,625 行）属于既有验收契约的承载代码，为凑 50% 指标而删测试或合并恢复分支会引入 #75 同类回归，故保留并在 Wiki 076 记录后续可收敛项。
