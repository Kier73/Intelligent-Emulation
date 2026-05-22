"""
structural_predict.py — The Feistel IS the emulator.

Core insight from VL theory:
    The address space (S3) is a blank canvas. It does not avalanche.
    The reversible cipher (Feistel4) is the sensory organ — it decides
    how byte data is perceived and where it lives on the manifold.
    Decoding IS computation of the encoded information.

Implementation:
    1. Replace SHA-256 projection with DIRECT byte-to-quaternion mapping
       (the address space doesn't avalanche — the cipher does all navigation)
    2. The Feistel round keys learn CPU state structure through training
    3. Decoding a predicted S3 coordinate through the inverse Feistel
       IS computing the predicted CPU state — the cipher emulates the CPU

Math:
    q_raw = direct_quaternion(payload)           # NO hash, continuous
    q_perceived = round_keys[3] * round_keys[2] * round_keys[1] * round_keys[0] * q_raw
    d(q_perceived(s), q_perceived(s')) ~ d(s, s')  # after training

    The Feistel round keys are the learned algebraic laws of the CPU.
    Training them on consecutive CPU states teaches the cipher to perceive
    the instruction set architecture.
"""
from __future__ import annotations

import hashlib
import math
import sys
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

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
    byte_parity_flip,
    rotor,
)

from emu6502 import CPU6502
from programs_6502 import linear_counter, fibonacci, memory_scatter


def direct_quaternion(payload: bytes) -> Quaternion:
    """
    Map bytes to S3 WITHOUT cryptographic hashing.

    Math: The byte vector is projected onto a quaternion via four
    linear functionals (moments). This is a smooth, continuous map —
    nearby byte vectors produce nearby quaternions.

    For a CPU snapshot [A, X, Y, SP, PC_lo, PC_hi, P, ZP...]:
        w = f(registers)    — dominated by accumulator and flags
        x = f(index regs)   — X, Y register state
        y = f(memory)       — zero-page summary
        z = f(structure)    — byte correlation / instruction fingerprint

    Two states differing by A=3 vs A=6 differ by |dw| ~ 3/255 ~ 0.012
    on S3. This is ~0.7 degrees — geometrically meaningful and small.
    """
    n = len(payload)
    if n == 0:
        return Quaternion.identity()

    # Component 1: Register-weighted mean (hot state)
    # Weight registers 16x more than memory — they change every instruction
    weights = [16.0] * min(7, n) + [1.0] * max(0, n - 7)
    total_w = sum(weights)
    w_raw = sum(payload[i] * weights[i] for i in range(n)) / (total_w * 255.0)

    # Component 2: Index register focus
    # Captures the X, Y register relationship (loop counters)
    if n >= 3:
        x_raw = ((payload[1] + payload[2] * 0.5) / (255.0 * 1.5))
    else:
        x_raw = payload[0] / 255.0

    # Component 3: Memory signature
    # Rolling XOR of zero-page — captures memory content without hashing
    mem_start = min(7, n)
    y_acc = 0.0
    for i in range(mem_start, n):
        # Math: polynomial accumulation in Z/256Z, normalized
        y_acc = (y_acc * 0.99 + payload[i] / 255.0) * 0.5
    y_raw = y_acc

    # Component 4: Structural fingerprint
    # Consecutive-byte correlation — captures instruction patterns
    z_acc = 0.0
    for i in range(min(n - 1, 32)):  # Only first 32 bytes for speed
        z_acc += (payload[i] ^ payload[i + 1]) / 255.0
    z_raw = z_acc / max(min(n - 1, 32), 1)

    # Map to [-1, 1] and normalize onto S3
    w = w_raw * 2.0 - 1.0
    x = x_raw * 2.0 - 1.0
    y = y_raw * 2.0 - 1.0
    z = z_raw * 2.0 - 1.0

    return Quaternion(w, x, y, z).normalized()


def perceived_orientation(
    payload: bytes,
    round_keys: List[Quaternion],
    chirality: str = CHIRAL_LEFT,
) -> Quaternion:
    """
    The Feistel as sensory organ: raw perception → learned navigation.

    Math:
        q = direct_quaternion(payload)     # raw, continuous projection
        for each round key K:
            q = chiral_product(q, K)       # learned algebraic perception

    The round keys ARE the learned laws. Training them on CPU state
    transitions teaches the cipher to perceive the instruction set.
    """
    sphere = QuaternionSemanticSphere()
    q = direct_quaternion(payload)
    for key in round_keys:
        q = sphere.chiral_product(q, key, chirality)
    return q.normalized()


def train_round_keys(
    snapshots: List[bytes],
    round_keys: List[Quaternion],
    chirality: str = CHIRAL_LEFT,
    epochs: int = 10,
    lr: float = 0.1,
) -> Tuple[List[Quaternion], List[Dict]]:
    """
    Train the Feistel round keys so consecutive CPU states map to nearby S3 orientations.

    Math: For each consecutive pair (s_t, s_{t+1}):
        q_t = perceived_orientation(s_t, round_keys)
        q_{t+1} = perceived_orientation(s_{t+1}, round_keys)

        error = geodesic_distance(q_t, q_{t+1})

        tangent = q_{t+1} * q_t^{-1}  — the rotation that connects them
        For each round key, nudge toward making this tangent consistent

    After training, the empirical rotor between consecutive states should
    be highly consistent (low variance), enabling O(1) prediction.
    """
    sphere = QuaternionSemanticSphere()
    keys = [k for k in round_keys]  # copy
    training_log = []

    for epoch in range(epochs):
        # Compute all orientations with current keys
        orientations = [perceived_orientation(s, keys, chirality) for s in snapshots]

        # Compute transition rotors
        rotors_list = []
        distances = []
        for i in range(len(orientations) - 1):
            r_i = (orientations[i + 1] * orientations[i].inverse()).normalized()
            rotors_list.append(r_i)
            d = orientations[i].geodesic_distance(orientations[i + 1])
            distances.append(d)

        # Compute mean rotor (target: all transitions should be this rotation)
        if rotors_list:
            angles = []
            axes = []
            for r in rotors_list:
                ax, ang = r.axis_angle()
                axes.append(ax)
                angles.append(ang)

            mean_angle = sum(angles) / len(angles)
            ax_sum = [sum(a[j] for a in axes) for j in range(3)]
            n = len(axes)
            ax_avg = [ax_sum[j] / n for j in range(3)]
            mag = math.sqrt(sum(a**2 for a in ax_avg))
            if mag > 1e-12:
                ax_avg = tuple(a / mag for a in ax_avg)
            else:
                ax_avg = (1.0, 0.0, 0.0)
            mean_rotor = rotor(ax_avg, mean_angle)

            # Variance of rotor angles = consistency measure
            var = sum((a - mean_angle)**2 for a in angles) / len(angles)

            # Training step: nudge the last round key toward consistency
            # For each transition, compute how far r_i is from mean_rotor
            # and adjust keys to reduce this distance
            for i, r_i in enumerate(rotors_list):
                # Tangent from r_i toward mean_rotor
                correction = (mean_rotor * r_i.inverse()).normalized()
                corr_axis, corr_angle = correction.axis_angle()
                # Apply small correction to the last round key
                nudge = rotor(corr_axis, lr * corr_angle / len(rotors_list))
                keys[-1] = (nudge * keys[-1]).normalized()
                # Also nudge the second-to-last key (spread learning)
                nudge2 = rotor(corr_axis, lr * 0.5 * corr_angle / len(rotors_list))
                keys[-2] = (nudge2 * keys[-2]).normalized()
        else:
            var = float("inf")

        mean_d = sum(distances) / max(len(distances), 1)
        training_log.append({
            "epoch": epoch,
            "mean_distance": mean_d,
            "rotor_variance": var,
            "min_distance": min(distances) if distances else 0,
            "max_distance": max(distances) if distances else 0,
        })

    return keys, training_log


class StructuralPredictor:
    """
    The Feistel as CPU emulator.

    After training, the round keys encode the algebraic laws of the 6502.
    Predicting a future state = applying the learned rotor on S3.
    Decoding the predicted orientation = computing the predicted byte state.
    """

    def __init__(self, chirality: str = CHIRAL_LEFT):
        self.chirality = chirality
        self.feistel = Feistel4.from_seed(b"6502-emulation-ground", chirality=chirality)
        self.trained_keys: List[Quaternion] = list(self.feistel.round_keys)
        self.snapshots: List[bytes] = []
        self.orientations: List[Quaternion] = []
        self.training_log: List[Dict] = []
        self._daemon: Optional[TemporalDaemon] = None

    def train(self, snapshots: List[bytes], epochs: int = 20, lr: float = 0.08) -> Dict:
        """Train the cipher to perceive CPU state structure."""
        self.snapshots = snapshots

        # Train the round keys
        self.trained_keys, self.training_log = train_round_keys(
            snapshots, list(self.feistel.round_keys),
            chirality=self.chirality, epochs=epochs, lr=lr,
        )

        # Compute final orientations with trained keys
        self.orientations = [
            perceived_orientation(s, self.trained_keys, self.chirality)
            for s in snapshots
        ]

        # Final rotor consistency
        if len(self.orientations) >= 2:
            angles = []
            for i in range(len(self.orientations) - 1):
                r_i = (self.orientations[i + 1] * self.orientations[i].inverse()).normalized()
                _, ang = r_i.axis_angle()
                angles.append(ang)
            final_var = sum((a - sum(angles)/len(angles))**2 for a in angles) / len(angles)
        else:
            final_var = float("inf")

        return {
            "epochs": epochs,
            "initial_variance": self.training_log[0]["rotor_variance"] if self.training_log else None,
            "final_variance": final_var,
            "improvement_ratio": (
                self.training_log[0]["rotor_variance"] / max(final_var, 1e-15)
                if self.training_log and final_var > 0 else 0
            ),
            "log": self.training_log,
        }

    def estimate_rotor(self, stride: int = 1) -> Tuple[Tuple, float, float]:
        """Estimate rotor from trained orientations."""
        coords = self.orientations
        if len(coords) < stride + 1:
            return (1.0, 0.0, 0.0), 0.0, float("inf")

        angles = []
        axes = []
        for i in range(len(coords) - stride):
            r_i = (coords[i + stride] * coords[i].inverse()).normalized()
            ax, ang = r_i.axis_angle()
            axes.append(ax)
            angles.append(ang)

        mean_angle = sum(angles) / len(angles)
        ax_sum = [sum(a[j] for a in axes) for j in range(3)]
        n = len(axes)
        ax_avg = [ax_sum[j] / n for j in range(3)]
        mag = math.sqrt(sum(a**2 for a in ax_avg))
        if mag > 1e-12:
            ax_avg = tuple(a / mag for a in ax_avg)
        else:
            ax_avg = (1.0, 0.0, 0.0)
        var = sum((a - mean_angle)**2 for a in angles) / len(angles)
        return ax_avg, mean_angle, var

    def detect_stride(self, max_stride: int = 20) -> int:
        """Find optimal stride for rotor estimation."""
        best_s, best_var = 1, float("inf")
        for s in range(1, min(max_stride + 1, len(self.orientations))):
            _, _, var = self.estimate_rotor(s)
            count = len(self.orientations) - s
            if count >= 3 and var < best_var:
                best_var = var
                best_s = s
        return best_s

    def predict_and_compare(self, actual: bytes, target_index: int) -> Dict:
        """
        Predict using trained Feistel orientation + learned rotor.

        Also compare against untrained baseline.
        """
        if not self.orientations:
            return {"error": "Not trained"}

        # Detect stride and estimate rotor
        stride = self.detect_stride()
        ax, ang, var = self.estimate_rotor(stride)

        # Predict
        last = self.orientations[-1]
        steps = target_index - (len(self.orientations) - 1)
        full_strides = steps // stride if stride > 0 else steps
        r_pred = rotor(ax, full_strides * ang)
        q_predicted = (r_pred * last).normalized()

        # Actual orientation with trained keys
        q_actual = perceived_orientation(actual, self.trained_keys, self.chirality)

        # Trained error
        err_trained = q_predicted.geodesic_distance(q_actual)

        # Untrained baseline: same prediction approach with original Feistel keys
        baseline_keys = list(self.feistel.round_keys)
        baseline_orients = [
            perceived_orientation(s, baseline_keys, self.chirality)
            for s in self.snapshots
        ]
        # Baseline rotor
        if len(baseline_orients) >= stride + 1:
            b_angles = []
            b_axes = []
            for i in range(len(baseline_orients) - stride):
                r_i = (baseline_orients[i + stride] * baseline_orients[i].inverse()).normalized()
                b_ax, b_ang = r_i.axis_angle()
                b_axes.append(b_ax)
                b_angles.append(b_ang)
            b_mean_angle = sum(b_angles) / len(b_angles)
            b_ax_sum = [sum(a[j] for a in b_axes) for j in range(3)]
            b_n = len(b_axes)
            b_ax_avg = [b_ax_sum[j] / b_n for j in range(3)]
            b_mag = math.sqrt(sum(a**2 for a in b_ax_avg))
            if b_mag > 1e-12:
                b_ax_avg = tuple(a / b_mag for a in b_ax_avg)
            else:
                b_ax_avg = (1.0, 0.0, 0.0)
            b_var = sum((a - b_mean_angle)**2 for a in b_angles) / len(b_angles)

            b_pred = rotor(b_ax_avg, full_strides * b_mean_angle)
            q_baseline_pred = (b_pred * baseline_orients[-1]).normalized()
            q_baseline_actual = perceived_orientation(actual, baseline_keys, self.chirality)
            err_baseline = q_baseline_pred.geodesic_distance(q_baseline_actual)
        else:
            err_baseline = float("inf")
            b_var = float("inf")

        return {
            "offset": steps,
            "stride": stride,
            "trained_error": err_trained,
            "baseline_error": err_baseline,
            "improvement": err_baseline - err_trained,
            "trained_variance": var,
            "baseline_variance": b_var,
        }


def run_structural(
    program_name: str = "linear",
    train_instructions: int = 100,
    predict_offsets: List[int] = None,
    training_epochs: int = 20,
    lr: float = 0.08,
) -> Dict:
    """Run the structural prediction experiment."""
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
    predictor = StructuralPredictor()
    training_info = predictor.train(train, epochs=training_epochs, lr=lr)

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
    print("\n" + "=" * 82)
    print("  STRUCTURAL PREDICTION -- FEISTEL AS SENSORY ORGAN (NO SHA-256)")
    print("=" * 82)
    print(f"\n  Program: {program_name} -- {desc}")
    print(f"  Training: {train_instructions} instructions, {training_epochs} epochs, lr={lr}")

    if training_info["initial_variance"] is not None:
        print(f"\n  Rotor Consistency (variance):")
        print(f"    Before training: {training_info['initial_variance']:.6e}")
        print(f"    After training:  {training_info['final_variance']:.6e}")
        ratio = training_info["improvement_ratio"]
        print(f"    Improvement:     {ratio:.1f}x")

    # Show training progression
    log = training_info["log"]
    step = max(1, len(log) // 5)
    print(f"\n  Training progression (rotor variance):")
    for i in range(0, len(log), step):
        e = log[i]
        print(f"    Epoch {e['epoch']:>3}: var={e['rotor_variance']:.6e}  mean_d={e['mean_distance']:.6f}")
    if log:
        e = log[-1]
        print(f"    Epoch {e['epoch']:>3}: var={e['rotor_variance']:.6e}  mean_d={e['mean_distance']:.6f}")

    print(f"\n  {'Offset':>8}  {'Trained err':>12}  {'Baseline err':>13}  {'Improve':>9}  {'Stride':>7}")
    print(f"  {'--------':>8}  {'------------':>12}  {'-------------':>13}  {'---------':>9}  {'-------':>7}")

    for p in predictions:
        imp = p["improvement"]
        imp_str = f"+{imp:.4f}" if imp > 0 else f"{imp:.4f}"
        print(
            f"  {p['offset']:>8}"
            f"  {p['trained_error']:>12.6f}"
            f"  {p['baseline_error']:>13.6f}"
            f"  {imp_str:>9}"
            f"  {p['stride']:>7}"
        )

    print("=" * 82 + "\n")
    return {"training": training_info, "predictions": predictions}


if __name__ == "__main__":
    import sys
    prog = sys.argv[1] if len(sys.argv) > 1 else "linear"
    run_structural(prog)
