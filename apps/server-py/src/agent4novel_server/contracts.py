from __future__ import annotations

import json
import math
import os
import re
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable

from jsonschema import Draft202012Validator, ValidationError
from jsonschema.protocols import Validator as JsonschemaValidator
from jsonschema.validators import extend as extend_validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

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
    "x-non-blank": "too_small",
    "anyOf": "invalid_union",
    "oneOf": "invalid_union",
}

UUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
LONE_SURROGATE_RE = re.compile(r"[\ud800-\udbff](?![\udc00-\udfff])|(?<![\ud800-\udbff])[\udc00-\udfff]")
DATETIME_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})[Tt](\d{2}):(\d{2}):(\d{2})(\.\d+)?([Zz]|[+-]\d{2}:\d{2})$")


def iso_now() -> str:
    now = datetime.now(timezone.utc)
    return now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z"


def json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def json_equal(a: Any, b: Any) -> bool:
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(json_equal(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(json_equal(x, y) for x, y in zip(a, b, strict=False))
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
    return len(text.encode("utf-16-le", errors="surrogatepass")) // 2


def utf16_slice(text: str, start: int, end: int | None = None) -> str:
    raw = text.encode("utf-16-le", errors="surrogatepass")
    sliced = raw[start * 2 : None if end is None else end * 2]
    return sliced.decode("utf-16-le", errors="replace")


def has_lone_surrogate(text: str) -> bool:
    return LONE_SURROGATE_RE.search(text) is not None


def valid_datetime(value: str, allow_offset: bool = False) -> bool:
    match = DATETIME_RE.match(value)
    if not match:
        return False
    tz = match.group(8)
    if tz not in ("Z", "z") and not allow_offset:
        return False
    if tz not in ("Z", "z"):
        hours, minutes = int(tz[1:3]), int(tz[4:6])
        if hours > 23 or minutes > 59:
            return False
    try:
        datetime.fromisoformat(value[:-1] + "+00:00" if value[-1] in ("Z", "z") else value)
    except ValueError:
        return False
    return True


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
        if not value.isascii() and (n * 2) > max_len and utf16_length(value) > max_len:
            return False
    return True


def _unique_list(items: list[Any]) -> bool:
    for i, item in enumerate(items):
        for prior in items[:i]:
            if json_equal(item, prior):
                return False
    return True


def _is_json_value(v: Any) -> bool:
    if v is None or isinstance(v, (str, bool, int)):
        return True
    if isinstance(v, float):
        return math.isfinite(v)
    if isinstance(v, list):
        for item in v:
            if not _is_json_value(item):
                return False
        return True
    if isinstance(v, dict):
        for key, val in v.items():
            if not isinstance(key, str) or not _is_json_value(val):
                return False
        return True
    return False


def _js_pattern(pattern: str) -> re.Pattern[str]:
    normalized = re.sub(r"(?<!\\)\$$", r"\\Z", pattern)
    return re.compile(normalized)


def _compile_pred(
    schema: dict[str, Any],
    schemas: dict[str, Any],
    memo: dict[str, list[Callable[[Any], bool]]] | None = None,
) -> Callable[[Any], bool]:
    if memo is None:
        memo = {}
    if "$ref" in schema:
        name = schema["$ref"].rsplit("/", 1)[-1]
        if name == "jsonValueSchema":
            return _is_json_value
        if name in memo:
            existing = memo[name]
            if existing:
                return existing[0]

            def _forward(v: Any, _slot: list[Callable[[Any], bool]] = existing) -> bool:
                return _slot[0](v)

            return _forward
        slot: list[Callable[[Any], bool]] = []
        memo[name] = slot
        compiled = _compile_pred(schemas[name], schemas, memo)
        slot.append(compiled)
        return compiled
    if "not" in schema and schema["not"] == {}:
        return lambda _v: False

    checks: list[Callable[[Any], bool]] = []
    kind = schema.get("type")
    if kind == "object" or "properties" in schema:
        props = schema.get("properties") or {}
        required = frozenset(schema.get("required") or ())
        allow_extra = schema.get("additionalProperties", True) is not False
        compiled_props = {k: _compile_pred(sub, schemas, memo) for k, sub in props.items()}

        def check_obj(v: Any, _r=required, _p=compiled_props, _extra=allow_extra) -> bool:
            if not isinstance(v, dict) or not _r.issubset(v.keys()):
                return False
            for k, val in v.items():
                pred = _p.get(k)
                if pred is None:
                    if not _extra:
                        return False
                elif not pred(val):
                    return False
            return True

        checks.append(check_obj)
        if schema.get("additionalProperties") not in (True, False, None) and isinstance(schema.get("additionalProperties"), dict):
            extra_pred = _compile_pred(schema["additionalProperties"], schemas, memo)
            known = frozenset(props.keys())

            def check_extra(v: Any, _e: Callable[[Any], bool] = extra_pred, _k: frozenset[str] = known) -> bool:
                return isinstance(v, dict) and all(_e(val) for key, val in v.items() if key not in _k)

            checks.append(check_extra)
    elif kind == "array":
        item_pred = _compile_pred(schema["items"], schemas, memo) if "items" in schema else (lambda _x: True)
        min_items, max_items = schema.get("minItems"), schema.get("maxItems")
        unique = schema.get("uniqueItems") is True

        def check_arr(v: Any, _ip=item_pred, _mn=min_items, _mx=max_items, _u=unique) -> bool:
            if not isinstance(v, list):
                return False
            if _mn is not None and len(v) < _mn:
                return False
            if _mx is not None and len(v) > _mx:
                return False
            if _u and not _unique_list(v):
                return False
            for item in v:
                if not _ip(item):
                    return False
            return True

        checks.append(check_arr)
    elif kind == "string":
        min_len, max_len = schema.get("minLength"), schema.get("maxLength")
        pattern = _js_pattern(schema["pattern"]) if "pattern" in schema else None
        fmt = schema.get("format")
        trim_before = schema.get("x-trim") == "before"
        non_blank = schema.get("x-non-blank") is True
        allow_offset = schema.get("x-datetime-offset") is True

        def check_str(
            v: Any,
            _mn=min_len,
            _mx=max_len,
            _pat=pattern,
            _fmt=fmt,
            _tb=trim_before,
            _nb=non_blank,
            _ao=allow_offset,
        ) -> bool:
            if not isinstance(v, str):
                return False
            if _nb and not v.strip():
                return False
            s = v.strip() if _tb else v
            if not _utf16_len_ok(s, _mn, _mx):
                return False
            if _pat is not None and not _pat.search(s):
                return False
            if _fmt == "uuid":
                return bool(UUID_RE.match(s))
            if _fmt == "date-time":
                return valid_datetime(s, _ao)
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

        def check_const(v: Any, _c: Any = const_val) -> bool:
            return type(v) is type(_c) and v == _c

        checks.append(check_const)
    bound_ops: tuple[tuple[str, Callable[[Any, Any], bool]], ...] = (
        ("minimum", lambda v, b: v >= b),
        ("maximum", lambda v, b: v <= b),
        ("exclusiveMinimum", lambda v, b: v > b),
        ("exclusiveMaximum", lambda v, b: v < b),
    )
    for key, fn in bound_ops:
        if key in schema:
            bound = schema[key]

            def check_bound(v: Any, _fn: Callable[[Any, Any], bool] = fn, _b: Any = bound) -> bool:
                return _is_num(v) and _fn(v, _b)

            checks.append(check_bound)
    if "anyOf" in schema:
        branches = [_compile_pred(sub, schemas, memo) for sub in schema["anyOf"]]

        def check_any(v: Any, _b: list[Callable[[Any], bool]] = branches) -> bool:
            for branch in _b:
                if branch(v):
                    return True
            return False

        checks.append(check_any)
    if "allOf" in schema:
        for sub in schema["allOf"]:
            if sub:
                checks.append(_compile_pred(sub, schemas, memo))
    if not checks:
        return lambda _v: True
    if len(checks) == 1:
        return checks[0]

    def check_all(v: Any, _c: list[Callable[[Any], bool]] = checks) -> bool:
        for check in _c:
            if not check(v):
                return False
        return True

    return check_all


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
    memo: dict[str, list[Callable[[Any], bool]]] = {}
    return {name: _compile_pred({"$ref": f"#/components/schemas/{name}"}, schemas, memo) for name in schemas}


def _js_min_length(validator: Any, min_len: int, instance: Any, schema: dict[str, Any]):
    if isinstance(instance, str):
        value = instance.strip() if schema.get("x-trim") == "before" else instance
        if not _utf16_len_ok(value, min_len, None):
            yield ValidationError(f"{instance!r} is too short")


def _js_max_length(validator: Any, max_len: int, instance: Any, schema: dict[str, Any]):
    if isinstance(instance, str):
        value = instance.strip() if schema.get("x-trim") == "before" else instance
        if not _utf16_len_ok(value, None, max_len):
            yield ValidationError(f"{instance!r} is too long")


def _js_pattern_keyword(validator: Any, pattern: str, instance: Any, schema: dict[str, Any]):
    if isinstance(instance, str):
        value = instance.strip() if schema.get("x-trim") == "before" else instance
        if not _js_pattern(pattern).search(value):
            yield ValidationError(f"{instance!r} does not match pattern")


def _js_non_blank(validator: Any, enabled: bool, instance: Any, schema: dict[str, Any]):
    if enabled and isinstance(instance, str) and not instance.strip():
        yield ValidationError("blank string")


def _js_format(validator: Any, fmt: str, instance: Any, schema: dict[str, Any]):
    if not isinstance(instance, str):
        return
    value = instance.strip() if schema.get("x-trim") == "before" else instance
    if fmt == "uuid" and not UUID_RE.match(value):
        yield ValidationError("invalid uuid")
    elif fmt == "date-time" and not valid_datetime(value, allow_offset=schema.get("x-datetime-offset") is True):
        yield ValidationError("invalid date-time")


@lru_cache(maxsize=1)
def _validators() -> dict[str, JsonschemaValidator]:
    doc = {"$schema": "https://json-schema.org/draft/2020-12/schema", "components": {"schemas": _all_schemas()}}
    resource = Resource.from_contents(doc, default_specification=DRAFT202012)
    registry: Registry[Any] = Registry().with_resource("https://agent4novel.local/openapi.json", resource)
    custom = extend_validator(
        Draft202012Validator,
        {
            "minLength": _js_min_length,
            "maxLength": _js_max_length,
            "pattern": _js_pattern_keyword,
            "format": _js_format,
            "x-non-blank": _js_non_blank,
        },
    )
    root = custom(doc, registry=registry)
    return {name: root.evolve(schema=schema) for name, schema in _all_schemas().items()}


def openapi_document() -> dict[str, Any]:
    return json.loads(_default_openapi_path().read_text(encoding="utf-8"))


RULED_SCHEMAS = frozenset({
    "creativeContentSchema",
    "outlineContentSchema",
    "settingContentSchema",
    "settingReviewDraftSchema",
    "settingDraftSchema",
    "beatContentSchema",
    "beatReviewDraftSchema",
    "beatEditDraftSchema",
    "beatDraftSchema",
    "badExampleRequestSchema",
    "badExampleSchema",
    "badExamplePageSchema",
    "artifactInputSchema",
    "approveRequestSchema",
    "gateRefSchema",
    "creativeRegenerateRequestSchema",
    "beatRegenerateRequestSchema",
    "proseRegenerateRequestSchema",
    "proseSaveRequestSchema",
    "proseArtifactSchema",
    "settingExtensionImpactSchema",
    "settingExtensionProposalRecordSchema",
    "beatCommandObservationSchema",
    "proseCommandObservationSchema",
    "beatCommandResponseSchema",
    "proseCommandResponseSchema",
    "beatCommandErrorSchema",
    "proseCommandErrorSchema",
    "authorConfigViewSchema",
    "workDetailSchema",
    "workViewSchema",
    "stepExperimentRequestSchema",
    "stepExperimentResponseSchema",
    "artifactEnvelopeSchema",
})


@lru_cache(maxsize=1)
def _has_semantics() -> dict[str, bool]:
    schemas = _all_schemas()
    result = {name: name in RULED_SCHEMAS for name in schemas}

    def refs(node: Any) -> list[str]:
        if isinstance(node, dict):
            out = [node["$ref"].rsplit("/", 1)[-1]] if isinstance(node.get("$ref"), str) else []
            for k, v in node.items():
                if k != "$ref":
                    out.extend(refs(v))
            return out
        if isinstance(node, list):
            return [r for item in node for r in refs(item)]
        return []

    deps = {name: refs(schema) for name, schema in schemas.items()}
    deps["artifactEnvelopeSchema"] = [*deps["artifactEnvelopeSchema"], *(f"{k}ContentSchema" for k in PER_WORK_KINDS | PER_CHAPTER_KINDS), "proseEditDraftSchema"]
    changed = True
    while changed:
        changed = False
        for name, children in deps.items():
            if not result[name] and any(result.get(child, False) for child in children):
                result[name] = True
                changed = True
    return result


def _tree_semantic_issues(schema_name: str, value: Any) -> list[dict[str, Any]]:
    if not _has_semantics().get(schema_name, False):
        return []
    schemas = _all_schemas()
    seen: set[tuple[str, int]] = set()

    def walk(name: str, node: Any, path: list[Any]) -> list[dict[str, Any]]:
        if not _has_semantics().get(name, False) or (name, id(node)) in seen:
            return []
        seen.add((name, id(node)))
        found = [{"path": [*path, *i["path"]], "code": i["code"], "message": i["message"]} for i in _semantic_issues(name, node)]
        sub = schemas.get(name)
        if not sub:
            return found
        if name == "artifactEnvelopeSchema" and isinstance(node, dict):
            kind, status = node.get("kind"), node.get("humanStatus")
            if kind in (PER_WORK_KINDS | PER_CHAPTER_KINDS) and status in ("pending", "approved"):
                content_schema = "proseEditDraftSchema" if kind == "prose" and status == "pending" else f"{kind}ContentSchema"
                found.extend(walk(content_schema, node.get("content"), [*path, "content"]))

        def descend(s: dict[str, Any], n: Any, p: list[Any]) -> None:
            if "$ref" in s:
                found.extend(walk(s["$ref"].rsplit("/", 1)[-1], n, p))
                return
            for branch in s.get("anyOf") or []:
                if isinstance(branch, dict) and _compile_pred(branch, schemas)(n):
                    descend(branch, n, p)
            for branch in s.get("allOf") or []:
                if isinstance(branch, dict) and branch:
                    descend(branch, n, p)
            props = s.get("properties") or {}
            if isinstance(n, dict):
                for k, child in props.items():
                    if k in n and isinstance(child, dict):
                        descend(child, n[k], [*p, k])
                extra = s.get("additionalProperties")
                if isinstance(extra, dict):
                    for k, v in n.items():
                        if k not in props:
                            descend(extra, v, [*p, k])
            elif isinstance(n, list) and isinstance(s.get("items"), dict):
                for idx, item in enumerate(n):
                    descend(s["items"], item, [*p, idx])

        descend(sub, node, path)
        return found

    return walk(schema_name, value, [])


def fast_valid(schema_name: str, value: Any) -> bool:
    pred = _compiled().get(schema_name)
    if pred is None or not pred(value):
        return False
    if not _has_semantics().get(schema_name, False):
        return True
    return not _tree_semantic_issues(schema_name, value)


def validation_issues(schema_name: str, value: Any) -> list[dict[str, Any]]:
    validator = _validators().get(schema_name)
    if validator is None:
        raise KeyError(f"unknown contract schema: {schema_name}")
    issues = []

    def _error_path(err: Any) -> list[Any]:
        path = list(err.absolute_path)
        if err.validator == "required":
            match = re.match(r"^'([^']+)' is a required property$", err.message)
            if match:
                path.append(match.group(1))
        return path

    for error in validator.iter_errors(value):
        if error.validator in ("anyOf", "oneOf") and error.context:
            for sub in error.context:
                if sub.validator not in ("anyOf", "oneOf"):
                    issues.append({"path": _error_path(sub), "code": VALIDATOR_CODE_MAP.get(sub.validator, "custom"), "message": "invalid field"})
            continue
        issues.append(
            {
                "path": _error_path(error),
                "code": VALIDATOR_CODE_MAP.get(error.validator, "custom"),
                "message": "invalid field",
            }
        )
    return issues


def normalize_contract(schema_name: str, value: Any) -> Any:
    schemas = _all_schemas()
    compiled = _compiled()

    def walk(schema: dict[str, Any], node: Any, depth: int) -> Any:
        if depth > 64:
            return node
        if "$ref" in schema:
            return walk(schemas[schema["$ref"].rsplit("/", 1)[-1]], node, depth + 1)
        if "anyOf" in schema:
            for sub in schema["anyOf"]:
                pred = _compile_pred(sub, schemas)
                if pred(node):
                    return walk(sub, node, depth + 1)
            return node
        if "allOf" in schema:
            for sub in schema["allOf"]:
                if sub:
                    node = walk(sub, node, depth + 1)
            return node
        if isinstance(node, str) and schema.get("x-trim") in ("before", "after"):
            return node.strip()
        if isinstance(node, list) and isinstance(schema.get("items"), dict):
            return [walk(schema["items"], item, depth + 1) for item in node]
        if isinstance(node, dict):
            props = schema.get("properties") or {}
            extra = schema.get("additionalProperties")
            out = dict(node)
            for key, sub in props.items():
                if key in out:
                    out[key] = walk(sub, out[key], depth + 1)
            if isinstance(extra, dict):
                for key in out:
                    if key not in props:
                        out[key] = walk(extra, out[key], depth + 1)
            return out
        return node

    if schema_name not in schemas:
        raise KeyError(f"unknown contract schema: {schema_name}")
    _ = compiled
    return walk({"$ref": f"#/components/schemas/{schema_name}"}, clone(value), 0)


def _issue(path: list[Any], code: str = "custom") -> dict[str, Any]:
    return {"path": path, "code": code, "message": "invalid field"}


def _same_ref(a: Any, b: Any) -> bool:
    return isinstance(a, dict) and isinstance(b, dict) and a.get("artifactId") == b.get("artifactId") and a.get("version") == b.get("version")


def _chapter_matches_kind(kind: Any, chapter: Any) -> bool:
    return (kind in PER_CHAPTER_KINDS) == (chapter is not None)


def _command_observation_issues(kind: str, v: dict[str, Any]) -> list[dict[str, Any]]:
    if v.get("kind") != "execution-result":
        return []
    op = v.get("operation")
    regen = v.get("regeneration")
    expected = v.get("expectedHead")
    attempts = v.get("attemptIds") or []
    bad = False
    if regen is not None:
        bad = bad or op != f"regenerate-{kind}" or not isinstance(expected, dict) or not _same_ref(regen.get(f"expected{kind.capitalize()}"), expected)
    if (op == f"generate-{kind}") != (expected is None):
        bad = True
    if op in (f"approve-{kind}", "save-prose") and attempts:
        bad = True
    if (op == "save-prose") != (isinstance(expected, dict) and expected.get("humanStatus") is not None):
        bad = True
    if len(set(attempts)) != len(attempts):
        bad = True
    outcome = v.get("writeOutcome")
    result = v.get("resultHead")
    stage = v.get("failureStage")
    if outcome == "committed":
        if not isinstance(result, dict) or stage is not None:
            bad = True
        else:
            status = (
                expected.get("humanStatus") if op == "save-prose" and isinstance(expected, dict)
                else "approved" if op == f"approve-{kind}" else "pending"
            )
            version = expected.get("version") if op == f"approve-{kind}" and isinstance(expected, dict) else ((expected or {}).get("version") or 0) + 1
            if result.get("humanStatus") != status or result.get("version") != version:
                bad = True
            if isinstance(expected, dict) and ((result.get("artifactId") == expected.get("artifactId")) != (op == f"approve-{kind}")):
                bad = True
    elif not stage or result is not None:
        bad = True
    return [_issue([])] if bad else []


def _semantic_issues(schema_name: str, value: Any) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    if not isinstance(value, dict):
        return issues

    if schema_name == "creativeContentSchema" and isinstance(value.get("directions"), list):
        dir_ids: set[str] = set()
        for i, pack in enumerate(value["directions"]):
            if not isinstance(pack, dict):
                continue
            direction_id = pack.get("directionId")
            if isinstance(direction_id, str):
                if direction_id in dir_ids:
                    issues.append(_issue(["directions", i, "directionId"]))
                dir_ids.add(direction_id)

    elif schema_name == "outlineContentSchema" and isinstance(value.get("arcs"), list):
        arc_ids: set[str] = set()
        seg_ids: set[str] = set()
        for i, arc in enumerate(value["arcs"]):
            if not isinstance(arc, dict):
                continue
            arc_id = arc.get("arcId")
            if isinstance(arc_id, str):
                if arc_id in arc_ids:
                    issues.append(_issue(["arcs", i, "arcId"]))
                arc_ids.add(arc_id)
            for j, seg in enumerate(arc.get("segments") or []):
                if isinstance(seg, dict) and isinstance(seg.get("segmentId"), str):
                    sid = seg["segmentId"]
                    if sid in seg_ids:
                        issues.append(_issue(["arcs", i, "segments", j, "segmentId"]))
                    seg_ids.add(sid)

    elif schema_name in ("settingContentSchema", "settingReviewDraftSchema", "settingDraftSchema"):
        setting_ids: set[str] = set()
        count = 0
        chars = utf16_length(value.get("overview") or "") if isinstance(value.get("overview"), str) else 0
        for section_name in ("world", "characters", "factions", "relationships"):
            for i, item in enumerate(value.get(section_name) or []):
                if not isinstance(item, dict):
                    continue
                count += 1
                if isinstance(item.get("title"), str):
                    chars += utf16_length(item["title"])
                if isinstance(item.get("content"), str):
                    chars += utf16_length(item["content"])
                item_id = item.get("itemId")
                if isinstance(item_id, str):
                    if item_id in setting_ids:
                        issues.append(_issue([section_name, i, "itemId"]))
                    setting_ids.add(item_id)
        for i, section in enumerate(value.get("extensions") or []):
            if not isinstance(section, dict):
                continue
            if isinstance(section.get("title"), str):
                chars += utf16_length(section["title"])
            section_id = section.get("sectionId")
            if isinstance(section_id, str):
                if section_id in setting_ids:
                    issues.append(_issue(["extensions", i, "sectionId"]))
                setting_ids.add(section_id)
            for j, item in enumerate(section.get("items") or []):
                if not isinstance(item, dict):
                    continue
                count += 1
                if isinstance(item.get("title"), str):
                    chars += utf16_length(item["title"])
                if isinstance(item.get("content"), str):
                    chars += utf16_length(item["content"])
                item_id = item.get("itemId")
                if isinstance(item_id, str):
                    if item_id in setting_ids:
                        issues.append(_issue(["extensions", i, "items", j, "itemId"]))
                    setting_ids.add(item_id)
        if count > 256 or chars > 200_000:
            issues.append(_issue([]))

    elif schema_name in ("beatContentSchema", "beatReviewDraftSchema", "beatEditDraftSchema", "beatDraftSchema"):
        beat_ids: set[str] = set()
        beat_chars = sum(utf16_length(value[k]) for k in ("title", "goal", "ending") if isinstance(value.get(k), str))
        for i, item in enumerate(value.get("writingPlan") or []):
            if not isinstance(item, dict):
                continue
            beat_chars += sum(utf16_length(item[k]) for k in ("title", "content") if isinstance(item.get(k), str))
            item_id = item.get("itemId")
            if isinstance(item_id, str):
                if item_id in beat_ids:
                    issues.append(_issue(["writingPlan", i, "itemId"]))
                beat_ids.add(item_id)
        if beat_chars > 100_000:
            issues.append(_issue([]))

    elif schema_name in ("badExampleRequestSchema", "badExampleSchema"):
        text = value.get("text")
        start, end = value.get("start"), value.get("end")
        if isinstance(text, str) and has_lone_surrogate(text):
            issues.append(_issue(["text"]))
        if isinstance(text, str) and isinstance(start, int) and isinstance(end, int):
            if end <= start or end - start != utf16_length(text):
                issues.append(_issue([]))

    elif schema_name == "badExamplePageSchema":
        items = value.get("items") or []
        ids = [item.get("id") for item in items if isinstance(item, dict)]
        if len(set(ids)) != len(ids) or any(isinstance(item, dict) and (item.get("workId") != value.get("workId") or ("chapter" in value and item.get("chapter") != value["chapter"])) for item in items):
            issues.append(_issue([]))
        cursor = value.get("nextCursor")
        if cursor is not None and (len(items) != 50 or cursor <= (value.get("after") or 0)):
            issues.append(_issue(["nextCursor"]))

    elif schema_name in ("artifactInputSchema", "approveRequestSchema", "gateRefSchema"):
        if not _chapter_matches_kind(value.get("kind"), value.get("chapter")):
            issues.append(_issue(["chapter"]))

    elif schema_name == "creativeRegenerateRequestSchema":
        if (value.get("expectedArtifactId") is None) != (value.get("expectedHeadVersion") is None):
            issues.append(_issue(["expectedArtifactId"]))

    elif schema_name in ("beatRegenerateRequestSchema", "proseRegenerateRequestSchema"):
        regen = value.get("regeneration")
        if isinstance(regen, dict):
            target = "expectedBeat" if schema_name.startswith("beat") else "expectedProse"
            expected = {"artifactId": value.get("expectedArtifactId"), "version": value.get("expectedHeadVersion")}
            if not _same_ref(regen.get(target), expected):
                issues.append(_issue(["regeneration"]))

    elif schema_name == "proseSaveRequestSchema" and isinstance(value.get("content"), dict):
        if value.get("expectedHumanStatus") == "approved" and not str(value["content"].get("text") or "").strip():
            issues.append(_issue(["content", "text"]))

    elif schema_name == "proseArtifactSchema" and isinstance(value.get("content"), dict):
        if value.get("humanStatus") == "approved" and not str(value["content"].get("text") or "").strip():
            issues.append(_issue(["content", "text"]))

    elif schema_name == "settingExtensionImpactSchema":
        if value.get("continuityWarning") != ((value.get("approvedChapterCount") or 0) > 0):
            issues.append(_issue(["continuityWarning"]))

    elif schema_name == "settingExtensionProposalRecordSchema":
        req = value.get("request")
        if isinstance(req, dict):
            if value.get("workId") != req.get("workId"):
                issues.append(_issue(["request", "workId"]))
            if value.get("requestId") != req.get("requestId"):
                issues.append(_issue(["request", "requestId"]))
            if not _same_ref(value.get("expectedBase"), req.get("expectedBase")):
                issues.append(_issue(["request", "expectedBase"]))
            ext, req_ext = value.get("extension"), req.get("extension")
            if isinstance(ext, dict) and isinstance(req_ext, dict):
                if ext.get("title") != req_ext.get("title"):
                    issues.append(_issue(["extension", "title"]))
                ext_items, req_items = ext.get("items") or [], req_ext.get("items") or []
                if len(ext_items) != len(req_items):
                    issues.append(_issue(["extension", "items"]))
                for idx, (item, requested) in enumerate(zip(ext_items, req_items, strict=False)):
                    if isinstance(item, dict) and isinstance(requested, dict):
                        if item.get("title") != requested.get("title"):
                            issues.append(_issue(["extension", "items", idx, "title"]))
                        if item.get("content") != requested.get("content"):
                            issues.append(_issue(["extension", "items", idx, "content"]))
        status, candidate = value.get("status"), value.get("candidate")
        if (status == "approved" and candidate is None) or (status in ("pending", "cancelled") and candidate is not None):
            issues.append(_issue(["candidate"]))

    elif schema_name in ("beatCommandObservationSchema", "proseCommandObservationSchema"):
        issues.extend(_command_observation_issues("beat" if schema_name.startswith("beat") else "prose", value))

    elif schema_name in ("beatCommandResponseSchema", "proseCommandResponseSchema"):
        cmd, artifact = value.get("command") or {}, value.get("artifact") or {}
        result = cmd.get("resultHead") or {}
        if (
            cmd.get("kind") != "execution-result"
            or cmd.get("writeOutcome") != "committed"
            or (cmd.get("target") or {}).get("chapter") != artifact.get("chapter")
            or (cmd.get("target") or {}).get("workId") != artifact.get("workId")
            or result.get("artifactId") != artifact.get("id")
            or result.get("version") != artifact.get("version")
            or result.get("humanStatus") != artifact.get("humanStatus")
        ):
            issues.append(_issue([]))
        if schema_name.startswith("prose") and cmd.get("operation") != "save-prose" and check_contract("proseContentSchema", artifact.get("content")):
            issues.append(_issue(["artifact", "content"]))

    elif schema_name in ("beatCommandErrorSchema", "proseCommandErrorSchema"):
        cmd = value.get("command") or {}
        if cmd.get("writeOutcome") == "committed" or (
            cmd.get("kind") == "request-rejected" and value.get("code") not in ("bad-json", "invalid-input", "payload-too-large", "unsupported-chapter")
        ):
            issues.append(_issue([]))

    elif schema_name == "authorConfigViewSchema":
        effective = value.get("effective") or []
        files = value.get("files") or []
        ids = [s.get("id") for s in effective if isinstance(s, dict)]
        file_ids = [f.get("id") for f in files if isinstance(f, dict)]

        def in_library(ref: Any, kind: str) -> bool:
            return isinstance(ref, dict) and ref.get("kind") == kind and any(json_equal(ref, stored) for stored in files)

        if (
            len(set(ids)) != 6
            or len(set(file_ids)) != len(file_ids)
            or any(isinstance(f, dict) and f.get("workId") != value.get("workId") for f in files)
            or any(
                isinstance(s, dict) and (
                    str(s.get("model") or "").split(":", 1)[0] != s.get("provider")
                    or (s.get("systemPrompt") is not None and not in_library(s.get("systemPrompt"), "prompt"))
                    or any(not in_library(f, "skill") for f in (s.get("skills") or []))
                    or len({f.get("id") for f in (s.get("skills") or []) if isinstance(f, dict)}) != len(s.get("skills") or [])
                )
                for s in effective
            )
        ):
            issues.append(_issue(["effective"]))

    elif schema_name in ("workDetailSchema", "workViewSchema"):
        work_seen: set[tuple[Any, Any]] = set()
        for i, artifact in enumerate(value.get("artifacts") or []):
            if not isinstance(artifact, dict):
                continue
            if artifact.get("workId") != value.get("id"):
                issues.append(_issue(["artifacts", i, "workId"]))
            address = (artifact.get("kind"), artifact.get("chapter"))
            if address in work_seen:
                issues.append(_issue(["artifacts", i]))
            work_seen.add(address)

    elif schema_name == "stepExperimentRequestSchema":
        step_id = str(value.get("stepId") or "")
        inp = value.get("input") or {}
        regen = inp.get("regeneration")
        chapter_step = step_id in ("beat", "prose")
        if chapter_step != (inp.get("chapter") is not None):
            issues.append(_issue(["input", "chapter"]))
        if regen is not None:
            if not chapter_step and step_id != "creative":
                issues.append(_issue(["input", "regeneration"]))
            expected_content = {"creative": "creativeContentSchema", "beat": "beatEditDraftSchema", "prose": "proseEditDraftSchema"}.get(step_id)
            content = regen.get("content") if isinstance(regen, dict) else None
            if expected_content == "creativeContentSchema":
                if content is not None and check_contract("creativeContentSchema", content):
                    issues.append(_issue(["input", "regeneration", "content"]))
            elif expected_content and check_contract(expected_content, content):
                issues.append(_issue(["input", "regeneration", "content"]))

    elif schema_name == "stepExperimentResponseSchema" and value.get("kind") == "succeeded":
        resp_step_id = value.get("stepId")
        if resp_step_id in ("caption", "creative", "outline", "setting", "beat", "prose"):
            issues.extend(_issue(["content", *i["path"]], i["code"]) for i in check_contract(f"{resp_step_id}ContentSchema", value.get("content")))

    return issues


def check_contract(schema_name: str, value: Any) -> list[dict[str, Any]]:
    if fast_valid(schema_name, value):
        return []
    return validation_issues(schema_name, value) + _tree_semantic_issues(schema_name, value)


def parse_contract(schema_name: str, value: Any, *, content_error: bool = True) -> Any:
    issues = check_contract(schema_name, value)
    if issues:
        raise ContractValidationError(issues, content_error=content_error)
    return normalize_contract(schema_name, value)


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
        or not _chapter_matches_kind(kind, chapter)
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
