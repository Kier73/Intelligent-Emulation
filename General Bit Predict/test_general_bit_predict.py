from __future__ import annotations

import random
import unittest

from general_bit_predict import (
    CompressedExecutionTrace, GeneralBitDaemon, GeneralOrbitEstimator,
    HolonomyResult, OrbitKey, TraceCompressor, gauss_elim_mod,
)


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
