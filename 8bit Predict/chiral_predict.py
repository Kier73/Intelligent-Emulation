"""
chiral_predict.py — Dual-chirality CPU state prediction via enantiomorphic constraint.

Math:
    For each CPU state s_t, we compute TWO S³ coordinates:
        q_L(t) = left_chiral_product(daemon_L.state_at(t), feistel_L.orientation(s_t))
        q_R(t) = right_chiral_product(daemon_R.state_at(t), feistel_R.orientation(s_t))

    q_L and q_R are two non-overlapping mirror-image territories of the same bytes.
    The relationship between them is the invariant bridge law:
        q_R(t) = feistel_R.orientation(s_t) * daemon_R.state_at(t)   (reversed order)

    The chiral displacement:
        delta_chiral(t) = q_L(t) * q_R(t)^{-1}

    For a deterministic CPU, delta_chiral is ALSO deterministic, and changes
    only when the payload changes. The delta captures what the payload IS
    (the structural information) independent of the temporal component.

    KEY INSIGHT: The antipodal relationship byte_parity_flip(s) = s XOR 0xFF
    means that confirming a ground in left chirality automatically confirms
    a ground in right chirality. This is free error correction — the
    enantiomorphic map is an invariant bridge law.

    PREDICTION STRATEGY:
    1. Learn the chiral displacement trajectory: delta(0), delta(1), ..., delta(99)
    2. The chiral displacement evolves MORE SMOOTHLY than individual coordinates
       because the daemon's temporal component cancels out in the displacement
    3. Extrapolate the displacement pattern
    4. Reconstruct the predicted coordinate from predicted displacement + known daemon state
"""
from __future__ import annotations

import hashlib
import math
import sys
from dataclasses import dataclass, field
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
    continuity_coordinate,
    byte_parity_flip,
    rotor,
    normalize_axis,
)
from vl_blm import DenseEmpiricalMemory
from vl_map import LivingMap

from emu6502 import CPU6502


@dataclass
class ChiralPair:
    """One CPU state encoded in both chiralities."""
    cycle: int
    payload: bytes
    q_left: Quaternion
    q_right: Quaternion
    delta_chiral: Quaternion   # q_L * q_R^{-1}
    payload_orientation: Quaternion  # feistel orientation (chirality-independent)


@dataclass
class ChiralPrediction:
    """Prediction result from dual-chirality constraint."""
    target_cycle: int
    # Geodesic errors
    error_left: float          # d(q_L_predicted, q_L_actual)
    error_right: float         # d(q_R_predicted, q_R_actual)
    error_chiral_delta: float  # d(delta_predicted, delta_actual) — the key metric
    error_payload_orient: float  # d(orient_predicted, orient_actual)
    # Best overall error
    best_error: float
    best_method: str
    # Metadata
    delta_consistency: float   # variance of delta rotors
    payload_orient_consistency: float  # variance of payload orientation rotors


class ChiralPredictor:
    """
    Dual-chirality CPU state predictor.

    The key insight: by encoding each state in BOTH chiralities, the
    chiral displacement delta(t) = q_L(t) * q_R(t)^{-1} isolates the
    payload orientation from the daemon's temporal evolution.

    For the 6502's deterministic execution:
    - The daemon evolves identically in both chiralities (same rotor, same axis)
    - The payload orientation changes discretely per instruction
    - The chiral displacement captures ONLY the payload change
    - The displacement evolves more smoothly because daemon effects cancel
    """

    def __init__(
        self,
        data_dir: Path,
        feistel_seed: bytes = b"6502-emulation-ground",
    ) -> None:
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.sphere = QuaternionSemanticSphere()

        # Dual Feistel instances — same seed, different chirality
        self.feistel_L = Feistel4.from_seed(feistel_seed, chirality=CHIRAL_LEFT)
        self.feistel_R = Feistel4.from_seed(feistel_seed, chirality=CHIRAL_RIGHT)

        # Dual daemons — will be seeded from initial state
        self._daemon_L: Optional[TemporalDaemon] = None
        self._daemon_R: Optional[TemporalDaemon] = None

        self.pairs: List[ChiralPair] = []

    def _ensure_daemons(self, initial_payload: bytes) -> None:
        """Seed both daemons from the initial CPU state."""
        if self._daemon_L is None:
            seed = hashlib.sha256(initial_payload).digest()
            self._daemon_L = TemporalDaemon.from_seed(seed, chirality=CHIRAL_LEFT)
            self._daemon_R = TemporalDaemon.from_seed(seed, chirality=CHIRAL_RIGHT)

    def ingest(self, snapshots: List[bytes], start_cycle: int = 0) -> List[ChiralPair]:
        """Ingest CPU state snapshots into both chiral territories."""
        self._ensure_daemons(snapshots[0])
        pairs = []

        for i, payload in enumerate(snapshots):
            t = float(start_cycle + i)

            # Left-chirality coordinate
            q_L = continuity_coordinate(
                payload, t, self.feistel_L, self._daemon_L, CHIRAL_LEFT
            )
            # Right-chirality coordinate
            q_R = continuity_coordinate(
                payload, t, self.feistel_R, self._daemon_R, CHIRAL_RIGHT
            )

            # Chiral displacement: isolates payload structure from time
            delta = (q_L * q_R.inverse()).normalized()

            # Raw payload orientation (no daemon, no time — just bytes through Feistel)
            orient = self.feistel_L.orientation_for_bytes(payload)

            pair = ChiralPair(
                cycle=start_cycle + i,
                payload=payload,
                q_left=q_L,
                q_right=q_R,
                delta_chiral=delta,
                payload_orientation=orient,
            )
            pairs.append(pair)
            self.pairs.append(pair)

        return pairs

    def _estimate_rotor_from_sequence(
        self, coords: List[Quaternion], stride: int = 1
    ) -> Tuple[Tuple[float, float, float], float, float]:
        """
        Estimate mean rotor axis/angle from a sequence of coordinates.
        Returns (axis, angle, consistency_variance).
        """
        if len(coords) < stride + 1:
            return (1.0, 0.0, 0.0), 0.0, float("inf")

        angles = []
        axes = []
        for i in range(len(coords) - stride):
            r_i = (coords[i + stride] * coords[i].inverse()).normalized()
            ax, ang = r_i.axis_angle()
            axes.append(ax)
            angles.append(ang)

        if not angles:
            return (1.0, 0.0, 0.0), 0.0, float("inf")

        mean_angle = sum(angles) / len(angles)
        ax_sum = [0.0, 0.0, 0.0]
        for ax in axes:
            ax_sum[0] += ax[0]
            ax_sum[1] += ax[1]
            ax_sum[2] += ax[2]
        n = len(axes)
        ax_avg = (ax_sum[0] / n, ax_sum[1] / n, ax_sum[2] / n)
        mag = math.sqrt(ax_avg[0]**2 + ax_avg[1]**2 + ax_avg[2]**2)
        if mag < 1e-12:
            ax_avg = (1.0, 0.0, 0.0)
        else:
            ax_avg = (ax_avg[0] / mag, ax_avg[1] / mag, ax_avg[2] / mag)

        var = sum((a - mean_angle)**2 for a in angles) / len(angles)
        return ax_avg, mean_angle, var

    def _detect_best_stride(
        self, coords: List[Quaternion], max_stride: int = 20
    ) -> int:
        """Find the stride with lowest rotor consistency variance."""
        best_s = 1
        best_var = float("inf")
        for s in range(1, min(max_stride + 1, len(coords))):
            _, _, var = self._estimate_rotor_from_sequence(coords, stride=s)
            count = len(coords) - s
            if count >= 3 and var < best_var:
                best_var = var
                best_s = s
        return best_s

    def predict(self, target_cycle: int) -> Dict:
        """
        Predict a future CPU state using three complementary strategies:

        Strategy 1: Left-chirality rotor extrapolation
        Strategy 2: Right-chirality rotor extrapolation
        Strategy 3: Chiral displacement rotor extrapolation (the key one)
        Strategy 4: Direct payload orientation extrapolation

        The chiral displacement should have LOWER variance than individual
        chirality coordinates because the daemon's rotation cancels out.
        """
        if len(self.pairs) < 2:
            return {"error": "Need at least 2 ingested states"}

        last = self.pairs[-1]
        steps = target_cycle - last.cycle

        results = {}

        # Strategy 1: Left-chirality
        coords_L = [p.q_left for p in self.pairs]
        stride_L = self._detect_best_stride(coords_L)
        ax_L, ang_L, var_L = self._estimate_rotor_from_sequence(coords_L, stride_L)
        full_L = steps // stride_L if stride_L > 0 else steps
        rem_L = steps % stride_L if stride_L > 0 else 0
        q_pred_L = last.q_left
        if full_L > 0:
            r = rotor(ax_L, full_L * ang_L)
            q_pred_L = (r * q_pred_L).normalized()
        results["left"] = {
            "predicted": q_pred_L,
            "stride": stride_L,
            "variance": var_L,
        }

        # Strategy 2: Right-chirality
        coords_R = [p.q_right for p in self.pairs]
        stride_R = self._detect_best_stride(coords_R)
        ax_R, ang_R, var_R = self._estimate_rotor_from_sequence(coords_R, stride_R)
        full_R = steps // stride_R if stride_R > 0 else steps
        q_pred_R = last.q_right
        if full_R > 0:
            r = rotor(ax_R, full_R * ang_R)
            q_pred_R = (r * q_pred_R).normalized()
        results["right"] = {
            "predicted": q_pred_R,
            "stride": stride_R,
            "variance": var_R,
        }

        # Strategy 3: Chiral displacement
        deltas = [p.delta_chiral for p in self.pairs]
        stride_D = self._detect_best_stride(deltas)
        ax_D, ang_D, var_D = self._estimate_rotor_from_sequence(deltas, stride_D)
        full_D = steps // stride_D if stride_D > 0 else steps
        delta_pred = last.delta_chiral
        if full_D > 0:
            r = rotor(ax_D, full_D * ang_D)
            delta_pred = (r * delta_pred).normalized()
        results["delta"] = {
            "predicted": delta_pred,
            "stride": stride_D,
            "variance": var_D,
        }

        # Strategy 4: Direct payload orientation
        orients = [p.payload_orientation for p in self.pairs]
        stride_O = self._detect_best_stride(orients)
        ax_O, ang_O, var_O = self._estimate_rotor_from_sequence(orients, stride_O)
        full_O = steps // stride_O if stride_O > 0 else steps
        orient_pred = last.payload_orientation
        if full_O > 0:
            r = rotor(ax_O, full_O * ang_O)
            orient_pred = (r * orient_pred).normalized()
        results["orientation"] = {
            "predicted": orient_pred,
            "stride": stride_O,
            "variance": var_O,
        }

        # Reconstruct left coordinate from predicted delta + known daemon state
        # Math: q_L = delta * q_R, so if we know delta_predicted and q_R_predicted:
        q_L_from_delta = (delta_pred * q_pred_R).normalized()
        results["reconstructed_L"] = q_L_from_delta

        return results

    def predict_and_compare(
        self, actual_payload: bytes, target_cycle: int
    ) -> ChiralPrediction:
        """
        The litmus test: compare all prediction strategies against ground truth.

        The chiral displacement should have the lowest error because:
        1. Daemon rotation cancels in delta = q_L * q_R^{-1}
        2. What remains is purely the payload structure
        3. CPU payload structure evolves smoothly for deterministic programs
        """
        results = self.predict(target_cycle)
        t = float(target_cycle)

        # Compute actual coordinates
        q_L_actual = continuity_coordinate(
            actual_payload, t, self.feistel_L, self._daemon_L, CHIRAL_LEFT
        )
        q_R_actual = continuity_coordinate(
            actual_payload, t, self.feistel_R, self._daemon_R, CHIRAL_RIGHT
        )
        delta_actual = (q_L_actual * q_R_actual.inverse()).normalized()
        orient_actual = self.feistel_L.orientation_for_bytes(actual_payload)

        # Compute errors
        err_L = results["left"]["predicted"].geodesic_distance(q_L_actual)
        err_R = results["right"]["predicted"].geodesic_distance(q_R_actual)
        err_delta = results["delta"]["predicted"].geodesic_distance(delta_actual)
        err_orient = results["orientation"]["predicted"].geodesic_distance(orient_actual)

        # Find best method
        errors = {
            "left": err_L,
            "right": err_R,
            "delta": err_delta,
            "orientation": err_orient,
        }
        best_method = min(errors, key=errors.get)
        best_error = errors[best_method]

        return ChiralPrediction(
            target_cycle=target_cycle,
            error_left=err_L,
            error_right=err_R,
            error_chiral_delta=err_delta,
            error_payload_orient=err_orient,
            best_error=best_error,
            best_method=best_method,
            delta_consistency=results["delta"]["variance"],
            payload_orient_consistency=results["orientation"]["variance"],
        )


def run_chiral_experiment(
    program_name: str = "linear",
    train_instructions: int = 100,
    predict_offsets: List[int] = None,
) -> Dict:
    """Run the dual-chirality prediction experiment."""
    from programs_6502 import PROGRAMS, linear_counter, fibonacci, memory_scatter

    if predict_offsets is None:
        predict_offsets = [1, 4, 8, 16, 32]

    # Load program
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

    max_predict = max(predict_offsets)
    total = train_instructions + max_predict + 1
    all_snaps = cpu.run_instructions(total)

    train = [initial] + all_snaps[:train_instructions]

    # Build predictor
    data_dir = Path(__file__).parent / "data" / f"chiral_{program_name}"
    predictor = ChiralPredictor(data_dir=data_dir)
    predictor.ingest(train)

    # Predictions
    predictions = []
    for offset in predict_offsets:
        idx = train_instructions + offset
        if idx - 1 < len(all_snaps):
            actual = all_snaps[idx - 1]
            cycle = train_instructions + offset
            result = predictor.predict_and_compare(actual, cycle)
            predictions.append(result)

    # Print results
    print("\n" + "=" * 78)
    print("  DUAL-CHIRALITY PREDICTION — ENANTIOMORPHIC CONSTRAINT")
    print("=" * 78)
    print(f"\n  Program: {program_name} -- {desc}")
    print(f"  Training: {train_instructions} instructions ({len(train)} snapshots)")

    # Show consistency comparison
    if predictions:
        print(f"\n  Consistency Analysis (variance of transition rotors):")
        p0 = predictions[0]
        print(f"    Chiral delta variance:       {p0.delta_consistency:.6e}")
        print(f"    Payload orient. variance:    {p0.payload_orient_consistency:.6e}")

    print(f"\n  {'Offset':>8}  {'Left err':>10}  {'Right err':>10}  {'Delta err':>10}  {'Orient err':>10}  {'Best':>8}")
    print(f"  {'--------':>8}  {'----------':>10}  {'----------':>10}  {'----------':>10}  {'----------':>10}  {'--------':>8}")

    for pred in predictions:
        print(
            f"  {pred.target_cycle - train_instructions:>8}"
            f"  {pred.error_left:>10.6f}"
            f"  {pred.error_right:>10.6f}"
            f"  {pred.error_chiral_delta:>10.6f}"
            f"  {pred.error_payload_orient:>10.6f}"
            f"  {pred.best_method:>8}"
        )

    print("=" * 78 + "\n")
    return {
        "program": program_name,
        "predictions": [
            {
                "offset": p.target_cycle - train_instructions,
                "error_left": p.error_left,
                "error_right": p.error_right,
                "error_delta": p.error_chiral_delta,
                "error_orient": p.error_payload_orient,
                "best_method": p.best_method,
                "best_error": p.best_error,
            }
            for p in predictions
        ],
    }


if __name__ == "__main__":
    import sys
    prog = sys.argv[1] if len(sys.argv) > 1 else "linear"
    run_chiral_experiment(prog)
