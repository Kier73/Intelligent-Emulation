"""
vl_emulator.py — The Virtual Layer Emulator

The ultimate synthesis of the Emulating 6502 on VL-BLM experiment.
"Decoding becomes computation of the encoded information."

Architecture:
1. The Address Space is a Blank Canvas
   - We map CPU bytes directly to S3 via continuous linear functionals (no SHA-256 scatter).
   - This projection guarantees byte-level continuity: d(q(s), q(s')) ~ d(s, s').

2. The Cipher is the Sensory Organ
   - Feistel round keys are trained to perceive the CPU's state transitions.
   - The cipher encodes the byte space into the geometric address space.

3. Computation is Extrapolation
   - The BLM_D ByteDaemon finds orbit keys in Z/256Z for each byte position.
   - It predicts future byte states directly (99%+ accuracy) without executing the CPU.
   - We decode the predicted bytes into S3 coordinates using the trained cipher.

4. The Chiral Constraint
   - Every state is perceived in both Left and Right chiralities.
   - The chiral displacement delta = q_L * q_R^{-1} isolates structural truth.
   - Confirmed Left coordinates automatically confirm Right coordinates via byte parity flip.
"""
from __future__ import annotations

import sys
import math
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
    QuaternionSemanticSphere,
    byte_parity_flip,
)
from BLM_D import ByteDaemon, ByteOrbitEstimator

from emu6502 import CPU6502
from programs_6502 import linear_counter, fibonacci, memory_scatter
from structural_predict import direct_quaternion, perceived_orientation, train_round_keys
from byte_daemon_predict import ByteDaemonPredictor


class VLEmulator:
    """
    The complete Virtual Layer Emulator.
    Predicts CPU state purely through geometric and algebraic invariants.
    """

    def __init__(self, feistel_seed: bytes = b"vl-emulator-seed"):
        self.sphere = QuaternionSemanticSphere()

        # Dual-chirality ciphers (sensory organs)
        self.feistel_L = Feistel4.from_seed(feistel_seed, chirality=CHIRAL_LEFT)
        self.feistel_R = Feistel4.from_seed(feistel_seed, chirality=CHIRAL_RIGHT)

        self.keys_L = list(self.feistel_L.round_keys)
        self.keys_R = list(self.feistel_R.round_keys)

        # Z/256Z computational engine
        self.byte_engine = ByteDaemonPredictor(feistel_seed)

        self.snapshots: List[bytes] = []

    def ingest_and_train(self, snapshots: List[bytes], epochs: int = 20, lr: float = 0.08) -> Dict:
        """
        1. Ingest CPU state snapshots.
        2. Fit ByteDaemons for structural computation.
        3. Train Left and Right Feistel round keys to perceive the transitions.
        """
        self.snapshots = snapshots

        # Train ByteDaemons
        self.byte_engine.ingest(snapshots)

        # Train Feistel Left
        self.keys_L, log_L = train_round_keys(
            snapshots, self.keys_L, chirality=CHIRAL_LEFT, epochs=epochs, lr=lr
        )

        # Train Feistel Right
        self.keys_R, log_R = train_round_keys(
            snapshots, self.keys_R, chirality=CHIRAL_RIGHT, epochs=epochs, lr=lr
        )

        return {
            "byte_profile": self.byte_engine.signature_profile(),
            "log_L": log_L,
            "log_R": log_R,
        }

    def compute_future_state(self, target_index: int, actual: bytes) -> Dict:
        """
        Compute the future state and verify it across all layers.

        Decoding IS computation:
        1. Predict bytes using Z/256Z daemons.
        2. Project to S3 using trained Left & Right ciphers.
        3. Compare chiral displacements.
        """
        # Computational prediction in byte space
        predicted_bytes = self.byte_engine.predict_bytes(target_index)

        # Byte accuracy
        min_len = min(len(predicted_bytes), len(actual))
        byte_matches = sum(1 for i in range(min_len) if predicted_bytes[i] == actual[i])
        byte_acc = byte_matches / min_len if min_len > 0 else 0.0

        # Geometric decoding: S3 perception
        q_L_pred = perceived_orientation(predicted_bytes, self.keys_L, CHIRAL_LEFT)
        q_R_pred = perceived_orientation(predicted_bytes, self.keys_R, CHIRAL_RIGHT)

        q_L_actual = perceived_orientation(actual, self.keys_L, CHIRAL_LEFT)
        q_R_actual = perceived_orientation(actual, self.keys_R, CHIRAL_RIGHT)

        # Chiral displacements
        delta_pred = (q_L_pred * q_R_pred.inverse()).normalized()
        delta_actual = (q_L_actual * q_R_actual.inverse()).normalized()

        # Enantiomorphic verification
        flip_pred = byte_parity_flip(predicted_bytes)
        flip_actual = byte_parity_flip(actual)
        q_flip_pred = perceived_orientation(flip_pred, self.keys_L, CHIRAL_LEFT)
        q_flip_actual = perceived_orientation(flip_actual, self.keys_L, CHIRAL_LEFT)

        return {
            "offset": target_index - (len(self.snapshots) - 1),
            "byte_accuracy": byte_acc,
            "error_left": q_L_pred.geodesic_distance(q_L_actual),
            "error_right": q_R_pred.geodesic_distance(q_R_actual),
            "error_delta": delta_pred.geodesic_distance(delta_actual),
            "error_enantiomorphic": q_flip_pred.geodesic_distance(q_flip_actual),
        }


def run_emulator(program_name: str, train_instr: int = 100) -> None:
    predict_offsets = [1, 4, 8, 16, 32]

    cpu = CPU6502()
    if program_name == "linear":
        program, desc = linear_counter(step_val=3, iterations=200)
    elif program_name == "fibonacci":
        program, desc = fibonacci(iterations=200)
    elif program_name == "scatter":
        program, desc = memory_scatter(count=200)
    else:
        raise ValueError(f"Unknown program: {program_name}")

    cpu.load_program(program)
    initial = cpu.snapshot()
    max_p = max(predict_offsets)
    all_snaps = cpu.run_instructions(train_instr + max_p + 1)

    # Need at least max_p snapshots to evaluate
    actual_train = min(train_instr, len(all_snaps) - max_p - 1)
    if actual_train < 10:
        print(f"Warning: {program_name} ran too short. Only {len(all_snaps)} total snapshots.")
        actual_train = len(all_snaps) // 2
        predict_offsets = [1, 2, 4]

    train = [initial] + all_snaps[:actual_train]

    print("\n" + "=" * 85)
    print("  VIRTUAL LAYER EMULATOR -- DECODING IS COMPUTATION")
    print("=" * 85)
    print(f"\n  Program: {program_name} -- {desc}")
    print(f"  Training: {actual_train} instructions, testing up to +{max(predict_offsets)} offsets")

    emulator = VLEmulator()
    info = emulator.ingest_and_train(train, epochs=20, lr=0.08)

    prof = info["byte_profile"]
    print(f"\n  Computation Profile (Z/256Z Orbit Keys):")
    print(f"    Total state bytes:    {prof['total_positions']}")
    print(f"    Perfect structural fits: {prof['perfect_match_count']} ({prof['high_match_pct']:.1f}%)")

    log_L = info["log_L"]
    print(f"\n  Left-Chiral Perception Training:")
    print(f"    Initial rotor variance: {log_L[0]['rotor_variance']:.6e}")
    print(f"    Final rotor variance:   {log_L[-1]['rotor_variance']:.6e}")

    predictions = []
    for offset in predict_offsets:
        target_idx = actual_train + offset
        if target_idx < len(all_snaps):
            actual = all_snaps[target_idx]
            predictions.append(emulator.compute_future_state(target_idx, actual))

    print(f"\n  {'Offset':>8}  {'Byte Acc':>9}  {'Left Err':>12}  {'Right Err':>12}  {'Delta Err':>12}  {'Enantiom':>12}")
    print(f"  {'--------':>8}  {'---------':>9}  {'------------':>12}  {'------------':>12}  {'------------':>12}  {'------------':>12}")

    for p in predictions:
        print(
            f"  {p['offset']:>8}"
            f"  {p['byte_accuracy']:>9.4f}"
            f"  {p['error_left']:>12.6f}"
            f"  {p['error_right']:>12.6f}"
            f"  {p['error_delta']:>12.6f}"
            f"  {p['error_enantiomorphic']:>12.6f}"
        )
    print("=" * 85 + "\n")


if __name__ == "__main__":
    for prog in ["linear", "fibonacci", "scatter"]:
        run_emulator(prog)
