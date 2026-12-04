from __future__ import annotations

import os
import re
import sqlite3
import time
from typing import Any

from .errors import SqliteInitializationError, UnsupportedDatabaseError

SCHEMA_V1 = [
    ("table", "works", """CREATE TABLE works (
    id TEXT PRIMARY KEY NOT NULL,
    title TEXT NOT NULL,
    seed TEXT NOT NULL,
    config TEXT NOT NULL CHECK (json_valid(config)),
    created_at TEXT NOT NULL
  ) STRICT"""),
    ("table", "artifacts", """CREATE TABLE artifacts (
    id TEXT PRIMARY KEY NOT NULL,
    work_id TEXT NOT NULL REFERENCES works(id),
    kind TEXT NOT NULL CHECK (
      kind IN ('caption','creative','outline','setting','beat','prose')
    ),
    chapter INTEGER,
    version INTEGER NOT NULL CHECK (version BETWEEN 1 AND 9007199254740991),
    content TEXT NOT NULL CHECK (json_valid(content)),
    human_status TEXT NOT NULL CHECK (human_status IN ('pending','approved')),
    created_at TEXT NOT NULL,
    inputs TEXT CHECK (inputs IS NULL OR json_valid(inputs)),
    CHECK (
      (kind IN ('caption','creative','outline','setting') AND chapter IS NULL)
      OR (
        kind IN ('beat','prose') AND chapter IS NOT NULL
        AND chapter BETWEEN 1 AND 9007199254740991
      )
    )
  ) STRICT"""),
    ("index", "artifact_work_version", "CREATE UNIQUE INDEX artifact_work_version ON artifacts(work_id, kind, version) WHERE chapter IS NULL"),
    ("index", "artifact_chapter_version", "CREATE UNIQUE INDEX artifact_chapter_version ON artifacts(work_id, kind, chapter, version) WHERE chapter IS NOT NULL"),
]

ADDITIONS_V2 = [
    ("table", "author_configs", """CREATE TABLE author_configs (
    work_id TEXT NOT NULL REFERENCES works(id),
    revision INTEGER NOT NULL CHECK (revision BETWEEN 1 AND 9007199254740991),
    request_id TEXT NOT NULL,
    expected_revision INTEGER NOT NULL,
    document TEXT NOT NULL CHECK (json_valid(document)),
    PRIMARY KEY (work_id, revision), UNIQUE (work_id, request_id)
  ) STRICT"""),
    ("table", "agent_files", """CREATE TABLE agent_files (
    id TEXT PRIMARY KEY NOT NULL,
    work_id TEXT NOT NULL REFERENCES works(id),
    metadata TEXT NOT NULL CHECK (json_valid(metadata))
  ) STRICT"""),
]

ADDITIONS_V3 = [
    ("table", "bad_examples", """CREATE TABLE bad_examples (
    id TEXT PRIMARY KEY NOT NULL,
    work_id TEXT NOT NULL REFERENCES works(id),
    chapter INTEGER NOT NULL CHECK (chapter BETWEEN 1 AND 9007199254740991),
    record TEXT NOT NULL CHECK (json_valid(record)),
    request TEXT NOT NULL CHECK (json_valid(request))
  ) STRICT"""),
    ("index", "bad_example_work_chapter", "CREATE INDEX bad_example_work_chapter ON bad_examples(work_id, chapter)"),
]

ADDITIONS_V4 = [
    ("table", "setting_extension_proposals", """CREATE TABLE setting_extension_proposals (
    work_id TEXT NOT NULL REFERENCES works(id),
    request_id TEXT NOT NULL,
    record TEXT NOT NULL CHECK (json_valid(record)),
    PRIMARY KEY (work_id, request_id)
  ) STRICT"""),
]

ADDITIONS_V5 = [
    ("index", "artifact_work_head", "CREATE INDEX artifact_work_head ON artifacts(work_id, kind, chapter, version)"),
    ("index", "agent_file_work", "CREATE INDEX agent_file_work ON agent_files(work_id)"),
]

SCHEMA_VERSIONS = [SCHEMA_V1, ADDITIONS_V2, ADDITIONS_V3, ADDITIONS_V4, ADDITIONS_V5]
EXPECTED_SCHEMAS: list[list[tuple[str, str, str]]] = []
for _addition in SCHEMA_VERSIONS:
    EXPECTED_SCHEMAS.append((EXPECTED_SCHEMAS[-1] if EXPECTED_SCHEMAS else []) + _addition)
ALL_SCHEMA_OBJECTS = EXPECTED_SCHEMAS[-1]

RETRYABLE_BUSY_CODES = frozenset({"SQLITE_BUSY", "SQLITE_BUSY_RECOVERY", "SQLITE_BUSY_SNAPSHOT", "SQLITE_BUSY_TIMEOUT"})


def _normalize(sql: str) -> str:
    return re.sub(r"\s+", " ", sql).strip()


def _sqlite_error_code(error: BaseException) -> str | None:
    return getattr(error, "sqlite_errorname", None)


def open_sqlite_file(path: str) -> sqlite3.Connection:
    if path != ":memory:":
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.close(fd)
        except FileExistsError:
            pass
    try:
        conn = sqlite3.connect(path, timeout=5.0, isolation_level=None, check_same_thread=False)
        conn.row_factory = sqlite3.Row
    except sqlite3.Error as err:
        raise SqliteInitializationError("open", _sqlite_error_code(err), 1, False) from err
    try:
        initialize_sqlite_database(conn, in_memory=(path == ":memory:"))
        conn.execute("PRAGMA busy_timeout = 5000")
        return conn
    except BaseException as err:
        conn.close()
        if isinstance(err, (UnsupportedDatabaseError, SqliteInitializationError)):
            raise
        raise SqliteInitializationError("open", _sqlite_error_code(err), 1, False) from err


def initialize_sqlite_database(
    conn: sqlite3.Connection,
    *,
    in_memory: bool = False,
    busy_timeout_ms: int = 100,
    max_attempts: int = 8,
    retry_delay_ms: int = 10,
) -> None:
    max_attempts = min(20, max(1, max_attempts))
    stage = "foreign_keys"
    for attempt in range(1, max_attempts + 1):
        stage = "foreign_keys"
        try:
            conn.execute(f"PRAGMA busy_timeout = {busy_timeout_ms}")
            conn.execute("PRAGMA foreign_keys = ON")
            stage = "schema"
            initialize_sqlite_schema(conn)
            stage = "wal"
            if not in_memory:
                mode = conn.execute("PRAGMA journal_mode = WAL").fetchone()[0]
                if str(mode).lower() != "wal":
                    raise SqliteInitializationError(stage, None, attempt, False)
            stage = "synchronous"
            conn.execute("PRAGMA synchronous = FULL")
            if int(conn.execute("PRAGMA synchronous").fetchone()[0]) != 2:
                raise SqliteInitializationError(stage, None, attempt, False)
            return
        except (UnsupportedDatabaseError, SqliteInitializationError):
            raise
        except sqlite3.Error as err:
            code = _sqlite_error_code(err)
            retryable = code in RETRYABLE_BUSY_CODES
            if not retryable or attempt == max_attempts:
                raise SqliteInitializationError(stage, code, attempt, retryable) from err
            if retry_delay_ms > 0:
                time.sleep(retry_delay_ms / 1000)


def initialize_sqlite_schema(conn: sqlite3.Connection) -> None:
    conn.execute("BEGIN IMMEDIATE")
    try:
        version = int(conn.execute("PRAGMA user_version").fetchone()[0])
        objects: list[dict[str, Any]] = [
            dict(row)
            for row in conn.execute(
                "SELECT type, name, sql FROM sqlite_schema WHERE name NOT GLOB 'sqlite_*' ORDER BY name"
            ).fetchall()
        ]
        if version == 0 and not objects:
            for _, _, sql in ALL_SCHEMA_OBJECTS:
                conn.execute(sql)
            conn.execute("PRAGMA user_version = 5")
            conn.execute("COMMIT")
            return
        if version not in (1, 2, 3, 4, 5):
            raise UnsupportedDatabaseError()
        expected = {name: (kind, sql) for kind, name, sql in EXPECTED_SCHEMAS[version - 1]}
        if len(objects) != len(expected) or any(
            obj["name"] not in expected
            or expected[obj["name"]][0] != obj["type"]
            or _normalize(expected[obj["name"]][1]) != _normalize(obj["sql"] or "")
            for obj in objects
        ):
            raise UnsupportedDatabaseError()
        for index in range(version, len(SCHEMA_VERSIONS)):
            for _, _, sql in SCHEMA_VERSIONS[index]:
                conn.execute(sql)
        if version != 5:
            conn.execute("PRAGMA user_version = 5")
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise
