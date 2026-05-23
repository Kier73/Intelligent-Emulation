from __future__ import annotations

"""Public exports for the standalone VL OS package."""

from .process import (
    PAGE_SIZE,
    PROC_BLOCKED,
    PROC_NEW,
    PROC_READY,
    PROC_RUNNING,
    PROC_ZOMBIE,
    FileDescriptor,
    FileDescriptorTable,
    PageFaultReceipt,
    PageTableEntry,
    PhysicalMemory,
    ProcessState,
    VirtualMemory,
)
from .syscall_codonic import (
    CachedSyscallEffect,
    SyscallExtrapolationCache,
    SyscallReceipt,
)
from .kernel import (
    CONTEXT_SWITCH_PHYSICAL_COST,
    ContextSwitchReceipt,
    Kernel,
    SYS_CLOSE,
    SYS_EXIT,
    SYS_FORK,
    SYS_FREE,
    SYS_GETPID,
    SYS_MALLOC,
    SYS_MMAP,
    SYS_OPEN,
    SYS_READ,
    SYS_WRITE,
    SYS_YIELD,
    SYSCALL_NAMES,
    VL_CACHED_COST,
)
from .hypervisor import (
    Hypervisor,
    MigrationReceipt,
    VirtualMachineState,
)
from .applications import (
    BootExtrapolationEngine,
    ContextSwitchEngine,
    HTTPRequest,
    SQLExtrapolationEngine,
    SQLRow,
    SQLTable,
    WebServerConcurrencyEngine,
)
from .demos import (
    boot_demo,
    context_switch_demo,
    demo_report,
    hypervisor_demo,
    sql_demo,
    syscall_caching_demo,
    webserver_demo,
)
from .quine_engine import (
    QuineEngine,
    QuineReceipt,
    QuineSeed,
)
from .vl_fpga import (
    FPGABenchmark,
    FPGAFabric,
    MetaFPGA,
    build_adder_fpga,
    build_alu_fpga,
    build_hash_fpga,
    build_meta_fpga,
    build_xor_array_fpga,
    build_counter_fpga,
)

__all__ = [
    "BootExtrapolationEngine",
    "CONTEXT_SWITCH_PHYSICAL_COST",
    "CachedSyscallEffect",
    "ContextSwitchEngine",
    "ContextSwitchReceipt",
    "FileDescriptor",
    "FileDescriptorTable",
    "HTTPRequest",
    "Hypervisor",
    "Kernel",
    "MigrationReceipt",
    "PAGE_SIZE",
    "PageFaultReceipt",
    "PageTableEntry",
    "PhysicalMemory",
    "ProcessState",
    "QuineEngine",
    "QuineReceipt",
    "QuineSeed",
    "SQLExtrapolationEngine",
    "SQLRow",
    "SQLTable",
    "SyscallExtrapolationCache",
    "SyscallReceipt",
    "VL_CACHED_COST",
    "VirtualMachineState",
    "VirtualMemory",
    "WebServerConcurrencyEngine",
    "boot_demo",
    "context_switch_demo",
    "demo_report",
    "hypervisor_demo",
    "sql_demo",
    "syscall_caching_demo",
    "webserver_demo",
]
