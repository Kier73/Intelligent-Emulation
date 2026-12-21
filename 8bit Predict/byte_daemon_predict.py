"""
byte_daemon_predict.py — Byte-space prediction via BLM_D orbit keys.

Math insight from the codebase:
    The ByteOrbitEstimator extracts (c1, c2) from consecutive 4-byte windows.
    The ByteDaemon uses matrix exponentiation to evaluate a(n) in O(log n).

    For a deterministic CPU:
    - Each register/memory byte follows a deterministic sequence
    - The orbit key (c1, c2) of that sequence IS the algebraic law
    - If the byte follows a stable linear recurrence, the daemon can
      predict arbitrary future values in O(log n) without running the CPU

    This is the Z/256Z version of the O(1) jump — not on S3, but directly
    in byte space. The orbit key IS the "rotor" of the byte ring.

    STRATEGY:
    For each byte position in the CPU snapshot:
        1. Collect the time series: [s_0[i], s_1[i], ..., s_99[i]]
        2. Fit a ByteDaemon to each byte position
        3. Predict s_100[i], s_101[i], ... using daemon.eval(n)
        4. Compare predicted bytes to actual CPU state
        5. Map the predicted snapshot to S3 to get the predicted coordinate

    This is "Approach 2: Byte-Space Prediction via Carry Patterns"
    from the implementation plan, but using the BLM_D machinery.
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
    Feistel4,
    Quaternion,
    TemporalDaemon,
    continuity_coordinate,
)

# Import BLM_D machinery
sys.path.insert(0, str(_vl_root))
from BLM_D import ByteOrbitEstimator, ByteDaemon, CodeSignatureProfiler

from emu6502 import CPU6502
from programs_6502 import linear_counter, fibonacci, memory_scatter


@dataclass
class BytePositionDaemon:
    """A ByteDaemon fitted to one byte position across all snapshots."""
    position: int
    daemon: Optional[ByteDaemon]
    signature: Optional[Tuple[int, int]]
    match_rate: float  # Reserved holdout accuracy; never in-sample fit.
    values: List[int]
    training_match_rate: float = 0.0
    training_count: int = 0
    holdout_count: int = 0


@dataclass
class BytePrediction:
    """Prediction result; byte_total counts modeled lanes only."""
    target_cycle: int
    predicted_bytes: bytes
    actual_bytes: bytes
    byte_match_count: int
    byte_total: int
    byte_accuracy: float
    positions_with_daemon: int
    geodesic_error: float
    modeled_positions: int = 0
    unknown_positions: int = 0


class ByteDaemonPredictor:
    """
    Predict CPU states by fitting a ByteDaemon to each byte position.

    Confidence is measured on a disjoint held-out suffix, not on the same
    snapshots used to infer the recurrence coefficients. Unmodeled fallback
    bytes remain placeholders and are excluded from modeled accuracy.

    Math: Each byte position i in the snapshot vector follows the sequence
        b_i(0), b_i(1), b_i(2), ...

    The ByteOrbitEstimator tries to find (c1, c2) such that
        b_i(n+2) = c1 * b_i(n+1) + c2 * b_i(n)  mod 256

    If this linear recurrence holds, the ByteDaemon can predict b_i(N)
    in O(log N) via matrix exponentiation — exact, in Z/256Z.
    """

    def __init__(self, feistel_seed: bytes = b"6502-emulation-ground"):
        self.feistel = Feistel4.from_seed(feistel_seed, chirality=CHIRAL_LEFT)
        self._daemon: Optional[TemporalDaemon] = None
        self.snapshots: List[bytes] = []
        self.position_daemons: List[BytePositionDaemon] = []
        self.estimator = ByteOrbitEstimator()
        self.contextual_predictor = None

    def fit_contextual(
        self,
        snapshots: List[bytes],
        contexts: List[Dict[str, str]],
        *,
        train_count: int = 100,
        validation_count: int = 24,
        features=None,
    ) -> Dict:
        """Fit the validation-selected per-lane context predictor."""
        from contextual_byte_predictor import ContextualByteDaemonPredictor
        self.contextual_predictor = ContextualByteDaemonPredictor.fit(
            snapshots, contexts,
            train_count=train_count,
            validation_count=validation_count,
            features=features,
        )
        return self.contextual_predictor.diagnostics()

    def predict_contextual_next(self, source_context: Dict[str, str]):
        """Predict one next state from context observed before its transition."""
        if self.contextual_predictor is None:
            raise ValueError("fit_contextual before requesting contextual predictions")
        return self.contextual_predictor.predict_next(source_context)

    def observe_contextual_transition(
        self, source_context: Dict[str, str], actual_target: bytes
    ) -> None:
        """Advance contextual persistence state after an actual target is observed."""
        if self.contextual_predictor is None:
            raise ValueError("fit_contextual before observing contextual transitions")
        self.contextual_predictor.observe_transition(source_context, actual_target)

    def _ensure_daemon(self, initial: bytes) -> TemporalDaemon:
        if self._daemon is None:
            seed = hashlib.sha256(initial).digest()
            self._daemon = TemporalDaemon.from_seed(seed, chirality=CHIRAL_LEFT)
        return self._daemon

    def ingest(self, snapshots: List[bytes], holdout_fraction: float = 0.2) -> None:
        """Fit on a prefix and score a disjoint suffix; never score in-sample fit.

        The legacy orbit estimator identifies coefficients from the first four
        values. Those values and the remaining training prefix are used only
        for fitting diagnostics. Admission confidence is the exact match rate
        on the reserved suffix, which is not used to choose coefficients.
        """
        if not snapshots:
            raise ValueError("at least one snapshot is required")
        width = len(snapshots[0])
        if width == 0 or any(len(snapshot) != width for snapshot in snapshots):
            raise ValueError("snapshots must have one shared, non-zero width")
        if not 0.0 < holdout_fraction < 1.0:
            raise ValueError("holdout_fraction must be strictly between zero and one")
        self.snapshots = snapshots
        self._ensure_daemon(snapshots[0])

        n_bytes = len(snapshots[0])
        n_snaps = len(snapshots)
        split = max(4, min(n_snaps - 1, int(n_snaps * (1.0 - holdout_fraction)))) if n_snaps >= 5 else n_snaps

        self.position_daemons = []

        for pos in range(n_bytes):
            # Collect time series for this byte position
            values = [snap[pos] if pos < len(snap) else 0 for snap in snapshots]

            # Try to fit a ByteDaemon
            daemon = None
            sig = None
            match_rate = 0.0
            training_match_rate = 0.0

            if n_snaps >= 5 and split >= 4 and split < n_snaps:
                # Use first 4 values to estimate orbit key
                key = self.estimator.estimate(values[0], values[1], values[2], values[3])
                if key is not None:
                    c1, c2 = key
                    daemon = ByteDaemon(c1=c1, c2=c2, a0=values[0], a1=values[1])
                    sig = (c1, c2)

                    # Training fit is diagnostic only; admission uses the
                    # disjoint suffix that did not participate in fitting.
                    train_correct = sum(1 for i in range(split) if daemon.eval(i) == values[i])
                    holdout_correct = sum(1 for i in range(split, n_snaps) if daemon.eval(i) == values[i])
                    training_match_rate = train_correct / split
                    match_rate = holdout_correct / (n_snaps - split)

            self.position_daemons.append(BytePositionDaemon(
                position=pos,
                daemon=daemon,
                signature=sig,
                match_rate=match_rate,
                values=values,
                training_match_rate=training_match_rate,
                training_count=split,
                holdout_count=max(0, n_snaps - split),
            ))

    def predict_bytes(self, target_index: int) -> bytes:
        """
        Predict the byte vector at a future snapshot index.

        For each position:
            - If daemon exists and match_rate > threshold: use daemon.eval(target_index)
            - Else: use the last known value (zero-order hold)
        """
        if target_index < 0:
            raise ValueError("target_index must be non-negative")
        predicted = bytearray()

        for pd in self.position_daemons:
            if pd.daemon is not None and pd.match_rate > 0.8:
                # Use daemon for high-confidence positions
                predicted.append(pd.daemon.eval(target_index) & 0xFF)
            elif pd.values:
                # Fall back to last known value
                predicted.append(pd.values[-1])
            else:
                predicted.append(0)

        return bytes(predicted)

    def predict_and_compare(
        self, actual_bytes: bytes, target_index: int
    ) -> BytePrediction:
        """
        Predict and compare against actual CPU state.
        Also compute geodesic error on S3 for the predicted vs actual state.
        """
        if target_index < 0:
            raise ValueError("target_index must be non-negative")
        if not self.position_daemons:
            raise ValueError("ingest snapshots before predicting")
        if len(actual_bytes) != len(self.position_daemons):
            raise ValueError("actual_bytes width must match the ingested snapshots")
        predicted = self.predict_bytes(target_index)

        # Score only lanes backed by a fitted law; zero-order fallback bytes are
        # placeholders, not model predictions, and must not inflate accuracy.
        modeled = [
            pd.position for pd in self.position_daemons
            if pd.daemon is not None and pd.match_rate > 0.8 and pd.position < len(actual_bytes)
        ]
        matches = sum(1 for i in modeled if predicted[i] == actual_bytes[i])
        modeled_count = len(modeled)

        # S3 geodesic error
        daemon = self._ensure_daemon(self.snapshots[0])
        t = float(target_index)
        q_pred = continuity_coordinate(predicted, t, self.feistel, daemon, CHIRAL_LEFT)
        q_actual = continuity_coordinate(actual_bytes, t, self.feistel, daemon, CHIRAL_LEFT)
        geo_err = q_pred.geodesic_distance(q_actual)

        positions_with_daemon = sum(
            1 for pd in self.position_daemons
            if pd.daemon is not None and pd.match_rate > 0.8
        )

        return BytePrediction(
            target_cycle=target_index,
            predicted_bytes=predicted,
            actual_bytes=actual_bytes,
            byte_match_count=matches,
            byte_total=modeled_count,
            byte_accuracy=matches / modeled_count if modeled_count > 0 else 0.0,
            positions_with_daemon=positions_with_daemon,
            geodesic_error=geo_err,
            modeled_positions=modeled_count,
            unknown_positions=max(0, len(self.position_daemons) - modeled_count),
        )

    def signature_profile(self) -> Dict:
        """
        Profile the orbit key distribution across byte positions.

        Positions where the daemon fits well → deterministic byte sequences.
        Positions where it doesn't → high-entropy or nonlinear byte evolution.
        """
        total = len(self.position_daemons)
        fitted = sum(1 for pd in self.position_daemons if pd.daemon is not None)
        high_match = sum(1 for pd in self.position_daemons if pd.match_rate > 0.8)
        perfect = sum(1 for pd in self.position_daemons if pd.match_rate == 1.0)

        # Signature frequency
        sig_freq: Dict[Tuple[int, int], int] = {}
        for pd in self.position_daemons:
            if pd.signature and pd.match_rate > 0.8:
                sig_freq[pd.signature] = sig_freq.get(pd.signature, 0) + 1

        return {
            "total_positions": total,
            "daemon_fitted": fitted,
            "high_match_count": high_match,
            "perfect_match_count": perfect,
            "mean_training_match_rate": (sum(pd.training_match_rate for pd in self.position_daemons) / total) if total else 0.0,
            "mean_holdout_match_rate": (sum(pd.match_rate for pd in self.position_daemons) / total) if total else 0.0,
            "holdout_snapshots": max((pd.holdout_count for pd in self.position_daemons), default=0),
            "high_match_pct": 100 * high_match / total if total > 0 else 0,
            "distinct_signatures": len(sig_freq),
            "top_signatures": sorted(sig_freq.items(), key=lambda x: -x[1])[:5],
        }

    def structural_lane_evidence(self) -> Dict:
        """Return exact finite-window lane rank and a descriptive redundancy diagnostic.

        This does not certify recurrence beyond the ingested snapshots. The
        daemon's in-sample match rates and held-out prediction scores remain
        separate evidence.
        """
        if not self.snapshots:
            raise ValueError("ingest snapshots before structural analysis")
        from structural_lane_evidence import analyze_snapshot_lanes
        return analyze_snapshot_lanes(self.snapshots)


def run_byte_daemon_experiment(
    program_name: str = "linear",
    train_instructions: int = 100,
    predict_offsets: List[int] = None,
) -> Dict:
    """Run the byte-daemon prediction experiment."""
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
        raise ValueError(f"Unknown program: {program_name}")

    cpu.load_program(program)
    initial = cpu.snapshot()

    max_predict = max(predict_offsets)
    total = train_instructions + max_predict + 1
    all_snaps = cpu.run_instructions(total)

    train = [initial] + all_snaps[:train_instructions]

    # Build predictor
    predictor = ByteDaemonPredictor()
    predictor.ingest(train)

    # Profile
    profile = predictor.signature_profile()

    # Predictions
    predictions = []
    for offset in predict_offsets:
        idx = train_instructions + offset
        if idx - 1 < len(all_snaps):
            actual = all_snaps[idx - 1]
            target_idx = len(train) - 1 + offset  # snapshot index
            result = predictor.predict_and_compare(actual, target_idx)
            predictions.append(result)

    # Print results
    print("\n" + "=" * 78)
    print("  BYTE-DAEMON PREDICTION — Z/256Z ORBIT KEY EXTRAPOLATION")
    print("=" * 78)
    print(f"\n  Program: {program_name} -- {desc}")
    print(f"  Training: {train_instructions} instructions ({len(train)} snapshots)")
    print(f"\n  Orbit Key Profile:")
    print(f"    Snapshot size:         {profile['total_positions']} bytes")
    print(f"    Daemon fitted:         {profile['daemon_fitted']}")
    print(f"    High-match (>80%):     {profile['high_match_count']} ({profile['high_match_pct']:.1f}%)")
    print(f"    Perfect match (100%):  {profile['perfect_match_count']}")
    print(f"    Distinct signatures:   {profile['distinct_signatures']}")
    if profile['top_signatures']:
        print(f"    Top signatures:")
        for sig, count in profile['top_signatures'][:3]:
            print(f"      (c1={sig[0]}, c2={sig[1]}): {count} positions")

    print(f"\n  {'Offset':>8}  {'Byte Acc':>10}  {'Match':>8}  {'Total':>6}  {'Daemons':>8}  {'S3 err':>10}")
    print(f"  {'--------':>8}  {'----------':>10}  {'--------':>8}  {'------':>6}  {'--------':>8}  {'----------':>10}")

    for pred in predictions:
        print(
            f"  {pred.target_cycle - (len(train) - 1):>8}"
            f"  {pred.byte_accuracy:>10.4f}"
            f"  {pred.byte_match_count:>8}"
            f"  {pred.byte_total:>6}"
            f"  {pred.positions_with_daemon:>8}"
            f"  {pred.geodesic_error:>10.6f}"
        )

    # Show first few bytes of prediction vs actual for the offset=1 case
    if predictions:
        p = predictions[0]
        print(f"\n  First 20 bytes (offset={p.target_cycle - (len(train) - 1)}):")
        print(f"    Predicted: {' '.join(f'{b:02X}' for b in p.predicted_bytes[:20])}")
        print(f"    Actual:    {' '.join(f'{b:02X}' for b in p.actual_bytes[:20])}")
        diff = ""
        for i in range(min(20, len(p.predicted_bytes), len(p.actual_bytes))):
            diff += " **" if p.predicted_bytes[i] != p.actual_bytes[i] else "   "
        print(f"    Diff:     {diff}")

    print("=" * 78 + "\n")
    return {"program": program_name, "profile": profile, "predictions": predictions}


if __name__ == "__main__":
    import sys
    prog = sys.argv[1] if len(sys.argv) > 1 else "linear"
    run_byte_daemon_experiment(prog)
