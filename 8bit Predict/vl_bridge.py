"""
vl_bridge.py — CPU state ↔ S³ manifold mapping layer.

Maps 6502 byte states into the VL architecture's S³ geometry using
Feistel4 encoding, TemporalDaemon time coordinates, and
DenseEmpiricalMemory carry pattern learning.

Math overview:
    payload_t = snapshot(cpu_at_t)                     # bytes in (Z/256Z)^263
    q_payload = Feistel4.orientation_for_bytes(payload) # S³ orientation
    q_time    = daemon.state_at(t)                      # O(1) temporal jump
    q_t       = chiral_product(q_time, q_payload)       # combined coordinate

Empirical rotor estimation:
    r_empirical(i) = q_{i+1} * q_i^{-1}
    r_avg = geodesic mean of empirical rotors
    q_predicted(N) = r_avg^(N - t_last) * q_last
"""
from __future__ import annotations

import hashlib
import math
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

# Add parent to path so we can import VL_Continuity
_vl_root = Path(__file__).resolve().parent.parent / "VL_Continuity"
if str(_vl_root) not in sys.path:
    sys.path.insert(0, str(_vl_root))

from vl_geometry import (
    CHIRAL_LEFT,
    Feistel4,
    Quaternion,
    TemporalDaemon,
    QuaternionSemanticSphere,
    continuity_coordinate,
    quaternion_slerp,
    rotor,
    branch_id_from_parts,
)
from vl_blm import (
    CoordinateResolutionEngine,
    DenseEmpiricalMemory,
    DenseTrace,
)
from vl_map import LivingMap, GroundRecord

from emu6502 import CPU6502


@dataclass
class TracePoint:
    """One CPU state mapped onto S³."""
    cycle: int
    payload: bytes
    coordinate: Quaternion
    payload_digest: str
    ground_id: Optional[str] = None


@dataclass
class TraversalCurvature:
    """
    Curvature analysis of the S³ trajectory.

    Math: curvature at point i is the angular deficit:
        kappa_i = d(q_{i-1}, q_i) + d(q_i, q_{i+1}) - d(q_{i-1}, q_{i+1})

    High curvature signals a branch/discontinuity in the CPU execution.
    Low curvature signals a smooth, predictable transition (e.g., loop body).
    """
    distances: List[float]       # d(q_i, q_{i+1}) for consecutive pairs
    curvatures: List[float]      # kappa_i at each interior point
    mean_distance: float
    max_curvature: float
    mean_curvature: float

    def summary(self) -> dict:
        return {
            "n_segments": len(self.distances),
            "mean_distance": self.mean_distance,
            "max_curvature": self.max_curvature,
            "mean_curvature": self.mean_curvature,
        }


@dataclass
class EmpiricalRotor:
    """
    Learned rotor from observed S³ trajectory.

    Math: Given coordinates q_0, q_1, ..., q_N, the empirical rotor
    at step i is r_i = q_{i+1} * q_i^{-1}. If the CPU transition is
    approximately a fixed rotation, all r_i should be similar.

    Consistency measure: variance of geodesic distances between r_i values.
    """
    mean_rotor: Quaternion
    axis: Tuple[float, float, float]
    angle: float
    consistency: float  # 0 = perfectly consistent, >0 = variance
    sample_count: int

    def predict(self, q_last: Quaternion, steps: int) -> Quaternion:
        """
        O(1) jump: q_predicted = r^steps * q_last.

        Math: rotor exponentiation r^n = cos(n*theta) + u*sin(n*theta).
        """
        r_n = rotor(self.axis, steps * self.angle)
        return (r_n * q_last).normalized()


class VLBridge:
    """
    Bridge between 6502 CPU states and the VL S³ manifold.

    Handles ingestion, coordinate mapping, rotor estimation, and prediction.
    """

    def __init__(
        self,
        data_dir: Path,
        feistel_seed: bytes = b"6502-emulation-ground",
        chirality: str = CHIRAL_LEFT,
    ) -> None:
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.chirality = chirality
        self.feistel = Feistel4.from_seed(feistel_seed, chirality=chirality)
        self.living_map = LivingMap(self.data_dir / "living_map.jsonl")
        self.dense_memory = DenseEmpiricalMemory()
        self.sphere = QuaternionSemanticSphere()
        self.trace_points: List[TracePoint] = []

        # Single daemon seeded from a fixed initial seed.
        # This daemon governs the ENTIRE trajectory — its rotor angle
        # and axis are the temporal frame for the emulation trace.
        self._trajectory_daemon: Optional[TemporalDaemon] = None

    def _ensure_daemon(self, initial_payload: bytes) -> TemporalDaemon:
        """
        Create or return the trajectory daemon seeded from the initial CPU state.

        Math: One daemon per execution trace. The seed is SHA-256(s_0),
        giving a deterministic rotor r whose axis and angle are fixed
        for the entire trajectory. q_t = r^t * q_0.
        """
        if self._trajectory_daemon is None:
            seed = hashlib.sha256(initial_payload).digest()
            self._trajectory_daemon = TemporalDaemon.from_seed(
                seed, chirality=self.chirality
            )
        return self._trajectory_daemon

    def compute_coordinate(
        self, payload: bytes, timestamp: float
    ) -> Quaternion:
        """
        Map a CPU state snapshot + timestamp to an S³ coordinate.

        Math: q = chiral_product(daemon.state_at(t), feistel.orientation(payload))
        """
        daemon = self._ensure_daemon(
            self.trace_points[0].payload if self.trace_points else payload
        )
        return continuity_coordinate(
            payload, timestamp, self.feistel, daemon, self.chirality
        )

    def ingest_trace(
        self, snapshots: List[bytes], start_cycle: int = 0
    ) -> List[TracePoint]:
        """
        Ingest a sequence of CPU state snapshots as confirmed VL grounds.

        Each snapshot becomes a confirmed coordinate on S³ at its cycle timestamp.
        The DenseEmpiricalMemory learns carry patterns for each state.
        """
        points = []
        for i, payload in enumerate(snapshots):
            timestamp = float(start_cycle + i)
            digest = hashlib.sha256(payload).hexdigest()

            # Ensure daemon is seeded from the first snapshot
            daemon = self._ensure_daemon(snapshots[0])

            # Compute S³ coordinate
            coord = continuity_coordinate(
                payload, timestamp, self.feistel, daemon, self.chirality
            )

            # Register as confirmed ground in the LivingMap
            branch = branch_id_from_parts(digest, timestamp, self.chirality)
            record = self.living_map.register_ground(
                payload=payload,
                feistel=self.feistel,
                daemon=daemon,
                timestamp=timestamp,
                branch_id=branch,
                chirality=self.chirality,
                metadata={"cycle": start_cycle + i, "source": "6502_emulation"},
            )

            # Learn carry pattern in dense memory
            encoded = record.encoded_bytes
            self.dense_memory.learn(payload, encoded, coord)

            point = TracePoint(
                cycle=start_cycle + i,
                payload=payload,
                coordinate=coord,
                payload_digest=digest,
                ground_id=record.ground_id,
            )
            points.append(point)
            self.trace_points.append(point)

        return points

    def compute_curvature(self) -> TraversalCurvature:
        """
        Analyze the curvature of the S³ trajectory.

        Math: kappa_i = d(q_{i-1}, q_i) + d(q_i, q_{i+1}) - d(q_{i-1}, q_{i+1})
        A geodesic has kappa = 0. Branches cause kappa spikes.
        """
        coords = [p.coordinate for p in self.trace_points]
        n = len(coords)
        distances = []
        for i in range(n - 1):
            d = coords[i].geodesic_distance(coords[i + 1])
            distances.append(d)

        curvatures = []
        for i in range(1, n - 1):
            d_prev = distances[i - 1]
            d_next = distances[i]
            d_skip = coords[i - 1].geodesic_distance(coords[i + 1])
            kappa = d_prev + d_next - d_skip
            curvatures.append(kappa)

        mean_d = sum(distances) / max(len(distances), 1)
        max_k = max(curvatures) if curvatures else 0.0
        mean_k = sum(curvatures) / max(len(curvatures), 1)

        return TraversalCurvature(
            distances=distances,
            curvatures=curvatures,
            mean_distance=mean_d,
            max_curvature=max_k,
            mean_curvature=mean_k,
        )

    def estimate_rotor(self) -> EmpiricalRotor:
        """
        Learn the empirical rotor from the observed S³ trajectory.

        Math: r_i = q_{i+1} * q_i^{-1} for each consecutive pair.
        The mean rotor is computed by averaging axis-angle representations.
        Consistency is the variance of rotor angles.
        """
        coords = [p.coordinate for p in self.trace_points]
        if len(coords) < 2:
            return EmpiricalRotor(
                mean_rotor=Quaternion.identity(),
                axis=(1.0, 0.0, 0.0),
                angle=0.0,
                consistency=0.0,
                sample_count=0,
            )

        # Compute individual transition rotors
        rotors = []
        for i in range(len(coords) - 1):
            # Math: r_i = q_{i+1} * q_i^{-1}
            r_i = (coords[i + 1] * coords[i].inverse()).normalized()
            rotors.append(r_i)

        # Extract axis-angle from each rotor
        angles = []
        axes = []
        for r in rotors:
            ax, ang = r.axis_angle()
            axes.append(ax)
            angles.append(ang)

        # Mean angle
        mean_angle = sum(angles) / len(angles)

        # Mean axis (vector average, then normalize)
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

        # Reconstruct mean rotor
        mean_rotor = rotor(ax_avg, mean_angle)

        # Consistency: variance of angles
        var = sum((a - mean_angle) ** 2 for a in angles) / len(angles)

        return EmpiricalRotor(
            mean_rotor=mean_rotor,
            axis=ax_avg,
            angle=mean_angle,
            consistency=var,
            sample_count=len(rotors),
        )

    def predict_coordinate(self, target_cycle: int) -> Quaternion:
        """
        Predict the S³ coordinate at a future cycle using the empirical rotor.

        Math: q_predicted = r_avg^(target - last) * q_last
        This is the O(1) jump — no emulation needed.
        """
        if not self.trace_points:
            raise ValueError("No trace points ingested yet")

        emp_rotor = self.estimate_rotor()
        last_point = self.trace_points[-1]
        steps = target_cycle - last_point.cycle

        return emp_rotor.predict(last_point.coordinate, steps)

    def predict_and_compare(
        self, actual_payload: bytes, target_cycle: int
    ) -> Dict:
        """
        The litmus test: predict a future state and compare to ground truth.

        Returns prediction metrics including geodesic error and byte comparison.
        """
        # Predict coordinate via O(1) jump (per-step rotor)
        predicted_q = self.predict_coordinate(target_cycle)

        # Compute actual coordinate from the real CPU state
        actual_q = self.compute_coordinate(actual_payload, float(target_cycle))

        # Geodesic distance = prediction error
        epsilon = predicted_q.geodesic_distance(actual_q)

        # Also try stride-based prediction
        stride_result = self.predict_stride(target_cycle)
        stride_q = stride_result["predicted_q"]
        stride_epsilon = stride_q.geodesic_distance(actual_q) if stride_q else float("inf")

        # Find nearest confirmed ground to the predicted coordinate
        # Use whichever prediction was better
        best_q = stride_q if stride_epsilon < epsilon else predicted_q
        best_epsilon = min(epsilon, stride_epsilon)

        nearest_hits = self.living_map.nearest(best_q, limit=1)
        nearest_ground = None
        nearest_distance = None
        nearest_payload = None
        if nearest_hits:
            record, dist = nearest_hits[0]
            nearest_ground = record.ground_id
            nearest_distance = dist
            try:
                nearest_payload = self.feistel.decode_bytes(record.encoded_bytes)
            except Exception:
                nearest_payload = None

        # Byte-level comparison if we found a nearest ground
        byte_match = False
        byte_diff_count = 0
        if nearest_payload is not None:
            min_len = min(len(nearest_payload), len(actual_payload))
            byte_diff_count = sum(
                1 for i in range(min_len)
                if nearest_payload[i] != actual_payload[i]
            )
            byte_match = nearest_payload[:min_len] == actual_payload[:min_len]

        # Empirical rotor stats
        emp_rotor = self.estimate_rotor()

        return {
            "target_cycle": target_cycle,
            "geodesic_error": best_epsilon,
            "per_step_error": epsilon,
            "stride_error": stride_epsilon,
            "best_method": "stride" if stride_epsilon < epsilon else "per_step",
            "stride_used": stride_result.get("best_stride", 0),
            "geodesic_error_threshold": 1e-9,
            "prediction_pass": best_epsilon < 1e-9,
            "predicted_coordinate": best_q.as_tuple(),
            "actual_coordinate": actual_q.as_tuple(),
            "nearest_ground": nearest_ground,
            "nearest_ground_distance": nearest_distance,
            "byte_match": byte_match,
            "byte_diff_count": byte_diff_count,
            "empirical_rotor": {
                "axis": emp_rotor.axis,
                "angle": emp_rotor.angle,
                "consistency_variance": emp_rotor.consistency,
                "sample_count": emp_rotor.sample_count,
            },
        }

    def estimate_stride_rotor(self, stride: int) -> EmpiricalRotor:
        """
        Estimate a rotor from states separated by a fixed stride.

        Math: Instead of r_i = q_{i+1} * q_i^{-1} (per-instruction),
        compute r_i = q_{i+stride} * q_i^{-1} (per-loop-iteration).

        For a loop with a fixed body of `stride` instructions, this
        compound rotor should be highly consistent because the loop
        body is always the same sequence of operations.
        """
        coords = [p.coordinate for p in self.trace_points]
        if len(coords) < stride + 1:
            return EmpiricalRotor(
                mean_rotor=Quaternion.identity(),
                axis=(1.0, 0.0, 0.0),
                angle=0.0,
                consistency=float("inf"),
                sample_count=0,
            )

        rotors = []
        for i in range(len(coords) - stride):
            r_i = (coords[i + stride] * coords[i].inverse()).normalized()
            rotors.append(r_i)

        angles = []
        axes = []
        for r in rotors:
            ax, ang = r.axis_angle()
            axes.append(ax)
            angles.append(ang)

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

        mean_rotor_q = rotor(ax_avg, mean_angle)
        var = sum((a - mean_angle) ** 2 for a in angles) / len(angles)

        return EmpiricalRotor(
            mean_rotor=mean_rotor_q,
            axis=ax_avg,
            angle=mean_angle,
            consistency=var,
            sample_count=len(rotors),
        )

    def detect_loop_stride(self, max_stride: int = 20) -> int:
        """
        Auto-detect the loop stride by finding the stride with lowest
        rotor consistency variance.

        Math: The optimal stride s* = argmin_s Var(r_s) where r_s is
        the stride-s rotor. A consistent rotor (low variance) means
        the stride aligns with a repeating structure in the execution.
        """
        best_stride = 1
        best_var = float("inf")

        for s in range(1, min(max_stride + 1, len(self.trace_points))):
            emp = self.estimate_stride_rotor(s)
            if emp.sample_count >= 3 and emp.consistency < best_var:
                best_var = emp.consistency
                best_stride = s

        return best_stride

    def predict_stride(self, target_cycle: int) -> Dict:
        """
        Predict using loop-stride rotor estimation.

        Math: Detect the natural loop stride, estimate its compound rotor,
        then extrapolate by the appropriate number of stride steps.
        """
        if not self.trace_points:
            return {"predicted_q": None, "best_stride": 0}

        best_stride = self.detect_loop_stride()
        emp = self.estimate_stride_rotor(best_stride)

        last_point = self.trace_points[-1]
        steps_needed = target_cycle - last_point.cycle

        # How many full strides, and remainder
        full_strides = steps_needed // best_stride if best_stride > 0 else steps_needed
        remainder = steps_needed % best_stride if best_stride > 0 else 0

        # Apply full-stride rotors
        q_pred = last_point.coordinate
        if full_strides > 0:
            r_n = rotor(emp.axis, full_strides * emp.angle)
            q_pred = (r_n * q_pred).normalized()

        # Apply remainder using per-step rotor
        if remainder > 0:
            per_step = self.estimate_rotor()
            r_rem = rotor(per_step.axis, remainder * per_step.angle)
            q_pred = (r_rem * q_pred).normalized()

        return {
            "predicted_q": q_pred,
            "best_stride": best_stride,
            "stride_consistency": emp.consistency,
            "full_strides": full_strides,
            "remainder": remainder,
        }
