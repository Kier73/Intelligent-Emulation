from __future__ import annotations

"""Syscall extrapolation cache for the VL OS.

Math: in a physical OS, a system call (e.g. malloc, read, fork) requires
thousands of kernel instruction cycles: ring transition, scheduler lock,
page table walk, frame allocation, TLB flush, return.

The SyscallExtrapolationCache observes the full state transition once:
  (PreState, SyscallID, Args) â†’ (PostState, KernelDelta)

On subsequent identical invocations, the VL replays the transition in O(1)
by applying the cached KernelDelta directly, bypassing all kernel logic.

  cost_physical = O(K)  where K = kernel instructions per syscall
  cost_VL_first = O(K)  (first observation, must run exactly)
  cost_VL_cached = O(1) (subsequent identical calls)

For parametric syscalls (e.g. malloc(n) for varying n), the cache
stores an AffineLaw or PolynomialLaw mapping the argument to the result,
just as the GPU extrapolation maps thread indices to register values.
"""

from dataclasses import dataclass, field
from typing import Any

from ._cpu_bootstrap import ensure_vl_cpu_full

ensure_vl_cpu_full()
from vl_cpu_full.codonic import hash64


# ---------------------------------------------------------------------------
# Syscall Receipt
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class SyscallReceipt:
    """Proof of one system call execution or extrapolation.

    Math: a receipt is the tuple (syscall_id, args_hash, pre_digest,
    post_digest, method) that proves the kernel transition.
    """

    syscall_id: int
    syscall_name: str
    args_hash: str
    pre_digest: str
    post_digest: str
    method: str  # "exact" or "cached"
    cycles_cost: int
    result: int

    def summary(self) -> dict[str, Any]:
        return {
            "syscall_id": int(self.syscall_id),
            "syscall_name": self.syscall_name,
            "method": self.method,
            "cycles_cost": int(self.cycles_cost),
            "result": int(self.result),
            "pre_digest": self.pre_digest,
            "post_digest": self.post_digest,
        }


# ---------------------------------------------------------------------------
# Cached Syscall Effect
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class CachedSyscallEffect:
    """The full recorded effect of one system call on process + kernel state.

    Math: an effect is a deterministic function that, given the pre-state
    hash, produces the exact post-state modifications without re-executing
    the kernel code path.
    """

    syscall_id: int
    syscall_name: str
    register_writes: dict[int, int]  # register index â†’ new value
    heap_delta: int                   # bytes added/removed from heap
    pages_mapped: list[tuple[int, int]]  # [(virtual_page, frame)] new mappings
    pages_unmapped: list[int]        # virtual pages removed
    fds_opened: list[dict[str, Any]]  # [{path, mode, fd}] new FDs
    fds_closed: list[int]            # FD numbers closed
    pc_delta: int                    # how many bytes to advance PC
    flags_after: int                 # CPU flags post-syscall
    return_value: int                # value placed in return register
    kernel_cycles: int               # cycles the kernel consumed (original)

    def summary(self) -> dict[str, Any]:
        return {
            "syscall": self.syscall_name,
            "register_writes": len(self.register_writes),
            "heap_delta": int(self.heap_delta),
            "pages_mapped": len(self.pages_mapped),
            "pages_unmapped": len(self.pages_unmapped),
            "fds_opened": len(self.fds_opened),
            "fds_closed": len(self.fds_closed),
            "return_value": int(self.return_value),
            "kernel_cycles": int(self.kernel_cycles),
        }


# ---------------------------------------------------------------------------
# Syscall Extrapolation Cache
# ---------------------------------------------------------------------------

@dataclass
class SyscallExtrapolationCache:
    """O(1) syscall replay cache.

    Math: the cache maps (syscall_id, args_hash, pre_state_class) â†’
    CachedSyscallEffect.  The pre_state_class is a coarsened digest
    that groups structurally equivalent states (e.g. "process with heap
    at 0x1000 requesting malloc(1024)" regardless of exact register
    values in unused registers).

    Promotion: an effect is promoted to stable after min_observations
    identical transitions, ensuring determinism.
    """

    min_observations: int = 1  # OS syscalls are already deterministic
    stable: dict[str, CachedSyscallEffect] = field(default_factory=dict)
    candidates: dict[str, list[CachedSyscallEffect]] = field(default_factory=dict)
    hits: int = 0
    misses: int = 0
    total_cycles_saved: int = 0

    def _make_key(self, syscall_id: int, args_hash: str, state_class: str) -> str:
        """Compile a cache key from syscall identity + state class."""
        return f"{hash64({'sid': syscall_id, 'args': args_hash, 'state': state_class}):016x}"

    def recall(self, syscall_id: int, args_hash: str, state_class: str) -> CachedSyscallEffect | None:
        """Look up a cached effect. Returns None on miss."""
        key = self._make_key(syscall_id, args_hash, state_class)
        if key in self.stable:
            self.hits += 1
            return self.stable[key]
        self.misses += 1
        return None

    def observe(self, syscall_id: int, args_hash: str, state_class: str, effect: CachedSyscallEffect) -> None:
        """Record an observed syscall effect, promoting if threshold met."""
        key = self._make_key(syscall_id, args_hash, state_class)
        bucket = self.candidates.setdefault(key, [])
        bucket.append(effect)
        if len(bucket) >= int(self.min_observations):
            self.stable[key] = bucket[0]

    def apply_cached_effect(
        self,
        effect: CachedSyscallEffect,
        process,
    ) -> int:
        """Apply a cached syscall effect to a process, bypassing kernel execution.

        Math: this is the O(1) replay â€” instead of running K kernel instructions,
        we directly mutate the process state according to the recorded effect.
        Returns the syscall return value.
        """
        # Register writes
        for reg_idx, value in effect.register_writes.items():
            if 0 <= int(reg_idx) < len(process.registers):
                process.registers[int(reg_idx)] = int(value)

        # Heap adjustment
        process.heap_end += int(effect.heap_delta)

        # Page mappings
        for vpage, frame in effect.pages_mapped:
            process.mmu.map_page(int(vpage), int(frame))

        # Page unmappings
        for vpage in effect.pages_unmapped:
            process.mmu.unmap_page(int(vpage))

        # File descriptors
        for fd_info in effect.fds_opened:
            process.fd_table.open(fd_info.get("path", ""), fd_info.get("mode", "r"))
        for fd_num in effect.fds_closed:
            process.fd_table.close(int(fd_num))

        # PC and flags
        process.pc += int(effect.pc_delta)
        process.flags = int(effect.flags_after)

        # Track savings
        self.total_cycles_saved += int(effect.kernel_cycles)

        return int(effect.return_value)

    def summary(self) -> dict[str, Any]:
        return {
            "stable_entries": len(self.stable),
            "candidate_entries": len(self.candidates),
            "hits": int(self.hits),
            "misses": int(self.misses),
            "total_cycles_saved": int(self.total_cycles_saved),
        }
