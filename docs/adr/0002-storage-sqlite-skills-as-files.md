# 存储：SQLite 存作品产物，prompt/skill 存 SKILL.md 文件

> 状态：Accepted；SQLite 驱动细节由 [ADR-0004](./0004-python-fastapi-backend.md) 更新（2026-12-04）：Node `better-sqlite3` 已替换为 Python 标准库 `sqlite3`（`apps/server-py/src/agent4novel_server/sqlite_schema.py` / `store.py`），SQLite v5 物理 schema 与迁移不变；`SKILL.md` 文件形态继续有效，现位于 `apps/server-py/src/agent4novel_server/skills/`。

创作产物（脑洞/卖点/梗概/大纲/章纲/正文/设定）存单文件 SQLite（现使用 Python 标准库 `sqlite3`；原为 better-sqlite3），带 version 与 human_status 列支撑关卡。prompt/skill 是 config-as-code，存为遵循 Agent Skills 规范的 SKILL.md 文件而非数据库行，使"坏例 → 改 skill → 重跑步骤"的迭代闭环成为纯文件操作。
