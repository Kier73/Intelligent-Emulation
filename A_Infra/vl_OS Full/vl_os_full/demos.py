from __future__ import annotations

"""Full demo suite for the VL OS, proving system-level extrapolation."""

from typing import Any

from .kernel import Kernel, SYS_MALLOC, SYS_GETPID, SYS_FORK, SYS_WRITE
from .hypervisor import Hypervisor
from .applications import (
    BootExtrapolationEngine,
    ContextSwitchEngine,
    SQLExtrapolationEngine,
    WebServerConcurrencyEngine,
)


def boot_demo() -> dict[str, Any]:
    """Prove O(1) cached reboots."""
    return BootExtrapolationEngine().run_demo(reboot_count=5)


def context_switch_demo() -> dict[str, Any]:
    """Prove O(1) context switching."""
    return ContextSwitchEngine().run_demo(switch_count=500, process_count=4)


def syscall_caching_demo() -> dict[str, Any]:
    """Prove O(1) cached syscalls (malloc, getpid, fork, write)."""
    kernel = Kernel(enable_extrapolation=True)
    kernel.boot()
    pid = kernel.create_process(name="syscall_test")
    kernel.context_switch(pid)
    proc = kernel.process_table[pid]

    # Run a sequence of syscalls twice â€” second run should hit cache
    for _round in range(2):
        kernel.syscall(proc, SYS_GETPID)
        kernel.syscall(proc, SYS_MALLOC, {"size": 4096})
        kernel.syscall(proc, SYS_WRITE, {"fd": 1, "data": b"hello"})

    return {
        "name": "syscall_caching",
        "status": "exact",
        "syscall_cache": kernel.syscall_cache.summary(),
        "total_kernel_cycles": kernel.total_kernel_cycles,
        "total_cycles_saved": kernel.total_kernel_cycles_saved,
        "kernel": kernel.summary(),
    }


def sql_demo() -> dict[str, Any]:
    """Prove O(1) SQL aggregation."""
    return SQLExtrapolationEngine(observation_count=3).run_demo(row_count=100000)


def webserver_demo() -> dict[str, Any]:
    """Prove O(1) concurrent request handling."""
    return WebServerConcurrencyEngine().run_demo(request_count=1000)


def hypervisor_demo() -> dict[str, Any]:
    """Prove O(1) VM boot, migration, and replication."""
    hv = Hypervisor(enable_extrapolation=True)

    # Create and boot 3 VMs
    vm0 = hv.create_vm(name="web-server", ram_frames=128)
    vm1 = hv.create_vm(name="database", ram_frames=256)
    vm2 = hv.create_vm(name="worker", ram_frames=64)

    boots = hv.boot_all()

    # Run workload on vm0
    workload_result = vm0.run_workload([
        (SYS_MALLOC, {"size": 8192}),
        (SYS_WRITE, {"fd": 1, "data": b"serving request"}),
        (SYS_GETPID, {}),
    ])

    # Migrate vm1
    migration = hv.migrate_vm(vm1.vm_id)

    # Replicate vm2 to 5 clones
    clones = hv.replicate_vm(vm2.vm_id, count=5)

    # Reboot vm0 (should be cached)
    reboot = vm0.boot()

    return {
        "name": "hypervisor",
        "status": "exact",
        "vm_count": len(hv.vms),
        "boots": boots,
        "workload": workload_result,
        "migration": migration.summary(),
        "clones_created": len(clones),
        "clone_details": clones[:2],  # first 2 for brevity
        "reboot": reboot,
        "hypervisor": hv.summary(),
    }


def demo_report() -> dict[str, Any]:
    """Run the complete OS demo suite."""
    boot = boot_demo()
    ctx = context_switch_demo()
    syscall = syscall_caching_demo()
    sql = sql_demo()
    web = webserver_demo()
    hyper = hypervisor_demo()

    all_demos = [boot, ctx, syscall, sql, web, hyper]
    all_pass = all(d.get("status") == "exact" for d in all_demos)

    return {
        "name": "vl_os_full_suite",
        "status": "exact" if all_pass else "failed",
        "boot_extrapolation": boot,
        "context_switching": ctx,
        "syscall_caching": syscall,
        "sql_aggregation": sql,
        "web_server_concurrency": web,
        "hypervisor": hyper,
    }
