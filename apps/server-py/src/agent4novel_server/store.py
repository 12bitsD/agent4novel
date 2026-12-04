from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from typing import Any, Iterator

from .contracts import (
    assert_bucket_address,
    assert_direct_status_allowed,
    check_contract,
    clone,
    iso_now,
    json_dumps,
    json_equal,
    utf16_length,
    utf16_slice,
    validate_artifact,
    validate_store_value,
    validate_work_detail,
)
from .errors import KnownError, StoreContractError
from .setting_extension import (
    act_on_extension,
    extension_receipt,
    extension_resource,
    is_valid_approved_extension_candidate,
    propose_extension,
)
from .sqlite_schema import open_sqlite_file

CURRENT_ARTIFACT_HEAD = """NOT EXISTS (
  SELECT 1 FROM artifacts newer
  WHERE newer.work_id = a.work_id AND newer.kind = a.kind
    AND newer.chapter IS a.chapter AND newer.version > a.version
)"""

BAD_EXAMPLE_SOURCE_KEYS = (
    "chapter", "sourceArtifactId", "sourceVersion", "sourceHash", "start", "end", "text", "note",
)


def _parse_json(raw: str) -> Any:
    try:
        return json.loads(raw)
    except (ValueError, TypeError) as err:
        raise StoreContractError("invalid-stored-data") from err


def _work_from_row(row: sqlite3.Row) -> dict[str, Any]:
    return validate_store_value(
        "workSchema",
        {"id": row["id"], "title": row["title"], "seed": row["seed"], "config": _parse_json(row["config"]), "createdAt": row["created_at"]},
        "stored",
    )


def _artifact_from_row(row: sqlite3.Row) -> dict[str, Any]:
    artifact = {
        "id": row["id"],
        "workId": row["work_id"],
        "kind": row["kind"],
        "version": row["version"],
        "content": _parse_json(row["content"]),
        "humanStatus": row["human_status"],
        "createdAt": row["created_at"],
    }
    if row["chapter"] is not None:
        artifact["chapter"] = row["chapter"]
    if row["inputs"] is not None:
        artifact["inputs"] = _parse_json(row["inputs"])
    return validate_artifact(artifact, "stored")


def _matches_bad_example(record: dict[str, Any], work_id: str, request: dict[str, Any]) -> bool:
    return (
        record.get("workId") == work_id
        and record.get("id") == request.get("requestId")
        and all(record.get(key) == request.get(key) for key in BAD_EXAMPLE_SOURCE_KEYS)
    )


def _bad_example_from_row(row: sqlite3.Row) -> dict[str, Any]:
    record = validate_store_value("badExampleSchema", _parse_json(row["record"]), "stored")
    request = validate_store_value("badExampleRequestSchema", _parse_json(row["request"]), "stored")
    if (
        record["id"] != row["id"]
        or record["workId"] != row["work_id"]
        or record["chapter"] != row["chapter"]
        or not _matches_bad_example(record, row["work_id"], request)
    ):
        raise StoreContractError("invalid-stored-data")
    return record


class SqliteStore:
    def __init__(self, path: str) -> None:
        self.conn = open_sqlite_file(path)
        self._mutex = threading.RLock()
        self._local = threading.local()

    def close(self) -> None:
        with self._mutex:
            self.conn.close()

    @contextmanager
    def _tx(self, mode: str = "IMMEDIATE") -> Iterator[None]:
        with self._mutex:
            depth = getattr(self._local, "depth", 0)
            if depth > 0:
                self._local.depth = depth + 1
                try:
                    yield
                finally:
                    self._local.depth -= 1
                return
            self.conn.execute(f"BEGIN {mode}")
            self._local.depth = 1
            try:
                yield
                self.conn.execute("COMMIT")
            except BaseException:
                self.conn.execute("ROLLBACK")
                raise
            finally:
                self._local.depth = 0

    def _read_work(self, work_id: str) -> dict[str, Any] | None:
        row = self.conn.execute("SELECT * FROM works WHERE id = ?", (work_id,)).fetchone()
        return _work_from_row(row) if row else None

    def _require_work(self, work_id: str) -> None:
        if self._read_work(work_id) is None:
            raise KnownError("work-not-found", f"work not found: {work_id}")

    def _head(self, work_id: str, kind: str, chapter: int | None = None) -> dict[str, Any] | None:
        row = self.conn.execute(
            "SELECT * FROM artifacts WHERE work_id = ? AND kind = ? AND chapter IS ? ORDER BY version DESC LIMIT 1",
            (work_id, kind, chapter),
        ).fetchone()
        return _artifact_from_row(row) if row else None

    def _assert_preconditions(
        self,
        work_id: str,
        kind: str,
        chapter: int | None,
        conditions: list[dict[str, Any]] | None,
    ) -> None:
        for condition in conditions or []:
            assert_bucket_address(condition["kind"], condition.get("chapter"))
            head = self._head(work_id, condition["kind"], condition.get("chapter"))
            expected = condition.get("head")
            matches = (
                head is None
                if expected is None
                else head is not None
                and head["id"] == expected["artifactId"]
                and head["version"] == expected["version"]
                and head["humanStatus"] == expected["humanStatus"]
            )
            if not matches:
                same_bucket = condition["kind"] == kind and condition.get("chapter") == chapter
                raise KnownError(
                    "version-conflict" if same_bucket else "upstream-changed",
                    f"artifact precondition changed: {work_id}/{condition['kind']}",
                )

    @staticmethod
    def _make_work(request: dict[str, Any]) -> dict[str, Any]:
        parsed = validate_store_value("workCreateRequestSchema", request, "input")
        title = (parsed.get("title") or "").strip() or utf16_slice(parsed["seed"], 0, 20)
        return validate_store_value(
            "workSchema",
            {"id": f"work-{uuid.uuid4()}", "title": title, "seed": parsed["seed"], "config": {}, "createdAt": iso_now()},
            "input",
        )

    def _insert_work(self, work: dict[str, Any]) -> None:
        self.conn.execute(
            "INSERT INTO works (id, title, seed, config, created_at) VALUES (?, ?, ?, ?, ?)",
            (work["id"], work["title"], work["seed"], json_dumps(work["config"]), work["createdAt"]),
        )

    def create_work(self, request: dict[str, Any]) -> dict[str, Any]:
        work = self._make_work(request)
        with self._tx():
            self._insert_work(work)
        return work

    def create_works_if_empty(self, requests: list[dict[str, Any]]) -> bool:
        with self._tx():
            if self.conn.execute("SELECT 1 FROM works LIMIT 1").fetchone():
                return False
            works = [self._make_work(request) for request in requests]
            for work in works:
                self._insert_work(work)
            return True

    def _read_detail(self, work_id: str) -> dict[str, Any] | None:
        work = self._read_work(work_id)
        if work is None:
            return None
        rows = self.conn.execute(
            f"""SELECT a.* FROM artifacts a
            WHERE a.work_id = ? AND {CURRENT_ARTIFACT_HEAD}
            ORDER BY (
              SELECT MIN(first.rowid) FROM artifacts first
              WHERE first.work_id = a.work_id AND first.kind = a.kind AND first.chapter IS a.chapter
            )""",
            (work_id,),
        ).fetchall()
        detail = {**work, "artifacts": [_artifact_from_row(row) for row in rows]}
        return validate_work_detail(detail)

    def get_work(self, work_id: str) -> dict[str, Any] | None:
        with self._tx("DEFERRED"):
            return self._read_detail(work_id)

    def _artifact_version(self, work_id: str, kind: str, chapter: int | None, artifact_id: str, version: int) -> dict[str, Any] | None:
        row = self.conn.execute(
            "SELECT * FROM artifacts WHERE work_id = ? AND kind = ? AND chapter IS ? AND id = ? AND version = ?",
            (work_id, kind, chapter, artifact_id, version),
        ).fetchone()
        return _artifact_from_row(row) if row else None

    def get_artifact_version(self, work_id: str, kind: str, chapter: int | None, artifact_id: str, version: int) -> dict[str, Any] | None:
        with self._tx("DEFERRED"):
            return self._artifact_version(work_id, kind, chapter, artifact_id, version)

    def list_works(self) -> list[dict[str, Any]]:
        with self._tx("DEFERRED"):
            rows = self.conn.execute(
                f"""SELECT w.id, w.title, w.seed, w.config, w.created_at,
                    (SELECT COUNT(*) FROM artifacts a
                     WHERE a.work_id = w.id AND a.kind = 'prose' AND a.human_status = 'approved' AND {CURRENT_ARTIFACT_HEAD}
                    ) AS chapter_count
                FROM works w ORDER BY w.rowid"""
            ).fetchall()
            head_rows = self.conn.execute(
                f"SELECT a.* FROM artifacts a WHERE a.work_id IN (SELECT id FROM works) AND {CURRENT_ARTIFACT_HEAD}"
            ).fetchall()
            for row in head_rows:
                _artifact_from_row(row)
            summaries = []
            for row in rows:
                _work_from_row(row)
                seed = row["seed"]
                preview = f"{utf16_slice(seed, 0, 40)}…" if utf16_length(seed) > 40 else seed
                summaries.append({"id": row["id"], "title": row["title"], "seedPreview": preview, "chapterCount": row["chapter_count"]})
            return validate_store_value("workListResponseSchema", summaries, "stored")

    def _insert_artifact(self, artifact: dict[str, Any]) -> None:
        self.conn.execute(
            "INSERT INTO artifacts (id, work_id, kind, chapter, version, content, human_status, created_at, inputs) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                artifact["id"],
                artifact["workId"],
                artifact["kind"],
                artifact.get("chapter"),
                artifact["version"],
                json_dumps(artifact["content"]),
                artifact["humanStatus"],
                artifact["createdAt"],
                None if "inputs" not in artifact else json_dumps(artifact["inputs"]),
            ),
        )

    def append_artifact(
        self,
        work_id: str,
        kind: str,
        content: Any,
        *,
        chapter: int | None = None,
        human_status: str = "pending",
        preconditions: list[dict[str, Any]] | None = None,
        inputs: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        stored_content = clone(content)
        with self._tx():
            self._require_work(work_id)
            assert_bucket_address(kind, chapter)
            if human_status == "approved":
                assert_direct_status_allowed(kind)
            self._assert_preconditions(work_id, kind, chapter, preconditions)
            head = self._head(work_id, kind, chapter)
            artifact: dict[str, Any] = {
                "id": f"artifact-{uuid.uuid4()}",
                "workId": work_id,
                "kind": kind,
                "version": (head["version"] if head else 0) + 1,
                "content": stored_content,
                "humanStatus": human_status,
                "createdAt": iso_now(),
            }
            if chapter is not None:
                artifact["chapter"] = chapter
            if inputs is not None:
                artifact["inputs"] = clone(inputs)
            validated = validate_artifact(artifact, "input")
            self._insert_artifact(validated)
            return validated

    def finalize_artifact(
        self,
        *,
        work_id: str,
        kind: str,
        expected_artifact_id: str,
        expected_head_version: int,
        content: Any,
        chapter: int | None = None,
        preconditions: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        stored_content = clone(content)
        with self._tx():
            self._require_work(work_id)
            assert_bucket_address(kind, chapter)
            head = self._head(work_id, kind, chapter)
            if head is None or head["id"] != expected_artifact_id or head["version"] != expected_head_version:
                raise KnownError("version-conflict", f"artifact head changed: {work_id}/{kind}")
            if head["humanStatus"] == "approved":
                raise KnownError("artifact-already-approved", f"artifact already approved: {work_id}/{kind}")
            self._assert_preconditions(work_id, kind, chapter, preconditions)
            artifact = validate_artifact({**head, "content": stored_content, "humanStatus": "approved"}, "input")
            self.conn.execute(
                "UPDATE artifacts SET content = ?, human_status = ? WHERE id = ?",
                (json_dumps(artifact["content"]), artifact["humanStatus"], artifact["id"]),
            )
            return artifact

    def save_artifact(
        self,
        *,
        work_id: str,
        kind: str,
        expected_artifact_id: str,
        expected_head_version: int,
        expected_human_status: str,
        content: Any,
        chapter: int | None = None,
        preconditions: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        stored_content = clone(content)
        with self._tx():
            self._require_work(work_id)
            assert_bucket_address(kind, chapter)
            head = self._head(work_id, kind, chapter)
            if (
                head is None
                or head["id"] != expected_artifact_id
                or head["version"] != expected_head_version
                or head["humanStatus"] != expected_human_status
            ):
                raise KnownError("version-conflict", f"artifact head changed: {work_id}/{kind}")
            self._assert_preconditions(work_id, kind, chapter, preconditions)
            artifact = validate_artifact(
                {**head, "id": f"artifact-{uuid.uuid4()}", "version": head["version"] + 1, "content": stored_content, "createdAt": iso_now()},
                "input",
            )
            self._insert_artifact(artifact)
            return artifact

    def set_status(
        self,
        work_id: str,
        kind: str,
        status: str,
        *,
        chapter: int | None = None,
        preconditions: list[dict[str, Any]] | None = None,
    ) -> None:
        with self._tx():
            assert_direct_status_allowed(kind)
            assert_bucket_address(kind, chapter)
            self._assert_preconditions(work_id, kind, chapter, preconditions)
            head = self._head(work_id, kind, chapter)
            if head is None:
                raise KnownError("artifact-not-found", f"artifact not found: {work_id}/{kind}")
            artifact = validate_artifact({**head, "humanStatus": status}, "input")
            self.conn.execute("UPDATE artifacts SET human_status = ? WHERE id = ?", (artifact["humanStatus"], artifact["id"]))

    def _extension_record(self, work_id: str, request_id: str) -> dict[str, Any] | None:
        row = self.conn.execute(
            "SELECT record FROM setting_extension_proposals WHERE work_id = ? AND request_id = ?", (work_id, request_id)
        ).fetchone()
        if row is None:
            return None
        record = validate_store_value("settingExtensionProposalRecordSchema", _parse_json(row["record"]), "stored")
        if record["workId"] != work_id or record["requestId"] != request_id:
            raise StoreContractError("invalid-stored-data")
        return record

    def _put_extension_record(self, record: dict[str, Any]) -> None:
        snapshot = validate_store_value("settingExtensionProposalRecordSchema", record, "input")
        self.conn.execute(
            """INSERT INTO setting_extension_proposals (work_id, request_id, record) VALUES (?, ?, ?)
            ON CONFLICT (work_id, request_id) DO UPDATE SET record = excluded.record""",
            (snapshot["workId"], snapshot["requestId"], json_dumps(snapshot)),
        )

    def _validate_extension_candidate(self, record: dict[str, Any] | None) -> None:
        if not record or record["status"] != "approved":
            return
        candidate_ref = record.get("candidate")
        candidate = (
            self._artifact_version(record["workId"], "setting", None, candidate_ref["artifactId"], candidate_ref["version"])
            if candidate_ref
            else None
        )
        base_ref = record["expectedBase"]
        base = self._artifact_version(record["workId"], "setting", None, base_ref["artifactId"], base_ref["version"])
        if not is_valid_approved_extension_candidate(record, candidate, base):
            raise StoreContractError("invalid-stored-data")

    def propose_setting_extension(self, work_id: str, request: dict[str, Any]) -> dict[str, Any]:
        with self._tx():
            self._require_work(work_id)
            work = self._read_detail(work_id)
            assert work is not None
            prior = self._extension_record(work_id, str(request.get("requestId") or ""))
            record, created = propose_extension(work, request, prior)
            if created:
                self._put_extension_record(record)
            else:
                self._validate_extension_candidate(prior)
            return extension_receipt(record, "propose")

    def _act_setting_extension(self, work_id: str, request: dict[str, Any], operation: str) -> dict[str, Any]:
        with self._tx():
            self._require_work(work_id)
            work = self._read_detail(work_id)
            assert work is not None
            prior = self._extension_record(work_id, str(request.get("requestId") or ""))
            record, artifact, replay = act_on_extension(work, request, prior, operation)
            if replay:
                if operation == "approve":
                    self._validate_extension_candidate(prior)
                return extension_receipt(record, operation)
            if artifact is not None:
                self._insert_artifact(artifact)
            self._put_extension_record(record)
            return extension_receipt(record, operation)

    def approve_setting_extension(self, work_id: str, request: dict[str, Any]) -> dict[str, Any]:
        return self._act_setting_extension(work_id, request, "approve")

    def cancel_setting_extension(self, work_id: str, request: dict[str, Any]) -> dict[str, Any]:
        return self._act_setting_extension(work_id, request, "cancel")

    def get_setting_extension(self, work_id: str, request_id: str) -> dict[str, Any]:
        with self._tx("DEFERRED"):
            self._require_work(work_id)
            record = self._extension_record(work_id, request_id)
            self._validate_extension_candidate(record)
            work = self._read_detail(work_id)
            assert work is not None
            return extension_resource(work, request_id, record)

    def get_author_config(self, work_id: str) -> dict[str, Any] | None:
        with self._tx("DEFERRED"):
            self._require_work(work_id)
            row = self.conn.execute(
                "SELECT * FROM author_configs WHERE work_id = ? ORDER BY revision DESC LIMIT 1", (work_id,)
            ).fetchone()
            if row is None:
                return None
            return validate_store_value(
                "authorConfigReceiptSchema",
                {"workId": work_id, "revision": row["revision"], "requestId": row["request_id"], "document": _parse_json(row["document"])},
                "stored",
            )

    def save_author_config(self, work_id: str, request: dict[str, Any]) -> dict[str, Any]:
        parsed = validate_store_value("authorConfigSaveSchema", request, "input")
        with self._tx():
            self._require_work(work_id)
            prior = self.conn.execute(
                "SELECT * FROM author_configs WHERE work_id = ? AND request_id = ?", (work_id, parsed["requestId"])
            ).fetchone()
            if prior is not None:
                receipt = validate_store_value(
                    "authorConfigReceiptSchema",
                    {"workId": work_id, "revision": prior["revision"], "requestId": parsed["requestId"], "document": _parse_json(prior["document"])},
                    "stored",
                )
                if prior["expected_revision"] != parsed["expectedRevision"] or not json_equal(receipt["document"], parsed["document"]):
                    raise KnownError("version-conflict", "request identity already used")
                return receipt
            current_row = self.conn.execute(
                "SELECT revision FROM author_configs WHERE work_id = ? ORDER BY revision DESC LIMIT 1", (work_id,)
            ).fetchone()
            current = current_row["revision"] if current_row else 0
            if current != parsed["expectedRevision"]:
                raise KnownError("version-conflict", "configuration revision changed")
            receipt = validate_store_value(
                "authorConfigReceiptSchema",
                {"workId": work_id, "revision": current + 1, "requestId": parsed["requestId"], "document": parsed["document"]},
                "input",
            )
            self.conn.execute(
                "INSERT INTO author_configs (work_id, revision, request_id, expected_revision, document) VALUES (?, ?, ?, ?, ?)",
                (work_id, receipt["revision"], parsed["requestId"], parsed["expectedRevision"], json_dumps(receipt["document"])),
            )
            return receipt

    def get_author_config_receipt(self, work_id: str, request_id: str) -> dict[str, Any] | None:
        with self._tx("DEFERRED"):
            self._require_work(work_id)
            row = self.conn.execute(
                "SELECT * FROM author_configs WHERE work_id = ? AND request_id = ?", (work_id, request_id)
            ).fetchone()
            if row is None:
                return None
            return validate_store_value(
                "authorConfigReceiptSchema",
                {"workId": work_id, "requestId": request_id, "revision": row["revision"], "document": _parse_json(row["document"])},
                "stored",
            )

    def list_agent_files(self, work_id: str) -> list[dict[str, Any]]:
        with self._tx("DEFERRED"):
            self._require_work(work_id)
            rows = self.conn.execute("SELECT * FROM agent_files WHERE work_id = ? ORDER BY rowid", (work_id,)).fetchall()
            files = []
            for row in rows:
                file = validate_store_value("agentFileSchema", _parse_json(row["metadata"]), "stored")
                if file["id"] != row["id"] or file["workId"] != row["work_id"]:
                    raise StoreContractError("invalid-stored-data")
                files.append(file)
            return files

    def put_agent_file(self, file: dict[str, Any]) -> dict[str, Any]:
        parsed = validate_store_value("agentFileSchema", file, "input")
        with self._tx():
            self._require_work(parsed["workId"])
            existing = self.conn.execute("SELECT * FROM agent_files WHERE id = ?", (parsed["id"],)).fetchone()
            if existing is not None:
                prior = validate_store_value("agentFileSchema", _parse_json(existing["metadata"]), "stored")
                if prior["workId"] != parsed["workId"] or prior["sha256"] != parsed["sha256"] or prior["kind"] != parsed["kind"]:
                    raise KnownError("version-conflict", "file request identity already used")
                return prior
            if len(self.list_agent_files(parsed["workId"])) >= 64:
                raise KnownError("config-invalid", "file library limit exceeded")
            self.conn.execute(
                "INSERT INTO agent_files (id, work_id, metadata) VALUES (?, ?, ?)",
                (parsed["id"], parsed["workId"], json_dumps(parsed)),
            )
            return parsed

    def mark_bad_example(self, work_id: str, request: dict[str, Any]) -> dict[str, Any]:
        normalized = {**request, "note": request.get("note", "")}
        if check_contract("badExampleRequestSchema", normalized):
            raise KnownError("bad-example-invalid", "invalid bad-example selection")
        with self._tx():
            self._require_work(work_id)
            prior = self.conn.execute("SELECT * FROM bad_examples WHERE id = ?", (normalized["requestId"],)).fetchone()
            if prior is not None:
                record = _bad_example_from_row(prior)
                if not _matches_bad_example(record, work_id, normalized):
                    raise KnownError("version-conflict", "request identity already used")
                return record
            row = self.conn.execute(
                "SELECT * FROM artifacts WHERE id = ? AND work_id = ?", (normalized["sourceArtifactId"], work_id)
            ).fetchone()
            artifact = _artifact_from_row(row) if row else None
            if (
                artifact is None
                or artifact["kind"] != "prose"
                or artifact.get("chapter") != normalized["chapter"]
                or artifact["version"] != normalized["sourceVersion"]
            ):
                raise KnownError("bad-example-invalid", "selection source does not match")
            text = artifact["content"]["text"]
            if (
                normalized["end"] > utf16_length(text)
                or utf16_slice(text, normalized["start"], normalized["end"]) != normalized["text"]
                or hashlib.sha256(text.encode("utf-8")).hexdigest() != normalized["sourceHash"]
            ):
                raise KnownError("bad-example-invalid", "selection source content changed")
            record = validate_store_value(
                "badExampleSchema",
                {
                    "id": normalized["requestId"],
                    "workId": work_id,
                    **{key: normalized[key] for key in BAD_EXAMPLE_SOURCE_KEYS},
                    "createdAt": iso_now(),
                },
                "input",
            )
            self.conn.execute(
                "INSERT INTO bad_examples (id, work_id, chapter, record, request) VALUES (?, ?, ?, ?, ?)",
                (record["id"], work_id, record["chapter"], json_dumps(record), json_dumps(normalized)),
            )
            return record

    def get_bad_example(self, work_id: str, sample_id: str) -> dict[str, Any] | None:
        with self._tx("DEFERRED"):
            self._require_work(work_id)
            row = self.conn.execute("SELECT * FROM bad_examples WHERE id = ? AND work_id = ?", (sample_id, work_id)).fetchone()
            return _bad_example_from_row(row) if row else None

    def list_bad_examples(self, work_id: str, query: dict[str, Any]) -> dict[str, Any]:
        if check_contract("badExampleQuerySchema", query):
            raise KnownError("bad-example-invalid", "invalid bad-example query")
        with self._tx("DEFERRED"):
            self._require_work(work_id)
            chapter = query.get("chapter")
            after = query.get("after")
            rows = self.conn.execute(
                "SELECT *, rowid AS cursor FROM bad_examples WHERE work_id = ? AND (? IS NULL OR chapter = ?) AND rowid > ? ORDER BY rowid LIMIT ?",
                (work_id, chapter, chapter, after or 0, 51),
            ).fetchall()
            page = rows[:50]
            result: dict[str, Any] = {"workId": work_id, **query, "items": [_bad_example_from_row(row) for row in page]}
            if len(rows) > 50:
                result["nextCursor"] = page[-1]["cursor"]
            return validate_store_value("badExamplePageSchema", result, "stored")
