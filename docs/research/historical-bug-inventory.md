# 历史 Bug 台账与属性测试映射（截至 `1173a5d`）

## 来源与分类规则

- 来源：`git log --no-merges` 全部 196 次提交中的 fix / review-fix / race / recovery / hardening 提交，GitHub 修复票（#25、#43、#46、#5、#10、#11、#67–#72）及对应 Wiki。
- 分类：
  - **P（属性/状态机属性测试）**：可用任意合法输入或命令序列表达普适定律（往返、单调性、幂等、无碰撞、CAS 保护、路径安全、互斥）。使用 `fast-check`（TS 契约/前端侧）与 `hypothesis`（Python 后端侧）。
  - **E（确定性回归测试）**：依赖特定 DOM 交互时序、外部 wire fixture、真实子进程信号或固定错误优先级顺序；保留并核对现有 Vitest 用例。
  - **N/A（非运行时行为）**：文案/术语、CSS 排版、文档结构；不强行包装为属性测试。

## 逐项台账

| 提交 / 票据 | 修复问题 | 现有回归测试 | 分类 | 属性定律 / 不适用理由 |
|---|---|---|---|---|
| `64456ab` (#2) | 领域词与 ADR 命名漂移 | `apps/server/test/store.test.ts`（历史） | N/A | 术语/文档对齐，非算法行为 |
| `cca33da` (#3a) | 空标题回退、去重、UI 词汇 | `store.test.ts`；Web 入口测试 | P | 任意空白/非空标题输入：trim 后为空则回退默认标题，非空保持原文且不产生控制字符 |
| `4ed74f9` (#10) | 关卡词汇、KnownError code 化、SKILL 输入协议 | `app.test.ts`、`pipeline.test.ts` | N/A + P | 文案属 N/A；错误分类属 P：任意内部错误映射后不含原始堆栈/密钥且 code 稳定 |
| `d89199a` (#11) | 未选定方向即消费 creative、`/approve` 绕过单方向选定、failed 读模型 | `apps/server/test/app.test.ts`、`pipeline.test.ts` | P | 任意 `directions.length !== 1` 的 creative 不得被下游消费；通用 approve 对 creative 必须拒绝或保持关卡契约 |
| `f5f7406` (#4) | 大纲弧线/剧情点生成与 ID 注入 | `apps/server/test/outline-step.test.ts`、`app.test.ts` | P | 任意弧线/剧情点草稿（含重复 ID、空 ID、新插入项）注入后 ID 全局唯一且已有合法 ID 不变 |
| #5 (`ca96896` 及后续) | Beat 序号 ID 复用、原始错误外泄、首次 Web advance 无限等待 | `beat-pipeline.test.ts`、`beat-diagnostics.test.ts` | P + E | Beat 卡片编辑/重排后服务端 ID 唯一稳定；错误日志脱敏为 P，页面等待时序为 E |
| `681c5db` (#25) | CLI `--help` 触发副作用、非法参数静默忽略 | `apps/cli/test/command-entry.test.ts`、`step-transport.test.ts` | P | 任意命令 + `--help`/`-h`：零网络/文件副作用且退出 0；任意未知 flag/多余位置参数：非零退出且不发起业务请求 |
| `8d309e1` (#43) | 自动切章丢失配置草稿与原请求 | `apps/web/src/pages/Workspace.config-navigation.test.tsx` | E | React 状态与导航时序耦合，保留确定性 DOM 回归 |
| `ed52c60` (#43) | 起章前章版本在初检后被并发更新仍提交 | `apps/server/test/chapter-start-baseline.test.ts` | P | 任意交错：请求 `expectedPreviousProse(Id/Version)` 与输入取样或提交时前章 head 不一致 ⇒ 必须拒绝且不追加产物 |
| `1fcb646` (#43) | 静态资源校验与读取路径解码不一致 | `apps/server/test/static-web.test.ts` | P | 任意编码/未编码、`..`、反斜杠、双重编码、symlink 路径：校验与打开必须使用同一规范路径且永不逃逸 webRoot |
| `b28d7ad` (#49 前置) | 旧材料写入无界且忽略错误 | `apps/web/test/api-contract.test.ts` | P + E | 超过上限的输入必拒绝（P）；错误提示为 E |
| `176d1b3` (#49) | 外部客户端推进作品时覆盖本地草稿 | `Workspace.material-guards.test.tsx`、`LegacyMaterial.recovery.test.tsx` | E | 前端多源状态合并时序，保留 DOM 回归 |
| `36f3551` (#49) | Beat 回读归属 Workspace | `Workspace.beat-compare.eval.test.tsx` | E | UI 状态归属，保留 DOM 回归 |
| `1be0892` (#46) | 并发首次建库偶发 `SQLITE_BUSY` 失败 | `apps/server/test/sqlite-initialization.test.ts`、`sqlite-process.test.ts` | P | N 个并发初始化进程：全部成功或仅可重试锁竞争有界重试后成功，最终 `user_version=5` 且结构精确一致 |
| `d17e677` (#51) | 未知 step record 破坏 schema | `apps/cli/test/step-transport.test.ts` | P | 任意畸形/未知 record 输入必须分类拒绝，不污染合法结果 schema |
| `90d7776` / `689c962` / `31b4c88` (#20) | Beat 变体回执、安全 record 路径与比较评估缺口 | `beat-variant-selection.eval.test.ts` | P | record-dir 路径必须私有不可覆盖；任意重放/篡改回执不得伪造已提交状态 |
| `d3d2eda` (#20) | Beat A/B 选择竞争与未知结果恢复 | `beat-variant-selection.eval.test.ts`、`beat-variant-cli.eval.test.ts` | P | 选择 `original` 仅当 `A.version = B.version - 1` 且 A/B 身份不同、内容精确匹配时追加 A-copy C；任何 head 变化必 409 零写入 |
| `51b713e` (backend review) | issues>128 截断计数、Beat 选择回执、传输未知写入回读 | `app.test.ts`、`validation-issues-entry.test.ts`、`step-transport.test.ts` | P | 任意 N 个校验问题：`issues.length === min(N,128)`，`issueCount === N`，`issuesTruncated === (N>128)` |
| `c755454` (#70 前置) | Setting 扩展第二次写入失败回滚 | `setting-extension.test.ts` | P | 扩展审批任意一步失败：Setting head 与 extension record 要么同时提交，要么完全不变 |
| `5c81ef5` | 独立 runner Setting 守卫顺序 | `isolated-runner.test.ts` | P + E | 任意非法输入组合：守卫优先级固定（schema → kind/chapter → 业务前置） |
| `09f7a8d` / `0c45371` | Vitest worker 并发与 CLI 冷启动 | CI 配置 / `cli.test.ts` | E | 测试基础设施约束，保留进程级用例 |
| `a9dec06` (#69) | 失败流水线状态恢复、快照与配置重复工作 | `apps/server/test/pipeline.test.ts`、`app.test.ts`、`author-config-pipeline.test.ts` | P | 失败后重试/配置不变时复用快照；任意失败不留下半提交 head；缓存有界且键含配置版本 |
| `a22f7c7` (#70) | Setting extension 重放未校验 candidate/base | `apps/server/test/setting-extension.test.ts`、`setting-extension-golden.test.ts` | P | 终态 record 重放：candidate 必须精确匹配同作品 approved Setting 历史版本、含相同 extension 与 expectedBase，否则拒绝/报损坏且零写入 |
| `eabbc88` (#71) | 独立 step worker 僵尸进程与信号回收 | `apps/cli/test/local-step-lifecycle.test.ts`、`step-lab-error.test.ts` | E + P | 真实子进程信号时序为 E；任意输入到错误分类的映射确定性为 P |
| `fb2e74a` (#72) | 静态同步 IO、缓存头与 listen 失败清理 | `static-web.test.ts`、`server-startup.test.ts` | P + E | 任意构建指纹文件名：`名称-≥8位hash.扩展名` 且成功 GET/HEAD ⇒ immutable 缓存；HTML/404/416 不继承（P）；EADDRINUSE 为 E |
| `9a75922` (#67) | 治理终审：静态双交换竞态与守卫 | `static-web-race.test.ts`、`static-web.test.ts`、`setting-extension.test.ts` | P + E | 目录/文件双交换下 realpath + inode 复核不一致 ⇒ 拒绝；竞态注入为 E，路径/身份判定纯函数为 P |
| `1d99cc0` / `c436725` (#75) | 简化后错误优先级回归（章节操作与三种 review） | `app.test.ts`、`beat-pipeline.test.ts` 等 | P | 任意同时违反多条前置的请求：错误码与 HTTP 状态必须等于规范优先级表的确定结果 |

## 属性测试落地索引（Task 10 评审后现行文件）

> 说明：Task 4 曾将 TS 差分套件放在 `apps/server/test/property/`，Task 9 删除 TS 后端时一并移除；双轴 review 发现后已在 Task 10 迁移并扩展到以下现行位置（表中原 `apps/server/test/**` 确定性回归已对应迁移至 `apps/server-py/tests/**`）。

1. **TS `fast-check` 纯契约属性**（`packages/contracts/test/property/contract-properties.property.test.ts`、`apps/cli/test/command-safety.property.test.ts`）：`managedAgentFileText` 包装、Zod `.trim()` 先行语义、未完成 `beatEditDraftSchema` vs 完整 `beatContentSchema`、未知字段拒绝、OpenAPI 33 操作唯一性、CLI `--help` 零副作用与严格参数。
2. **TS `fast-check` ↔ Python 参考模型跨语言差分**（`packages/contracts/test/property/model-differential.property.test.ts`，借助 `scripts/python-test-server.mjs` 启动真实 uvicorn 进程）：从 4 个 frontier 出发随机生成 12 类命令序列（`finalize`、`save_prose`、`select_creative`、`save_creative_draft`、`generic_set_status`、`propose/approve/cancel_extension`、`regenerate_pending_beat`、`regenerate_chapter_beat`、`select_beat_variant`、`start_next_chapter`），逐步比对错误码与 head `(version, humanStatus)`。
3. **Python `hypothesis` 纯函数/安全/并发/全 schema 属性**（`apps/server-py/tests/test_historical_properties.py`、`test_fast_validators.py`）：UTF-16 `truncate_seed` 前缀/预算/幂等、128 issues 截断计数与消息剥离、Beat/Setting/Outline ID 注入唯一性与伪造/重复拒绝、Skill YAML 重复键与 alias 拒绝、静态路径 containment 与指纹缓存头、遥测与日志密钥/prompt 脱敏、2–8 线程并发建库精确 v5 schema、131 个 schema 的 `fast_valid ↔ check_contract` 等价性。
4. **Python `hypothesis` 存储状态机差分与路由/运行时确定性回归**（`apps/server-py/tests/test_store_property.py`、`test_contract_parity_regressions.py`、`test_runtime_regressions.py`、`test_store.py`）：产物版本单调与历史不可变、专用 finalize、Prose `expectedHumanStatus` 防覆盖、生成提交 CAS（INV-10）、Setting extension 原子审批/取消与重放对账（INV-08）、#75 错误优先级表、命令 `command` 观测回执、未完成 Beat 再生、静态单次解码与 416 信封、LLM 总墙钟超时/围栏/取消传播、`A4N_SEED_DEMO`、外部写锁下事件循环不被冻结、v1–v5 迁移幂等与未知结构拒绝。
5. **CLI 录制恢复**（`apps/cli/test/step-record-meta-failure.test.ts` + `apps/server-py/tests/test_runner.py`）：`result.json` 已发布而 `meta.json` 最终替换失败时保留已发布结果并由 `markStepRecordUnknown` 标记 `incomplete`，不覆盖成功产物。
