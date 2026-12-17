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
- **实际落地**：`apps/server-py`（Python 3.13 + FastAPI + `sqlite3` + `httpx` + mypy/ruff）接管全部 33 条路由与 `run-step` worker；`apps/server` TS 包整体删除；Zod 契约由 `packages/contracts/src/openapi.ts` 确定性导出 `openapi.json`，Web 改由生成的 `RpcRouteTree` 驱动；建立 `formal/model_check.py` 穷尽式有界模型检验（`INV-01`..`INV-11` + 6 变异反例）及 TS `fast-check`（驱动真实 Python 进程）/ Python `hypothesis` 双侧差分属性测试。
- **当前价值**：公开 HTTP 协议、错误优先级、命令观测回执、SQLite v5 schema/迁移、CAS、`A4N_SEED_DEMO` 与卷恢复完全兼容；生产对生产（开启全路由出口校验）`listWorks` p50 提速 4.44x、`approveOutline` 1.83x、`saveProseCas` 1.56x；手写后端代码减少 57.1%，手写后端+契约减少 48.2%（派生产物口径见审计报告）。
- **后续变化**：无。
- **代码入口**：`apps/server-py/src/agent4novel_server/{app,pipeline,store,contracts,llm,author_config,static_web,runner,seed,main}.py`；`packages/contracts/{openapi.json,src/openapi.ts,scripts/export-openapi.ts}`；`formal/model_check.py`。

## 设计目的

在不改变作者可见能力与公开协议的前提下，将后端收敛到 Python，消除多层重复校验与平行实现，并用可复现的基准、属性测试和有界形式化模型防止重写回归。

## 起始上下文

固定点 `1173a5d52519e6b774dc3f6e566ba4be489736b4`（分支 `feat/frontend-integration-polish`），工作分支 `feat/python-backend-governance`（仅本地交付，未 push/建 PR/建远端 issue；`ticket: 76` 为本地预留编号）。此前 #67–#75 已做 SQLite 索引与 bits-style 简化，但 #75 引入了 2,187 处机械注释，`listWorks` 仍对每个 head 做多轮 Zod 深校验。

## 技术方案

1. **单一契约链（确定性导出）**：`packages/contracts/src/openapi.ts` 直接遍历 Zod v3 `_def` 导出 `packages/contracts/openapi.json`（129 schema / 33 操作，`$ref` 去重后 9,380 行），保留最紧链式边界（如 `shortText.max(120)` 实际生效 100），并用运行时探针标注 `x-trim: before|after`、`x-non-blank`、`uniqueItems`、`x-datetime-offset`；`openapi-contract.test.ts` 强制导出结果与落盘文件零漂移。语言无关黑盒套件 `scripts/http-contract-suite.mjs`（127 断言）校验全部路由与错误信封。
2. **形式化与属性测试**：`formal/model_check.py` 穷尽有界状态空间（`max_version=2` 穷尽 6,253 状态 / 59,267 迁移 0 违例；`max_version=3` 100 万状态 / 878 万迁移 0 违例触及上限），检验 `INV-01`..`INV-11`（含失败迁移后置锁检查），并对 6 类注入缺陷输出 ≤4 步最短反例；TS `fast-check`（`packages/contracts/test/property/model-differential.property.test.ts`）驱动真实 Python 服务与 `--stdio` oracle 对账 12 类命令，Python `hypothesis` 覆盖存储状态机差分与 23 项历史 bug 属性。
3. **Python 后端**：`contracts.py` 将 OpenAPI 编译为原生谓词 `fast_valid`（含 `jsonValueSchema` 单遍快路径与跨字段传递闭包剪枝），失败回退扩展 `jsonschema` 生成 `issues`，`_semantic_issues` 覆盖全部 Zod `superRefine`，`normalize_contract` 执行 `.trim()` 规范化；`app.py` 严格对齐 TS 的 404/400/409/422/413 检查顺序与 bodyLimit，并通过 `validate_outbound_contract` 中间件做出口契约验证；`pipeline.py` 将命令输入校验与再生锁纳入 `_observe`（422/409 均带完整 `command` 回执），未完成 Beat 草稿仅用 `assert_beat_ids`；`store.py` 单实现兼容文件与 `:memory:`，可重入锁 + 线程局部事务深度配合 `asyncio.to_thread` 避免阻塞事件循环；`llm.py` 使用 `httpx` 连接池、SSE/JSON 自适应、Markdown 围栏剥离、全程 `asyncio.timeout` 总墙钟超时与零重试；`author_config.py` 保留 `0600` + `fsync` + 排他硬链接原子发布并拒绝重复 YAML key/alias；`static_web.py` 基于 `raw_path` 单次解码、`O_NOFOLLOW` + inode/realpath 复核与 416 JSON 错误包；`seed.py` 恢复 `A4N_SEED_DEMO=1` 空库播种。
4. **客户端解耦**：`scripts/generate-ts-types.mjs` 生成紧凑 `RpcRouteTree`（286 行），Web `rpc-client.ts` 用零依赖 Proxy 实现原链式签名，33 路由编译期哨兵继续生效；CLI `run-step` 调用 `agent4novel_server.runner`（`A4N_STEP_WORKER` 支持可执行路径或 JSON argv，不使用 shell）。

## 代码落点

- 后端：`apps/server-py/src/agent4novel_server/`、`apps/server-py/pyproject.toml`、`apps/server-py/uv.lock`。
- 契约与类型：`packages/contracts/openapi.json`、`packages/contracts/src/{route-inventory,openapi}.ts`、`packages/contracts/scripts/export-openapi.ts`、`packages/contracts/src/generated/api.ts`、`scripts/generate-ts-types.mjs`。
- 形式化与基准：`formal/{INVARIANTS.md,model_check.py,test_model_check.py}`、`packages/contracts/test/property/`、`apps/server-py/tests/{test_historical_properties,test_store_property,test_contract_parity_regressions,test_runtime_regressions}.py`、`scripts/{bench-baseline,http-contract-suite,python-test-server}.mjs`、`docs/research/{performance-baseline,historical-bug-inventory}.md`。
- 运行与容器：`Dockerfile`、`compose.yaml`、`.github/workflows/ci.yml`、`scripts/{production-smoke,container-smoke}.mjs`、`docs/adr/0004-python-fastapi-backend.md`。

## 测试与验证

- Python：`uv run --directory apps/server-py pytest`（70 项，含 33 路由契约、历史属性、存储状态机差分、路由/运行时评审回归、33 路由出口 fail-closed、真实子进程生命周期与录制失败路径）。
- 形式化：`python3 -m unittest formal.test_model_check -v`（11 项）与 `python3 -m formal.model_check`（v2 穷尽 0 违例，6 变异全部检出）。
- TS 与静态门禁：`pnpm test`（contracts 151、cli 254、web 256）、`pnpm typecheck`（mypy + tsc）、`pnpm lint`（ruff + eslint）、`pnpm build`。
- 真实链路：真实 uvicorn 进程通过 `node scripts/http-contract-suite.mjs --url ...`（33 路由 / 127 断言）；`node scripts/production-smoke.mjs` 与 `node scripts/container-smoke.mjs`。
- 性能与行数：见 [性能与代码量审计](../research/performance-baseline.md)。

### 完成审核证据

- **清单与候选**：
  - 清单 blob：`42116082e8ca2804d826cc00f6578270077f60eb`（`docs/agents/ticket-completion-checklist.md`）。
  - 固定点 SHA：`1173a5d52519e6b774dc3f6e566ba4be489736b4`；交付分支：`feat/python-backend-governance`（仅本地）。
  - 候选演进：初次冻结 T0 `3705b5e533c75f94b4c0c8a5638a4ffc9e6e6b02`（`e4f4877`，双轴初审 `No`）→ 修复 `9a43eeb`（T0' `ded2f2e0`，C6.4 预审抓出状态机夹具失步与漏做轴复审，判 `FAIL`）→ 修复 `cefde96`（T0'' `3bada894`，Standards 复审 `Yes`，Spec 复审抓出出口中间件路径失配判 `No`）→ 修复 `e582ee0` 并完成两轴终审 `Yes`。
  - **最终受审候选 T0_final**：`58f141998f18b73403c17dd3de5dcab2462eb3c3`（HEAD `e582ee0ca763924e947af1cfa823138967321039`；精确暂存、`git diff --cached --check` 与 `git diff --check 1173a5d 58f14199` 均 clean，工作区无未暂存/未跟踪余项）。
  - pre-attestation tree（T1）：`0388acdda1add33620cc81cc5b739b9f03d7a59b`（仅暂存本页证据字段后由 `git write-tree` 生成）；最终 tree（T2）不在本页记录。
- **逐项判定**：
  - **C1 = PASS**（C1.1/C1.8 为 `N/A`）：C1.2 本地工作分支，未授权 push/PR/merge；C1.3 Plan mode 选定方案 B；C1.4 读取相关 Wiki/CONTEXT/schema/ADR；C1.5 已批准计划与 10 切片；C1.6 固定点与起点记录于 `.ryugi/sdd/superman-gamora-longshot/progress.md`；C1.7 范围/非目标见本页。`N/A（C1.1、C1.8）`：默认仅本地交付，未建/改远端 issue 与 Project；风险为远端暂无票面，落地时由用户决定。
  - **C2 = PASS**：C2.1/C2.2 全部切片与评审修复均先 RED 后 GREEN；C2.3 覆盖成功、边界、错误优先级、CAS/并发、损坏行、出口 fail-closed 与跨语言契约；C2.4 复用 `SqliteStore` 单实现、`_observe` 与 OpenAPI 编译校验单一接缝；C2.5 AC 全部反查；C2.6 `N/A（有行为变化，已走 RED/GREEN）`。
  - **C3 = PASS**：C3.1 `pnpm test`（pytest 70 + formal 11 + contracts 151 + cli 254 + web 256）、`pnpm typecheck`（mypy + tsc）、`pnpm build`；C3.2 `pnpm lint`（ruff + eslint）、`git diff --check`、生成物与锁文件同步；C3.3/C3.4 遥测脱敏属性测试、提交历史凭据扫描 clean，`.env.local` 未入库；C3.5 消除 `shell: true`、不可达分支与生成器开销；C3.6 见下节。
  - **C4 = PASS**：C4.1/C4.2 本页；C4.3 `docs/schema.md`、`CONTEXT.md` `N/A（数据形状与领域词未变）`；C4.4 ADR-0004 与 0001–0003 边界说明、research 审计与台账；C4.5 中英 README 已在 Task 9 同步，本轮 `N/A（无新增用户配置项）`；C4.6 `docs/handoff.md`；C4.7 drive skill、`CLAUDE.md`、`docs/agents/contract-governance.md`；C4.8 frontmatter/索引/链接核对；C4.9 三轮自校准完成。
  - **C5 = PASS**：C5.1–C5.3 精确暂存与 `1173a5d..HEAD` 逐笔提交审计（无凭据/票外文件）；C5.4 Standards（`agent-257`）与 C5.5 Spec（`agent-258`）隔离初审及修复后复审；C5.6 全部 Critical/Important 修复，`payoffs=120` 经 TS Zod 实测证伪；C5.7 实质修复后重新冻结 T0''/T0_final 并由两名独立 reviewer 完成受影响轴复审，最终两轴均 `Ready to land: Yes`。
  - **C6.1 = PASS / C6.2 = PASS**：全部行为缺陷与测试夹具缺陷补 RED 后修至 GREEN，重跑全量门禁与对应 review 轴通过。
  - **C6.3 = PASS**：已忠实转录 T0_final、C1–C5、C6.1/C6.2、AC/TDD、本地门禁、双轴结论、修复回归、知识维护与全部 `N/A`/剩余风险。
  - **C6.4 = PASS**：独立 reviewer（`agent-257`，未参与实现）精确比较 `T0_final (58f14199) → T1 (0388acdd)`，确认仅改动本页预留 `### 完成审核证据` 节（+29/-1 行），索引 tree 等于 T1，标识、门禁、形式化、基准、行数与双轴演进转录均与原始证据一致。C6.5–C6.7 按仓库约定不在 Wiki 提前宣称。
- **验收与 TDD**：
  - 本地预留 #76。AC1 后端仅 Python：`apps/server` 删除，`apps/server-py` 接管 33 路由与 `run-step`。AC2 提速：生产对生产（开启全部 33 路由出口校验）`listWorks` 8.360→1.884ms（4.44x）、`approveOutline` 1.83x、`saveOutlineCas` 1.64x、`saveProseCas` 1.56x。AC3 代码减半：手写后端 -57.1%（13,623→5,838 行），手写后端+契约 -48.2%（15,471→8,016 行），含派生 `openapi.json`（9,380 行）与 `api.ts`（286 行）物理行 +14.3%，已透明披露。AC4 历史 bug 属性化：`packages/contracts/test/property/` 与 `apps/server-py/tests/test_historical_properties.py`、`test_store_property.py`。AC5 形式化：`INV-01`..`INV-11`，v2 穷尽 6,253 状态 / 59,267 迁移 0 违例，v3 100 万状态 / 878 万迁移 0 违例触及上限，6 变异反例全检出。
  - RED→GREEN 证据：`test_contract_parity_regressions.py`（9 项，含 33/33 路由出口 fail-closed、缺省 `chapter`、405 信封）、`test_runtime_regressions.py`（8 项）、`test_store_property.py`（新增锁释放、原地 finalize CAS、扩展重放身份确定性回归 + 5 组全新 Hypothesis 存储目录种子全绿）、`formal/test_model_check.py`（11 项）、跨语言 `fast-check` 差分。
- **本地门禁**（2026-12-04，T0_final `58f14199`，日志存 `.ryugi/sdd/superman-gamora-longshot/final-*`）：
  - `pnpm test`：pytest **70 passed**、formal **11 tests OK**、contracts **151 passed**、cli **254 passed**、web **256 passed**；另以 5 个全新 `HYPOTHESIS_STORAGE_DIRECTORY` 种子（7/101/2026/99991/424242）验证无缓存全绿。
  - `pnpm typecheck`：mypy 16 文件 0 问题 + tsc 全绿；`pnpm lint`：ruff + eslint 全绿；`pnpm build`：exit 0（仅既有 Vite >500 kB chunk 提示）。
  - 真实 uvicorn 进程 `node scripts/http-contract-suite.mjs --url ...`：`PASS: 33 routes, 127 assertions`。
  - `node scripts/production-smoke.mjs`：PASS；`node scripts/container-smoke.mjs`：PASS（非 root、双章、整卷备份恢复、自清理镜像）。
  - `python3 -m formal.model_check`：v2 `exhausted=true, exploredStates=6253, exploredTransitions=59267, violation=null`；`--max-version 3 --max-states 1000000`：`exploredStates=1000000, exploredTransitions=8787916, violation=null, exhausted=false`。
  - secret/安全检查：提交历史无密钥/token，`.env.local` 未纳入，脱敏属性测试通过。
- **双轴 review**：
  - Standards 轴（`agent-257`）：初审 `No` → 修复后复审 `Yes`（3 Minor）→ 全新 Hypothesis 运行抓出测试/模型同桶状态翻转失配 → 修复并核验 5 组全新种子与 250 例无缓存压力探索后终审 **`Ready to land: Yes`**。
  - Spec 轴（`agent-258`）：初审 `No` → 修复后复审抓出出口中间件路径模板失配（N1，29/33 路由未命中）及缺省 `chapter` 错误码（N2）→ 修复路径归一化与 Starlette `_StreamingResponse.body_iterator` 读取后终审 **`Ready to land: Yes`**。
- **修复与回归**：修复提交 `9a43eeb`、`cefde96`、`e582ee0`；全部单元/属性/形式化/类型/lint/构建/黑盒/生产/容器门禁及两轴复审均通过。
- **知识维护**：Wiki 009/016/033/075/076 与索引、ADR-0001–0004、`docs/research/{performance-baseline,historical-bug-inventory}.md`、`formal/INVARIANTS.md`、`CLAUDE.md`、`docs/agents/contract-governance.md`、`docs/handoff.md`、drive skill 已同步；`docs/schema.md`、`CONTEXT.md`、README `N/A（模型/词汇/用户配置未变）`。
- **发布前裁决**：`PASS`。独立 reviewer（`agent-257`）attestation 原文：`C6.4 Attestation: PASS — T0_final→T1 仅修改 Wiki 076 预留证据字段，证据转录与 T1 完整候选核验通过。` 剩余风险：远程 LLM 墙钟与真实供应商质量未在本票验证；Web/CLI 渐进流式渲染与断连自动取消上游请求留待后续票据；仅本地交付，远端 CI/PR 未执行（后续落地需按 C7 回读远端检查）。

## 边界与非目标

- 未做全程序无界数学证明；形式化结论限定在 `max_version` 有界状态空间内（v2 穷尽，v3 限 100 万状态），实现一致性由双侧差分属性测试保障。
- 远程 LLM 生成墙钟受供应商限制，不承诺 100x 端到端提速；SSE 已在传输层启用，但 Web/CLI 渐进流式渲染与客户端断连自动取消上游请求（#73 剩余项）未在本票接线。
- CLI 恢复矩阵、Web 前端 Zod 表单校验与测试未为凑行数删减；计入派生的 `openapi.json` 物理行时总行数上升，口径已在审计报告中透明披露。
- 默认仅本地分支交付，远端 issue/PR/merge 需用户显式决定。

## 上下文演进

### 2026-12-04 — 双轴评审后契约等价与形式化补强

- **触发证据**：独立 Standards/Spec 评审及修复后复审发现初版迁移存在命令错误包缺 `command` 回执、未完成 Beat 草稿再生被拒、Zod `.trim()`/`superRefine`/UTF-16 语义丢失、多路由错误优先级漂移、`A4N_SEED_DEMO` 漏移植、属性套件随 TS 后端误删，以及新增出口中间件因 OpenAPI `{id}` 与 FastAPI `{work_id}` 参数名不同而在 29/33 条路由跳过校验。
- **原假设**：以为 OpenAPI 3.1 通用导出 + 编译谓词 + 黑盒套件即可天然保证与 TS Zod/Hono 逐分支等价，且路径模板可直接按字符串匹配。
- **决定**：引入无 `ai` 依赖的确定性 Zod→OpenAPI 导出器（`pnpm openapi`），在 Python 编译谓词与扩展 `jsonschema` 两侧统一 UTF-16/`\Z`/`date-time`/`required` 路径与全部跨字段 `superRefine`；出口中间件对路径参数名归一化并对全部 `/api/*` 错误体强制 `httpErrorSchema` 守卫；命令校验与再生锁统一纳入 `_observe`；形式化模型扩展至 `INV-01`..`INV-11` 并由双侧差分属性测试对齐。
- **影响**：33 路由错误码/状态/bodyLimit、损坏数据 500 fail-closed、作者配置与静态文件安全完全对齐 TS 基线；`mypy` + `ruff` 接入根门禁；行数与性能口径透明修正。
- **上下文处理**：`replace` 初版未修复快照的测试计数与行数结论，保留初审判 `No` → 修复 → 复审的演进原因。

## 交接结论

下一位 Agent 修改后端时直接改 `apps/server-py`。改动公开协议或数据形状时先改 `packages/contracts/src/*.ts`（Zod）与 `route-inventory.ts`，再运行 `pnpm openapi` 重新生成 `packages/contracts/openapi.json` 与 `src/generated/api.ts`（不要手编辑生成物），按需补充 Python `_semantic_issues` 跨字段规则，并重跑 `pnpm test`、`pnpm typecheck`（mypy + tsc）、`pnpm lint`（ruff + eslint）、`python3 -m formal.model_check` 与 production/container smoke。历史 TS 后端文件仅可从固定点 `1173a5d` 追溯，不再存在于工作区。
