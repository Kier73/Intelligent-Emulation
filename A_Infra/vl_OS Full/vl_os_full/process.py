from __future__ import annotations

"""Process model and virtual memory management for the VL OS.

Math: a process is a named execution context mapping a virtual address
space V â†’ physical substrate P via a page table T.  Two processes whose
page tables map disjoint physical frames are memory-isolated:

  P_i âˆ© P_j = âˆ…  â‡’  âˆ€ v: M_i[v] âŠ¥ M_j[v]

The kernel manages a process table as a finite map PID â†’ ProcessState.
Context switching replaces the active CPU register bank and page table
root â€” in VL, this is a single codonic address swap, not a physical
pipeline flush.
"""

from dataclasses import dataclass, field
from typing import Any

from ._cpu_bootstrap import ensure_vl_cpu_full

ensure_vl_cpu_full()
from vl_cpu_full.cpu import DEFAULT_WORD_BITS, DEFAULT_REGISTER_COUNT, word, mask_for_bits
from vl_cpu_full.codonic import hash64
from vl_cpu_full.memory import ByteMemory, MemoryReceipt

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
PAGE_SIZE = 4096          # 4 KB pages (matches real x86 pages)
DEFAULT_PHYS_PAGES = 256  # 1 MB physical memory (256 Ã— 4 KB)
KERNEL_HEAP_BASE = 0x0000_0000   # Kernel space: lower half
USER_SPACE_BASE  = 0x0080_0000   # User space: upper half

# Process states (mirrors real OS)
PROC_READY    = "ready"
PROC_RUNNING  = "running"
PROC_BLOCKED  = "blocked"
PROC_ZOMBIE   = "zombie"
PROC_NEW      = "new"


# ---------------------------------------------------------------------------
# Page Table Entry
# ---------------------------------------------------------------------------

@dataclass
class PageTableEntry:
    """One virtual-to-physical page mapping.

    Math: PTE(v) = (frame, perms, present, dirty, accessed) maps a virtual
    page number v to a physical frame number f.  An unmapped page has
    present = False, triggering a page fault receipt.
    """
    frame_number: int = 0
    present: bool = False
    readable: bool = True
    writable: bool = True
    executable: bool = False
    dirty: bool = False
    accessed: bool = False
    user_mode: bool = True

    def summary(self) -> dict[str, Any]:
        return {
            "frame": int(self.frame_number),
            "present": self.present,
            "rwx": f"{'r' if self.readable else '-'}{'w' if self.writable else '-'}{'x' if self.executable else '-'}",
            "dirty": self.dirty,
            "user": self.user_mode,
        }


# ---------------------------------------------------------------------------
# Virtual Memory / MMU
# ---------------------------------------------------------------------------

@dataclass
class PageFaultReceipt:
    """Proof of a page fault event."""
    pid: int
    virtual_page: int
    fault_type: str  # "not_present", "permission", "write_to_readonly"
    resolved: bool = False
    frame_allocated: int = -1

    def summary(self) -> dict[str, Any]:
        return {
            "pid": int(self.pid),
            "virtual_page": int(self.virtual_page),
            "fault_type": self.fault_type,
            "resolved": self.resolved,
            "frame_allocated": int(self.frame_allocated),
        }


@dataclass
class VirtualMemory:
    """Memory Management Unit â€” translates virtual addresses to physical.

    Math: the MMU is a function T: V â†’ P âˆª {fault} where
      T(v) = page_table[v // PAGE_SIZE].frame * PAGE_SIZE + (v % PAGE_SIZE)
    if the page is present, else T(v) = fault.

    In a physical CPU, a TLB miss costs hundreds of cycles walking the
    page table radix tree.  In VL, the translation is a direct dict
    lookup â€” O(1) already â€” and the page fault handling itself can be
    extrapolated via the SyscallExtrapolationCache.
    """

    page_table: dict[int, PageTableEntry] = field(default_factory=dict)
    page_faults: list[PageFaultReceipt] = field(default_factory=list)
    tlb_hits: int = 0
    tlb_misses: int = 0

    def translate(self, virtual_address: int, *, write: bool = False, pid: int = 0) -> int | None:
        """Translate a virtual address to a physical address.

        Returns physical address on success, None on page fault.
        """
        vpage = int(virtual_address) // PAGE_SIZE
        offset = int(virtual_address) % PAGE_SIZE

        pte = self.page_table.get(vpage)
        if pte is None or not pte.present:
            self.tlb_misses += 1
            fault = PageFaultReceipt(
                pid=pid, virtual_page=vpage, fault_type="not_present",
            )
            self.page_faults.append(fault)
            return None

        if write and not pte.writable:
            self.tlb_misses += 1
            fault = PageFaultReceipt(
                pid=pid, virtual_page=vpage, fault_type="write_to_readonly",
            )
            self.page_faults.append(fault)
            return None

        pte.accessed = True
        if write:
            pte.dirty = True
        self.tlb_hits += 1
        return pte.frame_number * PAGE_SIZE + offset

    def map_page(self, virtual_page: int, frame_number: int, **kwargs) -> None:
        """Map a virtual page to a physical frame."""
        self.page_table[int(virtual_page)] = PageTableEntry(
            frame_number=int(frame_number),
            present=True,
            readable=kwargs.get("readable", True),
            writable=kwargs.get("writable", True),
            executable=kwargs.get("executable", False),
            user_mode=kwargs.get("user_mode", True),
        )

    def unmap_page(self, virtual_page: int) -> None:
        if int(virtual_page) in self.page_table:
            self.page_table[int(virtual_page)].present = False

    @property
    def mapped_page_count(self) -> int:
        return sum(1 for pte in self.page_table.values() if pte.present)

    def digest(self) -> str:
        table_data = {
            k: v.summary() for k, v in sorted(self.page_table.items()) if v.present
        }
        return f"{hash64(table_data):016x}"

    def summary(self) -> dict[str, Any]:
        return {
            "mapped_pages": self.mapped_page_count,
            "tlb_hits": int(self.tlb_hits),
            "tlb_misses": int(self.tlb_misses),
            "page_faults": len(self.page_faults),
            "digest": self.digest(),
        }


# ---------------------------------------------------------------------------
# File Descriptor Table
# ---------------------------------------------------------------------------

@dataclass
class FileDescriptor:
    """One open file descriptor in a process."""

    fd: int
    path: str = ""
    mode: str = "r"
    offset: int = 0
    size: int = 0
    data: bytes = b""
    is_open: bool = True

    def read(self, count: int) -> bytes:
        """Read count bytes from current offset."""
        end = min(int(self.offset) + int(count), len(self.data))
        chunk = self.data[int(self.offset):end]
        self.offset = end
        return chunk

    def write(self, payload: bytes) -> int:
        """Write bytes at current offset, extending if needed."""
        start = int(self.offset)
        new_data = bytearray(self.data)
        end = start + len(payload)
        if end > len(new_data):
            new_data.extend(b'\x00' * (end - len(new_data)))
        new_data[start:end] = payload
        self.data = bytes(new_data)
        self.offset = end
        self.size = len(self.data)
        return len(payload)

    def summary(self) -> dict[str, Any]:
        return {
            "fd": int(self.fd),
            "path": self.path,
            "mode": self.mode,
            "offset": int(self.offset),
            "size": int(self.size),
            "is_open": self.is_open,
        }


@dataclass
class FileDescriptorTable:
    """Process-level file descriptor table."""

    descriptors: dict[int, FileDescriptor] = field(default_factory=dict)
    next_fd: int = 3  # 0=stdin, 1=stdout, 2=stderr

    def __post_init__(self) -> None:
        if not self.descriptors:
            # Initialise standard streams
            self.descriptors[0] = FileDescriptor(fd=0, path="/dev/stdin", mode="r")
            self.descriptors[1] = FileDescriptor(fd=1, path="/dev/stdout", mode="w")
            self.descriptors[2] = FileDescriptor(fd=2, path="/dev/stderr", mode="w")

    def open(self, path: str, mode: str = "r", data: bytes = b"") -> int:
        fd = int(self.next_fd)
        self.descriptors[fd] = FileDescriptor(
            fd=fd, path=path, mode=mode, data=data, size=len(data),
        )
        self.next_fd += 1
        return fd

    def close(self, fd: int) -> bool:
        if int(fd) in self.descriptors:
            self.descriptors[int(fd)].is_open = False
            return True
        return False

    def get(self, fd: int) -> FileDescriptor | None:
        desc = self.descriptors.get(int(fd))
        if desc and desc.is_open:
            return desc
        return None


# ---------------------------------------------------------------------------
# Process State / PCB
# ---------------------------------------------------------------------------

@dataclass
class ProcessState:
    """Process Control Block (PCB) â€” one isolated execution context.

    Math: a process is the tuple (pid, registers, mmu, fds, state, priority)
    in the product space:
      Z Ã— (Z/2^b Z)^R Ã— MMU Ã— FDTable Ã— State Ã— Z

    Context switching replaces the active PCB pointer.  In physical CPUs
    this flushes pipelines and TLBs.  In VL, it is a codonic address swap.
    """

    pid: int = 0
    name: str = "init"
    state: str = PROC_NEW
    priority: int = 0
    exit_code: int = 0

    # CPU register snapshot
    registers: list[int] = field(default_factory=list)
    pc: int = 0
    flags: int = 0
    word_bits: int = DEFAULT_WORD_BITS
    register_count: int = DEFAULT_REGISTER_COUNT

    # Memory
    mmu: VirtualMemory = field(default_factory=VirtualMemory)
    heap_start: int = 0
    heap_end: int = 0
    stack_top: int = 0

    # File descriptors
    fd_table: FileDescriptorTable = field(default_factory=FileDescriptorTable)

    # Accounting
    total_cycles: int = 0
    syscall_count: int = 0
    context_switches_in: int = 0

    # Program image
    program: list = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.registers:
            self.registers = [0] * int(self.register_count)

    def save_context(self) -> dict[str, Any]:
        """Snapshot the full CPU context for context switch."""
        return {
            "pid": int(self.pid),
            "registers": list(self.registers),
            "pc": int(self.pc),
            "flags": int(self.flags),
        }

    def restore_context(self, ctx: dict[str, Any]) -> None:
        """Restore saved CPU context."""
        self.registers = [word(int(v), bits=self.word_bits) for v in ctx["registers"]]
        self.pc = int(ctx["pc"])
        self.flags = int(ctx["flags"])

    def digest(self) -> str:
        return f"{hash64({'pid': self.pid, 'state': self.state, 'pc': self.pc, 'regs': self.registers[:8], 'heap': self.heap_end, 'cycles': self.total_cycles}):016x}"

    def summary(self) -> dict[str, Any]:
        return {
            "pid": int(self.pid),
            "name": self.name,
            "state": self.state,
            "priority": int(self.priority),
            "pc": int(self.pc),
            "heap_size": int(self.heap_end) - int(self.heap_start),
            "mapped_pages": self.mmu.mapped_page_count,
            "open_fds": sum(1 for d in self.fd_table.descriptors.values() if d.is_open),
            "total_cycles": int(self.total_cycles),
            "syscall_count": int(self.syscall_count),
            "context_switches_in": int(self.context_switches_in),
            "digest": self.digest(),
        }


# ---------------------------------------------------------------------------
# Physical Memory Manager (Frame Allocator)
# ---------------------------------------------------------------------------

@dataclass
class PhysicalMemory:
    """Physical memory substrate with frame-level allocation.

    Math: the physical memory is a byte vector P âˆˆ (Z/256Z)^N partitioned
    into frames of PAGE_SIZE bytes.  The frame allocator maintains a free
    list as a bit vector F âˆˆ {0,1}^(N/PAGE_SIZE).
    """

    substrate: ByteMemory = field(default_factory=lambda: ByteMemory(DEFAULT_PHYS_PAGES * PAGE_SIZE))
    total_frames: int = DEFAULT_PHYS_PAGES
    free_bitmap: list[bool] = field(default_factory=list)
    allocation_receipts: list[dict[str, Any]] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.free_bitmap:
            # Frame 0 is reserved for kernel page tables
            self.free_bitmap = [True] * int(self.total_frames)
            self.free_bitmap[0] = False  # reserved

    @property
    def free_frame_count(self) -> int:
        return sum(1 for f in self.free_bitmap if f)

    def allocate_frame(self) -> int:
        """Allocate one physical frame. Returns frame number or -1."""
        for i, free in enumerate(self.free_bitmap):
            if free:
                self.free_bitmap[i] = False
                self.allocation_receipts.append({
                    "action": "allocate", "frame": i,
                })
                return i
        return -1

    def free_frame(self, frame_number: int) -> None:
        idx = int(frame_number)
        if 0 <= idx < self.total_frames:
            self.free_bitmap[idx] = True
            self.allocation_receipts.append({
                "action": "free", "frame": idx,
            })

    def read_physical(self, address: int, size: int) -> int:
        return self.substrate.read_u(int(address), int(size))

    def write_physical(self, address: int, value: int, size: int) -> None:
        self.substrate.write_u(int(address), int(value), int(size))

    def digest(self) -> str:
        return self.substrate.digest()

    def summary(self) -> dict[str, Any]:
        return {
            "total_frames": int(self.total_frames),
            "free_frames": self.free_frame_count,
            "used_frames": int(self.total_frames) - self.free_frame_count,
            "allocations": len(self.allocation_receipts),
            "digest": self.digest(),
        }
