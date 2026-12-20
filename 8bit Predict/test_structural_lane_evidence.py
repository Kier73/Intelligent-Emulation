import unittest
from structural_lane_evidence import analyze_snapshot_lanes


class ByteLaneEvidenceTests(unittest.TestCase):
    def test_duplicate_lanes_have_exact_rank_one(self):
        report = analyze_snapshot_lanes([bytes([1, 2]), bytes([2, 4]), bytes([3, 6])])
        self.assertEqual(report["exact_observed_lane_rank"], 1)
        self.assertEqual(report["innovative_lane_positions"], [0])
        self.assertEqual(report["redundant_lane_positions"], [1])
        self.assertAlmostEqual(report["participation_ratio"], 1.0)

    def test_orthogonal_lanes_have_rank_two(self):
        report = analyze_snapshot_lanes([bytes([1, 0]), bytes([0, 1])])
        self.assertEqual(report["exact_observed_lane_rank"], 2)
        self.assertAlmostEqual(report["participation_ratio"], 2.0)

    def test_window_scope_is_not_future_guarantee(self):
        report = analyze_snapshot_lanes([bytes([1]), bytes([2]), bytes([3])])
        self.assertIn("finite observed", report["scope"])
        self.assertIn("not an exact rank", report["participation_ratio_interpretation"])

    def test_invalid_width_rejected(self):
        with self.assertRaises(ValueError):
            analyze_snapshot_lanes([b"ab", b"a"])


if __name__ == "__main__":
    unittest.main()
