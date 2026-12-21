from __future__ import annotations

import random
import unittest

from general_bit_predict import (
    CompressedExecutionTrace, GeneralBitDaemon, GeneralOrbitEstimator,
    HolonomyResult, OrbitKey, TraceCompressor, gauss_elim_mod,
)
from holographic_heap import HolographicHeap
from geometric_isa import InstructionBlock, GeometricProgram, ProgramLifter
from geometric_gpu import GeometricGPU, GeometricWarpEngine
from living_atlas import AtlasQuaternion


class GeneralBitPredictorEvidenceTests(unittest.TestCase):
    def test_unit_pivot_solver_returns_verified_modular_solution(self):
        solution = gauss_elim_mod([[1, 2, 5], [3, 5, 13]], 256)
        self.assertEqual(solution, [1, 2])

    def test_nonunit_pivot_solver_abstains_instead_of_dividing_rows(self):
        # This system has no solution modulo 256. The former divide-by-two
        # fallback incorrectly transformed it into x=1, y=2.
        self.assertIsNone(gauss_elim_mod([[2, 1, 3], [0, 2, 4]], 256))
        # This second system is consistent but underdetermined; conservative
        # abstention is preferable to inventing a unique coefficient vector.
        self.assertIsNone(gauss_elim_mod([[2, 0, 2], [0, 2, 4]], 256))

    def test_solver_rejects_invalid_modulus_and_matrix_shape(self):
        with self.assertRaisesRegex(ValueError, "greater than one"):
            gauss_elim_mod([[1, 1]], 1)
        with self.assertRaisesRegex(ValueError, "square"):
            gauss_elim_mod([[1, 2, 3]], 256)

    def test_estimator_recovers_multiple_recurrence_orders(self):
        estimator = GeneralOrbitEstimator(256)
        arithmetic = [(7 + 3 * index) % 256 for index in range(20)]
        geometric = [(3 * pow(5, index, 256)) % 256 for index in range(20)]
        quadratic = [(index * index + 3 * index + 5) % 256 for index in range(20)]
        fibonacci = [0, 1]
        for _ in range(18):
            fibonacci.append((fibonacci[-1] + fibonacci[-2]) % 257)
        self.assertEqual(estimator.estimate_sequence(arithmetic), [2, 255])
        self.assertEqual(estimator.estimate_sequence(geometric), [5])
        self.assertEqual(estimator.estimate_sequence(quadratic), [3, 253, 1])
        self.assertEqual(GeneralOrbitEstimator(257).estimate_sequence(fibonacci), [1, 1])

    def test_daemon_matches_iterative_recurrence_and_rejects_negative_cycles(self):
        key = OrbitKey(
            modulus=257, coefficients=[1, 1], initial_conditions=[0, 1],
        )
        daemon = GeneralBitDaemon(key)
        sequence = [0, 1]
        for _ in range(100):
            sequence.append((sequence[-1] + sequence[-2]) % 257)
        for index, value in enumerate(sequence):
            self.assertEqual(daemon.predict_state(index), value)
        with self.assertRaisesRegex(ValueError, "non-negative"):
            daemon.predict_state(-1)

    def test_holonomy_correction_is_opt_in_not_part_of_default_prediction(self):
        holonomy = HolonomyResult(
            phi_total=1.0, phi_dynamic=0.5, phi_berry=0.5,
            spectral_radius=2.0, enclosed_area=0.2, trajectory_length=8,
            is_chaotic=True, correction_angle=0.5,
            correction_axis=(0.0, 0.0, 1.0),
        )
        key = OrbitKey(
            modulus=256, coefficients=[1], initial_conditions=[7],
            holonomy=holonomy,
        )
        daemon = GeneralBitDaemon(key)
        self.assertEqual(daemon.predict_state(3), 7)
        self.assertNotEqual(
            daemon.predict_state(3, apply_heuristic_holonomy=True), 7,
        )

    def test_trace_compressor_uses_full_order_and_disjoint_holdout(self):
        rng = random.Random(17)
        snapshots = []
        for index in range(30):
            snapshots.append([
                (7 + 3 * index) % 256,
                (index * index + 2 * index + 3) % 256,
                rng.randrange(256),
            ])
        trace = TraceCompressor(256).compress(snapshots, validation_count=5)
        self.assertEqual(trace.fit_count, 25)
        self.assertEqual(trace.validation_count, 5)
        self.assertEqual(trace.vector_keys[0].order, 2)
        self.assertEqual(trace.vector_keys[1].order, 3)
        self.assertIsNone(trace.vector_keys[2])
        self.assertEqual(trace.lane_statuses[0], "holdout-verified-recurrence")
        self.assertEqual(trace.lane_statuses[1], "holdout-verified-recurrence")
        self.assertTrue(trace.lane_statuses[2].startswith("abstained-"))
        self.assertEqual(trace.reconstruct_at(29), snapshots[-1])
        within = trace.reconstruct_with_status(29)
        beyond = trace.reconstruct_with_status(10**9)
        self.assertEqual(
            within["lane_statuses"][:2],
            ["recurrence-verified-within-observed-window"] * 2,
        )
        self.assertEqual(
            beyond["lane_statuses"][:2],
            ["recurrence-extrapolation-beyond-holdout"] * 2,
        )
        self.assertTrue(beyond["fallback_values_are_last_observations"])
        self.assertTrue(beyond["future_extrapolation_is_not_independently_verified"])

    def test_trace_compressor_abstains_when_holdout_breaks_training_law(self):
        snapshots = [[(5 + 7 * index) % 256] for index in range(20)]
        snapshots[-1][0] = (snapshots[-1][0] + 1) % 256
        trace = TraceCompressor(256).compress(snapshots, validation_count=3)
        self.assertIsNone(trace.vector_keys[0])
        self.assertEqual(trace.lane_statuses[0], "abstained-validation-mismatch")
        self.assertEqual(trace.reconstruct_at(10**6), [snapshots[-1][0]])
        self.assertEqual(
            trace.reconstruct_with_status(10**6)["lane_statuses"],
            ["abstained-validation-mismatch"],
        )

    def test_geometric_isa_distinguishes_higher_order_laws(self):
        lifter = ProgramLifter(256)
        first = OrbitKey(
            modulus=256, coefficients=[1, 2, 3],
            initial_conditions=[0, 1, 2],
        )
        second = OrbitKey(
            modulus=256, coefficients=[1, 2, 4],
            initial_conditions=[0, 1, 2],
        )
        self.assertFalse(lifter._keys_match([first], [second]))
        self.assertNotEqual(lifter._block_id([first]), lifter._block_id([second]))
        self.assertNotEqual(
            InstructionBlock(
                block_id="a", start_cycle=0, length=4,
                orbit_keys=[first], position=AtlasQuaternion(1, 0, 0, 0),
            ).signature_vector,
            InstructionBlock(
                block_id="b", start_cycle=0, length=4,
                orbit_keys=[second], position=AtlasQuaternion(1, 0, 0, 0),
            ).signature_vector,
        )

    def test_program_lifter_retains_verified_block_and_fallback_scope(self):
        snapshots = [
            [(5 + 3 * index) % 256, 7]
            for index in range(12)
        ]
        program = ProgramLifter(256).lift(snapshots, isa_origin="test-isa")
        within = program.evaluate_with_status(11)
        beyond = program.evaluate_with_status(20)
        self.assertEqual(within["values"], snapshots[-1])
        self.assertEqual(within["status"], "within-observed-program")
        self.assertEqual(
            within["lane_statuses"],
            ["recurrence-verified-within-observed-block"] * 2,
        )
        self.assertEqual(
            beyond["status"],
            "program-extrapolation-beyond-observed-trace",
        )
        self.assertTrue(all(
            status == "recurrence-extrapolation-beyond-observed-block"
            for status in beyond["lane_statuses"]
        ))

    def test_geometric_gpu_respects_thread_lattice_and_reports_extrapolation(self):
        engine = GeometricWarpEngine(256)
        snapshots = {
            100 + 2 * index: [
                (5 + 3 * index) % 256,
                7,
                0 if index < 10 else index - 9,
            ]
            for index in range(12)
        }
        geometry = engine.train(snapshots)
        self.assertEqual(geometry.training_thread_start, 100)
        self.assertEqual(geometry.training_thread_step, 2)
        within = engine.predict_with_status(122)
        beyond = engine.predict_with_status(124)
        self.assertEqual(within["sequence_index"], 11)
        self.assertEqual(
            within["lane_statuses"][0],
            "recurrence-verified-within-observed-threads",
        )
        self.assertEqual(
            beyond["lane_statuses"][0],
            "recurrence-extrapolation-beyond-training-threads",
        )
        self.assertEqual(beyond["values"][0], (5 + 3 * 12) % 256)
        self.assertEqual(
            beyond["lane_statuses"][2],
            "abstained-last-observed-fallback",
        )
        with self.assertRaisesRegex(ValueError, "thread-index lattice"):
            engine.predict(123)

    def test_geometric_gpu_statistics_count_only_real_extrapolation(self):
        snapshots = {
            index: [index * 2, 5, 0 if index < 10 else index - 9]
            for index in range(12)
        }
        gpu = GeometricGPU(modulus=256, warp_size=2)
        gpu.train_kernel("fixture", snapshots)
        gpu.execute_with_status("fixture", 0)
        gpu.execute_with_status("fixture", 12)
        stats = gpu.statistics()
        self.assertEqual(stats["total_predictions"], 2)
        self.assertEqual(stats["total_extrapolated"], 1)
        self.assertEqual(stats["total_abstained_lanes"], 2)

    def test_geometric_gpu_rejects_irregular_training_thread_ids(self):
        engine = GeometricWarpEngine(256)
        snapshots = {index: [index] for index in range(11)}
        snapshots[12] = [12]
        with self.assertRaisesRegex(ValueError, "regular positive-step lattice"):
            engine.train(snapshots)

    def test_geometric_isa_marks_within_block_and_program_extrapolation(self):
        key = OrbitKey(
            modulus=256, coefficients=[2, 255], initial_conditions=[1, 3],
        )
        block = InstructionBlock(
            block_id="block-a", start_cycle=0, length=5,
            orbit_keys=[key, None],
            position=AtlasQuaternion(1.0, 0.0, 0.0, 0.0),
            fallback_values=[0, 9],
        )
        program = GeometricProgram(
            blocks=[block], modulus=256, total_cycles=5,
        )
        within = program.evaluate_with_status(4)
        beyond = program.evaluate_with_status(10)
        self.assertEqual(within["status"], "within-observed-program")
        self.assertEqual(
            within["lane_statuses"],
            ["recurrence-verified-within-observed-block", "abstained-no-verified-orbit-key"],
        )
        self.assertEqual(within["values"][1], 9)
        self.assertEqual(beyond["status"], "program-extrapolation-beyond-observed-trace")
        self.assertEqual(
            beyond["lane_statuses"][0],
            "recurrence-extrapolation-beyond-observed-block",
        )

    def test_holographic_heap_requires_holdout_for_spatial_regions(self):
        data = bytes((5 + 7 * index) & 0xFF for index in range(32))
        heap = HolographicHeap(256)
        heap.ingest_spatial(data, base_addr=0x200)
        self.assertEqual(len(heap.regions), 1)
        region = heap.regions[0]
        self.assertEqual(region.base_addr, 0x200)
        self.assertEqual(region.length, 32)
        self.assertEqual(region.match_rate, 1.0)
        self.assertEqual(
            region.predict_byte_with_status(5)["status"],
            "recurrence-verified-within-observed-region",
        )
        self.assertEqual(
            region.predict_byte_with_status(32)["status"],
            "recurrence-extrapolation-beyond-observed-region",
        )
        self.assertIn("coefficients", region.to_dict()["orbit_key_full"])

    def test_holographic_heap_temporal_regions_keep_observation_scope(self):
        snapshots = []
        for index in range(20):
            first = (3 + 2 * index) & 0xFF
            second = 9
            snapshots.append(bytes((first, second)) if index < 19 else bytes((first,)))
        heap = HolographicHeap(256)
        heap.ingest_temporal(snapshots, (0, 3))
        self.assertEqual(len(heap.temporal_regions), 1)
        region = heap.temporal_regions[0]
        within = region.predict_at_with_status(0, 19)
        beyond = region.predict_at_with_status(0, 1000)
        self.assertEqual(within["value"], snapshots[19][0])
        self.assertEqual(within["status"], "recurrence-verified-within-observed-window")
        self.assertEqual(beyond["status"], "recurrence-extrapolation-beyond-holdout")

    def test_compressor_rejects_ragged_or_out_of_modulus_snapshots(self):
        compressor = TraceCompressor(256)
        with self.assertRaisesRegex(ValueError, "common non-zero vector width"):
            compressor.compress([[1, 2], [3], [4, 5], [6, 7], [8, 9]])
        with self.assertRaisesRegex(ValueError, "within the configured modulus"):
            compressor.compress([[1], [2], [3], [4], [256]])
        with self.assertRaisesRegex(ValueError, "validation_count"):
            compressor.compress([[1], [2], [3], [4], [5]], validation_count=0)


if __name__ == "__main__":
    unittest.main()
