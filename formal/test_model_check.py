from __future__ import annotations

import unittest
from dataclasses import replace

from formal.model_check import MUTATIONS, ReferenceModel, explore


class ModelCheckTest(unittest.TestCase):
    def test_reference_protocol_has_no_invariant_violation_within_bound(self) -> None:
        model = ReferenceModel()
        result = explore(model, max_version=2, max_states=60_000)
        self.assertIsNone(result.violation, result.violation)
        self.assertGreater(result.explored_states, 500)
        self.assertGreater(result.explored_transitions, 1_000)
        self.assertTrue(result.exhausted, "state space must be fully explored within bound")

    def test_every_injected_mutation_produces_a_concrete_counterexample(self) -> None:
        for mutation in sorted(MUTATIONS):
            with self.subTest(mutation=mutation):
                result = explore(ReferenceModel(mutations=frozenset({mutation})), max_version=2, max_states=60_000)
                self.assertIsNotNone(result.violation, f"mutation {mutation} escaped detection")
                violation = result.violation
                assert violation is not None
                self.assertTrue(violation.invariant.startswith("INV-"))
                self.assertGreater(len(violation.trace), 0)
                self.assertLessEqual(len(violation.trace), 6, "counterexample should be short and actionable")

    def test_late_pending_prose_save_cannot_overwrite_approved_head(self) -> None:
        model = ReferenceModel()
        state = model.initial_state()
        for command in model.bootstrap_to_prose_pending():
            state, outcome = model.step(state, command)
            self.assertEqual(outcome, "ok", f"{command} -> {outcome}")
        prose = state.head("prose")
        assert prose is not None
        state, outcome = model.step(state, ("finalize", "prose", prose[0], prose[1], True))
        self.assertEqual(outcome, "ok")
        approved = state.head("prose")
        assert approved is not None
        self.assertEqual(approved[2], "approved")
        state, outcome = model.step(state, ("save_prose", approved[0], approved[1], "pending", False))
        self.assertEqual(outcome, "version-conflict")
        self.assertEqual(state.head("prose"), approved)

    def test_generic_approve_rejects_dedicated_finalize_kinds(self) -> None:
        model = ReferenceModel()
        state = model.initial_state()
        for kind in ("setting", "beat", "prose"):
            next_state, outcome = model.step(state, ("generic_set_status", kind, "approved"))
            self.assertEqual(outcome, f"{kind}-approval-required")
            self.assertEqual(next_state, state)

    def test_route_boundary_rejects_generic_creative_approve(self) -> None:
        model = ReferenceModel(boundary="route")
        state = model.initial_state()
        for cmd in (("begin_generate", "caption"), ("commit_generate", "caption"), ("begin_generate", "creative"), ("commit_generate", "creative")):
            state, outcome = model.step(state, cmd)
            self.assertEqual(outcome, "ok")
        next_state, outcome = model.step(state, ("generic_set_status", "creative", "approved"))
        self.assertEqual(outcome, "direction-not-selected")
        self.assertEqual(next_state, state)

    def _proposed_extension_state(self, model: ReferenceModel):
        state = dict(model.frontier_states())["prose-pending"]
        state = replace_state_without_chapters(state)
        state, outcome = model.step(state, ("propose_extension", "req-1", "新设定：雨夜旧桥", "*"))
        assert outcome == "ok"
        return state

    def test_extension_approve_after_setting_head_moves_returns_stale(self) -> None:
        model = ReferenceModel()
        state = self._proposed_extension_state(model)
        state, outcome = model.step(state, ("propose_extension", "req-2", "第二扩展", "*"))
        self.assertEqual(outcome, "ok")
        state, outcome = model.step(state, ("approve_extension", "req-2"))
        self.assertEqual(outcome, "ok")
        next_state, outcome = model.step(state, ("approve_extension", "req-1"))
        self.assertEqual(outcome, "setting-extension-stale")
        self.assertEqual(next_state, state)

    def test_cancel_extension_replays_without_candidate_and_blocks_approve(self) -> None:
        model = ReferenceModel()
        state = self._proposed_extension_state(model)
        state, outcome = model.step(state, ("cancel_extension", "req-1"))
        self.assertEqual(outcome, "ok")
        self.assertIsNone(model.check_invariants(state))
        replayed, outcome = model.step(state, ("cancel_extension", "req-1"))
        self.assertEqual((replayed, outcome), (state, "ok"))
        blocked, outcome = model.step(state, ("approve_extension", "req-1"))
        self.assertEqual(outcome, "setting-extension-state-conflict")
        self.assertEqual(blocked, state)

    def test_beat_variant_selection_requires_immediate_pending_predecessor(self) -> None:
        model = ReferenceModel()
        state = dict(model.frontier_states())["prose-pending"]
        beat = state.head("beat")
        assert beat is not None and beat[2] == "approved"
        # Ordinary pending-beat regeneration cannot reopen an approved beat; explicit chapter regeneration can.
        blocked, outcome = model.step(state, ("regenerate_pending_beat", beat[1]))
        self.assertEqual(outcome, "artifact-already-approved")
        self.assertEqual(blocked, state)
        prose = state.head("prose")
        assert prose is not None
        state, outcome = model.step(state, ("finalize", "prose", prose[0], prose[1], True))
        self.assertEqual(outcome, "ok")
        state, outcome = model.step(state, ("regenerate_chapter_beat", beat[1], 1))
        self.assertEqual(outcome, "ok")
        self.assertIsNone(model.check_invariants(state))
        approved_predecessor, outcome = model.step(state, ("select_beat_variant", "original", 2, 1))
        self.assertEqual(outcome, "version-conflict")
        self.assertEqual(approved_predecessor, state)

        pending_state = dict(model.frontier_states())["prose-pending"]
        pending_state = replace_state_without_prose(pending_state)
        pending_beat = pending_state.head("beat")
        pending_state = replace(
            pending_state,
            heads=tuple((k, (h[0], h[1], "pending", h[3]) if k == "beat" else h) for k, h in pending_state.heads),
            history=tuple((key, (e[0], "pending", e[2], e[3], e[4]) if key == ("beat", 1) else e) for key, e in pending_state.history),
        )
        assert pending_beat is not None
        pending_state, outcome = model.step(pending_state, ("regenerate_pending_beat", 1))
        self.assertEqual(outcome, "ok")
        bad, outcome = model.step(pending_state, ("select_beat_variant", "original", 99, 1))
        self.assertEqual(outcome, "version-conflict")
        self.assertEqual(bad, pending_state)
        selected, outcome = model.step(pending_state, ("select_beat_variant", "original", 2, 1))
        self.assertEqual(outcome, "ok")
        self.assertEqual(selected.head("beat")[1], 3)
        self.assertEqual(selected.head("beat")[2], "pending")

    def test_setting_finalize_binds_version_only_and_reports_already_approved(self) -> None:
        model = ReferenceModel(boundary="route")
        state = dict(model.frontier_states())["extension-proposed"]
        next_state, outcome = model.step(state, ("finalize", "setting", "wrong-id", 1, False))
        self.assertEqual(outcome, "artifact-already-approved")
        self.assertEqual(next_state, state)
        conflict, outcome = model.step(state, ("finalize", "setting", "wrong-id", 2, False))
        self.assertEqual(outcome, "version-conflict")
        self.assertEqual(conflict, state)

    def test_chapter_replanning_chain_over_approved_beat_preserves_inv09(self) -> None:
        model = ReferenceModel()
        state = dict(model.frontier_states())["chapter1-approved"]
        state, outcome = model.step(state, ("regenerate_chapter_beat", 1, 1))
        self.assertEqual(outcome, "ok")
        self.assertIsNone(model.check_invariants(state))
        state, outcome = model.step(state, ("regenerate_pending_beat", 2))
        self.assertEqual(outcome, "ok")
        self.assertIsNone(model.check_invariants(state))
        state, outcome = model.step(state, ("select_beat_variant", "original", 3, 2))
        self.assertEqual(outcome, "ok")
        self.assertIsNone(model.check_invariants(state))

    def test_start_next_chapter_enforces_previous_prose_cas(self) -> None:
        model = ReferenceModel()
        state = dict(model.frontier_states())["prose-pending"]
        prose = state.head("prose")
        assert prose is not None
        state, outcome = model.step(state, ("finalize", "prose", prose[0], prose[1], True))
        self.assertEqual(outcome, "ok")
        approved_v1 = state.head("prose")
        edited, outcome = model.step(state, ("save_prose", approved_v1[0], approved_v1[1], "approved", True))
        self.assertEqual(outcome, "ok")
        approved_v2 = edited.head("prose")
        stale_start, outcome = model.step(edited, ("start_next_chapter", approved_v1[0], approved_v1[1]))
        self.assertEqual(outcome, "version-conflict")
        self.assertEqual(stale_start, edited)
        started, outcome = model.step(edited, ("start_next_chapter", approved_v2[0], approved_v2[1]))
        self.assertEqual(outcome, "ok")
        self.assertIsNone(model.check_invariants(started))
        replay, outcome = model.step(started, ("start_next_chapter", approved_v2[0], approved_v2[1]))
        self.assertEqual(outcome, "awaiting-approval")
        self.assertEqual(replay, started)


def replace_state_without_chapters(state):
    return replace(state, heads=tuple((k, h) for k, h in state.heads if k not in ("beat", "prose")))


def replace_state_without_prose(state):
    return replace(state, heads=tuple((k, h) for k, h in state.heads if k != "prose"))


if __name__ == "__main__":
    unittest.main()
