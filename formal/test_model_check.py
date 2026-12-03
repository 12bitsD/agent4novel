from __future__ import annotations

import unittest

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


if __name__ == "__main__":
    unittest.main()
