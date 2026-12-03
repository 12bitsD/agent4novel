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
