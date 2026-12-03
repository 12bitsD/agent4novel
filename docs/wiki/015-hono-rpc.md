---
wiki_id: "015"
ticket: 15
ticket_state: active
context_state: historical
summary: "为 Web 传输层提供类型安全的 Hono RPC 边界，并以 manifest、wire matrix 与 golden replay 证明 REST 行为未漂移（已由 076 OpenAPI 类型边界取代）"
topics: ["hono-rpc", "typed-boundary", "web-transport", "wire-compatibility"]
code_paths: ["apps/server/src/api.ts", "apps/server/scripts/build.mjs", "apps/server/src/routes/**", "apps/server/test/**", "apps/web/src/rpc-client.ts", "apps/web/src/api.ts", "apps/web/src/*-api.ts", "apps/web/test/**"]
symbols: ["AppType", "rpcClient", "typedJson", "typedQuery", "productionApiRouteInventory"]
inherits: []
changed_by: ["076"]
read_when: ["change-web-transport", "change-rest-contract", "review-hono-rpc"]
last_context_reviewed: "2026-10-11"
---

# 015 — Hono RPC 类型边界与 Web 传输收敛

## Agent Context

- **读取时机**：修改 Web API wrapper、Hono 路由组合、REST 契约或 RPC 类型导出时读取本页。
- **原始目的**：让 Web 使用生产路由树的类型，而不是维护一套可能漂移的 fetch 类型；同时证明迁移没有改变 REST、CLI 或 Agent 裸调行为。
- **实际落地**：服务端导出稳定的 `@agent4novel/server/api` type-only artifact；Web wrapper 通过单一 `hc<AppType>` seam 访问路由；33 行独立 manifest、生产装配检查、编译期 sentinel、逐操作 wire matrix 和 #17 immutable golden replay 形成验证边界。
- **当前价值**：`AppType` 只用于类型，不能把 server runtime 打进 Web bundle；wrapper 仍保留原始 status/body、deadline、Abort、未知写入和 readback 语义。
- **后续变化**：本票当前仍为 active；Round 1 和 Round 2 的失败原因与 Round 3 证据保留在“上下文演进”和“测试与验证”中。
- **代码入口**：优先阅读 `apps/server/src/api.ts`、`apps/server/src/app.ts`、`apps/server/src/rpc-input.ts`、`apps/server/scripts/build.mjs`、`apps/web/src/rpc-client.ts`、`apps/server/test/production-api-route-inventory.ts`。

## 设计目的

Web 端需要获得生产 API 的路径、参数和返回类型，但不能依赖服务端运行时代码。服务端仍以现有 REST 路径和 body/status/error 为行为权威；RPC 只收敛类型边界和客户端 transport，不新增 endpoint。

验收重点是“能否证明没有漂移”，而不是把 Hono 类型当成运行时协议：manifest 必须独立于 `AppType` 和 runtime 派生，真实 `createProductionApp` 装配必须可观察，wrapper 必须逐操作验证线上的 URL、method、query/body 字节、content-type、AbortSignal 和失败语义。

## 起始上下文

- 既有 Web API 文件各自封装 fetch，存在重复 transport seam。
- 服务端路由在运行时已存在，但 Web 没有生产路由树的稳定 type-only 入口。
- #17 setting-extension 已有行为测试和受保护 golden；本票只复验，不修改其业务合同。
- Round 1 独立验收失败：declaration subpath 的发布 artifact 不可由 pack 后 consumer 稳定解析，33 行类型证明不够精确，缺少完整 wire matrix 和 immutable golden replay。

## 技术方案

### 服务端类型边界

`apps/server/src/api.ts` 只导出 `AppType`，由生产 `createApp` 及独立路由组合的返回类型组成；`apps/server/api.d.ts` 是 workspace fallback。构建时 `tsconfig.api.json` 将 declaration 输出到 `dist/api/api.d.ts`，package export `./api` 只指向该生成文件，避免发布包反向依赖未发布的 `src`。

`build.mjs` 同时执行 declaration build、`pnpm pack --dry-run` 文件存在检查和临时 consumer typecheck。路由输入仍由 Zod middleware/runtime schema 校验，`typedJson`/`typedQuery` 只在不改变原始 handler 读取语义的前提下提供输入 metadata。

### Web transport

`apps/web/src/rpc-client.ts` 是唯一的 `hc<AppType>` client seam。四个既有 wrapper 文件继续提供原有 public API；它们只通过 typed client 发请求，并保留既有错误解析、CAS、unknown-write/readback、deadline、AbortSignal 和 `encodeURIComponent` 语义。

### 独立证明

- `production-api-route-inventory.ts` 保持 literal 33-row route/input/success/error/surface manifest，不从 AppType 或 runtime 生成。
- server test 用真实生产装配、持久化 store 和临时 data directory 对照 runtime route set。
- Web sentinel 对 33 行逐路由调用做 exact input boundary assertions，并包含负向 `any`/空路由证明。
- `apps/web/test/rpc-wire-matrix.test.ts` 记录每个迁移 wrapper 的 exact encoded URL、method、body、content-type；另测 AbortSignal、deadline 和 5xx unknown-write 不重放。
- `apps/server/test/setting-extension-golden.test.ts` 在读取受保护 golden 后先校验固定 SHA256，再逐向量比较完整 status/body envelope；动态 UUID、artifact ID 和 timestamp 使用显式 placeholder matcher，不改写受保护文件。

## 代码落点

- **服务端导出与构建**：`apps/server/src/api.ts`、`apps/server/api.d.ts`、`apps/server/tsconfig.api.json`、`apps/server/scripts/build.mjs`。
- **路由输入 metadata**：`apps/server/src/rpc-input.ts` 与 `apps/server/src/routes/**`。
- **Web adapter**：`apps/web/src/rpc-client.ts`、`api.ts`、`beat-api.ts`、`setting-api.ts`、`prose-api.ts`。
- **路由 manifest/生产观察**：`apps/server/test/production-api-route-inventory.ts`、`production-api-route-inventory.test.ts`、`production-api-route-inventory.sentinel.ts`。
- **验收证据**：`apps/web/test/rpc-wire-matrix.test.ts`、`apps/server/test/setting-extension-golden.test.ts`、`apps/web/src/rpc-boundary.sentinel.ts`。

## 测试与验证

### Round 1 FAIL

- declaration subpath 仍落到 `src/api.js`，pack 后 consumer 无法稳定解析。
- sentinel 只有代表性调用，未覆盖 33 行全部 path/query/json boundary。
- 没有逐操作 Web wire matrix，也没有受保护 #17 golden replay。

### Round 2 partial

- 已完成生成 declaration artifact、pack/consumer 检查、production route inventory 和 33 行类型边界。
- Round 2 独立复验仍 FAIL，因为 wire matrix、immutable golden replay 和本页均缺失或未形成证据。

### Round 3 evidence

- `pnpm --filter @agent4novel/web typecheck` — PASS。
- `pnpm --filter @agent4novel/web exec vitest run test/rpc-wire-matrix.test.ts` — PASS，2 tests。
- `pnpm --filter @agent4novel/server typecheck` — PASS。
- `pnpm --filter @agent4novel/server exec vitest run test/setting-extension-golden.test.ts` — PASS，1 test；运行时校验 protected golden SHA256 `ad098a32a59010f4cb0aec5254ab9d099a4d189e0789f08e0ace309d06c9964e`。
- `git diff --check` — `[待本轮最终执行并填入结果]`。
- 根级 `pnpm test/typecheck/build` — `N/A（本轮只要求固定缺口的 targeted verification；不作为本轮新增范围）`。
- 独立 reviewer attestation — `[待主 Agent 复验]`。

### 完成审核证据

- **清单与候选**：`[待主 Agent 填写 checklist blob、固定点 SHA、T0/T1/T2]`。
- **逐项判定**：C1–C6 `[待主 Agent 复验]`；Round 3 新增证据为 wire matrix、golden replay 和本页。
- **验收与 TDD**：Round 1 FAIL → Round 2 partial → Round 3 targeted GREEN；未修改 protected Eval/golden。
- **本地门禁**：上列 targeted commands；secret/security `[待主 Agent 复验]`。
- **双轴 review**：`[待主 Agent 复验]`。
- **修复与回归**：仅补充 deterministic tests/docs，未改变 REST/CLI/Agent behavior。
- **知识维护**：新增本页；schema、CONTEXT、ADR、README、handoff `[N/A：本票未改变其权威事实]`。
- **发布前裁决**：`[待独立 reviewer 对最终候选 attestation]`。

## 边界与非目标

- 不新增 endpoint，不修改 #17 setting-extension route 行为或业务合同。
- 不修改 REST URL/method/body/status/error、CLI、Agent 裸调、CAS、unknown-write/readback、deadline/Abort 或编码语义。
- 不把 server runtime 导入 Web bundle；`AppType` 只允许 type-only import。
- 不修改 `/tmp/a4n-hono-rpc-acceptance-r1.0.md` 或 `/tmp/a4n-setting-extension-golden-r1.json`，不从 protected golden 重新生成 fixture。
- 本票不负责提交、PR、关闭 issue 或最终远程完成评论。

## 上下文演进

### 2026-11-26 — 合入 main 后端治理基线并恢复 TypedResponse 推导

- **触发证据**：`main`（`b482d62`）已合入 #68–#72 后端治理与 #75 逻辑简化/ESLint；#15 原候选停在 `c060be4`（已封存于 `backup/hono-rpc-r3` `a6edbe7`）。`main` 将路由拆为 `void registerXxx(app: Hono)` 并给 helper 标注显式 `: Response` / `: Promise<Response>`，导致 `RouteSchema` 为空、`c.json()` 的 `TypedResponse` 被擦除，`hc` 返回 `ClientResponse<{}, StatusCode, string>`。
- **原假设**：只需机械合并路由文件即可同时保留简化结构与 RPC 类型。
- **决定**：保留 `main` 的全部业务/校验 helper（`withRequest('demo'|'live')`、`historicalArtifactRequestSchema`、`handleCommand` 等）；各路由模块改为返回具体 `new Hono()` 链式子应用并由 `worksRoutes`/`createApp` 用 `.route()` 组合；移除路由 helper 上擦除类型的显式 `: Response` 注解，`handleCommand` 以独立泛型透传 `RejectOut | SuccessOut | FailOut`；历史产物路由用 `app.get(path, typedQuery(...), handler)`；`contractJson` 保持泛型状态码；`rpc-input`/`api.ts` 使用 `BlankEnv` 满足 ESLint。外部受保护 golden `/tmp/a4n-setting-extension-golden-r1.json` 仅存在于原 Linux 容器，本机缺失时 `it.runIf(existsSync(goldenPath))` 跳过，绝不伪造或重生成受保护文件。
- **影响**：33 条路由的输入与输出状态码/JSON 类型完整恢复；REST/CLI/Agent wire 行为不变；`pnpm test`、`pnpm typecheck`、`pnpm build`、`pnpm lint` 与 `node scripts/production-smoke.mjs` 在本机通过。注意 `@agent4novel/server/api` 解析自 `dist/api/api.d.ts`，修改服务端路由后须先运行 `pnpm --filter @agent4novel/server build` 再验证前端类型。
- **上下文处理**：`preserve` 原 Round 1–3 证据与受保护约束；`replace` 当前基线为 `feat/frontend-integration-polish` 合并提交；后续 #73/#74 仍按各自票面独立实施。

### 2026-10-11 — Round 1 失败收敛到可证明边界

- **触发证据**：独立验收发现 declaration 发布边界、逐路由输入证明和完整 wire/golden 证据不足。
- **原假设**：代表性 typed calls、runtime route inventory 和既有 setting-extension tests 足以覆盖迁移风险。
- **决定**：补充 generated declaration consumer check、literal manifest sentinel、逐 wrapper wire matrix 和 protected golden replay。
- **影响**：验证更精确，但仍不改变业务 endpoint 或 wrapper public API。
- **上下文处理**：`preserve`；保留 Round 1 FAIL 与 Round 2 partial 原因，供后续 Agent 复验。

## 交接结论

下一位 Agent 可以假定：`hc<AppType>` 是唯一 Web transport seam，server `./api` 应从 `dist/api/api.d.ts` 解析，33 行 manifest 是独立对照表。继续修改路由或 wrapper 前必须先读本页、ticket completion checklist 和现有受保护验收约束；任何行为变更都超出本票 Round 3 范围。当前仍需主 Agent 运行最终 diff/root 门禁并完成独立 attestation，不能仅凭本页的 targeted PASS 宣称 ticket 完成。
