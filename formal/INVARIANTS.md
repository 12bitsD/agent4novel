# 领域不变量目录与有界形式化检验

## 方法与边界

- 参考模型：`formal/model_check.py`（`ReferenceModel(boundary="route" | "store")`），仅依赖 Python 标准库。
- 检验方式：从空作品及关键边界状态（待审批正文、已提案/已通过设定扩展、第一章正文已通过）出发，对所有合法动作交错做**穷尽式广度优先状态空间探索**（有界模型检验，BMC），并对**所有迁移（含失败/拒绝迁移）**检查后置不变量。
- 边界含义：在 `max_version=2`（每个产物桶最多 2 个版本）界限内**数学上穷尽**所有可达状态与交错；`max_version=3` 在新增章纲重规划/A-B 命令后状态空间超过 100 万，在 100 万状态界限内做有界探索。不声称对任意 Python 程序做无界全程序证明；实现与模型的一致性由 TS `fast-check`（驱动真实 Python 服务）与 Python `hypothesis` 状态机差分测试保障。

## 不变量清单（Python 实现落点 ↔ 形式化 ID）

以下路径均位于 `apps/server-py/src/agent4novel_server/`（原 TS `apps/server/src/**` 已由 Wiki 076 移除）。

| ID | 不变量 | 现行实现落点 | 破坏后果 |
|---|---|---|---|
| **INV-01** | 桶地址合法：`caption/creative/outline/setting` 无 `chapter`；`beat/prose` 必须带正安全整数 `chapter`；版本号为正安全整数 | `contracts.py` `assert_bucket_address` / `validate_artifact`；`sqlite_schema.py` CHECK | 产物错绑章节或版本回退 |
| **INV-02** | 版本严格单调且历史不可变：`append`/`save` 追加 `version+1` 与新 UUID；`finalize` 保持同 id/version；历史版本永不被后续写入改写 | `store.py` `append_artifact` / `save_artifact` / `finalize_artifact`；部分唯一索引 | 历史证据丢失、A/B 比较错乱 |
| **INV-03** | 已通过 `beat`/`setting` 不可原地修改：不提供通过后编辑或退回 pending；更新只能追加新版本 | `contracts.py` `assert_direct_status_allowed`；专用 finalize | 已写入正文的基准事实被静默篡改 |
| **INV-04** | 创意稿单方向消费守卫：`outline`/`setting` 每次生成与提交时，其记录的 `creative` 输入版本必须 `approved` 且 `directions.length === 1`（后续上游重编不改写历史下游快照） | `pipeline.py` `_guard_ok` / `_inputs_for`；`select_creative` | 多方向歧义输入污染大纲 |
| **INV-05** | 正文审批保护：`approved` 正文必须非空；携带 `expectedHumanStatus: "pending"` 的迟到保存绝不能覆盖已 `approved` 的 head | `pipeline.py` `_prepare_prose_review`；`store.py` `save_artifact` 的 `expected_human_status` | 审批前发出的自动保存覆盖作者刚通过的正文 |
| **INV-06** | 专用定稿入口：`setting`/`beat`/`prose` 只能通过各自专用命令审批；通用 `set_status`/`approve` 必须拒绝；路由层通用 `creative` 审批返回 `direction-not-selected` | `contracts.py` `assert_direct_status_allowed`；`pipeline.py` `approve`；`app.py` `generic_approve` | 绕过内容校验与上游关卡检查直接放行 |
| **INV-07** | 单作品生成互斥与锁释放：同一作品同一时间至多一个生成/起章/再生操作持有锁，成功、失败、取消（`CancelledError`）均在 `finally` 释放 | `pipeline.py` `_acquire` / `finally: self._advancing.discard(...)`；`llm.py` 透传取消 | 并发 LLM 结果交错提交，或失败后作品永久死锁 |
| **INV-08** | 设定扩展对账：`approved` 扩展记录的 candidate 必须指向同作品某不可变 `approved` Setting 版本，其 `extensions = base.extensions + [ext]` 且 `inputs = [expectedBase]`；`pending/cancelled` 无 candidate；record 与内层 request 一致；合法重放零写入 | `setting_extension.py` `is_valid_approved_extension_candidate`；`contracts.py` `_semantic_issues("settingExtensionProposalRecordSchema")`；`store.py` 同事务双写 | 扩展记录与正式设定脱节、重放重复追加 |
| **INV-09** | 章节上游把关：存在 `beat` head ⇒ `outline`/`setting` head 为 `approved`；存在 `prose` head ⇒ `setting` head 为 `approved`，且 `beat` head 为 `approved` 或其版本链中存在已 `approved` 的把关基准版本（允许在已把关章上做连续 pending 重规划） | `pipeline.py` `get_state_from_work`；`regenerate_beat` 的普通/两阶段分支限制 | 下游基于未把关的上游生成 |
| **INV-10** | 生成提交无过期快照：LLM 等待期间不占数据库事务，但提交时必须重检输入上游 refs（不一致 → `upstream-changed`）；正文重写还须重检目标 prose 的 `(id, version, status)`（同桶变化 → `version-conflict`） | `pipeline.py` `_run_entry` / `regenerate_prose` preconditions；`store.py` `_assert_preconditions` | 把旧输入/旧草稿上的模型结果提交到已变化的作品 |
| **INV-11** | 起章前章基线 CAS：开始第 2 章必须绑定第 1 章当前已 `approved` 且消费当前 beat 的 prose `(id, version)`；若作者通过后再编辑使前章 prose head 前进，旧基线起章必须 `version-conflict` 零写入；已起章重放幂等返回 `awaiting-approval` | `pipeline.py` `start_chapter`；`store.py` 事务 preconditions | 基于过期前章正文生成下一章章纲 |

## 检验证据与反例验证（2026-12-04 评审后模型）

运行：

```bash
python3 -m unittest formal.test_model_check -v
python3 -m formal.model_check
python3 -m formal.model_check --max-version 3 --max-states 1000000
```

- **协议穷尽证明（`max_version=2`）**：穷尽探索 **6,253 个可达状态、59,267 次状态迁移**，`exhausted = true`，**0 不变量违例**。
- **加深界限（`max_version=3`，上限 100 万状态）**：探索 **1,000,000 个可达状态、8,787,916 次状态迁移**，**0 不变量违例**；因新增章纲重规划/A-B 选择命令扩展了状态空间，触及 100 万上限（`exhausted = false`，非违例）。
- **6 类注入变异全部产出最短反例（≤4 步）**：
  1. `allow_generic_approve_beat` → 1 步命中 `INV-06`：`generic_set_status('beat', 'approved')`。
  2. `allow_late_pending_save` → 1 步命中 `INV-05`：`<chapter1-approved>` 后以 `pending` 基线 `save_prose` 覆盖已通过正文。
  3. `skip_commit_precondition` → 3 步命中 `INV-10`：`begin_generate('prose')` → 并发 `finalize('prose', ...)` → `commit_generate('prose')`。
  4. `corrupt_extension_candidate` → 命中 `INV-08`（candidate 缺 `expectedBase` 输入引用）。
  5. `leak_lock_on_stale_commit` → 3 步命中 `INV-07`：`begin_generate('prose')` → 并发 `finalize` → `commit_generate('prose') -> version-conflict` 后未释放锁。
  6. `skip_chapter_baseline_cas` → 2 步命中 `INV-11`：`<chapter1-approved>` → `save_prose(..., 'approved', True)` 推进前章正文 → 用旧版本 `start_next_chapter`。

## 形式化检验过程中发现并修正的隐式约束

1. **生成锁必须在失败/拒绝迁移上同样释放**：原检查器只检查 `outcome == "ok"` 的后置状态，漏掉了失败路径泄锁；现对所有迁移检查后置不变量。
2. **章纲 A/B 选择仅适用于 `pending` 紧邻前驱**：不能通过 A/B 选择回滚到已 `approved` 的 beat v1；且先检查 `getState` 的 `pendingGate == beat`（否则 `beat-gate-not-ready`）再比对版本。
3. **连续章重规划的 `INV-09` 精确化**：`max_version=3` 探索给出反例 `<chapter1-approved>` → `regenerate_chapter_beat(1,1)` → `regenerate_pending_beat(2)`（beat v3 pending，紧邻前驱 v2 为 pending）。核对 TS/Python 实现确认这是合法的连续重规划，因此将 `INV-09` 从「紧邻前驱必须 approved」精确化为「beat 版本链中存在已 approved 的把关基准版本」，并补入单测。
4. **两阶段章重生缺失 head 的优先级**：当目标章 beat/prose 不存在时，`chapterBeatPair` 按 `(id, version)` 判 `version-conflict` 而非 `beat-gate-not-ready`（由跨语言 `fast-check` 差分测试对齐）。
