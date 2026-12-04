# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

```bash
uv sync --directory apps/server-py --frozen  # Python 3.13 backend deps (FastAPI + httpx + jsonschema)
pnpm install          # pnpm workspaces (apps/cli, apps/web + packages/contracts)
pnpm dev              # Python FastAPI server :8787 + web :5173 (vite), in parallel
pnpm test             # pytest + hypothesis, formal model check, vitest + fast-check; never networked
pnpm typecheck        # mypy (apps/server-py) + tsc (contracts, cli, web)
pnpm lint             # ruff (Python + formal) + eslint (TS)
pnpm build            # regenerate TS types from OpenAPI + build web
pnpm openapi          # deterministically export Zod contracts -> packages/contracts/openapi.json -> TS types
pnpm -s cli <cmd>     # CLI for driving the whole pipeline (or ./apps/cli/bin/a4n, cleaner stdout)
```

The project ships an end-to-end operating skill at `.claude/skills/agent4novel-drive/SKILL.md`. Read it before starting the app, changing model configuration, running CLI cases, or diagnosing LLM failures.

Before planning, implementing, debugging, or reviewing existing behavior, use `.claude/skills/agent4novel-wiki/SKILL.md` to locate the minimum relevant ticket context (start with `docs/wiki/076-python-backend-migration.md` for backend/contract work). Use the same skill when creating or updating `docs/wiki/` so design intent and change reasons survive implementation.

Run a single test: `uv run --directory apps/server-py pytest tests/test_pipeline.py`, `python3 -m unittest formal.test_model_check -v`, or `pnpm --filter @agent4novel/contracts exec vitest run test/openapi-contract.test.ts` (also `@agent4novel/web`, `@agent4novel/cli`).

Model runtime rules live in `docs/wiki/016-model-runtime-provider-config.md` (runtime implementation moved to Python in Wiki 076); use the Wiki skill to read only the relevant configuration, provider, credential, URL, or timeout section. Never put a credential inline in a command or print `.env.local`.

## Architecture

Monorepo: `apps/server-py` (Python 3.13 + FastAPI + `sqlite3` + `httpx`, the only backend, ADR-0004), `packages/contracts` (Zod schemas + deterministic OpenAPI 3.1 exporter `src/openapi.ts` → `openapi.json` → `src/generated/api.ts`), `apps/web` (React 19 + Vite, OpenAPI-typed `rpc-client.ts`), `apps/cli` (Node/TS CLI; `run-step` delegates to `agent4novel_server.runner`), and `formal/` (stdlib bounded model checker). The old TypeScript backend `apps/server` was removed in Wiki 076.

The system is a **human-in-the-loop pipeline**: machines generate, the author gates everything. Three core pieces:

- **Pipeline** (`apps/server-py/src/agent4novel_server/pipeline.py`) — the orchestrator and the only owner of flow control. Steps run in fixed `production_definition()` order (`caption` → `creative` → `outline` → `setting` → `beat` → `prose`, repeating per chapter). Each entry declares `outputKind`, `consumes` (latest upstream version must be `approved`), and optional `gateAfter` (lands `pending`, blocks downstream until approved). Stage (`ready | blocked | awaiting-approval | complete`) is **derived from artifact status**, not stored. `advance()` runs auto-approved steps until the next gate under a per-work mutex, and returns an exhaustive outcome (`advanced | awaiting-approval | complete | failed`). Blocking SQLite/fsync calls are offloaded to worker threads so the event loop stays responsive.
- **Steps & ModelRuntime** (`steps.py`, `llm.py`) — contract-bound generations. Prompts live in `agent4novel_server/skills/<step>/SKILL.md` (ADR-0002). `ModelRuntime` calls OpenAI-compatible `/chat/completions` via pooled `httpx` (`stream: true` with SSE/JSON auto-detection, Markdown fence stripping, JSON mode + compiled contract validation, total wall-clock `asyncio.timeout`, `maxRetries=0`, redacted telemetry).
- **Contracts & Artifacts** (`contracts.py`, `store.py`, `app.py`) — `contracts.py` compiles `openapi.json` into fast native predicates (`fast_valid`) preserving Zod `.trim()`, UTF-16 lengths, `\Z` regexes, `date-time` and all cross-field `superRefine` rules, falling back to an extended `jsonschema` validator for `issues`. `SqliteStore` (SQLite v5, single implementation for file and `:memory:`) enforces append-only version chains keyed by `{kind, chapter?}` and transactional CAS preconditions. `app.py` validates outbound responses against the route's OpenAPI schema.

Tests use `fake_steps()` (demo mode), `httpx.MockTransport`, and temporary SQLite directories, and never call a real provider.

## Data model

`docs/schema.md` is the single source of truth. Artifact kinds map 1:1 to pipeline nodes: `caption` (提炼稿: inputStage + summary + elements + gaps), `creative` (创意稿: `directions[]` of hint-level packs with server-injected `directionId`), `outline`, `setting` (per-work), `beat`, `prose` (per-chapter). Invariants: per-work kinds never have `chapter`; per-chapter kinds always do. 卖点/梗概 are **not** standalone artifacts — they live inside a creative pack (`hook`/`payoffs`/`synopsis`).

## Documentation conventions (this repo is docs-for-agents)

- `CONTEXT.md` — domain glossary. Use its exact terms (脑洞, 卖点, 梗概, 大纲, 章纲, 正文, 设定, 关卡…); each entry lists forbidden synonyms — don't introduce them.
- `docs/wiki/NNN-<slug>.md` — per-ticket engineering context: original purpose, technical/code landing, reasons for changes, and the handoff boundary. Use the Wiki skill for selective reading and updates; verify current executable behavior in code and tests.
- `docs/adr/` — irreversible decisions; new ones become new ADRs, wiki only links.
- `docs/agents/ticket-completion-checklist.md` — canonical gate from ticket scope and TDD planning through review, PR/merge, and remote verification. Read it before starting, reviewing a candidate or attestation, or completing a ticket.
- Issues are managed via `gh` CLI with five canonical triage labels (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`); see `docs/agents/`.

## Language

Code identifiers and user-facing English docs are English; domain docs (CONTEXT.md, schema.md, wiki) are Chinese, and code comments are often Chinese. Match the language of the file you're editing. Keep README.md (English) and README.zh-CN.md in sync.
