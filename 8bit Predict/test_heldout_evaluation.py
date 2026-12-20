import unittest

from run_heldout_evaluation import (
    capture_execution_contexts,
    discover_context_features,
    evaluate_phase_conditioned,
    evaluate_snapshots,
    select_context_feature,
    _program,
    summarize_context_candidate,
)


class HeldoutByteLaneEvaluationTests(unittest.TestCase):
    def test_preinstruction_context_decodes_semantic_operation(self):
        program, _ = _program("linear", iterations=120, variant=0)
        contexts = capture_execution_contexts(program, 5)
        self.assertEqual(contexts[0]["operation"], "CLC")
        self.assertEqual(contexts[1]["operation"], "LDA")
        self.assertEqual(contexts[1]["addressing_mode"], "imm")
        self.assertEqual(contexts[3]["operation_family"], "arithmetic")
        self.assertEqual(contexts[3]["operation_mode"], "ADC:imm")

    def test_program_variants_change_the_underlying_transition_system(self):
        for name in ("linear", "fibonacci", "scatter"):
            first, label_first = _program(name, iterations=120, variant=0)
            second, label_second = _program(name, iterations=120, variant=1)
            self.assertNotEqual(first, second)
            self.assertNotEqual(label_first, label_second)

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

    def test_source_pc_conditioned_recurrence_predicts_phase_local_sequence(self):
        # Each source PC has its own arithmetic output sequence. Global
        # instruction order interleaves the two laws; PC is known pre-step.
        frames = []
        pcs = [0x0600 if i % 2 == 0 else 0x0610 for i in range(24)]
        phase_counts = {0x0600: 0, 0x0610: 0}
        for index, pc in enumerate(pcs):
            frame = bytearray(7)
            frame[4] = pc & 0xFF
            frame[5] = (pc >> 8) & 0xFF
            if index:
                source_pc = pcs[index - 1]
                phase_counts[source_pc] += 1
                frame[0] = (3 * phase_counts[source_pc] + 7) & 0xFF
            frames.append(bytes(frame))
        contexts = [{"opcode": "A" if pc == 0x0600 else "B"} for pc in pcs]
        report = evaluate_phase_conditioned(
            frames, train_count=14, offsets=(1, 2, 3, 4),
            contexts=contexts, context_name="opcode",
        )
        self.assertGreater(report["admitted_phase_lane_models"], 0)
        self.assertEqual(
            [row["active_phase_model_accuracy"] for row in report["holdout"]],
            [1.0, 1.0, 1.0, 1.0],
        )
        for row in report["holdout"]:
            if row["changed_lane_count"]:
                self.assertEqual(row["phase_conditioned_changed_lane_accuracy"], 1.0)
                if row["active_changed_model_lane_count"]:
                    self.assertEqual(row["active_changed_model_accuracy"], 1.0)
                else:
                    self.assertIsNone(row["active_changed_model_accuracy"])
            else:
                self.assertIsNone(row["phase_conditioned_changed_lane_accuracy"])
                self.assertIsNone(row["active_changed_model_accuracy"])

    def test_context_discovery_reports_support_and_fragmentation(self):
        contexts = [
            {"pc": "0600", "opcode": "A9"},
            {"pc": "0601", "opcode": "A9"},
            {"pc": "0602", "opcode": "A9"},
            {"pc": "0603", "opcode": "A9"},
            {"pc": "0610", "opcode": "EA"},
            {"pc": "0611", "opcode": "EA"},
        ]
        report = discover_context_features(contexts, min_support=2)
        self.assertEqual(report["pc"]["distinct_contexts"], 6)
        self.assertEqual(report["pc"]["supported_transition_coverage"], 0.0)
        self.assertEqual(report["opcode"]["distinct_contexts"], 2)
        self.assertEqual(report["opcode"]["supported_transition_coverage"], 1.0)

    def test_context_summary_weights_changed_transitions_not_static_bytes(self):
        report = {
            "conditioning": "source-side opcode",
            "training_phase_count": 2,
            "admitted_phase_lane_models": 3,
            "phase_lane_model_coverage": 0.1,
            "holdout": [
                {
                    "changed_lane_count": 2,
                    "phase_local_persistence_changed_lane_accuracy": 0.0,
                    "phase_conditioned_changed_lane_accuracy": 1.0,
                    "active_changed_model_lane_count": 1,
                    "active_changed_model_accuracy": 1.0,
                },
                {
                    "changed_lane_count": 1,
                    "phase_local_persistence_changed_lane_accuracy": 1.0,
                    "phase_conditioned_changed_lane_accuracy": 0.0,
                    "active_changed_model_lane_count": 1,
                    "active_changed_model_accuracy": 0.0,
                },
            ],
        }
        summary = summarize_context_candidate(report)
        self.assertAlmostEqual(summary["hybrid_changed_lane_accuracy"], 2 / 3)
        self.assertAlmostEqual(summary["phase_persistence_changed_lane_accuracy"], 1 / 3)
        self.assertAlmostEqual(summary["hybrid_delta_vs_phase_persistence"], 1 / 3)
        self.assertAlmostEqual(summary["admitted_model_changed_lane_accuracy"], 0.5)

    def test_context_selection_uses_validation_and_not_test_suffix(self):
        frames = []
        pcs = [0x0600 if i % 2 == 0 else 0x0610 for i in range(24)]
        counts = {0x0600: 0, 0x0610: 0}
        contexts = []
        for index, pc in enumerate(pcs):
            frame = bytearray(7)
            frame[4] = pc & 0xFF
            frame[5] = pc >> 8
            if index:
                source_pc = pcs[index - 1]
                counts[source_pc] += 1
                frame[0] = (3 * counts[source_pc] + 7) & 0xFF
            frames.append(bytes(frame))
            opcode = "A" if pc == 0x0600 else "B"
            contexts.append({
                "operation": opcode,
                "addressing_mode": "imm",
                "operation_family": "data-move",
                "memory_effect": "read",
                "destination": "A",
                "operation_mode": opcode + ":imm",
                "pc": f"{index:04X}",
                "opcode": opcode,
                "opcode_group": "all",
                "flags": "00",
                "opcode_flags": opcode + ":00",
                "pc_opcode": f"{index:04X}:{opcode}",
                "pc_opcode_flags": f"{index:04X}:{opcode}:00",
                "register_bucket": "000",
                "operation_flags": opcode + ":00",
                "family_flags": "data-move:00",
                "pc_operation": f"{index:04X}:{opcode}",
                "pc_operation_mode": f"{index:04X}:{opcode}:imm",
                "family_destination": "data-move:A",
            })
        first = select_context_feature(frames, contexts, fit_count=14, validation_count=6)
        changed_test = list(frames)
        for index in range(20, len(changed_test)):
            changed_test[index] = bytes([changed_test[index][0] ^ 0xFF]) + changed_test[index][1:]
        second = select_context_feature(changed_test, contexts, fit_count=14, validation_count=6)
        self.assertEqual(first["selected_feature"], "opcode")
        self.assertEqual(first["selected_feature"], second["selected_feature"])
        self.assertEqual(first["selection_source"], "chronological validation window only; test suffix is not inspected")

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
