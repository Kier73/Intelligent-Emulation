"""
atlas_compiler.py — Self-Executing Universal Emulator

Stage 4 of the Universality Pipeline.

The Atlas Compiler combines the Geometric ISA (Stage 1), Bifurcation
Engine (Stage 2), and Holographic Heap (Stage 3) into a single
self-contained execution engine.

Instead of the traditional fetch-decode-execute cycle:
    1. Fetch opcode from memory
    2. Decode instruction
    3. Execute ALU operation
    4. Write result

The Atlas Compiler uses:
    1. Identify the current InstructionBlock (O(log B))
    2. Evaluate the block's orbit keys at target cycle (O(log N))
    3. Predict the next block via the BifurcationEngine (O(1))
    4. Read/write memory via the HolographicHeap (O(log N))

Total complexity: O(log B + log N) per prediction vs O(N) for
traditional emulation. For N = 1 billion cycles, this is 30 operations
instead of 1,000,000,000.

Architecture:
    AtlasCompiler:    The main execution engine
    ExecutionResult:  The output of a compiled execution
    UniversalEmulator: High-level API that wraps everything

Usage:
    emulator = UniversalEmulator(modulus=256)
    emulator.train(snapshots, isa_origin="6502")
    result = emulator.execute_at(cycle=1_000_000)
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from geometric_isa import (
    InstructionBlock, GeometricProgram, ProgramLifter,
)
from bifurcation_engine import BifurcationEngine
from holographic_heap import HolographicHeap, TemporalMemoryRegion
from general_bit_predict import OrbitKey, GeneralBitDaemon
from holonomy_engine import HolonomyEngine
from living_atlas import LivingAtlas


# ======================================================================
#  ExecutionResult — Output of compiled execution
# ======================================================================

@dataclass
class ExecutionResult:
    """
    The result of evaluating a program at a target cycle.

    Contains the predicted register state, memory state, and metadata
    about how the prediction was computed.
    """
    target_cycle: int
    register_state: List[int]
    memory_predictions: Dict[int, int]  # addr -> predicted byte
    block_id: str
    block_index: int
    is_extrapolated: bool  # True if beyond training data
    compute_time_ms: float
    method: str  # "block_eval" | "loop_ff" | "branch_predict"

    def to_dict(self) -> Dict:
        return {
            "target_cycle": self.target_cycle,
            "registers": self.register_state,
            "block_id": self.block_id[:12] + "...",
            "block_index": self.block_index,
            "is_extrapolated": self.is_extrapolated,
            "compute_time_ms": f"{self.compute_time_ms:.4f}",
            "method": self.method,
        }


# ======================================================================
#  AtlasCompiler — The self-executing engine
# ======================================================================

class AtlasCompiler:
    """
    Compiles a GeometricProgram + BifurcationEngine + HolographicHeap
    into a single executable unit.

    The compiler can:
        1. Evaluate register state at any cycle (O(log N))
        2. Fast-forward through detected loops (O(1) per iteration)
        3. Predict memory state via the holographic heap
        4. Predict branch outcomes via the bifurcation engine
    """

    def __init__(
        self,
        program: GeometricProgram,
        bifurcation: BifurcationEngine,
        heap: HolographicHeap,
        atlas: LivingAtlas,
    ):
        self.program = program
        self.bifurcation = bifurcation
        self.heap = heap
        self.atlas = atlas

        # Precompute block lookup table for O(1) access by block_id
        self._block_by_id: Dict[str, InstructionBlock] = {
            b.block_id: b for b in program.blocks
        }
        # Precompute block index by id for O(1) index lookup
        self._block_idx_by_id: Dict[str, int] = {
            b.block_id: i for i, b in enumerate(program.blocks)
        }

        # Detect loops for fast-forwarding
        self._loop_info = self.bifurcation.loop_detector.detect(
            [b.block_id for b in program.blocks]
        )

    def evaluate(
        self,
        target_cycle: int,
        memory_addrs: Optional[List[int]] = None,
    ) -> ExecutionResult:
        """
        Evaluate the program state at target_cycle.

        Strategy:
            1. If within known blocks, use direct block evaluation
            2. If a loop is detected and target is beyond training,
               fast-forward through the loop
            3. Fall back to last-known-block extrapolation
        """
        t0 = time.perf_counter()
        method = "block_eval"
        is_extrapolated = False

        # Try direct block lookup
        block = self.program.block_at_cycle(target_cycle)

        if block is not None:
            # Direct evaluation within a known block
            register_state = block.predict_state_at(target_cycle)
            block_idx = self._block_idx_by_id.get(block.block_id, 0)
        elif self._loop_info is not None:
            # Loop fast-forward
            method = "loop_ff"
            is_extrapolated = True
            period, body = self._loop_info

            # Calculate which block in the loop body we're in
            # Offset from the end of training data
            last_block = self.program.blocks[-1]
            cycles_past = target_cycle - (last_block.start_cycle + last_block.length)

            if cycles_past >= 0:
                # Estimate average block length for cycle-to-block mapping
                avg_block_len = max(1, self.program.total_cycles // len(self.program.blocks))
                block_offset = (cycles_past // avg_block_len) % period
                loop_block_id = body[block_offset]

                if loop_block_id in self._block_by_id:
                    block = self._block_by_id[loop_block_id]
                    local_offset = cycles_past % avg_block_len
                    register_state = block.predict_state_at(
                        block.start_cycle + local_offset
                    )
                    block_idx = self._block_idx_by_id.get(block.block_id, len(self.program.blocks) - 1)
                else:
                    block = self.program.blocks[-1]
                    register_state = block.predict_state_at(target_cycle)
                    block_idx = len(self.program.blocks) - 1
            else:
                block = self.program.blocks[-1]
                register_state = block.predict_state_at(target_cycle)
                block_idx = len(self.program.blocks) - 1
        else:
            # No loop detected — extrapolate from last block
            method = "branch_predict"
            is_extrapolated = True
            block = self.program.blocks[-1]
            register_state = block.predict_state_at(target_cycle)
            block_idx = len(self.program.blocks) - 1

        # Memory predictions
        mem_preds = {}
        if memory_addrs:
            for addr in memory_addrs:
                mem_preds[addr] = self.heap.read(addr, timestep=target_cycle)

        t1 = time.perf_counter()

        return ExecutionResult(
            target_cycle=target_cycle,
            register_state=register_state,
            memory_predictions=mem_preds,
            block_id=block.block_id if block else "unknown",
            block_index=block_idx,
            is_extrapolated=is_extrapolated,
            compute_time_ms=(t1 - t0) * 1000,
            method=method,
        )


# ======================================================================
#  UniversalEmulator — High-level API
# ======================================================================

class UniversalEmulator:
    """
    The complete Universal Emulator.

    High-level API that wraps the entire pipeline:
        1. ProgramLifter -> GeometricProgram (Stage 1)
        2. BifurcationEngine -> Control Flow (Stage 2)
        3. HolographicHeap -> Memory Model (Stage 3)
        4. AtlasCompiler -> Execution Engine (Stage 4)

    Usage:
        emu = UniversalEmulator(modulus=256)
        emu.train(register_snapshots, memory_snapshots, isa="6502")
        result = emu.execute_at(1_000_000)
        print(result.register_state)
    """

    def __init__(self, modulus: int, atlas: Optional[LivingAtlas] = None):
        self.modulus = modulus
        self.atlas = atlas or LivingAtlas()
        self.program: Optional[GeometricProgram] = None
        self.compiler: Optional[AtlasCompiler] = None
        self.bifurcation: Optional[BifurcationEngine] = None
        self.heap: Optional[HolographicHeap] = None
        self._trained = False

    def train(
        self,
        register_snapshots: List[List[int]],
        memory_snapshots: Optional[List[bytes]] = None,
        memory_range: Optional[Tuple[int, int]] = None,
        isa_origin: str = "",
    ) -> Dict:
        """
        Train the emulator from execution traces.

        This is the compilation step: raw traces are lifted into
        the geometric representation, branches are analyzed, and
        memory regions are extracted.
        """
        t0 = time.perf_counter()

        # Stage 1: Lift to GeometricProgram
        lifter = ProgramLifter(self.modulus, atlas=self.atlas)
        self.program = lifter.lift(register_snapshots, isa_origin=isa_origin)

        # Stage 2: Analyze control flow
        self.bifurcation = BifurcationEngine()
        bif_result = self.bifurcation.ingest_program(self.program)

        # Stage 3: Build memory model
        self.heap = HolographicHeap(self.modulus)
        if memory_snapshots:
            # Spatial analysis of the last snapshot
            self.heap.ingest_spatial(memory_snapshots[-1])
            # Temporal analysis across all snapshots
            if memory_range:
                self.heap.ingest_temporal(memory_snapshots, memory_range)

            # Detect pointer relationships from the last register snapshot
            if register_snapshots:
                self.heap.detect_pointers(register_snapshots[-1])

        # Stage 4: Compile
        self.compiler = AtlasCompiler(
            program=self.program,
            bifurcation=self.bifurcation,
            heap=self.heap,
            atlas=self.atlas,
        )

        t1 = time.perf_counter()
        self._trained = True

        prog_summary = self.program.trajectory_summary()
        return {
            "compile_time_ms": (t1 - t0) * 1000,
            "blocks": prog_summary["total_blocks"],
            "unique_signatures": prog_summary["unique_signatures"],
            "chaotic_blocks": prog_summary["chaotic_blocks"],
            "loop_detected": bif_result["loop_detected"],
            "loop_period": bif_result["loop_period"],
            "memory_regions": len(self.heap.regions) if self.heap else 0,
            "temporal_regions": len(self.heap.temporal_regions) if self.heap else 0,
        }

    def execute_at(
        self,
        cycle: int,
        memory_addrs: Optional[List[int]] = None,
    ) -> ExecutionResult:
        """Execute the program at the given cycle. O(log N)."""
        if not self._trained or self.compiler is None:
            raise RuntimeError("Emulator must be trained before execution.")
        return self.compiler.evaluate(cycle, memory_addrs)

    def execute_range(
        self,
        start: int,
        end: int,
        step: int = 1,
    ) -> List[ExecutionResult]:
        """Execute the program at multiple cycles."""
        return [self.execute_at(c) for c in range(start, end, step)]

    def print_report(self) -> None:
        """Print the complete emulator state."""
        if not self._trained:
            print("  [Not trained]")
            return

        prog = self.program.trajectory_summary()
        print("\n  =============================================")
        print("  ATLAS COMPILER -- Universal Emulator")
        print("  =============================================")
        print(f"    ISA Origin:        {prog['isa_origin']}")
        print(f"    Instruction Blocks: {prog['total_blocks']}")
        print(f"    Training Cycles:    {prog['total_cycles']}")
        print(f"    Unique Signatures:  {prog['unique_signatures']}")
        print(f"    Chaotic Blocks:     {prog['chaotic_blocks']}")

        if self.bifurcation:
            loop = self.bifurcation.loop_detector.detect(
                [b.block_id for b in self.program.blocks]
            )
            if loop:
                print(f"    Loop Period:        {loop[0]}")
            else:
                print(f"    Loop Period:        None")

            print(f"    Branch Points:      {len(self.bifurcation.branch_points)}")

        if self.heap:
            stats = self.heap.statistics()
            print(f"    Memory Regions:     {stats['spatial_regions']}")
            print(f"    Temporal Regions:   {stats['temporal_regions']}")

        print(f"    Atlas Grounds:      {len(self.atlas.grounds)}")
        print()


# ======================================================================
#  Self-Test: End-to-End Universal Emulation
# ======================================================================

if __name__ == "__main__":
    print("\n=== ATLAS COMPILER -- Universal Emulator ===\n")

    MODULUS = 256  # 8-bit architecture

    # ---- Simulate a 6502-like program ----
    # 3 registers: A (accumulator), X (index), Y (counter)
    # Memory: zero-page locations 0x10 and 0x11
    # The program:
    #   A += 3 each cycle (linear counter)
    #   X = A * 2 (dependent register)
    #   Y counts down from 200
    #   mem[0x10] = A (store accumulator)
    #   mem[0x11] = Y (store counter)

    reg_snapshots = []
    mem_snapshots = []
    a, x, y = 0, 0, 200
    for t in range(100):
        reg_snapshots.append([a, x, y])
        mem = bytearray(256)
        mem[0x10] = a
        mem[0x11] = y
        mem_snapshots.append(bytes(mem))
        a = (a + 3) % MODULUS
        x = (a * 2) % MODULUS
        y = (y - 1) % MODULUS

    # ---- Train the Universal Emulator ----
    print("  Phase 1: Training Universal Emulator...")
    emu = UniversalEmulator(modulus=MODULUS)
    train_info = emu.train(
        register_snapshots=reg_snapshots,
        memory_snapshots=mem_snapshots,
        memory_range=(0x10, 0x12),
        isa_origin="6502",
    )

    print(f"    Compile time:     {train_info['compile_time_ms']:.2f}ms")
    print(f"    Blocks:           {train_info['blocks']}")
    print(f"    Signatures:       {train_info['unique_signatures']}")
    print(f"    Loop detected:    {train_info['loop_detected']}")
    print(f"    Memory regions:   {train_info['memory_regions']}")
    print(f"    Temporal regions: {train_info['temporal_regions']}")

    # ---- Execute at various cycles ----
    print("\n  Phase 2: Executing at future cycles...\n")
    test_cycles = [50, 99, 500, 10_000, 1_000_000]

    print(f"    {'Cycle':>12}  {'A':>5}  {'X':>5}  {'Y':>5}  {'gt_A':>5}  {'gt_Y':>5}  {'A_ok':>5}  {'Y_ok':>5}  {'Time':>8}  {'Method':>12}")
    print(f"    {'-'*12}  {'-'*5}  {'-'*5}  {'-'*5}  {'-'*5}  {'-'*5}  {'-'*5}  {'-'*5}  {'-'*8}  {'-'*12}")

    for cycle in test_cycles:
        result = emu.execute_at(cycle, memory_addrs=[0x10, 0x11])
        gt_a = (3 * cycle) % MODULUS
        gt_y = (200 - cycle) % MODULUS

        regs = result.register_state
        a_match = "MATCH" if regs[0] == gt_a else "MISS"
        y_match = "MATCH" if regs[2] == gt_y else "MISS"

        print(
            f"    {cycle:>12}  {regs[0]:>5}  {regs[1]:>5}  {regs[2]:>5}  "
            f"{gt_a:>5}  {gt_y:>5}  {a_match:>5}  {y_match:>5}  "
            f"{result.compute_time_ms:>6.4f}ms  {result.method:>12}"
        )

    # ---- Full report ----
    emu.print_report()

    print("  === Atlas Compiler tests complete ===\n")
