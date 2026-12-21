import unittest

from contextual_byte_predictor import ContextualByteDaemonPredictor
from emu6502 import CPU6502
from execution_context import capture_execution_contexts
from programs_6502 import linear_counter
from byte_daemon_predict import ByteDaemonPredictor


class ContextualBytePredictorTests(unittest.TestCase):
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

    def test_runtime_predictor_uses_distinct_lane_contexts(self):
        snapshots, contexts = self._crossed_trace()
        predictor = ContextualByteDaemonPredictor.fit(
            snapshots,
            contexts,
            train_count=22,
            validation_count=8,
            features=("opcode", "operation_family", "pc"),
        )
        self.assertEqual(predictor.selected_feature_by_lane["0"], "opcode")
        self.assertEqual(predictor.selected_feature_by_lane["1"], "operation_family")

        # Source context at state 22 predicts the next state (23).
        prediction = predictor.predict_next(contexts[22])
        self.assertEqual(prediction.predicted_bytes[0], snapshots[23][0])
        self.assertEqual(prediction.predicted_bytes[1], snapshots[23][1])
        self.assertGreaterEqual(prediction.modeled_positions, 2)

        predictor.observe_transition(contexts[22], snapshots[23])
        self.assertEqual(predictor.diagnostics()["observed_post_fit_transitions"], 1)

    def test_selective_prediction_accepts_supported_lanes_and_abstains_elsewhere(self):
        snapshots, contexts = self._crossed_trace()
        predictor = ContextualByteDaemonPredictor.fit(
            snapshots,
            contexts,
            train_count=22,
            validation_count=8,
            features=("opcode", "operation_family", "pc"),
        )
        before = predictor.diagnostics()
        result = predictor.predict_selective_next(contexts[22])
        self.assertEqual(result.accepted_positions, (0, 1))
        self.assertEqual(result.predicted_values[0], snapshots[23][0])
        self.assertEqual(result.predicted_values[1], snapshots[23][1])
        self.assertEqual(result.abstained_positions, (2, 3, 4, 5, 6))
        self.assertTrue(all(value is None for value in result.predicted_values[2:]))
        self.assertEqual(result.predicted_mask[:2], bytes((1, 1)))
        self.assertIn("insufficient-validation-changes", result.reasons_by_lane["2"])
        self.assertIn("not a probability", result.validation_support_by_lane["0"]["interpretation"])
        self.assertEqual(predictor.diagnostics(), before)

    def test_selective_prediction_can_raise_the_evidence_threshold(self):
        snapshots, contexts = self._crossed_trace()
        predictor = ContextualByteDaemonPredictor.fit(
            snapshots,
            contexts,
            train_count=22,
            validation_count=8,
            features=("opcode", "operation_family", "pc"),
        )
        result = predictor.predict_selective_next(
            contexts[22], min_validation_changes=100,
        )
        self.assertEqual(result.accepted_positions, ())
        self.assertEqual(result.abstained_positions, tuple(range(7)))
        self.assertTrue(all(value is None for value in result.predicted_values))

    def test_existing_predictor_exposes_contextual_runtime(self):
        snapshots, contexts = self._crossed_trace()
        predictor = ByteDaemonPredictor()
        diagnostics = predictor.fit_contextual(
            snapshots, contexts, train_count=22, validation_count=8,
            features=("opcode", "operation_family", "pc"),
        )
        prediction = predictor.predict_contextual_next(contexts[22])
        self.assertGreaterEqual(prediction.modeled_positions, 2)
        self.assertEqual(diagnostics["width"], len(snapshots[0]))
        predictor.observe_contextual_transition(contexts[22], snapshots[23])

    def test_prediction_does_not_advance_without_observation(self):
        snapshots, contexts = self._crossed_trace()
        predictor = ContextualByteDaemonPredictor.fit(
            snapshots,
            contexts,
            train_count=22,
            validation_count=8,
            features=("opcode", "operation_family", "pc"),
        )
        first = predictor.predict_next(contexts[22])
        second = predictor.predict_next(contexts[22])
        self.assertEqual(first.predicted_bytes, second.predicted_bytes)
        self.assertEqual(predictor.diagnostics()["observed_post_fit_transitions"], 0)

    def test_open_loop_rollout_advances_predicted_state_separately(self):
        program, _ = linear_counter(step_val=3, iterations=180)
        cpu = CPU6502()
        cpu.load_program(program)
        snapshots = [cpu.snapshot()] + cpu.run_instructions(131)
        contexts = capture_execution_contexts(program, len(snapshots))
        predictor = ContextualByteDaemonPredictor.fit(
            snapshots, contexts, train_count=100, validation_count=24,
        )
        rollout = predictor.rollout(program, snapshots[99], steps=4)
        self.assertEqual(len(rollout), 4)
        self.assertTrue(all(len(state) == len(snapshots[0]) for state in rollout))
        diagnostics = predictor.diagnostics()
        self.assertEqual(diagnostics["predicted_rollout_steps"], 4)
        self.assertEqual(diagnostics["observed_post_fit_transitions"], 0)

    def test_semantic_store_rule_predicts_zero_page_write_directly(self):
        snapshots = [bytes(263) for _ in range(10)]
        contexts = [{"opcode": "NOP"} for _ in snapshots]
        predictor = ContextualByteDaemonPredictor.fit(
            snapshots,
            contexts,
            train_count=8,
            validation_count=3,
            features=("opcode",),
        )
        source_context = {
            "opcode": "STA",
            "memory_write_address": "0030",
            "memory_write_value": "41",
        }
        prediction = predictor.predict_next(source_context)
        self.assertEqual(prediction.predicted_bytes[7 + 0x30], 0x41)
        self.assertEqual(prediction.rule_predicted_lane_positions, (7 + 0x30,))
        self.assertEqual(prediction.recurrence_bytes[7 + 0x30], 0)

    def test_requires_source_features_and_matching_target_width(self):
        snapshots, contexts = self._crossed_trace()
        predictor = ContextualByteDaemonPredictor.fit(
            snapshots,
            contexts,
            train_count=22,
            validation_count=8,
            features=("opcode", "operation_family", "pc"),
        )
        with self.assertRaises(KeyError):
            predictor.predict_next({"pc": "0600"})
        with self.assertRaises(ValueError):
            predictor.observe_transition(contexts[22], b"short")


if __name__ == "__main__":
    unittest.main()
