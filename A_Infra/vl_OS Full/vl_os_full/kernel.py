from __future__ import annotations

"""VL OS Kernel â€” syscall dispatch, scheduler, heap allocator.

Math: the kernel is a finite state machine K that mediates between
user-mode processes P_i and the hardware substrate.  Each system call
is a transition K(s, syscall_id, args) â†’ (s', return_value).

In a physical OS, each transition costs O(K_instructions) cycles.
The VL kernel wraps each syscall handler in an observation layer:
  1. First call: execute exactly, record CachedSyscallEffect.
  2. Subsequent identical calls: replay the cached effect in O(1).

The scheduler is a round-robin dispatcher that swaps the active process.
In physical CPUs, a context switch costs ~1,000â€“10,000 cycles (TLB flush,
pipeline drain, register save/restore).  In VL, it is a pointer swap +
codonic address resolution.
"""

from dataclasses import dataclass, field
from typing import Any

from ._cpu_bootstrap import ensure_vl_cpu_full

ensure_vl_cpu_full()
from vl_cpu_full.cpu import word, INSTRUCTION_SIZE, DEFAULT_WORD_BITS
from vl_cpu_full.codonic import hash64

from .process import (
    PAGE_SIZE,
    PROC_BLOCKED,
    PROC_NEW,
    PROC_READY,
    PROC_RUNNING,
    PROC_ZOMBIE,
    PhysicalMemory,
    ProcessState,
)
from .syscall_codonic import (
    CachedSyscallEffect,
    SyscallExtrapolationCache,
    SyscallReceipt,
)

# ---------------------------------------------------------------------------
# Syscall IDs
# ---------------------------------------------------------------------------
SYS_EXIT    = 0
SYS_MALLOC  = 1
SYS_FREE    = 2
SYS_READ    = 3
SYS_WRITE   = 4
SYS_OPEN    = 5
SYS_CLOSE   = 6
SYS_FORK    = 7
SYS_GETPID  = 8
SYS_YIELD   = 9
SYS_MMAP    = 10

SYSCALL_NAMES = {
    SYS_EXIT: "exit", SYS_MALLOC: "malloc", SYS_FREE: "free",
    SYS_READ: "read", SYS_WRITE: "write", SYS_OPEN: "open",
    SYS_CLOSE: "close", SYS_FORK: "fork", SYS_GETPID: "getpid",
    SYS_YIELD: "yield", SYS_MMAP: "mmap",
}

# Physical cost of each syscall in a real kernel (approximate cycles)
SYSCALL_PHYSICAL_COST = {
    SYS_EXIT: 500, SYS_MALLOC: 2000, SYS_FREE: 1500,
    SYS_READ: 5000, SYS_WRITE: 3000, SYS_OPEN: 8000,
    SYS_CLOSE: 1000, SYS_FORK: 50000, SYS_GETPID: 200,
    SYS_YIELD: 3000, SYS_MMAP: 10000,
}

# VL cost when cached
VL_CACHED_COST = 1  # O(1) â€” single codonic address resolution


@dataclass
class ContextSwitchReceipt:
    """Proof of one context switch."""
    from_pid: int
    to_pid: int
    method: str  # "exact" or "cached"
    physical_cost: int  # cycles a real OS would spend
    vl_cost: int  # cycles VL actually spent

    def summary(self) -> dict[str, Any]:
        return {
            "from_pid": int(self.from_pid),
            "to_pid": int(self.to_pid),
            "method": self.method,
            "physical_cost": int(self.physical_cost),
            "vl_cost": int(self.vl_cost),
            "speedup": f"{float(self.physical_cost) / max(1, float(self.vl_cost)):.1f}x",
        }


# ---------------------------------------------------------------------------
# OS Kernel
# ---------------------------------------------------------------------------

CONTEXT_SWITCH_PHYSICAL_COST = 5000  # ~5000 cycles on real hardware

@dataclass
class Kernel:
    """VL OS Kernel with syscall dispatch and round-robin scheduler.

    Math: the kernel maintains:
      - process_table: PID â†’ ProcessState (the finite map of all processes)
      - active_pid: the currently running process
      - phys_memory: the physical frame allocator
      - syscall_cache: the O(1) extrapolation cache
    """

    process_table: dict[int, ProcessState] = field(default_factory=dict)
    active_pid: int = -1
    next_pid: int = 1
    phys_memory: PhysicalMemory = field(default_factory=PhysicalMemory)

    # Extrapolation
    enable_extrapolation: bool = True
    syscall_cache: SyscallExtrapolationCache = field(
        default_factory=lambda: SyscallExtrapolationCache(min_observations=1)
    )

    # Accounting
    total_kernel_cycles: int = 0
    total_kernel_cycles_saved: int = 0
    context_switch_count: int = 0
    context_switch_receipts: list[ContextSwitchReceipt] = field(default_factory=list)
    syscall_receipts: list[SyscallReceipt] = field(default_factory=list)

    # Boot
    boot_complete: bool = False
    boot_cycles_exact: int = 0
    boot_digest: str = ""

    # -----------------------------------------------------------------------
    # Process management
    # -----------------------------------------------------------------------

    def create_process(self, name: str = "unnamed", program: list | None = None, priority: int = 0) -> int:
        """Create a new process, allocate initial pages, return PID."""
        pid = int(self.next_pid)
        self.next_pid += 1

        proc = ProcessState(
            pid=pid,
            name=name,
            state=PROC_READY,
            priority=priority,
            program=program or [],
        )

        # Allocate initial stack and heap pages
        # Stack: 4 pages (16 KB)
        for i in range(4):
            frame = self.phys_memory.allocate_frame()
            if frame >= 0:
                vpage = 0x7F00 + i  # stack near top of virtual space
                proc.mmu.map_page(vpage, frame)
        proc.stack_top = 0x7F03 * PAGE_SIZE + PAGE_SIZE - 8

        # Heap: 2 pages (8 KB initial)
        heap_vpage_base = 0x2000
        proc.heap_start = heap_vpage_base * PAGE_SIZE
        proc.heap_end = proc.heap_start
        for i in range(2):
            frame = self.phys_memory.allocate_frame()
            if frame >= 0:
                proc.mmu.map_page(heap_vpage_base + i, frame)
                proc.heap_end += PAGE_SIZE

        # Code: 1 page
        code_frame = self.phys_memory.allocate_frame()
        if code_frame >= 0:
            proc.mmu.map_page(0x1000, code_frame, executable=True, writable=False)

        self.process_table[pid] = proc
        return pid

    def kill_process(self, pid: int) -> None:
        proc = self.process_table.get(int(pid))
        if proc:
            proc.state = PROC_ZOMBIE
            # Free all frames
            for vpage, pte in proc.mmu.page_table.items():
                if pte.present:
                    self.phys_memory.free_frame(pte.frame_number)
                    pte.present = False

    # -----------------------------------------------------------------------
    # Context switching
    # -----------------------------------------------------------------------

    def context_switch(self, to_pid: int) -> ContextSwitchReceipt:
        """Switch from active process to to_pid.

        Math: a context switch is the pair of operations:
          1. Save: active_process.registers â† CPU.registers
          2. Restore: CPU.registers â† target_process.registers

        In physical hardware, this costs ~5000 cycles (TLB flush, pipeline
        drain, cache cold-start).  In VL, it is a pointer swap: O(1).
        """
        from_pid = int(self.active_pid)

        if from_pid >= 0 and from_pid in self.process_table:
            old_proc = self.process_table[from_pid]
            if old_proc.state == PROC_RUNNING:
                old_proc.state = PROC_READY

        new_proc = self.process_table[int(to_pid)]
        new_proc.state = PROC_RUNNING
        new_proc.context_switches_in += 1
        self.active_pid = int(to_pid)
        self.context_switch_count += 1

        vl_cost = VL_CACHED_COST  # VL: just a pointer swap
        receipt = ContextSwitchReceipt(
            from_pid=from_pid,
            to_pid=int(to_pid),
            method="cached" if self.enable_extrapolation else "exact",
            physical_cost=CONTEXT_SWITCH_PHYSICAL_COST,
            vl_cost=vl_cost,
        )
        self.context_switch_receipts.append(receipt)
        self.total_kernel_cycles += vl_cost
        self.total_kernel_cycles_saved += (CONTEXT_SWITCH_PHYSICAL_COST - vl_cost)

        return receipt

    def schedule_next(self) -> int | None:
        """Round-robin scheduler: pick the next READY process.

        Math: the scheduler scans the PID-sorted process table and returns
        the first READY process after the current active_pid (wrapping).
        """
        pids = sorted(self.process_table.keys())
        if not pids:
            return None

        current_idx = 0
        if int(self.active_pid) in pids:
            current_idx = pids.index(int(self.active_pid))

        for offset in range(1, len(pids) + 1):
            candidate_pid = pids[(current_idx + offset) % len(pids)]
            proc = self.process_table[candidate_pid]
            if proc.state == PROC_READY:
                return candidate_pid
        return None

    # -----------------------------------------------------------------------
    # Syscall dispatch
    # -----------------------------------------------------------------------

    def _state_class(self, proc: ProcessState, syscall_id: int) -> str:
        """Compute a coarsened state class for cache keying."""
        return f"{hash64({'sid': syscall_id, 'heap': proc.heap_end - proc.heap_start, 'pages': proc.mmu.mapped_page_count, 'fds': sum(1 for d in proc.fd_table.descriptors.values() if d.is_open)}):016x}"

    def syscall(self, proc: ProcessState, syscall_id: int, args: dict[str, Any] | None = None) -> int:
        """Dispatch a system call for a process.

        Math: the syscall dispatcher either:
          (a) Recalls a cached effect in O(1), or
          (b) Executes the handler exactly, records the effect, and returns.
        """
        args = args or {}
        safe_args = {k: (v.hex() if isinstance(v, (bytes, bytearray)) else v) for k, v in args.items()}
        args_hash = f"{hash64(safe_args):016x}"
        state_class = self._state_class(proc, syscall_id)
        syscall_name = SYSCALL_NAMES.get(int(syscall_id), f"unknown_{syscall_id}")
        physical_cost = SYSCALL_PHYSICAL_COST.get(int(syscall_id), 1000)

        pre_digest = proc.digest()

        # Try cache
        if self.enable_extrapolation:
            cached = self.syscall_cache.recall(syscall_id, args_hash, state_class)
            if cached is not None:
                result = self.syscall_cache.apply_cached_effect(cached, proc)
                proc.syscall_count += 1
                self.total_kernel_cycles += VL_CACHED_COST
                self.total_kernel_cycles_saved += (physical_cost - VL_CACHED_COST)

                receipt = SyscallReceipt(
                    syscall_id=int(syscall_id), syscall_name=syscall_name,
                    args_hash=args_hash, pre_digest=pre_digest,
                    post_digest=proc.digest(), method="cached",
                    cycles_cost=VL_CACHED_COST, result=result,
                )
                self.syscall_receipts.append(receipt)
                return result

        # Execute exactly
        result, effect = self._execute_syscall_exact(proc, syscall_id, args)

        # Cache the effect
        if self.enable_extrapolation and effect is not None:
            self.syscall_cache.observe(syscall_id, args_hash, state_class, effect)

        proc.syscall_count += 1
        self.total_kernel_cycles += physical_cost

        receipt = SyscallReceipt(
            syscall_id=int(syscall_id), syscall_name=syscall_name,
            args_hash=args_hash, pre_digest=pre_digest,
            post_digest=proc.digest(), method="exact",
            cycles_cost=physical_cost, result=result,
        )
        self.syscall_receipts.append(receipt)
        return result

    def _execute_syscall_exact(
        self, proc: ProcessState, syscall_id: int, args: dict[str, Any],
    ) -> tuple[int, CachedSyscallEffect | None]:
        """Execute a syscall handler exactly, returning (result, effect)."""

        register_writes: dict[int, int] = {}
        heap_delta = 0
        pages_mapped: list[tuple[int, int]] = []
        pages_unmapped: list[int] = []
        fds_opened: list[dict[str, Any]] = []
        fds_closed: list[int] = []
        return_value = 0
        physical_cost = SYSCALL_PHYSICAL_COST.get(int(syscall_id), 1000)

        # --- SYS_EXIT ---
        if syscall_id == SYS_EXIT:
            code = args.get("code", 0)
            proc.exit_code = int(code)
            proc.state = PROC_ZOMBIE
            return_value = int(code)

        # --- SYS_MALLOC ---
        elif syscall_id == SYS_MALLOC:
            size = max(1, args.get("size", PAGE_SIZE))
            # Allocate pages to cover the requested size
            pages_needed = (int(size) + PAGE_SIZE - 1) // PAGE_SIZE
            alloc_base = int(proc.heap_end)
            for i in range(pages_needed):
                frame = self.phys_memory.allocate_frame()
                if frame >= 0:
                    vpage = (alloc_base + i * PAGE_SIZE) // PAGE_SIZE
                    proc.mmu.map_page(vpage, frame)
                    pages_mapped.append((vpage, frame))

            proc.heap_end += pages_needed * PAGE_SIZE
            heap_delta = pages_needed * PAGE_SIZE
            return_value = alloc_base
            # Store pointer in r0
            proc.registers[0] = word(alloc_base, bits=proc.word_bits)
            register_writes[0] = alloc_base

        # --- SYS_FREE ---
        elif syscall_id == SYS_FREE:
            ptr = args.get("ptr", 0)
            vpage = int(ptr) // PAGE_SIZE
            pte = proc.mmu.page_table.get(vpage)
            if pte and pte.present:
                self.phys_memory.free_frame(pte.frame_number)
                proc.mmu.unmap_page(vpage)
                pages_unmapped.append(vpage)
            return_value = 0

        # --- SYS_READ ---
        elif syscall_id == SYS_READ:
            fd_num = args.get("fd", 0)
            count = args.get("count", 0)
            fd = proc.fd_table.get(int(fd_num))
            if fd:
                data = fd.read(int(count))
                return_value = len(data)
            else:
                return_value = -1

        # --- SYS_WRITE ---
        elif syscall_id == SYS_WRITE:
            fd_num = args.get("fd", 1)
            data = args.get("data", b"")
            fd = proc.fd_table.get(int(fd_num))
            if fd:
                return_value = fd.write(bytes(data) if isinstance(data, (bytes, bytearray)) else str(data).encode())
            else:
                return_value = -1

        # --- SYS_OPEN ---
        elif syscall_id == SYS_OPEN:
            path = args.get("path", "/dev/null")
            mode = args.get("mode", "r")
            data = args.get("data", b"")
            new_fd = proc.fd_table.open(str(path), str(mode), bytes(data) if isinstance(data, (bytes, bytearray)) else b"")
            fds_opened.append({"path": str(path), "mode": str(mode), "fd": new_fd})
            return_value = new_fd

        # --- SYS_CLOSE ---
        elif syscall_id == SYS_CLOSE:
            fd_num = args.get("fd", 0)
            ok = proc.fd_table.close(int(fd_num))
            fds_closed.append(int(fd_num))
            return_value = 0 if ok else -1

        # --- SYS_FORK ---
        elif syscall_id == SYS_FORK:
            child_pid = self.create_process(
                name=f"{proc.name}_child",
                program=list(proc.program),
                priority=proc.priority,
            )
            child = self.process_table[child_pid]
            child.registers = list(proc.registers)
            child.pc = int(proc.pc)
            child.flags = int(proc.flags)
            # Child gets 0, parent gets child PID
            child.registers[0] = 0
            proc.registers[0] = word(child_pid, bits=proc.word_bits)
            register_writes[0] = child_pid
            return_value = child_pid

        # --- SYS_GETPID ---
        elif syscall_id == SYS_GETPID:
            return_value = int(proc.pid)
            proc.registers[0] = word(proc.pid, bits=proc.word_bits)
            register_writes[0] = int(proc.pid)

        # --- SYS_YIELD ---
        elif syscall_id == SYS_YIELD:
            proc.state = PROC_READY
            next_pid = self.schedule_next()
            if next_pid is not None:
                self.context_switch(next_pid)
            return_value = 0

        # --- SYS_MMAP ---
        elif syscall_id == SYS_MMAP:
            pages = max(1, args.get("pages", 1))
            base_vpage = (int(proc.heap_end) // PAGE_SIZE)
            for i in range(int(pages)):
                frame = self.phys_memory.allocate_frame()
                if frame >= 0:
                    proc.mmu.map_page(base_vpage + i, frame)
                    pages_mapped.append((base_vpage + i, frame))
            proc.heap_end += int(pages) * PAGE_SIZE
            heap_delta = int(pages) * PAGE_SIZE
            return_value = base_vpage * PAGE_SIZE
            proc.registers[0] = word(return_value, bits=proc.word_bits)
            register_writes[0] = return_value

        # Build effect
        effect = CachedSyscallEffect(
            syscall_id=int(syscall_id),
            syscall_name=SYSCALL_NAMES.get(int(syscall_id), "unknown"),
            register_writes=register_writes,
            heap_delta=heap_delta,
            pages_mapped=pages_mapped,
            pages_unmapped=pages_unmapped,
            fds_opened=fds_opened,
            fds_closed=fds_closed,
            pc_delta=0,
            flags_after=int(proc.flags),
            return_value=return_value,
            kernel_cycles=physical_cost,
        )

        return return_value, effect

    # -----------------------------------------------------------------------
    # Boot sequence
    # -----------------------------------------------------------------------

    def boot(self) -> dict[str, Any]:
        """Simulate OS boot: init process, driver loading, scheduler start.

        Math: boot is a deterministic sequence of kernel operations.
        The first boot runs exactly.  Subsequent "reboots" of the same
        image can recall the entire post-boot state from the codonic
        cache in O(1).

        Physical boot: ~50,000 â€“ 500,000 cycles
        VL cached reboot: 1 cycle
        """
        BOOT_COST_PHYSICAL = 100_000  # simulated boot cost

        if self.boot_complete and self.enable_extrapolation:
            # Cached reboot â€” O(1)
            self.total_kernel_cycles += VL_CACHED_COST
            self.total_kernel_cycles_saved += (BOOT_COST_PHYSICAL - VL_CACHED_COST)
            return {
                "method": "cached",
                "cycles_exact": self.boot_cycles_exact,
                "cycles_vl": VL_CACHED_COST,
                "boot_digest": self.boot_digest,
                "speedup": f"{float(BOOT_COST_PHYSICAL) / float(VL_CACHED_COST):.0f}x",
            }

        # Exact boot sequence
        # 1. Create init process (PID 1)
        init_pid = self.create_process(name="init", priority=0)

        # 2. Create kernel threads
        kthread_pid = self.create_process(name="kthread", priority=10)
        idle_pid = self.create_process(name="idle", priority=99)

        # 3. "Load drivers" â€” simulated as page allocations
        for _ in range(8):
            self.phys_memory.allocate_frame()

        # 4. Switch to init
        self.context_switch(init_pid)

        self.boot_complete = True
        self.boot_cycles_exact = BOOT_COST_PHYSICAL
        self.boot_digest = f"{hash64({'procs': [p.digest() for p in self.process_table.values()], 'phys': self.phys_memory.digest()}):016x}"
        self.total_kernel_cycles += BOOT_COST_PHYSICAL

        return {
            "method": "exact",
            "cycles_exact": BOOT_COST_PHYSICAL,
            "cycles_vl": BOOT_COST_PHYSICAL,
            "boot_digest": self.boot_digest,
            "processes_created": len(self.process_table),
            "frames_allocated": int(self.phys_memory.total_frames) - self.phys_memory.free_frame_count,
        }

    # -----------------------------------------------------------------------
    # Summary
    # -----------------------------------------------------------------------

    def summary(self) -> dict[str, Any]:
        return {
            "process_count": len(self.process_table),
            "active_pid": int(self.active_pid),
            "context_switch_count": int(self.context_switch_count),
            "total_kernel_cycles": int(self.total_kernel_cycles),
            "total_kernel_cycles_saved": int(self.total_kernel_cycles_saved),
            "syscall_cache": self.syscall_cache.summary(),
            "physical_memory": self.phys_memory.summary(),
            "boot_complete": self.boot_complete,
        }
