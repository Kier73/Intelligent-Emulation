import unittest

from run_heldout_evaluation import evaluate_snapshots


class HeldoutByteLaneEvaluationTests(unittest.TestCase):
    def test_recurrence_is_fitted_on_prefix_and_scores_future(self):
        # Every lane is a distinct exact recurrence over Z/256Z.
        snapshots = [
            bytes([(3 * n + 7) & 0xFF, (5 * n + 11) & 0xFF])
            for n in range(24)
        ]
        report = evaluate_snapshots(snapshots, train_count=12, offsets=(1, 4, 8))
        self.assertEqual(report["admitted_lane_count"], 2)
        self.assertEqual([x["admitted_lane_accuracy"] for x in report["holdout"]], [1.0, 1.0, 1.0])
        self.assertEqual(report["holdout"][0]["target_snapshot_index"], 12)

    def test_constant_fallback_is_not_counted_as_model_coverage(self):
        snapshots = [bytes([n & 0xFF, 9]) for n in range(20)]
        report = evaluate_snapshots(snapshots, train_count=10, offsets=(1, 3))
        self.assertEqual(report["admitted_lane_count"], 1)
        self.assertAlmostEqual(report["admitted_lane_coverage"], 0.5)
        self.assertEqual(report["holdout"][0]["admitted_lane_count"], 1)

    def test_training_prefix_cannot_include_holdout_rows(self):
        snapshots = [bytes([(n * 7) & 0xFF]) for n in range(16)]
        first = evaluate_snapshots(snapshots, train_count=8, offsets=(1,))
        changed_holdout = list(snapshots)
        changed_holdout[8] = bytes([(snapshots[8][0] + 1) & 0xFF])
        second = evaluate_snapshots(changed_holdout, train_count=8, offsets=(1,))
        self.assertEqual(first["admitted_lane_count"], second["admitted_lane_count"])
        self.assertEqual(first["training_fit_rate_mean"], second["training_fit_rate_mean"])
        self.assertNotEqual(
            first["holdout"][0]["admitted_lane_accuracy"],
            second["holdout"][0]["admitted_lane_accuracy"],
        )


if __name__ == "__main__":
    unittest.main()
