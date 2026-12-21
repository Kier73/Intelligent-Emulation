import unittest
from dataclasses import dataclass

from structural_evidence_bridge import (
    LaneEvidenceError, analyze_snapshot_lanes, summarize_daemon_fit,
)


class StructuralEvidenceBridgeTests(unittest.TestCase):
    def test_duplicate_byte_lanes_have_rank_one(self):
        report = analyze_snapshot_lanes([bytes([1, 2]), bytes([2, 4]), bytes([3, 6])])
        self.assertEqual(report["exact_observed_lane_rank"], 1)
        self.assertEqual(report["innovative_lane_positions"], [0])
        self.assertEqual(report["redundant_lane_positions"], [1])
        self.assertAlmostEqual(report["participation_ratio"], 1.0)

    def test_orthogonal_byte_lanes_are_independent_on_observed_window(self):
        report = analyze_snapshot_lanes([bytes([1, 0]), bytes([0, 1])])
        self.assertEqual(report["exact_observed_lane_rank"], 2)
        self.assertEqual(report["innovative_lane_positions"], [0, 1])
        self.assertAlmostEqual(report["participation_ratio"], 2.0)

    def test_rank_claim_is_explicitly_finite_window(self):
        report = analyze_snapshot_lanes([bytes([1]), bytes([2]), bytes([3])])
        self.assertIn("finite observed", report["scope"])
        self.assertIn("not an exact rank", report["participation_ratio_interpretation"])

    def test_daemon_fit_is_separate_from_held_out_validation(self):
        @dataclass
        class Lane:
            daemon: object
            match_rate: float
        report = summarize_daemon_fit([Lane(object(), 1.0), Lane(None, 0.0), Lane(object(), 0.75)])
        self.assertEqual(report["modeled_lane_count"], 2)
        self.assertEqual(report["unmodeled_lane_count"], 1)
        self.assertEqual(report["high_fit_lane_count"], 1)
        self.assertIn("not held-out", report["scope"])

    def test_invalid_snapshot_and_daemon_inputs(self):
        with self.assertRaises(LaneEvidenceError):
            analyze_snapshot_lanes([])
        with self.assertRaises(LaneEvidenceError):
            analyze_snapshot_lanes([b"ab", b"a"])
        with self.assertRaises(LaneEvidenceError):
            summarize_daemon_fit([object()])


if __name__ == "__main__":
    unittest.main()
