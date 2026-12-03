# 领域不变量目录与有界形式化检验

## 方法与边界

- 参考模型：`formal/model_check.py`（`ReferenceModel`），仅依赖 Python 标准库（兼容 Python 3.9+）。
- 检验方式：从空作品及关键边界状态（待审批正文、已提案/已通过设定扩展）出发，对所有合法动作交错做**穷尽式广度优先状态空间探索**（有界模型检验，BMC）。
- 边界含义：在 `max_version=2`（每个产物桶最多 2 个版本）界限内**数学上穷尽**所有可达状态与交错；不声称对任意 TypeScript/Python 程序做无界全程序证明。实现与模型的一致性由 Task 4 起的模型差分属性测试保障。

## 不变量清单（代码落点 ↔ 形式化 ID）

| ID | 不变量 | 现有实现落点 | 破坏后果 |
|---|---|---|---|
| **INV-01** | 桶地址合法：`caption/creative/outline/setting` 无 `chapter`；`beat/prose` 必须带正安全整数 `chapter`；版本号为正安全整数 | `apps/server/src/store/invariants.ts` `assertBucketAddress`；`sqlite-schema.ts` CHECK | 产物错绑章节或版本回退 |
| **INV-02** | 版本严格单调且历史不可变：`append`/`save` 追加 `version+1` 与新 UUID；`finalize` 保持同 id/version；历史版本永不被后续写入改写 | `sqlite-store.ts` `appendArtifact` / `saveArtifact` / `finalizeArtifact`；部分唯一索引 | 历史证据丢失、A/B 比较错乱 |
| **INV-03** | 已通过 `beat`/`setting` 不可原地修改：不提供通过后编辑或退回 pending；更新只能追加新版本 | `invariants.ts` `assertDirectStatusAllowed`；专用 finalize | 已写入正文的基准事实被静默篡改 |
| **INV-04** | 创意稿单方向消费守卫：`outline`/`setting` 每次生成与提交时，其记录的 `creative` 输入版本必须 `approved` 且 `directions.length === 1`（后续上游重编不改写历史下游快照） | `consume-guards.ts` `creative` guard；`selectCreativeDirection`；`runEntry` inputs | 多方向歧义输入污染大纲 |
| **INV-05** | 正文审批保护：`approved` 正文必须非空；携带 `expectedHumanStatus: "pending"` 的迟到保存绝不能覆盖已 `approved` 的 head | `prose-review.ts` `reviewTarget`；`saveArtifact` 的 `expectedHumanStatus` | 审批前发出的自动保存覆盖作者刚通过的正文 |
| **INV-06** | 专用定稿入口：`setting`/`beat`/`prose` 只能通过各自专用命令审批；通用 `setStatus`/`approve` 必须拒绝 | `invariants.ts` `assertDirectStatusAllowed`；`pipeline.approve` | 绕过内容校验与上游关卡检查直接放行 |
| **INV-07** | 单作品生成互斥：同一作品同一时间至多一个生成/起章操作持有锁，成功/失败均在 `finally` 释放 | `pipeline.ts` `advancing` Set → 409 `advance-in-progress` | 并发 LLM 结果交错提交、版本空洞 |
| **INV-08** | 设定扩展对账：`approved` 扩展记录的 candidate 必须指向同作品某不可变 `approved` Setting 版本，其 `extensions = base.extensions + [ext]` 且 `inputs = [expectedBase]`；`pending/cancelled` 无 candidate；合法重放零写入 | `setting-extension.ts` `isValidApprovedExtensionCandidate`；`sqlite-store.ts` 同事务双写 | 扩展记录与正式设定脱节、重放重复追加 |
| **INV-09** | 章节上游已通过：存在 `beat` head ⇒ `outline`/`setting` head 为 `approved`；存在 `prose` head ⇒ `beat`/`setting` head 为 `approved`（普通推进不退化已通过上游） | `pipeline.ts` `getStateFromWork` 顺序推进；`regeneratePendingBeat` 关卡限制 | 下游基于未把关的上游生成 |
| **INV-10** | 生成提交无过期快照：LLM 等待期间不占数据库事务，但提交时必须重检输入上游 refs；正文重写还须重检目标 pending prose 的 `(id, version, status)` | `pipeline.ts` `runEntry` / `regeneratePendingProse` preconditions | 把旧输入/旧草稿上的模型结果提交到已变化的作品 |

## 检验证据与反例验证

运行：

```bash
python3 -m unittest formal.test_model_check -v
python3 -m formal.model_check
```

`max_version=2` 实测结果（`1173a5d` 基线协议）：

- **协议证明（`max_version=2`，单测默认）**：穷尽探索 **2,451 个可达状态、20,673 次状态迁移**，`exhausted = true`，**0 不变量违例**（约 0.1s）。
- **加深界限（`python3 -m formal.model_check --max-version 3 --max-states 300000`）**：穷尽探索 **296,850 个可达状态、2,703,483 次状态迁移**，`exhausted = true`，**0 不变量违例**（约 15.2s）。
- **变异反例**（故意移除一处保护，检验器必须给出最短反例）：
  1. 允许通用接口审批 Beat（`allow_generic_approve_beat`）→ 1 步命中 `INV-06`：`generic_set_status('beat', 'approved')`。
  2. 忽略 `expectedHumanStatus`（`allow_late_pending_save`）→ 2 步命中 `INV-05`：先 `finalize('prose', ...)` 再以 `pending` 基线 `save_prose` 覆盖。
  3. 生成提交跳过 CAS（`skip_commit_precondition`）→ 3 步命中 `INV-10`：`begin_generate('prose')` → 并发 `finalize('prose', ...)` → `commit_generate('prose')` 把重写结果覆盖到已审批正文上。
  4. 扩展 candidate 缺 `expectedBase`（`corrupt_extension_candidate`）→ 命中 `INV-08`。

## 建模过程中对齐的隐式约束

模型探索暴露了两处此前只散落在实现分支中的隐式规则，已显式纳入 `_can_generate`：
1. `advance()` 只运行定义顺序中第一个尚未 `approved` 的步骤，已通过的上游不会因后续 `advance` 退回 `pending`。
2. 当某章 `prose` 已存在时，普通章纲再生入口（`regeneratePendingBeat`）必须拒绝，只有显式的两阶段历史章重生（#21）才允许在严格前置下追加新 pending beat。
