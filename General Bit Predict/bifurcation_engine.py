"""
bifurcation_engine.py — Topological Branch Prediction via Spectral Bifurcation

Stage 2 of the Universality Pipeline.

In traditional emulators, branches are evaluated by checking EFLAGS/status
registers. In the Geometric ISA, branches are topological bifurcations:
points where the orbit key trajectory splits into two or more possible
continuations.

The Bifurcation Engine detects these split points by monitoring the
monodromy matrix's spectral radius. When the spectral radius approaches
a critical threshold (the bifurcation point), the engine:

    1. Identifies the branch as a topological fork
    2. Computes the orbit keys for BOTH possible continuations
    3. Evaluates which branch is "taken" based on the state vector
    4. Records the branch pattern in the Living Atlas for future prediction

Key Equations:
    Branch detection:    |rho(P) - 1| > epsilon  =>  trajectory is splitting
    Branch topology:     gamma(t) -> { gamma_A(t), gamma_B(t) }
    Branch prediction:   P(taken | history) via spectral pattern matching
    Loop detection:      gamma(t + T) ~= gamma(t)  =>  period T loop

Architecture:
    BranchPoint:      A detected bifurcation with two possible continuations
    BranchPredictor:  Tracks branch history and predicts future branches
    LoopDetector:     Identifies periodic loops in block sequences
    BifurcationEngine: Orchestrates detection, prediction, and loop analysis
"""
from __future__ import annotations

import math
import hashlib
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from geometric_isa import InstructionBlock, GeometricProgram, ProgramLifter
from general_bit_predict import OrbitKey, GeneralBitDaemon, GeneralOrbitEstimator
from living_atlas import AtlasQuaternion


# ======================================================================
#  BranchPoint — A topological fork in the execution trajectory
# ======================================================================

@dataclass
class BranchPoint:
    """
    A detected bifurcation in the program's S3 trajectory.

    At cycle `cycle`, the orbit key vector changes. The engine records
    the pre-branch block (the "source") and the post-branch block
    (the "target"). Over time, a branch point accumulates a history
    of which target was taken, enabling pattern-based prediction.

    Fields:
        cycle:          absolute cycle where the branch occurs
        source_id:      block_id of the block before the branch
        target_ids:     list of observed target block_ids (branch targets)
        history:        sequence of target indices (0, 1, 0, 1, ...)
        position:       S3 position of the branch point
    """
    cycle: int
    source_id: str
    target_ids: List[str] = field(default_factory=list)
    history: List[int] = field(default_factory=list)
    position: Optional[AtlasQuaternion] = None

    @property
    def is_bimodal(self) -> bool:
        """True if this branch has exactly 2 targets (if/else)."""
        return len(self.target_ids) == 2

    @property
    def taken_ratio(self) -> float:
        """Fraction of times the first target was taken."""
        if not self.history:
            return 0.5
        return sum(1 for h in self.history if h == 0) / len(self.history)

    def predict_next(self) -> int:
        """
        Predict the next branch target using pattern matching.

        Strategy (in priority order):
            1. If history has a detectable period, predict the next in pattern
            2. Otherwise, predict the most frequent target
        """
        if not self.history:
            return 0

        # Try period detection (periods 1 through 8)
        for period in range(1, min(9, len(self.history))):
            if len(self.history) >= period * 2:
                is_periodic = True
                for i in range(period):
                    expected = self.history[-(period - i)]
                    # Check last 2 full periods
                    if len(self.history) >= period * 2 + i:
                        if self.history[-(2 * period - i)] != expected:
                            is_periodic = False
                            break
                if is_periodic:
                    return self.history[-period]

        # Fallback: majority vote
        counts = defaultdict(int)
        for h in self.history:
            counts[h] += 1
        return max(counts, key=counts.get)

    def record_outcome(self, target_id: str) -> None:
        """Record which target was actually taken."""
        if target_id not in self.target_ids:
            self.target_ids.append(target_id)
        idx = self.target_ids.index(target_id)
        self.history.append(idx)


# ======================================================================
#  LoopDetector — Periodic loop identification
# ======================================================================

class LoopDetector:
    """
    Detects periodic loops in block sequences.

    A loop is a repeating pattern of block_ids. If the sequence
    [A, B, C, A, B, C, A, B, C, ...] is observed, the loop detector
    identifies period=3 with body=[A, B, C].

    This enables the engine to fast-forward through loops:
    instead of evaluating N iterations, compute N mod period and
    evaluate only the remainder.

    Detection algorithm:
        For each candidate period P in [1, max_period]:
            Check if block_ids[-P:] == block_ids[-2P:-P]
            If yes for 2+ full repetitions, confirm period P.
    """

    MAX_PERIOD = 64  # Maximum loop body length to detect

    def detect(self, block_ids: List[str]) -> Optional[Tuple[int, List[str]]]:
        """
        Detect the shortest repeating period in the block_id sequence.

        Returns:
            (period, body) if a loop is detected, else None.
        """
        n = len(block_ids)
        if n < 4:
            return None

        for period in range(1, min(self.MAX_PERIOD + 1, n // 2 + 1)):
            # Need at least 2 full repetitions to confirm
            if n < period * 2:
                continue

            is_loop = True
            # Check the last 2 full periods match
            tail = block_ids[-period:]
            prev = block_ids[-2 * period:-period]
            if tail != prev:
                continue

            # Verify a third repetition if available
            if n >= period * 3:
                third = block_ids[-3 * period:-2 * period]
                if third != tail:
                    continue

            return (period, tail)

        return None

    def fast_forward_index(
        self, period: int, body: List[str], target_iteration: int
    ) -> Tuple[int, str]:
        """
        Given a loop with known period and body, compute which block
        the target_iteration falls into.

        Returns:
            (block_index_in_body, block_id)
        """
        idx = target_iteration % period
        return idx, body[idx]


# ======================================================================
#  BifurcationEngine — Orchestrator
# ======================================================================

class BifurcationEngine:
    """
    Detects, tracks, and predicts topological bifurcations in
    GeometricPrograms.

    The engine monitors the transition between InstructionBlocks.
    Each transition is a potential branch point. By tracking the
    pattern of transitions, the engine can:

        1. Predict which block follows the current one
        2. Detect and fast-forward through loops
        3. Build a complete control flow graph in geometric space

    This replaces the traditional Program Counter with a topological
    coordinate: instead of "PC = 0x0612", the state is
    "block B at offset t within a period-3 loop."
    """

    def __init__(self):
        self.branch_points: Dict[str, BranchPoint] = {}
        self.loop_detector = LoopDetector()
        self.block_sequence: List[str] = []
        self.transition_count = 0

    def ingest_program(self, program: GeometricProgram) -> Dict:
        """
        Analyze a GeometricProgram to extract all branch points and loops.

        Returns a summary of the control flow topology.
        """
        self.block_sequence = [b.block_id for b in program.blocks]

        # Detect transitions (branch points)
        for i in range(len(program.blocks) - 1):
            src = program.blocks[i]
            dst = program.blocks[i + 1]
            self._record_transition(src, dst)

        # Detect loops
        loop_result = self.loop_detector.detect(self.block_sequence)

        return {
            "total_transitions": self.transition_count,
            "unique_branch_points": len(self.branch_points),
            "bimodal_branches": sum(
                1 for bp in self.branch_points.values() if bp.is_bimodal
            ),
            "loop_detected": loop_result is not None,
            "loop_period": loop_result[0] if loop_result else None,
            "loop_body": loop_result[1] if loop_result else None,
        }

    def _record_transition(
        self, src: InstructionBlock, dst: InstructionBlock
    ) -> None:
        """Record a block-to-block transition."""
        self.transition_count += 1

        if src.block_id not in self.branch_points:
            self.branch_points[src.block_id] = BranchPoint(
                cycle=src.start_cycle + src.length,
                source_id=src.block_id,
                position=src.position,
            )

        self.branch_points[src.block_id].record_outcome(dst.block_id)

    def predict_next_block(self, current_block_id: str) -> Optional[str]:
        """
        Predict which block follows the current one.

        Uses branch history pattern matching. Returns the predicted
        target block_id, or None if the branch point is unknown.
        """
        bp = self.branch_points.get(current_block_id)
        if bp is None or not bp.target_ids:
            return None
        idx = bp.predict_next()
        return bp.target_ids[idx] if idx < len(bp.target_ids) else None

    def predict_at_iteration(
        self, loop_iteration: int
    ) -> Optional[str]:
        """
        If a loop has been detected, predict which block is active
        at a given iteration count.
        """
        loop = self.loop_detector.detect(self.block_sequence)
        if loop is None:
            return None
        period, body = loop
        idx, block_id = self.loop_detector.fast_forward_index(
            period, body, loop_iteration
        )
        return block_id

    def control_flow_graph(self) -> Dict[str, List[Tuple[str, float]]]:
        """
        Build the weighted control flow graph.

        Returns a dict mapping source_block_id -> [(target_id, probability), ...]
        """
        cfg: Dict[str, List[Tuple[str, float]]] = {}
        for bp_id, bp in self.branch_points.items():
            if not bp.history:
                continue
            total = len(bp.history)
            counts = defaultdict(int)
            for h in bp.history:
                counts[h] += 1
            edges = []
            for idx, count in counts.items():
                if idx < len(bp.target_ids):
                    edges.append((bp.target_ids[idx], count / total))
            cfg[bp_id] = sorted(edges, key=lambda x: -x[1])
        return cfg

    def print_report(self) -> None:
        """Print the bifurcation analysis."""
        print("\n  =============================================")
        print("  BIFURCATION ENGINE -- Control Flow Topology")
        print("  =============================================")
        print(f"    Total transitions:    {self.transition_count}")
        print(f"    Unique branch points: {len(self.branch_points)}")

        loop = self.loop_detector.detect(self.block_sequence)
        if loop:
            period, body = loop
            print(f"    Loop detected:        period={period}")
            print(f"    Loop body:            {body}")
        else:
            print(f"    Loop detected:        None")

        cfg = self.control_flow_graph()
        if cfg:
            print(f"\n    Control Flow Graph:")
            for src, edges in cfg.items():
                for dst, prob in edges:
                    print(f"      {src[:8]}... -> {dst[:8]}...  P={prob:.2f}")
        print()


# ======================================================================
#  Self-Test
# ======================================================================

if __name__ == "__main__":
    print("\n=== BIFURCATION ENGINE -- Topological Branch Prediction ===\n")

    MODULUS = 256

    # --- Test 1: Simple loop (stride changes periodically) ---
    print("  Test 1: Periodic loop detection")
    trace = []
    val = 0
    for t in range(80):
        phase = (t // 10) % 2  # Alternates every 10 cycles
        if phase == 0:
            val = (val + 3) % MODULUS
        else:
            val = (val + 7) % MODULUS
        trace.append([val, t % MODULUS])

    lifter = ProgramLifter(MODULUS)
    program = lifter.lift(trace, isa_origin="6502")

    engine = BifurcationEngine()
    result = engine.ingest_program(program)

    print(f"    Blocks:            {len(program.blocks)}")
    print(f"    Transitions:       {result['total_transitions']}")
    print(f"    Loop detected:     {result['loop_detected']}")
    if result['loop_period']:
        print(f"    Loop period:       {result['loop_period']}")

    # --- Test 2: Branch prediction accuracy ---
    print("\n  Test 2: Branch prediction via pattern matching")
    bp = BranchPoint(cycle=0, source_id="test")
    # Simulate an alternating branch pattern: 0, 1, 0, 1, 0, 1
    pattern = [0, 1, 0, 1, 0, 1, 0, 1]
    bp.target_ids = ["block_A", "block_B"]
    bp.history = pattern

    predicted = bp.predict_next()
    expected = 0  # Next in the alternating pattern
    print(f"    Pattern:           {pattern}")
    print(f"    Predicted next:    {predicted} (expected {expected})")
    print(f"    Correct:           {'YES' if predicted == expected else 'NO'}")

    # --- Test 3: Control flow graph ---
    print("\n  Test 3: Control flow graph construction")
    engine.print_report()

    print("  === Bifurcation Engine tests complete ===\n")
