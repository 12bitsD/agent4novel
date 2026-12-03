from __future__ import annotations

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


def json_equal(a: Any, b: Any) -> bool:
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(json_equal(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(json_equal(x, y) for x, y in zip(a, b))
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    return type(a) is type(b) and a == b or (
        isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) and not isinstance(b, bool) and a == b
    )


def clone(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: clone(v) for k, v in value.items()}
    if isinstance(value, list):
        return [clone(v) for v in value]
    return value


def utf16_length(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


def utf16_slice(text: str, start: int, end: int | None = None) -> str:
    raw = text.encode("utf-16-le", errors="surrogatepass")
    sliced = raw[start * 2 : None if end is None else end * 2]
    return sliced.decode("utf-16-le", errors="replace")


def load_local_env() -> bool:
    for parent in Path(__file__).resolve().parents:
        candidate = parent / ".env.local"
        if candidate.is_file():
            for line in candidate.read_text(encoding="utf-8").splitlines():
                stripped = line.strip()
                if not stripped or stripped.startswith("#") or "=" not in stripped:
                    continue
                key, value = stripped.split("=", 1)
                key = key.strip()
                if key and key not in os.environ:
                    os.environ[key] = value.strip().strip('"').strip("'")
            return True
    return False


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


import math
import re
from typing import Callable


def _is_int(value: Any) -> bool:
    return (isinstance(value, int) and not isinstance(value, bool)) or (isinstance(value, float) and value.is_integer())


def _is_num(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _utf16_len_ok(value: str, min_len: int | None, max_len: int | None) -> bool:
    n = len(value)
    if min_len is not None and n < min_len:
        return False
    if max_len is not None:
        if n > max_len:
            return False
        if n > max_len // 2 and (n * 2) > max_len and not value.isascii():
            if utf16_length(value) > max_len:
                return False
    return True


def _compile_pred(schema: dict[str, Any], schemas: dict[str, Any]) -> Callable[[Any], bool]:
    if "$ref" in schema:
        target = schemas[schema["$ref"].rsplit("/", 1)[-1]]
        return _compile_pred(target, schemas)
    if "not" in schema and schema["not"] == {}:
        return lambda _v: False

    checks: list[Callable[[Any], bool]] = []
    kind = schema.get("type")
    if kind == "object" or "properties" in schema:
        props = schema.get("properties") or {}
        required = frozenset(schema.get("required") or ())
        allow_extra = schema.get("additionalProperties", True) is not False
        compiled_props = {k: _compile_pred(sub, schemas) for k, sub in props.items()}

        def check_obj(v: Any, _r=required, _p=compiled_props, _extra=allow_extra) -> bool:
            if not isinstance(v, dict):
                return False
            if not _r.issubset(v.keys()):
                return False
            if not _extra and any(k not in _p for k in v):
                return False
            for k, pred in _p.items():
                if k in v and not pred(v[k]):
                    return False
            return True

        checks.append(check_obj)
        if schema.get("additionalProperties") not in (True, False, None) and isinstance(schema.get("additionalProperties"), dict):
            extra_pred = _compile_pred(schema["additionalProperties"], schemas)
            known = frozenset(props.keys())
            checks.append(lambda v, _e=extra_pred, _k=known: isinstance(v, dict) and all(_e(val) for key, val in v.items() if key not in _k))
    elif kind == "array":
        item_pred = _compile_pred(schema["items"], schemas) if "items" in schema else (lambda _x: True)
        min_items, max_items = schema.get("minItems"), schema.get("maxItems")

        def check_arr(v: Any, _ip=item_pred, _mn=min_items, _mx=max_items) -> bool:
            if not isinstance(v, list):
                return False
            if _mn is not None and len(v) < _mn:
                return False
            if _mx is not None and len(v) > _mx:
                return False
            return all(_ip(item) for item in v)

        checks.append(check_arr)
    elif kind == "string":
        min_len, max_len = schema.get("minLength"), schema.get("maxLength")
        pattern = re.compile(schema["pattern"]) if "pattern" in schema else None
        fmt = schema.get("format")

        def check_str(v: Any, _mn=min_len, _mx=max_len, _pat=pattern, _fmt=fmt) -> bool:
            if not isinstance(v, str) or not _utf16_len_ok(v, _mn, _mx):
                return False
            if _pat is not None and not _pat.search(v):
                return False
            if _fmt == "uuid":
                return bool(re.fullmatch(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}", v))
            return True

        checks.append(check_str)
    elif kind == "integer":
        checks.append(_is_int)
    elif kind == "number":
        checks.append(_is_num)
    elif kind == "boolean":
        checks.append(lambda v: isinstance(v, bool))
    elif kind == "null":
        checks.append(lambda v: v is None)

    if "enum" in schema:
        allowed = schema["enum"]

        def check_enum(v: Any, _a=allowed) -> bool:
            for x in _a:
                if type(v) is type(x) and v == x:
                    return True
                if isinstance(v, (int, float)) and not isinstance(v, bool) and isinstance(x, (int, float)) and not isinstance(x, bool) and v == x:
                    return True
            return False

        checks.append(check_enum)
    if "const" in schema:
        const_val = schema["const"]
        checks.append(lambda v, _c=const_val: type(v) is type(_c) and v == _c)
    for key, fn in (("minimum", lambda v, b: v >= b), ("maximum", lambda v, b: v <= b), ("exclusiveMinimum", lambda v, b: v > b), ("exclusiveMaximum", lambda v, b: v < b)):
        if key in schema:
            bound = schema[key]
            checks.append(lambda v, _fn=fn, _b=bound: _is_num(v) and _fn(v, _b))
    if "anyOf" in schema:
        branches = [_compile_pred(sub, schemas) for sub in schema["anyOf"]]
        checks.append(lambda v, _b=branches: any(branch(v) for branch in _b))
    if "allOf" in schema:
        for sub in schema["allOf"]:
            if sub:
                checks.append(_compile_pred(sub, schemas))
    if not checks:
        return lambda _v: True
    if len(checks) == 1:
        return checks[0]
    return lambda v, _c=checks: all(check(v) for check in _c)


def _without_keys(schema: dict[str, Any], removed: tuple[str, ...]) -> dict[str, Any]:
    result = clone(schema)
    result["required"] = [k for k in result.get("required") or [] if k not in removed]
    for key in removed:
        (result.get("properties") or {}).pop(key, None)
    return result


@lru_cache(maxsize=1)
def _all_schemas() -> dict[str, Any]:
    schemas = clone(json.loads(_default_openapi_path().read_text(encoding="utf-8"))["components"]["schemas"])
    schemas["creativeLlmOutputSchema"] = {
        "type": "object",
        "properties": {
            "directions": {
                "type": "array",
                "minItems": 1,
                "maxItems": 3,
                "items": _without_keys(schemas["creativePackSchema"], ("directionId",)),
            }
        },
        "required": ["directions"],
        "additionalProperties": False,
    }
    schemas["outlineLlmOutputSchema"] = {
        "type": "object",
        "properties": {
            "arcs": {
                "type": "array",
                "minItems": 3,
                "maxItems": 8,
                "items": {
                    **_without_keys(schemas["outlineArcSchema"], ("arcId", "segments")),
                    "properties": {
                        **_without_keys(schemas["outlineArcSchema"], ("arcId", "segments"))["properties"],
                        "segments": {
                            "type": "array",
                            "minItems": 2,
                            "maxItems": 8,
                            "items": _without_keys(schemas["outlineSegmentSchema"], ("segmentId",)),
                        },
                    },
                },
            }
        },
        "required": ["arcs"],
        "additionalProperties": False,
    }
    return schemas


@lru_cache(maxsize=1)
def _compiled() -> dict[str, Callable[[Any], bool]]:
    schemas = _all_schemas()
    return {name: _compile_pred(schema, schemas) for name, schema in schemas.items()}


def fast_valid(schema_name: str, value: Any) -> bool:
    pred = _compiled().get(schema_name)
    if pred is None or not pred(value):
        return False
    return not _semantic_issues(schema_name, value)


@lru_cache(maxsize=1)
def _validators() -> dict[str, Draft202012Validator]:
    return {name: Draft202012Validator(schema) for name, schema in _all_schemas().items()}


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
    if fast_valid(schema_name, value):
        return []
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
    if not fast_valid(schema_name, value):
        raise StoreContractError("invalid-stored-data" if source == "stored" else "invalid-store-input")
    return clone(value)


def validate_artifact(artifact: dict[str, Any], source: str) -> dict[str, Any]:
    kind = artifact.get("kind")
    chapter = artifact.get("chapter")
    status = artifact.get("humanStatus")
    bad = (
        not fast_valid("artifactEnvelopeSchema", artifact)
        or (kind in PER_CHAPTER_KINDS) != (chapter is not None)
        or (kind not in PER_WORK_KINDS and kind not in PER_CHAPTER_KINDS)
        or status not in ("pending", "approved")
    )
    if bad:
        raise StoreContractError("invalid-stored-data" if source == "stored" else "invalid-store-input")
    content_schema = "proseEditDraftSchema" if kind == "prose" and status == "pending" else f"{kind}ContentSchema"
    valid_content = fast_valid(content_schema, artifact.get("content"))
    if kind == "prose" and status == "approved" and not str((artifact.get("content") or {}).get("text") or "").strip():
        valid_content = False
    if not valid_content:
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
