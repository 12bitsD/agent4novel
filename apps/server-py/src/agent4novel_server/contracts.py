from __future__ import annotations

import copy
import json
import os
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from .errors import ContractValidationError, StoreContractError

PER_WORK_KINDS = frozenset({"caption", "creative", "outline", "setting"})
PER_CHAPTER_KINDS = frozenset({"beat", "prose"})
DEDICATED_FINALIZE_KINDS = frozenset({"setting", "beat", "prose"})
SEED_CHAR_BUDGET = 100_000
MAX_SAFE_INTEGER = 9_007_199_254_740_991

VALIDATOR_CODE_MAP = {
    "required": "invalid_type",
    "additionalProperties": "unrecognized_keys",
    "type": "invalid_type",
    "enum": "invalid_enum_value",
    "const": "invalid_literal",
    "minLength": "too_small",
    "minimum": "too_small",
    "exclusiveMinimum": "too_small",
    "minItems": "too_small",
    "maxLength": "too_big",
    "maximum": "too_big",
    "exclusiveMaximum": "too_big",
    "maxItems": "too_big",
    "pattern": "invalid_string",
    "format": "invalid_string",
    "uniqueItems": "custom",
    "anyOf": "invalid_union",
    "oneOf": "invalid_union",
}


def iso_now() -> str:
    now = datetime.now(timezone.utc)
    return now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z"


def json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def clone(value: Any) -> Any:
    return copy.deepcopy(value)


def utf16_length(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


def utf16_slice(text: str, start: int, end: int | None = None) -> str:
    raw = text.encode("utf-16-le", errors="surrogatepass")
    sliced = raw[start * 2 : None if end is None else end * 2]
    return sliced.decode("utf-16-le", errors="replace")


def _default_openapi_path() -> Path:
    env = os.environ.get("A4N_OPENAPI_PATH")
    if env:
        return Path(env)
    relative = Path("packages") / "contracts" / "openapi.json"
    for parent in Path(__file__).resolve().parents:
        candidate = parent / relative
        if candidate.is_file():
            return candidate
    raise FileNotFoundError("packages/contracts/openapi.json not found; set A4N_OPENAPI_PATH")


@lru_cache(maxsize=1)
def _validators() -> dict[str, Draft202012Validator]:
    document = json.loads(_default_openapi_path().read_text(encoding="utf-8"))
    return {
        name: Draft202012Validator(schema)
        for name, schema in document["components"]["schemas"].items()
    }


def openapi_document() -> dict[str, Any]:
    return json.loads(_default_openapi_path().read_text(encoding="utf-8"))


def validation_issues(schema_name: str, value: Any) -> list[dict[str, Any]]:
    validator = _validators().get(schema_name)
    if validator is None:
        raise KeyError(f"unknown contract schema: {schema_name}")
    issues = []
    for error in validator.iter_errors(value):
        issues.append(
            {
                "path": list(error.absolute_path),
                "code": VALIDATOR_CODE_MAP.get(error.validator, "custom"),
                "message": "invalid field",
            }
        )
    return issues


def _semantic_issues(schema_name: str, value: Any) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    if not isinstance(value, dict):
        return issues

    if schema_name == "creativeContentSchema" and isinstance(value.get("directions"), list):
        seen: set[str] = set()
        for i, pack in enumerate(value["directions"]):
            if not isinstance(pack, dict):
                continue
            direction_id = pack.get("directionId")
            if isinstance(direction_id, str):
                if direction_id in seen:
                    issues.append({"path": ["directions", i, "directionId"], "code": "custom", "message": "invalid field"})
                seen.add(direction_id)
            tags = pack.get("tags")
            if isinstance(tags, list) and len(set(tags)) != len(tags):
                issues.append({"path": ["directions", i, "tags"], "code": "custom", "message": "invalid field"})

    elif schema_name == "outlineContentSchema" and isinstance(value.get("arcs"), list):
        arc_ids: set[str] = set()
        seg_ids: set[str] = set()
        for i, arc in enumerate(value["arcs"]):
            if not isinstance(arc, dict):
                continue
            arc_id = arc.get("arcId")
            if isinstance(arc_id, str):
                if arc_id in arc_ids:
                    issues.append({"path": ["arcs", i, "arcId"], "code": "custom", "message": "invalid field"})
                arc_ids.add(arc_id)
            for j, seg in enumerate(arc.get("segments") or []):
                if isinstance(seg, dict) and isinstance(seg.get("segmentId"), str):
                    sid = seg["segmentId"]
                    if sid in seg_ids:
                        issues.append({"path": ["arcs", i, "segments", j, "segmentId"], "code": "custom", "message": "invalid field"})
                    seg_ids.add(sid)

    elif schema_name in ("settingContentSchema", "settingReviewDraftSchema"):
        ids: set[str] = set()
        count = 0
        chars = utf16_length(value.get("overview") or "")
        for section_name in ("world", "characters", "factions", "relationships"):
            for i, item in enumerate(value.get(section_name) or []):
                if not isinstance(item, dict):
                    continue
                count += 1
                chars += utf16_length(item.get("title") or "") + utf16_length(item.get("content") or "")
                item_id = item.get("itemId")
                if isinstance(item_id, str):
                    if item_id in ids:
                        issues.append({"path": [section_name, i, "itemId"], "code": "custom", "message": "invalid field"})
                    ids.add(item_id)
        for i, section in enumerate(value.get("extensions") or []):
            if not isinstance(section, dict):
                continue
            chars += utf16_length(section.get("title") or "")
            section_id = section.get("sectionId")
            if isinstance(section_id, str):
                if section_id in ids:
                    issues.append({"path": ["extensions", i, "sectionId"], "code": "custom", "message": "invalid field"})
                ids.add(section_id)
            for j, item in enumerate(section.get("items") or []):
                if not isinstance(item, dict):
                    continue
                count += 1
                chars += utf16_length(item.get("title") or "") + utf16_length(item.get("content") or "")
                item_id = item.get("itemId")
                if isinstance(item_id, str):
                    if item_id in ids:
                        issues.append({"path": ["extensions", i, "items", j, "itemId"], "code": "custom", "message": "invalid field"})
                    ids.add(item_id)
        if count > 256 or chars > 200_000:
            issues.append({"path": [], "code": "custom", "message": "invalid field"})

    elif schema_name in ("beatContentSchema", "beatReviewDraftSchema", "beatEditDraftSchema"):
        ids = set()
        chars = sum(utf16_length(value.get(k) or "") for k in ("title", "goal", "ending"))
        for i, item in enumerate(value.get("writingPlan") or []):
            if not isinstance(item, dict):
                continue
            chars += utf16_length(item.get("title") or "") + utf16_length(item.get("content") or "")
            item_id = item.get("itemId")
            if isinstance(item_id, str):
                if item_id in ids:
                    issues.append({"path": ["writingPlan", i, "itemId"], "code": "custom", "message": "invalid field"})
                ids.add(item_id)
        if chars > 100_000:
            issues.append({"path": [], "code": "custom", "message": "invalid field"})

    elif schema_name == "proseContentSchema" and isinstance(value.get("text"), str):
        if not value["text"].strip():
            issues.append({"path": ["text"], "code": "custom", "message": "invalid field"})

    elif schema_name == "proseSaveRequestSchema" and isinstance(value.get("content"), dict):
        if value.get("expectedHumanStatus") == "approved" and not str(value["content"].get("text") or "").strip():
            issues.append({"path": ["content", "text"], "code": "custom", "message": "invalid field"})

    elif schema_name == "badExampleRequestSchema":
        text = value.get("text")
        start, end = value.get("start"), value.get("end")
        if isinstance(text, str) and isinstance(start, int) and isinstance(end, int):
            if not text.strip() or end <= start or end - start != utf16_length(text):
                issues.append({"path": [], "code": "custom", "message": "invalid field"})

    return issues


def check_contract(schema_name: str, value: Any) -> list[dict[str, Any]]:
    issues = validation_issues(schema_name, value)
    if issues:
        return issues
    return _semantic_issues(schema_name, value)


def parse_contract(schema_name: str, value: Any, *, content_error: bool = True) -> Any:
    issues = check_contract(schema_name, value)
    if issues:
        raise ContractValidationError(issues, content_error=content_error)
    return clone(value)


def validate_store_value(schema_name: str, value: Any, source: str) -> Any:
    if check_contract(schema_name, value):
        raise StoreContractError("invalid-stored-data" if source == "stored" else "invalid-store-input")
    return clone(value)


def validate_artifact(artifact: dict[str, Any], source: str) -> dict[str, Any]:
    kind = artifact.get("kind")
    chapter = artifact.get("chapter")
    status = artifact.get("humanStatus")
    bad = (
        check_contract("artifactEnvelopeSchema", artifact)
        or (kind in PER_CHAPTER_KINDS) != (chapter is not None)
        or (kind not in PER_WORK_KINDS and kind not in PER_CHAPTER_KINDS)
        or status not in ("pending", "approved")
    )
    if bad:
        raise StoreContractError("invalid-stored-data" if source == "stored" else "invalid-store-input")
    content_schema = "proseEditDraftSchema" if kind == "prose" and status == "pending" else f"{kind}ContentSchema"
    issues = check_contract(content_schema, artifact.get("content"))
    if kind == "prose" and status == "approved" and not str((artifact.get("content") or {}).get("text") or "").strip():
        issues = issues or [{"path": ["content", "text"], "code": "custom", "message": "invalid field"}]
    if issues:
        raise StoreContractError("invalid-stored-data" if source == "stored" else "invalid-store-input")
    return clone(artifact)


def validate_work_detail(work: dict[str, Any]) -> dict[str, Any]:
    validate_store_value("workSchema", {k: v for k, v in work.items() if k != "artifacts"}, "stored")
    seen: set[tuple[str, Any]] = set()
    artifacts = work.get("artifacts") or []
    for artifact in artifacts:
        if artifact.get("workId") != work["id"]:
            raise StoreContractError("invalid-stored-data")
        address = (artifact["kind"], artifact.get("chapter"))
        if address in seen:
            raise StoreContractError("invalid-stored-data")
        seen.add(address)
    return clone(work)


def assert_bucket_address(kind: str, chapter: int | None) -> None:
    if kind in PER_CHAPTER_KINDS and (not isinstance(chapter, int) or isinstance(chapter, bool) or chapter <= 0 or chapter > MAX_SAFE_INTEGER):
        raise ValueError(f'kind "{kind}" requires a positive safe integer chapter')
    if kind in PER_WORK_KINDS and chapter is not None:
        raise ValueError(f'kind "{kind}" must not have a chapter')


def assert_direct_status_allowed(kind: str) -> None:
    from .errors import KnownError

    if kind in DEDICATED_FINALIZE_KINDS:
        raise KnownError(f"{kind}-approval-required", f"{kind} requires the dedicated finalization command")
