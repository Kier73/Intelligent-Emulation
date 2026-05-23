from __future__ import annotations

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "vl_CPU Full"))

from vl_os_full import (
    BootExtrapolationEngine,
    ContextSwitchEngine,
    FileDescriptorTable,
    Hypervisor,
    Kernel,
    PAGE_SIZE,
    PhysicalMemory,
    ProcessState,
    SQLExtrapolationEngine,
    SQLTable,
    SYS_EXIT,
    SYS_FORK,
    SYS_GETPID,
    SYS_MALLOC,
    SYS_MMAP,
    SYS_OPEN,
    SYS_READ,
    SYS_WRITE,
    VirtualMemory,
    VirtualMachineState,
    WebServerConcurrencyEngine,
    boot_demo,
    context_switch_demo,
    demo_report,
    hypervisor_demo,
    sql_demo,
    syscall_caching_demo,
    webserver_demo,
)


# ---------------------------------------------------------------------------
# Phase 1: Process and Virtual Memory
# ---------------------------------------------------------------------------

def test_process_state_initialises_with_zero_registers() -> None:
    # Math: all registers start as 0 âˆˆ (Z/2^256 Z)^64
    proc = ProcessState(pid=1, name="test")
    assert len(proc.registers) == 64
    assert all(r == 0 for r in proc.registers)


def test_virtual_memory_maps_and_translates_pages() -> None:
    # Math: T(v) = frame * PAGE_SIZE + offset must hold after mapping.
    mmu = VirtualMemory()
    mmu.map_page(0x100, 5)  # vpage 0x100 â†’ frame 5
    phys = mmu.translate(0x100 * PAGE_SIZE + 42)
    assert phys == 5 * PAGE_SIZE + 42


def test_virtual_memory_faults_on_unmapped_page() -> None:
    mmu = VirtualMemory()
    result = mmu.translate(0xDEAD * PAGE_SIZE)
    assert result is None
    assert len(mmu.page_faults) == 1
    assert mmu.page_faults[0].fault_type == "not_present"


def test_physical_memory_allocates_and_frees_frames() -> None:
    phys = PhysicalMemory(total_frames=8)
    f1 = phys.allocate_frame()
    f2 = phys.allocate_frame()
    assert f1 != f2
    assert f1 >= 0 and f2 >= 0
    free_before = phys.free_frame_count
    phys.free_frame(f1)
    assert phys.free_frame_count == free_before + 1


def test_file_descriptor_table_open_read_close() -> None:
    fdt = FileDescriptorTable()
    fd = fdt.open("/test.txt", "r", b"hello world")
    desc = fdt.get(fd)
    assert desc is not None
    data = desc.read(5)
    assert data == b"hello"
    fdt.close(fd)
    assert fdt.get(fd) is None


# ---------------------------------------------------------------------------
# Phase 2: Kernel and Syscalls
# ---------------------------------------------------------------------------

def test_kernel_boot_creates_init_process() -> None:
    kernel = Kernel(enable_extrapolation=False)
    result = kernel.boot()
    assert result["method"] == "exact"
    assert kernel.boot_complete is True
    assert len(kernel.process_table) >= 3  # init, kthread, idle


def test_kernel_cached_reboot_costs_one_cycle() -> None:
    # Math: second boot of same image must resolve in O(1).
    kernel = Kernel(enable_extrapolation=True)
    boot1 = kernel.boot()
    assert boot1["method"] == "exact"
    boot2 = kernel.boot()
    assert boot2["method"] == "cached"
    assert boot2["cycles_vl"] == 1


def test_syscall_malloc_allocates_pages() -> None:
    kernel = Kernel(enable_extrapolation=False)
    kernel.boot()
    pid = kernel.create_process(name="test")
    kernel.context_switch(pid)
    proc = kernel.process_table[pid]

    heap_before = proc.heap_end
    kernel.syscall(proc, SYS_MALLOC, {"size": 8192})
    assert proc.heap_end > heap_before
    assert proc.registers[0] == heap_before  # pointer returned in r0


def test_syscall_caching_replays_getpid() -> None:
    # Math: SYS_GETPID is perfectly deterministic â€” the cached effect
    # must produce the same PID register write.
    kernel = Kernel(enable_extrapolation=True)
    kernel.boot()
    pid = kernel.create_process(name="test")
    kernel.context_switch(pid)
    proc = kernel.process_table[pid]

    # First call: exact
    kernel.syscall(proc, SYS_GETPID)
    assert kernel.syscall_cache.misses >= 1

    # Second call: should hit cache
    kernel.syscall(proc, SYS_GETPID)
    assert kernel.syscall_cache.hits >= 1
    assert proc.registers[0] == pid


def test_syscall_fork_creates_child() -> None:
    kernel = Kernel(enable_extrapolation=False)
    kernel.boot()
    pid = kernel.create_process(name="parent")
    kernel.context_switch(pid)
    proc = kernel.process_table[pid]

    child_pid = kernel.syscall(proc, SYS_FORK)
    assert child_pid > pid
    assert child_pid in kernel.process_table
    child = kernel.process_table[child_pid]
    assert child.registers[0] == 0  # child gets 0
    assert proc.registers[0] == child_pid  # parent gets child PID


def test_context_switch_preserves_state() -> None:
    kernel = Kernel(enable_extrapolation=True)
    kernel.boot()
    p1 = kernel.create_process(name="p1")
    p2 = kernel.create_process(name="p2")

    kernel.context_switch(p1)
    assert kernel.active_pid == p1

    kernel.context_switch(p2)
    assert kernel.active_pid == p2
    assert kernel.context_switch_count >= 2


# ---------------------------------------------------------------------------
# Phase 3: Hypervisor
# ---------------------------------------------------------------------------

def test_hypervisor_creates_and_boots_vms() -> None:
    hv = Hypervisor(enable_extrapolation=True)
    vm = hv.create_vm(name="test-vm", ram_frames=64)
    result = vm.boot()
    assert vm.booted is True
    assert result["boot_number"] == 1


def test_vm_cached_reboot_is_instant() -> None:
    hv = Hypervisor(enable_extrapolation=True)
    vm = hv.create_vm(name="test-vm", ram_frames=64)
    boot1 = vm.boot()
    boot2 = vm.boot()
    assert boot2["method"] == "cached"
    assert boot2["cycles_vl"] == 1


def test_live_migration_compresses_state() -> None:
    # Math: migration_vl_bytes â‰ª physical_ram_bytes
    hv = Hypervisor(enable_extrapolation=True)
    vm = hv.create_vm(name="migrate-vm", ram_frames=128)
    vm.boot()
    receipt = hv.migrate_vm(vm.vm_id)
    assert receipt.compression_ratio > 0.99  # >99% compression
    assert receipt.vl_migration_bytes < receipt.physical_migration_bytes


def test_vm_replication_uses_codonic_cloning() -> None:
    hv = Hypervisor(enable_extrapolation=True)
    vm = hv.create_vm(name="source", ram_frames=64)
    vm.boot()
    clones = hv.replicate_vm(vm.vm_id, count=5)
    assert len(clones) == 5
    # All clones share the source's codonic address
    source_addr = vm.snapshot()["codonic_address"]
    for clone in clones:
        assert clone["codonic_address"] == source_addr


# ---------------------------------------------------------------------------
# Phase 4: Applications
# ---------------------------------------------------------------------------

def test_sql_aggregation_exact_equals_extrapolated() -> None:
    # Math: SUM_{i=0}^{N-1} (50000 + 100i) must match the closed-form
    # N*50000 + 100*N*(N-1)/2 exactly.
    result = SQLExtrapolationEngine(observation_count=3).run_demo(row_count=10000)
    assert result["status"] == "exact"
    assert result["match"] is True
    assert result["law_kind"] == "affine"
    assert result["reduction_ratio"] > 0.99


def test_sql_sum_formula_matches_serial() -> None:
    # Direct verification of the affine sum formula.
    table = SQLTable(name="t", columns=["val"])
    table.populate(1000)
    engine = SQLExtrapolationEngine(observation_count=2)
    exact_sum, _ = engine.sum_exact(table, "val")
    extrap_sum, _, law = engine.sum_extrapolated(table, "val")
    assert exact_sum == extrap_sum
    assert law == "affine"


def test_webserver_concurrency_shows_speedup() -> None:
    result = WebServerConcurrencyEngine().run_demo(request_count=100)
    assert result["status"] == "exact"
    assert result["cached_syscalls"] > 0


def test_context_switch_stress_completes() -> None:
    result = ContextSwitchEngine().run_demo(switch_count=100, process_count=3)
    assert result["status"] == "exact"
    assert result["vl_total_cycles"] < result["physical_total_cycles"]


def test_boot_extrapolation_proves_cached_speedup() -> None:
    result = BootExtrapolationEngine().run_demo(reboot_count=3)
    assert result["status"] == "exact"
    boots = result["boots"]
    assert boots[0]["method"] == "exact"
    assert boots[1]["method"] == "cached"
    assert boots[1]["cycles_vl"] == 1


# ---------------------------------------------------------------------------
# Phase 5: Full demo suite integration
# ---------------------------------------------------------------------------

def test_full_demo_suite_passes() -> None:
    result = demo_report()
    assert result["status"] == "exact"


def test_auto_vl_compiles_ifexp_params_get_and_power_two_ops() -> None:
    # Math: Auto-VL should lower ternary control, params.get defaults,
    # comparisons, shifts, and power-of-two arithmetic into gate fabric.
    from vl_os_full.auto_vl import VLSynthesizer

    source = """
def f(x, params=None, t=0):
    return (x & params.get("mask", 3)) if x <= 1 else ((x >> 1) ^ 3)
"""

    def f(x, params=None, t=0):
        return (x & (params or {}).get("mask", 3)) if x <= 1 else ((x >> 1) ^ 3)

    fabric = VLSynthesizer(bits=4).synthesize(f, source=source)
    for x in range(16):
        primary = [(x >> i) & 1 for i in range(4)]
        clb_out, _ = fabric.evaluate_gate_level(primary)
        y = sum(clb_out.get(cid, 0) << bit for bit, cid in fabric.output_map.items())
        assert y == (f(x, {}) & 0xF)


# ---------------------------------------------------------------------------
# Individual demo functions
# ---------------------------------------------------------------------------

def test_boot_demo() -> None:
    assert boot_demo()["status"] == "exact"

def test_context_switch_demo() -> None:
    assert context_switch_demo()["status"] == "exact"

def test_syscall_caching_demo() -> None:
    assert syscall_caching_demo()["status"] == "exact"

def test_sql_demo() -> None:
    result = sql_demo()
    assert result["status"] == "exact"
    assert result["match"] is True

def test_webserver_demo() -> None:
    assert webserver_demo()["status"] == "exact"

def test_hypervisor_demo() -> None:
    assert hypervisor_demo()["status"] == "exact"
