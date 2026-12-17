# 编排层：Vercel AI SDK + 薄 DIY workflow（不上重型框架）

> 状态：部分由 [ADR-0004](./0004-python-fastapi-backend.md) 取代（2026-12-04）。「不采用重型编排框架、固定 6 步薄流水线 + 应用层关卡 + SQLite 落库」的核心决定继续有效；具体运行时已从 Vercel AI SDK v7 + TypeScript 迁移为 Python `Pipeline`（`pipeline.py`）+ `httpx` OpenAI-compatible `ModelRuntime`（`llm.py`）。以下保留原选型论证供追溯。

agent4novel 的编排层采用 Vercel AI SDK v7 作为模型/prompt/tool 层，另加自己维护的薄 TypeScript workflow——每步一个纯函数、产物落 SQLite、关卡在应用层 approve/reject。不采用 LangGraph / CrewAI / Mastra / OpenAI Agents SDK 作为编排层：固定 6 步流水线 + 人关卡使"持久化/恢复"基本免费，而这些框架各自带来 Python 割裂、Enterprise 门槛或 `ee/` 授权拆分。依据见 docs/research/agent-tech-stack.md。
