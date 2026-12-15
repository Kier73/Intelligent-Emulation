import copy
import unittest

from intelligent_emulation.active_ground import (
    ActiveGroundSession, GroundHypothesis, HypothesisError,
    plan_distinguishing_probe,
)


def candidate(ground_id, read_output, flip_output="t"):
    return GroundHypothesis.from_dict({
        "schema": "intelligent_emulation.ground-hypothesis.v1",
        "ground_id": ground_id, "states": ["s0", "s1"],
        "actions": ["read", "flip"], "initial_state": "s0",
        "transitions": {
            "s0": {"read": {"next_state": "s0", "output": read_output},
                   "flip": {"next_state": "s1", "output": flip_output}},
            "s1": {"read": {"next_state": "s1", "output": read_output},
                   "flip": {"next_state": "s0", "output": flip_output}},
        },
    })


class ActiveGroundTests(unittest.TestCase):
    def setUp(self):
        self.models = [candidate("a", "alpha"), candidate("b", "beta"), candidate("c", "gamma")]

    def test_plan_separates_candidates(self):
        plan = plan_distinguishing_probe(self.models, max_depth=2)
        self.assertEqual(plan["status"], "PROBE_PROPOSED")
        self.assertEqual(plan["action_word"], ["read"])
        self.assertEqual(plan["partition_profile"]["distinct_classes"], 3)

    def test_observation_refines_without_proving_equivalence(self):
        session = ActiveGroundSession(self.models)
        record = session.apply(session.plan(), ["beta"], probe_source="test", authority="local-test")
        self.assertEqual(record["status"], "ONE_HYPOTHESIS_REMAINS")
        self.assertEqual(session.models[0].ground_id, "b")
        self.assertIn("not-equivalence-proof", record["scope"])

    def test_all_candidates_contradicted_is_preserved(self):
        session = ActiveGroundSession(self.models)
        record = session.apply(session.plan(), ["unpredicted"])
        self.assertEqual(record["status"], "CONTRADICTED_ALL_HYPOTHESES")
        self.assertEqual(session.models, [])
        self.assertEqual(len(session.receipt()["observations"]), 1)

    def test_stale_plan_rejected(self):
        session = ActiveGroundSession(self.models)
        plan = session.plan()
        session.apply(plan, ["beta"])
        with self.assertRaisesRegex(HypothesisError, "stale"):
            session.apply(plan, ["beta"])

    def test_tampered_plan_rejected(self):
        session = ActiveGroundSession(self.models)
        plan = copy.deepcopy(session.plan())
        plan["action_word"] = ["flip"]
        with self.assertRaisesRegex(HypothesisError, "digest"):
            session.apply(plan, ["t"])

    def test_no_discriminator_returns_unresolved(self):
        models = [candidate("same-a", "same"), candidate("same-b", "same")]
        plan = plan_distinguishing_probe(models, max_depth=3)
        self.assertEqual(plan["status"], "UNRESOLVED")

    def test_incomplete_rows_rejected(self):
        raw = candidate("valid", "x").to_dict()
        del raw["transitions"]["s0"]["flip"]
        with self.assertRaises(HypothesisError):
            GroundHypothesis.from_dict(raw)

    def test_digest_detects_candidate_mutation(self):
        raw = candidate("valid", "x").to_dict()
        raw["transitions"]["s0"]["read"]["output"] = "changed"
        with self.assertRaisesRegex(HypothesisError, "digest"):
            GroundHypothesis.from_dict(raw)


if __name__ == "__main__":
    unittest.main()
