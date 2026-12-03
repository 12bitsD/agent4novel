from __future__ import annotations

import uuid
from typing import Any

from .contracts import check_contract, clone, iso_now, json_dumps, parse_contract, validate_artifact
from .errors import KnownError, StoreContractError

SETTING_CARD_SECTIONS = ("world", "characters", "factions", "relationships")


def ref_of(artifact: dict[str, Any]) -> dict[str, Any]:
    return {"artifactId": artifact["id"], "version": artifact["version"]}


def same_ref(a: dict[str, Any] | None, b: dict[str, Any] | None) -> bool:
    return bool(a and b and a.get("artifactId") == b.get("artifactId") and a.get("version") == b.get("version"))


def setting_head(work: dict[str, Any]) -> dict[str, Any] | None:
    return next((a for a in work["artifacts"] if a["kind"] == "setting"), None)


def pending_chapter(work: dict[str, Any]) -> bool:
    return any(a["kind"] in ("beat", "prose") and a["humanStatus"] == "pending" for a in work["artifacts"])


def merged_setting(baseline: dict[str, Any], extension: dict[str, Any]) -> dict[str, Any]:
    merged = clone(baseline)
    merged["extensions"] = list(baseline.get("extensions") or []) + [clone(extension)]
    return merged


def _approved_setting(artifact: dict[str, Any] | None, work_id: str, ref: dict[str, Any]) -> bool:
    return bool(
        artifact
        and artifact.get("workId") == work_id
        and artifact.get("kind") == "setting"
        and artifact.get("chapter") is None
        and artifact.get("humanStatus") == "approved"
        and same_ref(ref_of(artifact), ref)
    )


def is_valid_approved_extension_candidate(
    record: dict[str, Any],
    candidate: dict[str, Any] | None,
    base: dict[str, Any] | None,
) -> bool:
    if record["status"] != "approved":
        return True
    if not record.get("candidate") or not candidate or not base:
        return False
    if not _approved_setting(candidate, record["workId"], record["candidate"]):
        return False
    if not _approved_setting(base, record["workId"], record["expectedBase"]):
        return False
    if check_contract("settingContentSchema", base.get("content")):
        return False
    expected = merged_setting(base["content"], record["extension"])
    return (
        json_dumps(candidate["content"]) == json_dumps(expected)
        and json_dumps(candidate.get("inputs")) == json_dumps([{"kind": "setting", **record["expectedBase"]}])
    )


def extension_receipt(record: dict[str, Any], operation: str) -> dict[str, Any]:
    return {
        "requestId": record["requestId"],
        "workId": record["workId"],
        "operation": operation,
        "outcome": "success",
        "writeOutcome": "committed",
        "proposal": {"workId": record["workId"], "requestId": record["requestId"]},
        "candidate": clone(record["candidate"]) if operation == "approve" else None,
        "errorCode": None,
    }


def _chapter_impact(work: dict[str, Any]) -> dict[str, Any]:
    approved = {a.get("chapter") for a in work["artifacts"] if a["kind"] == "prose" and a["humanStatus"] == "approved"}
    pending = {a.get("chapter") for a in work["artifacts"] if a["kind"] in ("beat", "prose") and a["humanStatus"] == "pending"}
    return {
        "observedAt": iso_now(),
        "approvedChapterCount": len(approved),
        "pendingChapterCount": len(pending),
        "continuityWarning": len(approved) > 0,
        "historicalArtifactsUnchanged": True,
        "futureGeneration": "uses-after-approval",
        "automaticRewrite": False,
        "existingFactMutation": False,
    }


def extension_resource(work: dict[str, Any], request_id: str, record: dict[str, Any] | None) -> dict[str, Any]:
    common = {"kind": "setting-extension", "workId": work["id"], "requestId": request_id, "impact": _chapter_impact(work)}
    if record is None:
        return parse_contract(
            "settingExtensionResourceSchema",
            {**common, "status": "none", "proposal": None, "base": None, "extension": None, "candidate": None, "createdAt": None, "updatedAt": None},
        )
    head = setting_head(work)
    stale = record["status"] == "pending" and (
        head is None or head["humanStatus"] != "approved" or not same_ref(ref_of(head), record["expectedBase"])
    )
    return parse_contract(
        "settingExtensionResourceSchema",
        {
            **common,
            "status": "stale" if stale else record["status"],
            "proposal": {"workId": work["id"], "requestId": request_id},
            "base": clone(record["expectedBase"]),
            "extension": clone(record["extension"]),
            "candidate": clone(record["candidate"]),
            "createdAt": record["createdAt"],
            "updatedAt": record["updatedAt"],
        },
    )


def _new_extension(baseline: dict[str, Any], request: dict[str, Any]) -> dict[str, Any]:
    used: set[str] = set()
    for section in SETTING_CARD_SECTIONS:
        for item in baseline.get(section) or []:
            used.add(item["itemId"])
    for section in baseline.get("extensions") or []:
        used.add(section["sectionId"])
        for item in section["items"]:
            used.add(item["itemId"])

    def next_id(prefix: str) -> str:
        while True:
            value = f"{prefix}-{uuid.uuid4()}"
            if value not in used:
                used.add(value)
                return value

    extension = {
        "sectionId": next_id("section"),
        "title": request["extension"]["title"].strip(),
        "items": [
            {"title": item["title"].strip(), "content": item["content"].strip(), "itemId": next_id("item")}
            for item in request["extension"]["items"]
        ],
    }
    if check_contract("settingContentSchema", merged_setting(baseline, extension)):
        raise KnownError("setting-extension-limit", "merged setting exceeds logical limits")
    return extension


def propose_extension(work: dict[str, Any], request: dict[str, Any], prior: dict[str, Any] | None) -> tuple[dict[str, Any], bool]:
    issues = check_contract("settingExtensionProposeRequestSchema", request)
    if issues:
        raise KnownError("invalid-input", "invalid setting extension request")
    normalized = {
        "requestId": request["requestId"],
        "expectedBase": clone(request["expectedBase"]),
        "extension": {
            "title": request["extension"]["title"].strip(),
            "items": [{"title": item["title"].strip(), "content": item["content"].strip()} for item in request["extension"]["items"]],
        },
    }
    persisted = {**normalized, "workId": work["id"]}
    if prior is not None:
        if json_dumps(prior["request"]) != json_dumps(persisted):
            raise KnownError("setting-extension-request-conflict", "request identity already used")
        return prior, False

    head = setting_head(work)
    if head is None or head["humanStatus"] != "approved" or not same_ref(ref_of(head), normalized["expectedBase"]):
        raise KnownError("setting-extension-base-conflict", "setting base is not the current approved head")
    if pending_chapter(work):
        raise KnownError("setting-extension-chapter-pending", "a chapter is pending review")
    baseline = parse_contract("settingContentSchema", head["content"])
    extension = _new_extension(baseline, normalized)
    now = iso_now()
    record = {
        "workId": work["id"],
        "requestId": normalized["requestId"],
        "request": persisted,
        "expectedBase": clone(normalized["expectedBase"]),
        "extension": extension,
        "status": "pending",
        "candidate": None,
        "createdAt": now,
        "updatedAt": now,
    }
    if check_contract("settingExtensionProposalRecordSchema", record):
        raise StoreContractError("invalid-store-input")
    return record, True


def act_on_extension(
    work: dict[str, Any],
    request: dict[str, Any],
    record: dict[str, Any] | None,
    operation: str,
) -> tuple[dict[str, Any], dict[str, Any] | None, bool]:
    if check_contract("settingExtensionActionRequestSchema", request):
        raise KnownError("invalid-input", "invalid setting extension action")
    if record is None:
        raise KnownError("setting-extension-not-found", "setting extension not found")
    if not same_ref(record["expectedBase"], request["expectedBase"]):
        raise KnownError("setting-extension-stale", "proposal base does not match")
    terminal = "approved" if operation == "approve" else "cancelled"
    if record["status"] == terminal:
        return record, None, True
    if record["status"] != "pending":
        raise KnownError("setting-extension-state-conflict", "proposal is already terminal")
    updated_at = iso_now()
    if operation == "cancel":
        return {**record, "status": "cancelled", "updatedAt": updated_at}, None, False

    head = setting_head(work)
    if head is None or head["humanStatus"] != "approved" or not same_ref(ref_of(head), record["expectedBase"]):
        raise KnownError("setting-extension-stale", "setting base changed")
    if pending_chapter(work):
        raise KnownError("setting-extension-chapter-pending", "a chapter is pending review")
    merged = merged_setting(head["content"], record["extension"])
    if check_contract("settingContentSchema", merged):
        raise KnownError("setting-extension-invalid", "invalid append-only setting extension")
    artifact = validate_artifact(
        {
            "id": f"artifact-{uuid.uuid4()}",
            "workId": work["id"],
            "kind": "setting",
            "version": head["version"] + 1,
            "content": merged,
            "humanStatus": "approved",
            "createdAt": updated_at,
            "inputs": [{"kind": "setting", **record["expectedBase"]}],
        },
        "input",
    )
    return {**record, "status": "approved", "candidate": ref_of(artifact), "updatedAt": updated_at}, artifact, False
