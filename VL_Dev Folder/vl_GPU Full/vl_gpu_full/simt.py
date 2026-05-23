from __future__ import annotations

"""SIMT state hierarchy for the 256-bit Virtual Layer GPU.

Math: a GPU execution domain is the product space
  Grid(gx,gy,gz) × Block(bx,by,bz) × Thread(tx,ty,tz)
Each thread owns one register bank in (Z/2^256 Z)^R.  Threads are grouped
into warps of width W that share a single program counter when convergent.
Divergence records a per-lane active bitmask M ∈ {0,1}^W and separate PCs.
"""

from dataclasses import dataclass, field
from typing import Any

import sys
import os

# ---------------------------------------------------------------------------
# Import the CPU's primitives so the GPU builds on the same exact arithmetic.
# ---------------------------------------------------------------------------
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "vl_CPU Full"))
from vl_cpu_full.cpu import (
    DEFAULT_WORD_BITS,
    DEFAULT_REGISTER_COUNT,
    NO_REGISTER,
    mask_for_bits,
    word,
)
from vl_cpu_full.codonic import hash64

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
DEFAULT_WARP_SIZE = 256  # Maximum — one bit per lane in a 256-bit register


@dataclass
class ThreadState:
    """Register bank and control state for one GPU thread.

    Math: a thread is one point (registers, pc, predicate, active) in the
    product ring (Z/2^b Z)^R × Z × {0,1} × {0,1} where R = register_count
    and b = word_bits.
    """

    thread_index: tuple[int, int, int] = (0, 0, 0)
    block_index: tuple[int, int, int] = (0, 0, 0)
    registers: list[int] = field(default_factory=list)
    pc: int = 0
    predicate: int = 1  # 1 = active, 0 = masked
    active: bool = True
    halted: bool = False
    halt_code: int = 0
    flags: int = 0
    word_bits: int = DEFAULT_WORD_BITS
    register_count: int = DEFAULT_REGISTER_COUNT

    def __post_init__(self) -> None:
        # Math: boot allocates the register vector as the zero element of the
        # product ring (Z/2^b Z)^R.
        if not self.registers:
            self.registers = [0] * int(self.register_count)
        self.registers = [word(int(v), bits=self.word_bits) for v in self.registers]

    @property
    def global_thread_id(self) -> int:
        # Math: tid = blockIdx · blockDim + threadIdx is the linearised global
        # coordinate when blockDim is supplied externally.  This property
        # returns the threadIdx-local linear id only.
        tx, ty, tz = self.thread_index
        return int(tx)  # extended to 3-D by callers with block dimensions

    def read_register(self, index: int) -> int:
        # Math: register read projects coordinate i, with NO_REGISTER → 0.
        if int(index) == NO_REGISTER:
            return 0
        return int(self.registers[int(index)])

    def write_register(self, index: int, value: int) -> None:
        # Math: register write replaces coordinate i with value mod 2^b.
        if int(index) == NO_REGISTER:
            return
        self.registers[int(index)] = word(int(value), bits=self.word_bits)

    def digest(self) -> str:
        # Math: hashing the full thread state gives one replay coordinate.
        return f"{hash64({'tid': list(self.thread_index), 'bid': list(self.block_index), 'pc': self.pc, 'flags': self.flags, 'halted': self.halted, 'regs': self.registers}):016x}"

    def summary(self) -> dict[str, Any]:
        return {
            "thread_index": list(self.thread_index),
            "block_index": list(self.block_index),
            "pc": int(self.pc),
            "active": bool(self.active),
            "halted": bool(self.halted),
            "flags": int(self.flags),
            "digest": self.digest(),
        }


@dataclass
class WarpState:
    """A group of W threads executing in lockstep.

    Math: a warp is a fibre bundle whose base is one program counter and
    whose fibre at each lane k ∈ [0,W) is one ThreadState.  The active mask
    M ∈ {0,1}^W tracks which lanes execute on each cycle; when all lanes
    share the same pc, M = 1^W (converged).
    """

    warp_id: int = 0
    warp_size: int = DEFAULT_WARP_SIZE
    threads: list[ThreadState] = field(default_factory=list)
    active_mask: int = 0  # bit k = 1 ⇔ lane k active
    converged: bool = True
    pc: int = 0

    def __post_init__(self) -> None:
        # Math: if no threads supplied, allocate W default-booted threads and
        # set the active mask to the all-ones element of {0,1}^W.
        if not self.threads:
            self.threads = [
                ThreadState(thread_index=(i, 0, 0))
                for i in range(int(self.warp_size))
            ]
        self.warp_size = len(self.threads)
        if self.active_mask == 0:
            self.active_mask = mask_for_bits(self.warp_size)

    def active_lane_count(self) -> int:
        # Math: |M| = popcount(active_mask) counts live lanes.
        return bin(int(self.active_mask)).count("1")

    def all_halted(self) -> bool:
        # Math: a warp retires when every thread has halted.
        return all(t.halted for t in self.threads)

    def set_active(self, lane: int, active: bool) -> None:
        # Math: mask update flips one bit in the active-mask vector.
        if active:
            self.active_mask |= (1 << int(lane))
        else:
            self.active_mask &= ~(1 << int(lane))

    def is_active(self, lane: int) -> bool:
        return bool(self.active_mask & (1 << int(lane)))

    def ballot(self, predicate_fn) -> int:
        # Math: ballot(p) = OR_{k: M_k=1} p(thread_k) << k collapses per-lane
        # predicates into one warp-wide bitmask.
        result = 0
        for lane, thread in enumerate(self.threads):
            if self.is_active(lane) and predicate_fn(thread):
                result |= (1 << lane)
        return result

    def digest(self) -> str:
        return f"{hash64({'warp_id': self.warp_id, 'pc': self.pc, 'mask': self.active_mask, 'threads': [t.digest() for t in self.threads]}):016x}"

    def summary(self) -> dict[str, Any]:
        return {
            "warp_id": int(self.warp_id),
            "warp_size": int(self.warp_size),
            "active_lanes": self.active_lane_count(),
            "converged": bool(self.converged),
            "pc": int(self.pc),
            "all_halted": self.all_halted(),
            "digest": self.digest(),
        }


@dataclass
class BlockState:
    """One thread block: a collection of warps sharing one shared-memory segment.

    Math: a block is the quotient of threads modulo warp size.
    block.warps[w].threads[l] = thread[w*W + l].
    """

    block_index: tuple[int, int, int] = (0, 0, 0)
    block_dim: tuple[int, int, int] = (256, 1, 1)
    warp_size: int = DEFAULT_WARP_SIZE
    warps: list[WarpState] = field(default_factory=list)
    shared_memory_size: int = 49152  # 48 KB default

    def __post_init__(self) -> None:
        # Math: total threads = product(block_dim), warps = ceil(total / W).
        if not self.warps:
            total_threads = int(self.block_dim[0]) * int(self.block_dim[1]) * int(self.block_dim[2])
            num_warps = (total_threads + int(self.warp_size) - 1) // int(self.warp_size)
            self.warps = []
            for w in range(num_warps):
                threads_in_warp = []
                for l in range(int(self.warp_size)):
                    linear = w * int(self.warp_size) + l
                    if linear >= total_threads:
                        # Math: trailing partial-warp threads are masked out.
                        ts = ThreadState(
                            thread_index=self._delinearize(linear),
                            block_index=self.block_index,
                        )
                        ts.active = False
                        ts.halted = True
                        threads_in_warp.append(ts)
                    else:
                        threads_in_warp.append(ThreadState(
                            thread_index=self._delinearize(linear),
                            block_index=self.block_index,
                        ))
                ws = WarpState(warp_id=w, warp_size=int(self.warp_size), threads=threads_in_warp)
                # Mask off inactive trailing threads
                mask = 0
                for l, t in enumerate(threads_in_warp):
                    if t.active:
                        mask |= (1 << l)
                ws.active_mask = mask
                self.warps.append(ws)

    def _delinearize(self, linear: int) -> tuple[int, int, int]:
        # Math: inverse of the row-major linearisation
        # linear = tx + ty * bx + tz * bx * by
        bx, by, _bz = self.block_dim
        tz = int(linear) // (int(bx) * int(by))
        rem = int(linear) % (int(bx) * int(by))
        ty = rem // int(bx)
        tx = rem % int(bx)
        return (tx, ty, tz)

    @property
    def total_threads(self) -> int:
        return int(self.block_dim[0]) * int(self.block_dim[1]) * int(self.block_dim[2])

    def all_halted(self) -> bool:
        return all(w.all_halted() for w in self.warps)

    def summary(self) -> dict[str, Any]:
        return {
            "block_index": list(self.block_index),
            "block_dim": list(self.block_dim),
            "warp_count": len(self.warps),
            "total_threads": self.total_threads,
            "all_halted": self.all_halted(),
        }


@dataclass(frozen=True)
class GridConfig:
    """Launch configuration for one GPU kernel dispatch.

    Math: the execution domain is the product
      [0, gx) × [0, gy) × [0, gz) × [0, bx) × [0, by) × [0, bz)
    with total threads = product(grid_dim) × product(block_dim).
    """

    grid_dim: tuple[int, int, int] = (1, 1, 1)
    block_dim: tuple[int, int, int] = (256, 1, 1)
    warp_size: int = DEFAULT_WARP_SIZE
    shared_memory_size: int = 49152

    @property
    def total_blocks(self) -> int:
        return int(self.grid_dim[0]) * int(self.grid_dim[1]) * int(self.grid_dim[2])

    @property
    def threads_per_block(self) -> int:
        return int(self.block_dim[0]) * int(self.block_dim[1]) * int(self.block_dim[2])

    @property
    def total_threads(self) -> int:
        return self.total_blocks * self.threads_per_block

    @property
    def warps_per_block(self) -> int:
        return (self.threads_per_block + int(self.warp_size) - 1) // int(self.warp_size)

    def summary(self) -> dict[str, Any]:
        return {
            "grid_dim": list(self.grid_dim),
            "block_dim": list(self.block_dim),
            "warp_size": int(self.warp_size),
            "total_blocks": self.total_blocks,
            "threads_per_block": self.threads_per_block,
            "total_threads": self.total_threads,
            "warps_per_block": self.warps_per_block,
        }


@dataclass
class KernelLaunch:
    """One dispatchable kernel: program image + grid config + arguments.

    Math: a kernel launch is the tuple (program, grid, args) that determines
    the full execution domain and its initial memory contents.
    """

    name: str = "unnamed_kernel"
    program: list = field(default_factory=list)
    grid_config: GridConfig = field(default_factory=GridConfig)
    arguments: dict[str, Any] = field(default_factory=dict)

    def summary(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "instruction_count": len(self.program),
            "grid": self.grid_config.summary(),
            "argument_keys": sorted(self.arguments.keys()),
        }
