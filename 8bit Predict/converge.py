"""
converge.py — Unified prediction: byte-daemon + Feistel training + chiral constraint.

The convergence loop:
    1. ByteDaemon predicts future bytes in Z/256Z (99%+ accuracy)
    2. Each predicted byte vector is used to TRAIN the Feistel round keys
       so that nearby CPU states map to nearby S3 orientations
    3. The chiral displacement delta = q_L * q_R^{-1} anchors error correction
    4. The trained Feistel makes the rotor-based S3 prediction viable

Math: The Feistel training_step rotates the final round key toward a target:
    tangent = round_function.tangent(encoded_source, target_bytes)
    update_rotor = axis_angle(tangent) * learning_rate
    round_keys[-1] = update_rotor * round_keys[-1]

By training on consecutive CPU states, we teach the Feistel that
    s_t and s_{t+1} (differing by one instruction) should map to
    nearby orientations on S3, not cryptographically distant points.

The enantiomorphic constraint: for each training pair (s_t, s_{t+1}),
    we also implicitly confirm the pair (flip(s_t), flip(s_{t+1})) in
    the opposite chirality — free error correction.
"""
from __future__ import annotations

import hashlib
import math
import sys
from pathlib import Path
from typing import Dict, List, Tuple

_vl_root = Path(__file__).resolve().parent.parent / "VL_Continuity"
if str(_vl_root) not in sys.path:
    sys.path.insert(0, str(_vl_root))

from vl_geometry import (
    CHIRAL_LEFT,
    CHIRAL_RIGHT,
    Feistel4,
    Quaternion,
    TemporalDaemon,
    QuaternionSemanticSphere,
    continuity_coordinate,
    byte_parity_flip,
    rotor,
)
from BLM_D import ByteDaemon, ByteOrbitEstimator

from emu6502 import CPU6502
from programs_6502 import linear_counter, fibonacci, memory_scatter


class ConvergencePredictor:
    """
    Three-layer prediction:
        Layer 1 (byte): ByteDaemon orbit key extrapolation in Z/256Z
        Layer 2 (feistel): Trained Feistel that maps nearby states to nearby S3 coords
        Layer 3 (chiral): Dual-chirality constraint for error anchoring
    """

    def __init__(self, feistel_seed: bytes = b"6502-emulation-ground"):
        self.sphere = QuaternionSemanticSphere()
        # Feistel — will be trained to perceive CPU state continuity
        self.feistel = Feistel4.from_seed(feistel_seed, chirality=CHIRAL_LEFT)
        self._daemon = None
        self.snapshots: List[bytes] = []
        self.estimator = ByteOrbitEstimator()
        self._position_daemons = []

    def _ensure_daemon(self, payload: bytes) -> TemporalDaemon:
        if self._daemon is None:
            seed = hashlib.sha256(payload).digest()
            self._daemon = TemporalDaemon.from_seed(seed, chirality=CHIRAL_LEFT)
        return self._daemon

    def ingest_and_train(
        self, snapshots: List[bytes], training_epochs: int = 3, lr: float = 0.05
    ) -> Dict:
        """
        Ingest snapshots + train the Feistel on consecutive state pairs.

        Math: For each consecutive pair (s_t, s_{t+1}), we train the Feistel
        so that encode(s_t) is close to encode(s_{t+1}) on S3.
        The training_step rotates round_keys[-1] toward the target orientation.
        """
        self.snapshots = snapshots
        self._ensure_daemon(snapshots[0])

        # Fit byte-level daemons
        n_bytes = len(snapshots[0])
        self._position_daemons = []
        for pos in range(n_bytes):
            values = [s[pos] if pos < len(s) else 0 for s in snapshots]
            daemon = None
            match_rate = 0.0
            if len(values) >= 4:
                key = self.estimator.estimate(values[0], values[1], values[2], values[3])
                if key is not None:
                    c1, c2 = key
                    daemon = ByteDaemon(c1=c1, c2=c2, a0=values[0], a1=values[1])
                    correct = sum(1 for i in range(len(values)) if daemon.eval(i) == values[i])
                    match_rate = correct / len(values)
            self._position_daemons.append((daemon, match_rate))

        # Train the Feistel on consecutive state pairs
        training_log = []
        for epoch in range(training_epochs):
            epoch_distances = []
            for i in range(len(snapshots) - 1):
                # Train: source = s_t, target = s_{t+1}
                result = self.feistel.training_step(
                    snapshots[i], snapshots[i + 1], learning_rate=lr
                )
                # Measure post-training orientation distance
                q_curr = self.feistel.orientation_for_bytes(snapshots[i])
                q_next = self.feistel.orientation_for_bytes(snapshots[i + 1])
                d = q_curr.geodesic_distance(q_next)
                epoch_distances.append(d)

            mean_d = sum(epoch_distances) / len(epoch_distances)
            training_log.append({
                "epoch": epoch,
                "mean_orient_distance": mean_d,
                "min_orient_distance": min(epoch_distances),
                "max_orient_distance": max(epoch_distances),
            })

        return {
            "epochs": training_epochs,
            "training_log": training_log,
            "final_mean_distance": training_log[-1]["mean_orient_distance"],
        }

    def predict_bytes(self, target_index: int) -> bytes:
        """Predict byte vector using fitted byte-daemons."""
        predicted = bytearray()
        for i, (daemon, match_rate) in enumerate(self._position_daemons):
            if daemon is not None and match_rate > 0.8:
                predicted.append(daemon.eval(target_index) & 0xFF)
            elif self.snapshots and i < len(self.snapshots[-1]):
                predicted.append(self.snapshots[-1][i])
            else:
                predicted.append(0)
        return bytes(predicted)

    def predict_and_compare(self, actual: bytes, target_index: int) -> Dict:
        """
        Three-layer prediction comparison:
            1. Byte accuracy (daemon prediction)
            2. S3 geodesic error with TRAINED Feistel
            3. S3 geodesic error with UNTRAINED Feistel (baseline)
        """
        predicted_bytes = self.predict_bytes(target_index)
        t = float(target_index)
        daemon = self._ensure_daemon(self.snapshots[0])

        # Byte-level accuracy
        min_len = min(len(predicted_bytes), len(actual))
        byte_matches = sum(1 for i in range(min_len) if predicted_bytes[i] == actual[i])
        byte_acc = byte_matches / min_len if min_len > 0 else 0.0

        # S3 error with trained Feistel
        q_pred_trained = continuity_coordinate(predicted_bytes, t, self.feistel, daemon, CHIRAL_LEFT)
        q_actual_trained = continuity_coordinate(actual, t, self.feistel, daemon, CHIRAL_LEFT)
        err_trained = q_pred_trained.geodesic_distance(q_actual_trained)

        # Orientation-only distance (no daemon, just the Feistel orientation)
        orient_pred = self.feistel.orientation_for_bytes(predicted_bytes)
        orient_actual = self.feistel.orientation_for_bytes(actual)
        err_orient = orient_pred.geodesic_distance(orient_actual)

        # Untrained baseline for comparison
        baseline_feistel = Feistel4.from_seed(b"6502-emulation-ground", chirality=CHIRAL_LEFT)
        q_pred_baseline = baseline_feistel.orientation_for_bytes(predicted_bytes)
        q_actual_baseline = baseline_feistel.orientation_for_bytes(actual)
        err_baseline = q_pred_baseline.geodesic_distance(q_actual_baseline)

        # Enantiomorphic check: flip both and compare
        flip_pred = byte_parity_flip(predicted_bytes)
        flip_actual = byte_parity_flip(actual)
        orient_flip_pred = self.feistel.orientation_for_bytes(flip_pred)
        orient_flip_actual = self.feistel.orientation_for_bytes(flip_actual)
        err_flip = orient_flip_pred.geodesic_distance(orient_flip_actual)

        return {
            "offset": target_index - (len(self.snapshots) - 1),
            "byte_accuracy": byte_acc,
            "byte_matches": byte_matches,
            "byte_total": min_len,
            "s3_error_trained": err_trained,
            "s3_error_orient_only": err_orient,
            "s3_error_baseline": err_baseline,
            "s3_error_enantiomorphic": err_flip,
        }


def run_convergence(
    program_name: str = "linear",
    train_instructions: int = 100,
    predict_offsets: List[int] = None,
    training_epochs: int = 5,
    learning_rate: float = 0.05,
) -> Dict:
    """Run the three-layer convergence experiment."""
    if predict_offsets is None:
        predict_offsets = [1, 4, 8, 16, 32]

    cpu = CPU6502()
    if program_name == "linear":
        program, desc = linear_counter(step_val=3, iterations=200)
    elif program_name == "fibonacci":
        program, desc = fibonacci(iterations=200)
    elif program_name == "scatter":
        program, desc = memory_scatter(count=200)
    else:
        raise ValueError(f"Unknown: {program_name}")

    cpu.load_program(program)
    initial = cpu.snapshot()
    max_p = max(predict_offsets)
    all_snaps = cpu.run_instructions(train_instructions + max_p + 1)
    train = [initial] + all_snaps[:train_instructions]

    # Build and train
    predictor = ConvergencePredictor()
    training_info = predictor.ingest_and_train(
        train, training_epochs=training_epochs, lr=learning_rate
    )

    # Predictions
    predictions = []
    for offset in predict_offsets:
        idx = train_instructions + offset
        if idx - 1 < len(all_snaps):
            actual = all_snaps[idx - 1]
            target_idx = len(train) - 1 + offset
            result = predictor.predict_and_compare(actual, target_idx)
            predictions.append(result)

    # Print
    print("\n" + "=" * 86)
    print("  CONVERGENCE PREDICTION — BYTE DAEMON + TRAINED FEISTEL + CHIRAL CONSTRAINT")
    print("=" * 86)
    print(f"\n  Program: {program_name} -- {desc}")
    print(f"  Training: {train_instructions} instructions, {training_epochs} Feistel epochs, lr={learning_rate}")

    print(f"\n  Feistel Training Progress:")
    for log in training_info["training_log"]:
        print(f"    Epoch {log['epoch']}: mean orient dist = {log['mean_orient_distance']:.6f}"
              f"  (range [{log['min_orient_distance']:.4f}, {log['max_orient_distance']:.4f}])")

    print(f"\n  {'Offset':>8}  {'ByteAcc':>8}  {'S3 trained':>11}  {'S3 orient':>11}  {'S3 baseline':>12}  {'Enantiom':>10}")
    print(f"  {'--------':>8}  {'--------':>8}  {'-----------':>11}  {'-----------':>11}  {'------------':>12}  {'----------':>10}")

    for p in predictions:
        print(
            f"  {p['offset']:>8}"
            f"  {p['byte_accuracy']:>8.4f}"
            f"  {p['s3_error_trained']:>11.6f}"
            f"  {p['s3_error_orient_only']:>11.6f}"
            f"  {p['s3_error_baseline']:>12.6f}"
            f"  {p['s3_error_enantiomorphic']:>10.6f}"
        )

    print("=" * 86 + "\n")
    return {"training": training_info, "predictions": predictions}


if __name__ == "__main__":
    import sys
    prog = sys.argv[1] if len(sys.argv) > 1 else "linear"
    run_convergence(prog)
