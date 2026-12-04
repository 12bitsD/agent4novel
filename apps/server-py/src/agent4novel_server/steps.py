from __future__ import annotations

import json
import time
import uuid
from typing import Any, Awaitable, Callable

from .contracts import json_dumps, parse_contract, utf16_length, utf16_slice
from .errors import ContractValidationError, KnownError
from .llm import ModelRuntime

StepFn = Callable[[dict[str, Any], dict[str, Any]], Awaitable[dict[str, Any]]]


def pretty(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2)


def truncate_seed(seed: str) -> str:
    return utf16_slice(seed, 0, 100_000) if utf16_length(seed) > 100_000 else seed


def assign_setting_ids(draft: dict[str, Any], baseline: dict[str, Any] | None = None) -> dict[str, Any]:
    used: set[str] = set()
    for section in ("world", "characters", "factions", "relationships"):
        for item in draft.get(section) or []:
            if item.get("itemId"):
                used.add(item["itemId"])
    for section in draft.get("extensions") or []:
        if section.get("sectionId"):
            used.add(section["sectionId"])
        for item in section.get("items") or []:
            if item.get("itemId"):
                used.add(item["itemId"])

    if baseline is not None:
        baseline_items = {
            item["itemId"]
            for section in ("world", "characters", "factions", "relationships")
            for item in baseline.get(section) or []
        } | {item["itemId"] for ext in baseline.get("extensions") or [] for item in ext.get("items") or []}
        baseline_sections = {ext["sectionId"] for ext in baseline.get("extensions") or []}
        for section in ("world", "characters", "factions", "relationships"):
            for i, item in enumerate(draft.get(section) or []):
                if item.get("itemId") is not None and item["itemId"] not in baseline_items:
                    raise ContractValidationError([{"path": [section, i, "itemId"], "code": "custom", "message": "invalid field"}])
        for i, ext in enumerate(draft.get("extensions") or []):
            if ext.get("sectionId") is not None and ext["sectionId"] not in baseline_sections:
                raise ContractValidationError([{"path": ["extensions", i, "sectionId"], "code": "custom", "message": "invalid field"}])
            for j, item in enumerate(ext.get("items") or []):
                if item.get("itemId") is not None and item["itemId"] not in baseline_items:
                    raise ContractValidationError([{"path": ["extensions", i, "items", j, "itemId"], "code": "custom", "message": "invalid field"}])
        used |= baseline_items | baseline_sections

    def next_id(prefix: str) -> str:
        while True:
            value = f"{prefix}-{uuid.uuid4()}"
            if value not in used:
                used.add(value)
                return value

    def items(values: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [{**item, "itemId": item.get("itemId") or next_id("item")} for item in values]

    content = {
        "overview": draft["overview"],
        "world": items(draft["world"]),
        "characters": items(draft["characters"]),
        "factions": items(draft.get("factions") or []),
        "relationships": items(draft.get("relationships") or []),
        "extensions": [
            {
                **({"sectionId": section["sectionId"]} if section.get("sectionId") else {"sectionId": next_id("section")}),
                "title": section["title"],
                "items": items(section["items"]),
            }
            for section in draft.get("extensions") or []
        ],
    }
    return parse_contract("settingContentSchema", content)


def assert_beat_ids(draft: dict[str, Any], baseline: dict[str, Any] | None = None) -> None:
    allowed = {item["itemId"] for item in (baseline or {}).get("writingPlan") or []}
    seen: set[str] = set()
    for i, item in enumerate(draft.get("writingPlan") or []):
        item_id = item.get("itemId")
        if item_id is not None and (item_id not in allowed or item_id in seen):
            raise ContractValidationError([{"path": ["writingPlan", i, "itemId"], "code": "custom", "message": "invalid field"}])
        if item_id is not None:
            seen.add(item_id)


def assign_beat_ids(draft: dict[str, Any], baseline: dict[str, Any] | None = None) -> dict[str, Any]:
    assert_beat_ids(draft, baseline)
    used = {item["itemId"] for item in (baseline or {}).get("writingPlan") or []}
    plan = []
    for item in draft["writingPlan"]:
        item_id = item.get("itemId")
        if not item_id:
            item_id = f"beat-item-{uuid.uuid4()}"
            while item_id in used:
                item_id = f"beat-item-{uuid.uuid4()}"
            used.add(item_id)
        plan.append({**item, "itemId": item_id})
    return parse_contract("beatContentSchema", {**draft, "writingPlan": plan})


def fake_steps() -> dict[str, StepFn]:
    async def caption(step_input: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
        seed = step_input["seed"]
        return {
            "content": {
                "inputStage": "脑洞",
                "summary": f"(演示)一份关于「{utf16_slice(seed, 0, 40)}」的素材,核心是一个差异化点子。",
                "elements": [
                    {"kind": "设定", "content": f"基于输入:{utf16_slice(seed, 0, 50)}"},
                    {"kind": "冲突", "content": "(演示)主角处境与目标之间的核心矛盾"},
                ],
                "gaps": ["(演示)主角动机未明确"],
            }
        }

    async def creative(step_input: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
        count = config.get("directionCount") or 2
        seed = step_input["seed"]
        wid = step_input["workId"]
        flavors = ["稳健王道", "黑深残", "轻松日常"]
        directions = []
        for i in range(count):
            flavor = flavors[i]
            directions.append(
                {
                    "directionId": f"{wid}-dir-{i + 1}",
                    "title": f"(演示)方向{'ABC'[i]}:{flavor}",
                    "hook": f"(演示)主角在「{utf16_slice(seed, 0, 30)}」中以{flavor}方式逆势崛起",
                    "tags": ["演示", flavor],
                    "synopsis": f"(演示){utf16_slice(seed, 0, 60)}……故事以{flavor}基调展开,经转折抵达结局。",
                    "characters": [{"title": "主角", "content": f"(演示){flavor}路线的主人公"}],
                    "setting": [{"title": "(演示)世界观", "content": f"基于输入:{utf16_slice(seed, 0, 50)}"}],
                    "payoffs": [f"(演示){flavor}爽点:以小博大"],
                    "outline": [{"title": "(演示)主线", "content": "开端 → 发展 → 高潮 → 结局"}],
                }
            )
        return {"content": {"directions": directions}}

    async def outline(step_input: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
        seed = step_input["seed"]
        wid = step_input["workId"]
        arcs = []
        for i, title in enumerate(["开局立足", "冲突升级", "高潮收束"]):
            arc_id = f"{wid}-arc-{i + 1}"
            arcs.append(
                {
                    "arcId": arc_id,
                    "title": f"(演示){title}",
                    "conflict": f"(演示)第 {i + 1} 弧核心冲突:基于「{utf16_slice(seed, 0, 30)}」的矛盾",
                    "development": "(演示)冲突逐步升级,主角应对并成长",
                    "resolution": "(演示)矛盾解决,收束到新的局势起点",
                    "segments": [
                        {
                            "segmentId": f"{arc_id}-seg-{j}",
                            "title": f"(演示)剧情点 {j}",
                            "summary": f"(演示)本段发生的关键事件 {j}",
                            "outcome": f"(演示)本段结束后的局势 {j}",
                        }
                        for j in (1, 2, 3)
                    ],
                }
            )
        return {"content": {"arcs": arcs}}

    async def setting(step_input: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
        direction = step_input["upstream"]["creative"]["directions"][0]
        return {
            "content": assign_setting_ids(
                {
                    "overview": f"(演示){direction['synopsis']}",
                    "world": [{"title": "故事世界", "content": f"(演示)基于「{utf16_slice(step_input['seed'], 0, 80)}」展开，世界规则在整部作品中保持一致。"}],
                    "characters": [{"title": "主角", "content": f"(演示)围绕「{direction['hook']}」行动，在关键选择中成长。"}],
                    "factions": [],
                    "relationships": [],
                    "extensions": [],
                }
            )
        }

    async def beat(step_input: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
        chapter = step_input["chapter"]
        upstream = step_input["upstream"]
        regeneration = step_input.get("regeneration")
        segment = upstream["outline"]["arcs"][0]["segments"][0]
        previous = upstream.get("previousChapter")
        if regeneration:
            goal = f"(演示再生){regeneration['content']['goal']}\n修改意见：{regeneration['instructions'] or '重新安排本章'}"
        elif previous:
            goal = f"(演示)承接第 {previous['chapter']} 章已通过正文（{utf16_length(previous['prose']['text'])} 字），继续当前情境。"
        else:
            goal = f"(演示)围绕「{segment['title']}」展开：{segment['summary']}"
        return {
            "content": assign_beat_ids(
                {
                    "title": "(演示)第一章：初遇变局" if chapter == 1 else f"(演示)第 {chapter} 章：继续追寻",
                    "goal": goal,
                    "writingPlan": [
                        {
                            "title": "延续处境" if previous else "建立处境",
                            "content": (
                                "- 延续上一章留下的行动，不重复故事开篇。"
                                if previous
                                else "- 展示故事世界中的日常。\n- 让主要人物在行动中出现。"
                            )
                            + f"\n\n{upstream['setting']['world'][0]['content']}",
                        },
                        {"title": "遇到变化并选择", "content": "引入打破日常的线索，让主角作出一个有代价的选择；留下后续追问。"},
                    ],
                    "ending": (
                        f"(演示)朝「{segment['outcome']}」迈出第一步，停在主角将要行动的位置，不提前完成整条弧线。"
                        if chapter == 1
                        else "(演示)完成本章行动后出现新的线索，保持故事继续推进。"
                    ),
                }
            )
        }

    async def prose(step_input: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
        upstream = step_input["upstream"]
        regeneration = step_input.get("regeneration")
        previous = upstream.get("previousChapter")
        parts = [
            f"(演示){upstream['beat']['title']}。{upstream['beat']['goal']}",
            upstream["setting"]["world"][0]["content"],
        ]
        if previous:
            parts.append(f"(演示)承接第 {previous['chapter']} 章最终正文（{utf16_length(previous['prose']['text'])} 字），继续人物的行动。")
        parts.extend(item["content"] for item in upstream["beat"]["writingPlan"])
        if regeneration:
            parts.append(regeneration["content"]["text"])
            parts.append(f"本次意见：{regeneration['instructions'] or '基于当前正文重新尝试。'}")
        parts.append(upstream["beat"]["ending"])
        return {"content": {"text": "\n\n".join(parts)}}

    return {"caption": caption, "creative": creative, "outline": outline, "setting": setting, "beat": beat, "prose": prose}


def real_steps(runtime: ModelRuntime) -> dict[str, StepFn]:
    async def caption(step_input: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
        content = await runtime.call_llm(
            schema_name="captionContentSchema",
            system=runtime.system_for("caption", config),
            prompt=f"作者原始素材:\n{truncate_seed(step_input['seed'])}\n\n请输出提炼稿。",
            config=config,
            work_id=step_input["workId"],
            step_id="caption",
            attempt_id=f"{step_input['workId']}-caption-{int(time.time() * 1000)}",
        )
        return {"content": content}

    async def creative(step_input: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
        count = config.get("directionCount") or 2
        attempt_id = f"{step_input['workId']}-creative-{int(time.time() * 1000)}"
        sections = [
            f"作者原始素材:\n{truncate_seed(step_input['seed'])}",
            f"素材提炼稿:\n{pretty(step_input['upstream']['caption'])}",
        ]
        regen = step_input.get("regeneration")
        if regen:
            sections.append(f"当前已保存方向包(仅供本次再生参考):\n{pretty(regen['content'])}")
            sections.append(f"作者补充想法:\n{regen['instructions']}")
        sections.append(f"请产出 {count} 个差异化的创作方向(创意稿)。")
        raw = await runtime.call_llm(
            schema_name="creativeLlmOutputSchema",
            system=runtime.system_for("creative", config),
            prompt="\n\n".join(sections),
            config=config,
            work_id=step_input["workId"],
            step_id="creative",
            attempt_id=attempt_id,
            effective_config={"directionCount": count},
        )
        if len(raw["directions"]) != count:
            raise KnownError("llm-invalid-output", "direction count mismatch", retryable=True, attempt_id=attempt_id)
        directions = [{**d, "directionId": f"{step_input['workId']}-dir-{i + 1}"} for i, d in enumerate(raw["directions"])]
        return {"content": parse_contract("creativeContentSchema", {"directions": directions})}

    async def outline(step_input: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
        wid = step_input["workId"]
        creative_content = step_input["upstream"]["creative"]
        prompt = "\n\n".join(
            [
                f"作者原始素材:\n{truncate_seed(step_input['seed'])}",
                f"选定创作方向(创意稿):\n{pretty(creative_content['directions'][0])}",
                "请产出全书大纲(弧线 + 剧情点两层结构)。",
            ]
        )
        raw = await runtime.call_llm(
            schema_name="outlineLlmOutputSchema",
            system=runtime.system_for("outline", config),
            prompt=prompt,
            config=config,
            work_id=wid,
            step_id="outline",
            attempt_id=f"{wid}-outline-{int(time.time() * 1000)}",
            max_output_tokens=16_000,
        )
        arcs = []
        for i, arc in enumerate(raw["arcs"]):
            arc_id = f"{wid}-arc-{i + 1}"
            arcs.append({**arc, "arcId": arc_id, "segments": [{**seg, "segmentId": f"{arc_id}-seg-{j + 1}"} for j, seg in enumerate(arc["segments"])]})
        return {"content": parse_contract("outlineContentSchema", {"arcs": arcs})}

    async def setting(step_input: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
        upstream = step_input["upstream"]
        prompt = "\n\n".join(
            [
                f"作者原始素材:\n{truncate_seed(step_input['seed'])}",
                f"素材提炼稿:\n{pretty(upstream['caption'])}",
                f"选定创作方向(创意稿):\n{pretty(upstream['creative']['directions'][0])}",
                f"已通过大纲:\n{pretty(upstream['outline'])}",
                "请整份产出完整设定，供作者编辑并通过。",
            ]
        )
        draft = await runtime.call_llm(
            schema_name="settingDraftSchema",
            system=runtime.system_for("setting", config),
            prompt=prompt,
            config=config,
            work_id=step_input["workId"],
            step_id="setting",
            attempt_id=f"{step_input['workId']}-setting-{uuid.uuid4()}",
            max_output_tokens=16_000,
        )
        return {"content": assign_setting_ids(draft)}

    def _check_budget(kind: str, system: str, context: dict[str, Any]) -> None:
        actual = utf16_length(system) + utf16_length(context["prompt"])
        if actual <= 400_000:
            return
        budget = {
            "limit": 400_000,
            "actualLength": actual,
            "systemChars": utf16_length(system),
            **({"outlineChars": utf16_length(context["outlineText"])} if kind == "beat" else {"beatChars": utf16_length(context["beatText"])}),
            "settingChars": utf16_length(context["settingText"]),
            "previousChapterChars": utf16_length(context["previousChapterText"] or ""),
            "draftChars": utf16_length(context["draftText"] or ""),
            "instructionsChars": context["instructionsChars"],
        }
        raise KnownError("input-budget-exceeded", f"assembled {kind} context exceeds budget", input_budget=budget)

    async def beat(step_input: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
        chapter = step_input["chapter"]
        upstream = step_input["upstream"]
        regen = step_input.get("regeneration")
        outline_text = json_dumps(upstream["outline"])
        setting_text = json_dumps(upstream["setting"])
        previous_text = json_dumps(upstream["previousChapter"]) if upstream.get("previousChapter") else None
        draft_text = (
            json_dumps({**regen["content"], "writingPlan": [{"title": c["title"], "content": c["content"]} for c in regen["content"]["writingPlan"]]})
            if regen
            else None
        )
        sections = [
            f"模式：{'regenerate' if regen else 'initial'}；当前章号：{chapter}",
            f"完整已通过大纲：\n{outline_text}",
            f"完整已通过设定：\n{setting_text}",
        ]
        if previous_text:
            sections.append(f"完整已通过上一章（实际正文优先于章纲计划）：\n{previous_text}")
        if regen:
            sections.append(f"作者当前页章纲（可能尚未编辑完整）：\n{draft_text}")
            sections.append(f"本次修改意见：\n{regen['instructions']}")
        sections.append(f"请生成第 {chapter} 章的完整章纲，供作者审阅；只规划当前章，不生成其他章节。")
        system = runtime.system_for("beat", config)
        context: dict[str, Any] = {
            "prompt": "\n\n".join(sections),
            "outlineText": outline_text,
            "settingText": setting_text,
            "previousChapterText": previous_text,
            "draftText": draft_text,
            "instructionsChars": utf16_length(regen["instructions"]) if regen else 0,
        }
        _check_budget("beat", system, context)
        draft = await runtime.call_llm(
            schema_name="beatDraftSchema",
            system=system,
            prompt=context["prompt"],
            config=config,
            work_id=step_input["workId"],
            step_id="beat",
            chapter=chapter,
            attempt_id=f"{step_input['workId']}-beat-{chapter}-{uuid.uuid4()}",
            max_output_tokens=8000,
        )
        return {"content": assign_beat_ids(draft)}

    async def prose(step_input: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
        chapter = step_input["chapter"]
        upstream = step_input["upstream"]
        regen = step_input.get("regeneration")
        beat_text = json_dumps(upstream["beat"])
        setting_text = json_dumps(upstream["setting"])
        previous_text = json_dumps(upstream["previousChapter"]) if upstream.get("previousChapter") else None
        draft_text = json_dumps(regen["content"]) if regen else None
        sections = [
            f"模式：{'regenerate' if regen else 'initial'}；当前章号：{chapter}",
            f"完整已通过章纲：\n{beat_text}",
            f"完整已通过设定：\n{setting_text}",
        ]
        if previous_text:
            sections.append(f"完整已通过上一章（实际正文优先于章纲计划）：\n{previous_text}")
        if regen:
            sections.append(f"作者当前编辑的正文：\n{draft_text}")
            sections.append(f"本次修改意见：\n{regen['instructions']}")
        sections.append(f"请返回第 {chapter} 章完整正文，供作者独立把关。保持章纲方向及章末落点，不提前续写第 {chapter + 1} 章。")
        system = runtime.system_for("prose", config)
        context: dict[str, Any] = {
            "prompt": "\n\n".join(sections),
            "beatText": beat_text,
            "settingText": setting_text,
            "previousChapterText": previous_text,
            "draftText": draft_text,
            "instructionsChars": utf16_length(regen["instructions"]) if regen else 0,
        }
        _check_budget("prose", system, context)
        content = await runtime.call_llm(
            schema_name="proseContentSchema",
            system=system,
            prompt=context["prompt"],
            config=config,
            work_id=step_input["workId"],
            step_id="prose",
            chapter=chapter,
            attempt_id=f"{step_input['workId']}-prose-{chapter}-{uuid.uuid4()}",
            max_output_tokens=16_000,
        )
        return {"content": content}

    return {"caption": caption, "creative": creative, "outline": outline, "setting": setting, "beat": beat, "prose": prose}
