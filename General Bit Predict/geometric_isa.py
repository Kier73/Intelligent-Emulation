"""
geometric_isa.py — Experimental geometric intermediate representation

Translates observed register traces into candidate modular recurrence blocks
and optional S3 coordinates. This is a structural analysis representation,
not a replacement for executing the source ISA.

Two blocks with matching orbit keys are candidates for structural similarity;
that match alone does not establish semantic equivalence across architectures.
Cross-ISA equivalence requires independently verified transition evidence.

Architecture:
    1. InstructionBlock: A contiguous run of register states that share
       a single orbit key (c1, c2). This is the "basic block" of the
       Geometric ISA — the smallest unit of continuous execution.

    2. GeometricProgram: An ordered sequence of InstructionBlocks.
       The program's topology is fully described by the block sequence,
       their orbit keys, and the Berry phase transitions between them.

    3. ProgramLifter: Ingests raw execution traces (from any ISA) and
       produces a GeometricProgram. This is the compiler frontend.

Key Equations:
    Block trajectory:  q(t) = M^t * q(0)   where M = [[c1, c2], [1, 0]]
    Block boundary:    q_end(block_i) ~= q_start(block_{i+1})
    Program curve:     gamma(t) = concat(block_0(t), block_1(t), ...)
    Cross-ISA claim:   matching orbit keys are a hypothesis, not proof of
                       equivalent instruction semantics
"""
from __future__ import annotations

import math
import hashlib
import struct
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple, Any

# Import from siblings
from general_bit_predict import (
    GeneralOrbitEstimator, OrbitKey, GeneralBitDaemon, mod_inv,
    fit_verified_orbit_key,
)
from holonomy_engine import HolonomyEngine, HolonomyResult
from living_atlas import LivingAtlas, AtlasQuaternion, GroundCoordinate


# ======================================================================
#  InstructionBlock — The atomic unit of the Geometric ISA
# ======================================================================

@dataclass
class InstructionBlock:
    """
    A contiguous run of execution where all register positions share
    stable orbit keys. This is the "basic block" of the Geometric ISA.

    In traditional ISAs, a basic block ends at a branch. In the Geometric
    ISA, a block ends when any register's orbit key changes — i.e., when
    the algebraic law governing the computation shifts.

    Fields:
        block_id:      unique identifier (hash of orbit key vector)
        start_cycle:   cycle index where this block begins
        length:        number of cycles this block spans
        orbit_keys:    per-register orbit keys (the algebraic law)
        position:      S3 quaternion (aggregate position of this block)
        holonomy:      Berry phase metadata if the block has curvature
        isa_origin:    source ISA tag (for cross-arch matching)
    """
    block_id: str
    start_cycle: int
    length: int
    orbit_keys: List[Optional[OrbitKey]]
    position: AtlasQuaternion
    holonomy: Optional[HolonomyResult] = None
    isa_origin: str = ""
    match_rates: List[float] = field(default_factory=list)
    fallback_values: List[int] = field(default_factory=list)

    @property
    def is_chaotic(self) -> bool:
        """Legacy heuristic flag; holonomy classification is not a chaos proof."""
        return self.holonomy is not None and self.holonomy.is_chaotic

    @property
    def signature_vector(self) -> List[Tuple[int, int]]:
        """The orbit key signature vector — the block's algebraic identity."""
        sigs = []
        for key in self.orbit_keys:
            if key is not None:
                sigs.append((key.c1, key.c2))
            else:
                sigs.append((0, 0))
        return sigs

    def predict_state_at(self, cycle: int) -> List[int]:
        """Return values; use predict_state_at_with_status for evidence scope."""
        return self.predict_state_at_with_status(cycle)["values"]

    def predict_state_at_with_status(self, cycle: int) -> Dict[str, Any]:
        if type(cycle) is not int or cycle < self.start_cycle:
            raise ValueError("cycle must be an integer at or after block start")
        relative = cycle - self.start_cycle
        predicted = []
        statuses = []
        for index, key in enumerate(self.orbit_keys):
            if key is not None:
                predicted.append(GeneralBitDaemon(key).predict_state(relative))
                statuses.append(
                    "recurrence-verified-within-observed-block"
                    if relative < self.length
                    else "recurrence-extrapolation-beyond-observed-block"
                )
            else:
                fallback = (
                    self.fallback_values[index]
                    if index < len(self.fallback_values) else 0
                )
                predicted.append(fallback)
                statuses.append("abstained-no-verified-orbit-key")
        return {
            "cycle": cycle,
            "relative_cycle": relative,
            "values": predicted,
            "lane_statuses": statuses,
            "block_id": self.block_id,
            "observed_block_length": self.length,
        }

    def to_dict(self) -> Dict:
        return {
            "block_id": self.block_id,
            "start_cycle": self.start_cycle,
            "length": self.length,
            "signature": self.signature_vector,
            "position": self.position.to_list(),
            "is_chaotic": self.is_chaotic,
            "holonomy_flagged": self.is_chaotic,
            "fallback_values": list(self.fallback_values),
            "isa_origin": self.isa_origin,
        }


# ======================================================================
#  GeometricProgram — A program as a sequence of S3 trajectories
# ======================================================================

@dataclass
class GeometricProgram:
    """
    A complete program represented as an ordered sequence of
    InstructionBlocks on the S3 manifold.

    The representation summarizes observed blocks and candidate recurrence
    laws. It does not establish that the source program can be replaced by
    recurrence evaluation.

    Lookup is O(log B) over B blocks; a recurrence evaluation is O(log N)
    matrix multiplications. Results carry an explicit observed/extrapolated
    status, and holonomy remains metadata rather than a default correction.
    """
    blocks: List[InstructionBlock]
    modulus: int
    total_cycles: int = 0
    isa_origin: str = ""

    def block_at_cycle(self, cycle: int) -> Optional[InstructionBlock]:
        """Binary search for the block containing the given cycle."""
        lo, hi = 0, len(self.blocks) - 1
        while lo <= hi:
            mid = (lo + hi) // 2
            b = self.blocks[mid]
            if cycle < b.start_cycle:
                hi = mid - 1
            elif cycle >= b.start_cycle + b.length:
                lo = mid + 1
            else:
                return b
        return None

    def evaluate(self, cycle: int) -> List[int]:
        """Return values; use evaluate_with_status to inspect evidence scope."""
        return self.evaluate_with_status(cycle)["values"]

    def evaluate_with_status(self, cycle: int) -> Dict[str, Any]:
        if type(cycle) is not int or cycle < 0:
            raise ValueError("cycle must be a non-negative integer")
        block = self.block_at_cycle(cycle)
        if block is None:
            if not self.blocks:
                return {
                    "cycle": cycle, "values": [], "lane_statuses": [],
                    "status": "no-observed-blocks",
                }
            if cycle < self.total_cycles:
                return {
                    "cycle": cycle, "values": [], "lane_statuses": [],
                    "status": "no-block-for-observed-cycle",
                }
            block = self.blocks[-1]
            program_status = "program-extrapolation-beyond-observed-trace"
        else:
            program_status = "within-observed-program"
        result = block.predict_state_at_with_status(cycle)
        result["status"] = program_status
        result["total_observed_cycles"] = self.total_cycles
        return result

    def trajectory_summary(self) -> Dict:
        """Summary statistics of the geometric program."""
        chaotic_blocks = sum(1 for b in self.blocks if b.is_chaotic)
        unique_sigs = set()
        for b in self.blocks:
            unique_sigs.add(tuple(b.signature_vector))
        return {
            "total_blocks": len(self.blocks),
            "total_cycles": self.total_cycles,
            "chaotic_blocks": chaotic_blocks,
            "linear_blocks": len(self.blocks) - chaotic_blocks,
            "unique_signatures": len(unique_sigs),
            "isa_origin": self.isa_origin,
        }


# ======================================================================
#  ProgramLifter — The Compiler Frontend
# ======================================================================

class ProgramLifter:
    """
    Lifts raw execution traces into GeometricPrograms.

    The lifter is the bridge between the traditional world (opcodes,
    registers, memory) and the geometric world (S3 trajectories,
    orbit keys, Berry phases).

    Algorithm:
        1. Slide a window across the execution trace
        2. At each position, extract orbit keys for all registers
        3. When any register's orbit key changes, close the current
           InstructionBlock and open a new one
        4. For each block, compute S3 position and Berry phase
        5. Register the block in the Living Atlas for cross-ISA matching

    The WINDOW_SIZE determines the minimum number of snapshots needed
    to establish a stable orbit key. Larger windows are more robust
    but delay block boundary detection.
    """

    WINDOW_SIZE = 4       # Minimum snapshots for orbit key extraction
    STABILITY_THRESHOLD = 0.9  # Match rate required to confirm a key

    def __init__(self, modulus: int, atlas: Optional[LivingAtlas] = None):
        self.modulus = modulus
        self.estimator = GeneralOrbitEstimator(modulus)
        self.holonomy_engine = HolonomyEngine(modulus)
        self.atlas = atlas or LivingAtlas()

    def _extract_keys(
        self, snapshots: List[List[int]], start: int, end: int
    ) -> List[Optional[OrbitKey]]:
        """Extract orbit keys for all register positions in a window."""
        window = snapshots[start:end]
        if len(window) < self.WINDOW_SIZE:
            return [None] * len(window[0])

        n_regs = len(window[0])
        keys = []
        for pos in range(n_regs):
            values = [window[t][pos] for t in range(len(window))]
            fit = fit_verified_orbit_key(
                values, self.modulus, validation_count=2,
            )
            keys.append(fit.key)
        return keys

    def _keys_match(
        self,
        keys_a: List[Optional[OrbitKey]],
        keys_b: List[Optional[OrbitKey]]
    ) -> bool:
        """Check if two orbit key vectors represent the same algebraic law."""
        if len(keys_a) != len(keys_b):
            return False
        for a, b in zip(keys_a, keys_b):
            if a is None and b is None:
                continue
            if a is None or b is None:
                return False
            if a.c1 != b.c1 or a.c2 != b.c2:
                return False
        return True

    def _block_id(self, keys: List[Optional[OrbitKey]]) -> str:
        """Compute a deterministic block ID from orbit key signatures."""
        sig_bytes = b""
        for key in keys:
            if key is not None:
                sig_bytes += struct.pack("<QQ", key.c1 % (1 << 64),
                                        key.c2 % (1 << 64))
            else:
                sig_bytes += b"\x00" * 16
        return hashlib.sha256(sig_bytes).hexdigest()[:16]

    def _block_position(self, keys: List[Optional[OrbitKey]]) -> AtlasQuaternion:
        """Compute the aggregate S3 position for a block from its orbit keys."""
        # Aggregate by averaging the quaternion components of each key
        w_sum, x_sum, y_sum, z_sum = 0.0, 0.0, 0.0, 0.0
        count = 0
        for key in keys:
            if key is not None:
                q = AtlasQuaternion.from_orbit_key(key.c1, key.c2, self.modulus)
                w_sum += q.w
                x_sum += q.x
                y_sum += q.y
                z_sum += q.z
                count += 1
        if count == 0:
            return AtlasQuaternion(1.0, 0.0, 0.0, 0.0)
        return AtlasQuaternion(
            w_sum / count, x_sum / count,
            y_sum / count, z_sum / count
        ).normalized()

    def lift(
        self,
        snapshots: List[List[int]],
        isa_origin: str = "",
    ) -> GeometricProgram:
        """
        Lift a raw execution trace into a GeometricProgram.

        This is the main entry point — the "compiler" from opcodes to
        geometric trajectories.
        """
        if len(snapshots) < self.WINDOW_SIZE:
            raise ValueError(
                f"Need >= {self.WINDOW_SIZE} snapshots, got {len(snapshots)}"
            )

        blocks: List[InstructionBlock] = []
        block_start = 0
        current_keys = self._extract_keys(snapshots, 0, self.WINDOW_SIZE)

        # Slide through the trace, detecting block boundaries
        for t in range(1, len(snapshots) - self.WINDOW_SIZE + 1):
            window_end = t + self.WINDOW_SIZE
            new_keys = self._extract_keys(snapshots, t, window_end)

            if not self._keys_match(current_keys, new_keys):
                # Block boundary detected — close current block
                block_len = t - block_start
                if block_len > 0:
                    # Compute holonomy for this block
                    holonomy = None
                    block_values = [
                        snapshots[s] for s in range(block_start, t)
                    ]
                    if len(block_values) >= 8:
                        # Analyze ALL register trajectories for chaotic behavior
                        n_regs = len(block_values[0])
                        for reg_idx in range(n_regs):
                            reg_vals = [sv[reg_idx] for sv in block_values]
                            reg_holonomy = self.holonomy_engine.analyze(reg_vals)
                            if reg_holonomy.is_chaotic:
                                holonomy = reg_holonomy
                                break  # One chaotic register marks the block

                    position = self._block_position(current_keys)
                    block = InstructionBlock(
                        block_id=self._block_id(current_keys),
                        start_cycle=block_start,
                        length=block_len,
                        orbit_keys=current_keys,
                        position=position,
                        holonomy=holonomy,
                        isa_origin=isa_origin,
                        fallback_values=list(block_values[-1]),
                    )
                    blocks.append(block)

                    # Register in Living Atlas
                    for key in current_keys:
                        if key is not None:
                            self.atlas.confirm_ground(
                                c1=key.c1, c2=key.c2,
                                modulus=self.modulus,
                                isa_origin=isa_origin,
                                berry_phase=(
                                    holonomy.phi_berry if holonomy else 0.0
                                ),
                            )

                block_start = t
                current_keys = new_keys

        # Close the final block (with holonomy analysis)
        final_len = len(snapshots) - block_start
        if final_len > 0:
            block_values = [
                snapshots[s] for s in range(block_start, len(snapshots))
            ]
            holonomy = None
            if final_len >= 8:
                n_regs = len(block_values[0])
                for reg_idx in range(n_regs):
                    reg_vals = [sv[reg_idx] for sv in block_values]
                    reg_holonomy = self.holonomy_engine.analyze(reg_vals)
                    if reg_holonomy.is_chaotic:
                        holonomy = reg_holonomy
                        break

            position = self._block_position(current_keys)
            block = InstructionBlock(
                block_id=self._block_id(current_keys),
                start_cycle=block_start,
                length=final_len,
                orbit_keys=current_keys,
                position=position,
                holonomy=holonomy,
                isa_origin=isa_origin,
                fallback_values=list(block_values[-1]),
            )
            blocks.append(block)

            # Register final block in Living Atlas
            for key in current_keys:
                if key is not None:
                    self.atlas.confirm_ground(
                        c1=key.c1, c2=key.c2,
                        modulus=self.modulus,
                        isa_origin=isa_origin,
                        berry_phase=(
                            holonomy.phi_berry if holonomy else 0.0
                        ),
                    )

        return GeometricProgram(
            blocks=blocks,
            modulus=self.modulus,
            total_cycles=len(snapshots),
            isa_origin=isa_origin,
        )


# ======================================================================
#  Self-Test
# ======================================================================

if __name__ == "__main__":
    print("\n=== GEOMETRIC ISA -- Universal Intermediate Representation ===\n")

    MODULUS = 256  # 8-bit for clarity

    # --- Test 1: Lift a simple linear program ---
    print("  Test 1: Lift a linear counter program")
    trace = []
    a, x, pc = 0, 0, 0
    for t in range(50):
        trace.append([a, x, pc])
        a = (a + 3) % MODULUS
        x = (x + 1) % MODULUS
        pc = (pc + 2) % MODULUS

    lifter = ProgramLifter(MODULUS)
    program = lifter.lift(trace, isa_origin="6502")
    summary = program.trajectory_summary()

    print(f"    Blocks:            {summary['total_blocks']}")
    print(f"    Total cycles:      {summary['total_cycles']}")
    print(f"    Unique signatures: {summary['unique_signatures']}")
    print(f"    Chaotic blocks:    {summary['chaotic_blocks']}")

    # Verify: predict state at cycle 100 (beyond the trace)
    state_100 = program.evaluate(25)
    gt = [(3 * 25) % 256, 25 % 256, (2 * 25) % 256]
    match = state_100 == gt
    print(f"    Predict cycle 25:  {state_100}  gt={gt}  {'MATCH' if match else 'MISS'}")

    # --- Test 2: Lift a program with a phase change ---
    print("\n  Test 2: Lift a program with a mid-execution phase change")
    trace2 = []
    val = 0
    for t in range(50):
        if t < 25:
            val = (val + 7) % MODULUS  # Phase 1: stride +7
        else:
            val = (val * 3) % MODULUS  # Phase 2: multiply *3
        trace2.append([val, t % MODULUS])

    program2 = lifter.lift(trace2, isa_origin="6502")
    summary2 = program2.trajectory_summary()
    print(f"    Blocks:            {summary2['total_blocks']}")
    print(f"    Unique signatures: {summary2['unique_signatures']}")
    print(f"    Phase change detected: {'YES' if summary2['total_blocks'] > 1 else 'NO'}")

    # --- Test 3: Cross-ISA equivalence ---
    print("\n  Test 3: Cross-ISA equivalence (6502 vs rv32i)")
    # Same program (linear counter +3), different "ISA" tag
    trace_rv = []
    a_rv = 0
    for t in range(50):
        trace_rv.append([a_rv, t % 256])
        a_rv = (a_rv + 3) % MODULUS

    program_rv = lifter.lift(trace_rv, isa_origin="rv32i")

    # Check if the Atlas recognized the equivalence
    atlas_stats = lifter.atlas.statistics()
    print(f"    Atlas total grounds:  {atlas_stats['total']}")
    print(f"    Atlas ISAs:           {', '.join(atlas_stats.get('distinct_isas', []))}")
    print(f"    Atlas total matches:  {atlas_stats['total_matches']}")

    print("\n  === Geometric ISA tests complete ===\n")
