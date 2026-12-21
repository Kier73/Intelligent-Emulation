from __future__ import annotations

import unittest

from contextual_byte_predictor import ContextualByteDaemonPredictor
from selective_evaluation import (
    SelectiveEvaluationError, SelectivePredictionPolicy,
    evaluate_selective_risk_coverage,
)


class SelectiveRiskCoverageTests(unittest.TestCase):
    def _crossed_trace(self):
        snapshots = [bytes(7)]
        contexts = []
        opcode_counts = {"A": 0, "B": 0}
        family_counts = {"X": 0, "Y": 0}
        for index in range(26):
            group = index % 4
            opcode = "A" if group in (0, 1) else "B"
            family = "X" if group in (0, 2) else "Y"
            contexts.append({
                "pc": f"{0x0600 + index:04X}",
                "opcode": opcode,
                "operation_family": family,
            })
            frame = bytearray(snapshots[-1])
            opcode_counts[opcode] += 1
            family_counts[family] += 1
            frame[0] = (
                3 * opcode_counts[opcode] + 7
                if opcode == "A"
                else 5 * opcode_counts[opcode] + 50
            ) & 0xFF
            frame[1] = (
                7 * family_counts[family] + 11
                if family == "X"
                else 2 * family_counts[family] + 90
            ) & 0xFF
            snapshots.append(bytes(frame))
        group = 26 % 4
        contexts.append({
            "pc": f"{0x0600 + 26:04X}",
            "opcode": "A" if group in (0, 1) else "B",
            "operation_family": "X" if group in (0, 2) else "Y",
        })
        return snapshots, contexts

    def test_reports_heldout_risk_coverage_and_full_width_baselines(self):
        snapshots, contexts = self._crossed_trace()
        predictor = ContextualByteDaemonPredictor.fit(
            snapshots, contexts, train_count=22, validation_count=8,
            features=("opcode", "operation_family", "pc"),
        )
        before = predictor.diagnostics()
        report = evaluate_selective_risk_coverage(
            predictor, snapshots, contexts,
            policies=(
                SelectivePredictionPolicy(),
                SelectivePredictionPolicy(min_validation_changes=100),
            ),
        )
        self.assertEqual(report.heldout_start_index, 22)
        self.assertEqual(report.heldout_transition_count, 4)
        supported, strict = report.points
        self.assertEqual(supported.accepted_lane_predictions, 6)
        self.assertEqual(supported.abstained_lane_predictions, 22)
        self.assertEqual(supported.coverage, 6 / 28)
        self.assertEqual(supported.correct_accepted_predictions, 4)
        self.assertEqual(supported.incorrect_accepted_predictions, 2)
        self.assertAlmostEqual(supported.selective_risk, 2 / 6)
        self.assertAlmostEqual(supported.selective_accuracy, 4 / 6)
        self.assertEqual(strict.accepted_lane_predictions, 0)
        self.assertEqual(strict.coverage, 0.0)
        self.assertIsNone(strict.selective_risk)
        self.assertEqual(predictor.diagnostics(), before)
        self.assertFalse(report.to_dict()["interpretation"]["probability_claim"])

    def test_evaluation_rejects_a_predictor_already_advanced(self):
        snapshots, contexts = self._crossed_trace()
        predictor = ContextualByteDaemonPredictor.fit(
            snapshots, contexts, train_count=22, validation_count=8,
            features=("opcode", "operation_family", "pc"),
        )
        predictor.observe_transition(contexts[22], snapshots[23])
        with self.assertRaisesRegex(SelectiveEvaluationError, "unadvanced"):
            evaluate_selective_risk_coverage(
                predictor, snapshots, contexts, (SelectivePredictionPolicy(),),
            )

    def test_policy_thresholds_are_validated(self):
        with self.assertRaisesRegex(SelectiveEvaluationError, "positive integer"):
            SelectivePredictionPolicy(min_validation_changes=0)
        with self.assertRaisesRegex(SelectiveEvaluationError, "in \[0, 1\]"):
            SelectivePredictionPolicy(min_model_coverage=1.5)
        with self.assertRaisesRegex(SelectiveEvaluationError, "numeric"):
            SelectivePredictionPolicy(min_validation_delta="high")


if __name__ == "__main__":
    unittest.main()
