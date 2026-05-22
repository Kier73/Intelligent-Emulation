"""
isa_adapters.py — Real ISA Adapters for the Universal Emulator

Connects real emulators (6502, x86-64 via Unicorn) to the Universal
Emulator pipeline. Each adapter:

    1. Runs a real program on a real emulator
    2. Captures register + memory snapshots at each cycle
    3. Feeds the snapshots to the UniversalEmulator for training
    4. Validates the Universal Emulator's predictions against ground truth

This is the proof that the Geometric ISA actually works on real programs —
not just synthetic test data.

Adapters:
    Adapter6502:     Wraps emu6502.py (MOS 6502)
    AdapterGeneric:  Wraps any emulator that produces (registers, memory) snapshots
"""
from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Callable

# Add project paths
_root = Path(__file__).resolve().parent.parent
_8bit = _root / "8bit Predict"
_vl = _root / "VL_Continuity"
for p in [_8bit, _vl]:
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from atlas_compiler import UniversalEmulator, ExecutionResult
from living_atlas import LivingAtlas


# ======================================================================
#  Adapter6502 — MOS 6502 adapter
# ======================================================================

class Adapter6502:
    """
    Connects the MOS 6502 emulator to the Universal Emulator.

    Workflow:
        1. Load a 6502 program (machine code bytes)
        2. Run it on the real emu6502 CPU for N instructions
        3. Capture register snapshots (A, X, Y, SP, PC_lo, PC_hi, P)
           and zero-page memory snapshots
        4. Train the Universal Emulator on the captured data
        5. Validate predictions against ground truth at future cycles
    """

    # Register indices in the snapshot vector
    REG_A = 0
    REG_X = 1
    REG_Y = 2
    REG_SP = 3
    REG_PC_LO = 4
    REG_PC_HI = 5
    REG_P = 6
    ZP_START = 7  # Zero-page bytes start at index 7

    def __init__(self, atlas: Optional[LivingAtlas] = None):
        self.atlas = atlas or LivingAtlas()
        self.emu = None
        self.universal = None
        self._reg_snapshots: List[List[int]] = []
        self._mem_snapshots: List[bytes] = []

    def _snapshot_to_vectors(self, snap: bytes) -> Tuple[List[int], bytes]:
        """Split a 6502 snapshot into register vector + memory bytes."""
        regs = list(snap[:7])
        mem = snap[7:]
        return regs, mem

    def run_and_capture(
        self,
        program: bytes,
        n_instructions: int,
        load_addr: int = 0x0600,
    ) -> int:
        """
        Run a program on the real 6502 and capture snapshots.
        Returns the number of snapshots captured.
        """
        from emu6502 import CPU6502
        self.emu = CPU6502()
        self.emu.load_program(program, addr=load_addr)

        # Capture initial state
        initial = self.emu.snapshot()
        regs, mem = self._snapshot_to_vectors(initial)
        self._reg_snapshots = [regs]
        self._mem_snapshots = [bytes(mem)]

        # Run instructions and capture after each
        all_snaps = self.emu.run_instructions(n_instructions)
        for snap in all_snaps:
            regs, mem = self._snapshot_to_vectors(snap)
            self._reg_snapshots.append(regs)
            self._mem_snapshots.append(bytes(mem))

        return len(self._reg_snapshots)

    def train_universal(
        self,
        train_fraction: float = 0.6,
        memory_range: Optional[Tuple[int, int]] = None,
    ) -> Dict:
        """
        Train the Universal Emulator on the captured snapshots.

        Uses the first `train_fraction` of snapshots for training,
        reserves the rest for validation.
        """
        n_total = len(self._reg_snapshots)
        n_train = max(4, int(n_total * train_fraction))

        train_regs = self._reg_snapshots[:n_train]
        train_mems = self._mem_snapshots[:n_train] if self._mem_snapshots else None

        self.universal = UniversalEmulator(modulus=256, atlas=self.atlas)
        train_info = self.universal.train(
            register_snapshots=train_regs,
            memory_snapshots=train_mems,
            memory_range=memory_range,
            isa_origin="6502",
        )
        train_info["n_train"] = n_train
        train_info["n_total"] = n_total
        return train_info

    def validate(
        self,
        offsets: Optional[List[int]] = None,
        memory_addrs: Optional[List[int]] = None,
    ) -> List[Dict]:
        """
        Validate the Universal Emulator against ground truth.

        Compares predictions at each offset against the actual snapshots.
        """
        if self.universal is None:
            raise RuntimeError("Must call train_universal() first")

        n_total = len(self._reg_snapshots)
        n_train = int(n_total * 0.6)

        if offsets is None:
            # Test at a range of offsets beyond training
            offsets = [n_train + i for i in range(0, n_total - n_train, max(1, (n_total - n_train) // 10))]

        results = []
        for cycle in offsets:
            if cycle >= n_total:
                continue

            result = self.universal.execute_at(cycle, memory_addrs=memory_addrs)
            actual_regs = self._reg_snapshots[cycle]

            # Compare each register
            n_regs = min(len(result.register_state), len(actual_regs))
            matches = sum(
                1 for i in range(n_regs)
                if result.register_state[i] == actual_regs[i]
            )
            accuracy = matches / n_regs if n_regs > 0 else 0

            # Memory validation
            mem_matches = 0
            mem_total = 0
            if memory_addrs and cycle < len(self._mem_snapshots):
                actual_mem = self._mem_snapshots[cycle]
                for addr in memory_addrs:
                    if addr < len(actual_mem):
                        mem_total += 1
                        pred = result.memory_predictions.get(addr, -1)
                        if pred == actual_mem[addr]:
                            mem_matches += 1

            results.append({
                "cycle": cycle,
                "reg_accuracy": accuracy,
                "reg_matches": matches,
                "reg_total": n_regs,
                "mem_accuracy": mem_matches / mem_total if mem_total > 0 else None,
                "compute_time_ms": result.compute_time_ms,
                "method": result.method,
            })

        return results


# ======================================================================
#  AdapterGeneric — Generic adapter for any snapshot-producing emulator
# ======================================================================

class AdapterGeneric:
    """
    Generic adapter for any emulator that produces snapshot sequences.

    Usage:
        adapter = AdapterGeneric(modulus=2**64, isa_name="x86-64")
        adapter.ingest(register_snapshots, memory_snapshots)
        adapter.train()
        results = adapter.validate()
    """

    def __init__(self, modulus: int, isa_name: str = "generic"):
        self.modulus = modulus
        self.isa_name = isa_name
        self.atlas = LivingAtlas()
        self.universal = None
        self._reg_snapshots: List[List[int]] = []
        self._mem_snapshots: List[bytes] = []

    def ingest(
        self,
        register_snapshots: List[List[int]],
        memory_snapshots: Optional[List[bytes]] = None,
    ) -> None:
        self._reg_snapshots = register_snapshots
        self._mem_snapshots = memory_snapshots or []

    def train(
        self,
        train_fraction: float = 0.6,
        memory_range: Optional[Tuple[int, int]] = None,
    ) -> Dict:
        n_total = len(self._reg_snapshots)
        n_train = max(4, int(n_total * train_fraction))

        self.universal = UniversalEmulator(modulus=self.modulus, atlas=self.atlas)
        return self.universal.train(
            register_snapshots=self._reg_snapshots[:n_train],
            memory_snapshots=self._mem_snapshots[:n_train] if self._mem_snapshots else None,
            memory_range=memory_range,
            isa_origin=self.isa_name,
        )

    def validate(self, offsets: Optional[List[int]] = None) -> List[Dict]:
        if self.universal is None:
            raise RuntimeError("Must call train() first")
        n_total = len(self._reg_snapshots)
        n_train = int(n_total * 0.6)
        if offsets is None:
            offsets = list(range(n_train, n_total))

        results = []
        for cycle in offsets:
            if cycle >= n_total:
                continue
            result = self.universal.execute_at(cycle)
            actual = self._reg_snapshots[cycle]
            n_regs = min(len(result.register_state), len(actual))
            matches = sum(1 for i in range(n_regs) if result.register_state[i] == actual[i])
            results.append({
                "cycle": cycle,
                "reg_accuracy": matches / n_regs if n_regs > 0 else 0,
                "reg_matches": matches,
                "reg_total": n_regs,
                "method": result.method,
            })
        return results


# ======================================================================
#  Self-Test: Real 6502 Programs
# ======================================================================

if __name__ == "__main__":
    print("\n=== ISA ADAPTERS -- Real 6502 Program Validation ===\n")

    from programs_6502 import linear_counter, fibonacci, memory_scatter

    programs = [
        ("linear", linear_counter(step_val=3, iterations=100)),
        ("fibonacci", fibonacci(iterations=100)),
        ("scatter", memory_scatter(count=50)),
    ]

    for name, (program, desc) in programs:
        print(f"  Program: {name} -- {desc}")

        adapter = Adapter6502()
        n_captured = adapter.run_and_capture(program, n_instructions=150)
        print(f"    Captured:  {n_captured} snapshots")

        mem_range = (0x10, 0x23) if name != "scatter" else (0x30, 0x60)
        mem_addrs = list(range(mem_range[0], mem_range[1]))

        train_info = adapter.train_universal(
            train_fraction=0.6,
            memory_range=mem_range,
        )
        print(f"    Trained:   {train_info['n_train']}/{train_info['n_total']} snapshots")
        print(f"    Blocks:    {train_info['blocks']}")
        print(f"    Compile:   {train_info['compile_time_ms']:.2f}ms")

        results = adapter.validate(memory_addrs=mem_addrs)

        if results:
            total_acc = sum(r["reg_accuracy"] for r in results) / len(results)
            mem_accs = [r["mem_accuracy"] for r in results if r["mem_accuracy"] is not None]
            avg_mem = sum(mem_accs) / len(mem_accs) if mem_accs else 0

            print(f"    Validation ({len(results)} cycles):")
            print(f"      Register accuracy: {total_acc:.1%}")
            print(f"      Memory accuracy:   {avg_mem:.1%}")
            print(f"      Compute time:      {sum(r['compute_time_ms'] for r in results):.2f}ms total")

            # Show a few individual results
            show = results[:3] + (results[-2:] if len(results) > 5 else [])
            for r in show:
                print(f"        Cycle {r['cycle']:>4}: reg={r['reg_accuracy']:.1%}  mem={r.get('mem_accuracy', 'N/A')}  [{r['method']}]")
        else:
            print(f"    No validation cycles available")

        print()

    print("  === ISA Adapter tests complete ===\n")
