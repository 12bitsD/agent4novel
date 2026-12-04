from __future__ import annotations

from hypothesis import given, settings, strategies as st

from agent4novel_server.contracts import fast_valid, json_equal, validation_issues


def test_json_equal_ignores_key_order_but_distinguishes_bool_from_int() -> None:
    assert json_equal({"itemId": "a", "title": "t", "nested": [{"x": 1, "y": 2}]}, {"nested": [{"y": 2, "x": 1}], "title": "t", "itemId": "a"}) is True
    assert json_equal({"a": 1}, {"a": True}) is False
    assert json_equal({"a": 1}, {"a": 1.0}) is True
    assert json_equal([1, 2], [2, 1]) is False


def test_fast_validators_match_jsonschema_on_valid_and_mutated_inputs() -> None:
    valid_caption = {"inputStage": "脑洞", "summary": "提炼", "elements": [{"kind": "冲突", "content": "矛盾"}], "gaps": []}
    valid_creative = {
        "directions": [
            {"directionId": "d1", "title": "方向", "hook": "钩子", "tags": ["a"], "synopsis": "概要", "characters": [], "setting": [], "payoffs": [], "outline": []}
        ]
    }
    assert fast_valid("captionContentSchema", valid_caption) is True
    assert fast_valid("captionContentSchema", {"inputStage": "脑洞"}) is False
    assert fast_valid("captionContentSchema", {**valid_caption, "extra": 1}) is False
    assert fast_valid("creativeContentSchema", valid_creative) is True
    assert fast_valid("creativeContentSchema", {"directions": []}) is False
    assert fast_valid("proseContentSchema", {"text": "abc"}) is True
    assert fast_valid("proseContentSchema", {"text": 123}) is False
    valid_edit = {"title": "", "goal": "", "writingPlan": [{"title": "", "content": ""}], "ending": ""}
    assert fast_valid("beatEditDraftSchema", valid_edit) is True
    assert fast_valid("beatEditDraftSchema", {**valid_edit, "writingPlan": "not-an-array"}) is False
    assert fast_valid("beatEditDraftSchema", {**valid_edit, "writingPlan": [{"title": 1, "content": ""}]}) is False


@settings(max_examples=150)
@given(st.one_of(st.text(max_size=150), st.integers(), st.booleans(), st.none(), st.lists(st.text(max_size=20), max_size=5)))
def test_fast_validators_agree_with_jsonschema_on_prose_draft(value) -> None:
    payload = {"text": value}
    assert fast_valid("proseEditDraftSchema", payload) == (len(validation_issues("proseEditDraftSchema", payload)) == 0)
