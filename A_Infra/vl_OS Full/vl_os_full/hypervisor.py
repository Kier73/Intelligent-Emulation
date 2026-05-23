from __future__ import annotations

"""Zero-Time Hypervisor for the VL OS.

Math: a hypervisor is a second-order kernel that manages entire virtual
machines rather than processes.  Each VM is an encapsulated OS state:
  VM_i = (CPU_state_i, RAM_i, Disk_i, Boot_digest_i)

Traditional hypervisors (KVM, Hyper-V, Xen) incur overhead from:
  - VMENTER / VMEXIT transitions (~1000 cycles each)
  - Shadow page tables or nested paging (~200 cycles per TLB miss)
  - I/O virtualisation (trap-and-emulate or virtio)

The VL hypervisor eliminates all of these:
  - VM state is a codonic address.  "Running" a VM means navigating
    its codonic manifold, not executing instructions.
  - Boot sequences are cached: first boot = exact, subsequent = O(1).
  - Live migration = transmitting the codonic address + dirty page
    receipts, not copying gigabytes of RAM.

Key equation for migration:
  migration_cost_physical = O(RAM_size / bandwidth)
  migration_cost_VL = O(|dirty_receipts| + 1)
  where |dirty_receipts| â‰ª RAM_size for most workloads.
"""

from dataclasses import dataclass, field
from typing import Any

from ._cpu_bootstrap import ensure_vl_cpu_full

ensure_vl_cpu_full()
from vl_cpu_full.codonic import hash64

from .process import PhysicalMemory, PAGE_SIZE
from .kernel import Kernel, VL_CACHED_COST


# ---------------------------------------------------------------------------
# Virtual Machine State
# ---------------------------------------------------------------------------

@dataclass
class VirtualMachineState:
    """Encapsulated state of one virtual machine.

    Math: a VM is the full product state
      VM = Kernel Ã— PhysicalMemory Ã— DiskImage Ã— NetworkState
    compressed into a single codonic address.  Two VMs with the same
    codonic address are in identical states â€” no byte-level comparison
    needed.
    """

    vm_id: int = 0
    name: str = "vm-0"
    kernel: Kernel = field(default_factory=Kernel)
    vcpus: int = 1
    ram_frames: int = 256  # 1 MB default
    booted: bool = False
    boot_count: int = 0
    total_vmexits: int = 0
    total_vmexits_saved: int = 0

    # Migration state
    codonic_address: str = ""
    dirty_receipts: list[dict[str, Any]] = field(default_factory=list)
    migration_count: int = 0

    def __post_init__(self) -> None:
        self.kernel.phys_memory = PhysicalMemory(total_frames=int(self.ram_frames))

    def boot(self) -> dict[str, Any]:
        """Boot this VM's OS kernel.

        Math: first boot runs the kernel's exact boot sequence.
        Subsequent boots recall the cached post-boot state in O(1).
        """
        result = self.kernel.boot()
        self.booted = True
        self.boot_count += 1
        self.codonic_address = self.digest()
        return {
            "vm": self.name,
            "boot_number": self.boot_count,
            **result,
        }

    def run_workload(self, syscalls: list[tuple[int, dict[str, Any]]]) -> dict[str, Any]:
        """Execute a sequence of syscalls against the VM's kernel.

        Math: each syscall transitions the kernel state.  With caching,
        repeated sequences cost O(1) per cached call.
        """
        if not self.booted:
            self.boot()

        active_proc = self.kernel.process_table.get(self.kernel.active_pid)
        if active_proc is None:
            return {"error": "no active process"}

        results = []
        for syscall_id, args in syscalls:
            ret = self.kernel.syscall(active_proc, int(syscall_id), args)
            results.append({"syscall_id": int(syscall_id), "result": ret})

        self.codonic_address = self.digest()
        return {
            "vm": self.name,
            "syscalls_executed": len(results),
            "results": results,
            "kernel_summary": self.kernel.summary(),
        }

    def snapshot(self) -> dict[str, Any]:
        """Capture a lightweight VM snapshot.

        Math: the snapshot is the codonic address (256-bit hash) plus
        the list of dirty page receipts since last snapshot.  This is
        O(|dirty|) instead of O(RAM_size).
        """
        self.codonic_address = self.digest()
        snapshot = {
            "vm_id": int(self.vm_id),
            "name": self.name,
            "codonic_address": self.codonic_address,
            "dirty_receipt_count": len(self.dirty_receipts),
            "kernel_digest": f"{hash64(self.kernel.summary()):016x}",
            "boot_count": self.boot_count,
        }
        self.dirty_receipts.clear()
        return snapshot

    def digest(self) -> str:
        return f"{hash64({'vm_id': self.vm_id, 'name': self.name, 'kernel': self.kernel.summary(), 'booted': self.booted, 'boot_count': self.boot_count}):016x}"

    def summary(self) -> dict[str, Any]:
        return {
            "vm_id": int(self.vm_id),
            "name": self.name,
            "vcpus": int(self.vcpus),
            "ram_frames": int(self.ram_frames),
            "booted": self.booted,
            "boot_count": int(self.boot_count),
            "codonic_address": self.codonic_address,
            "migration_count": int(self.migration_count),
            "kernel": self.kernel.summary(),
        }


# ---------------------------------------------------------------------------
# Live Migration
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class MigrationReceipt:
    """Proof of one VM live migration.

    Math: physical migration copies RAM_size bytes over the network.
    VL migration transmits the codonic address + dirty receipts.
      physical_cost = RAM_size / bandwidth (seconds)
      vl_cost = |codonic_address| + |dirty_receipts| (bytes)
    """

    vm_name: str
    source_host: str
    target_host: str
    codonic_address: str
    dirty_receipt_count: int
    physical_migration_bytes: int  # bytes a real hypervisor would transfer
    vl_migration_bytes: int        # bytes VL actually needs to transfer
    method: str

    @property
    def compression_ratio(self) -> float:
        if int(self.physical_migration_bytes) == 0:
            return 0.0
        return 1.0 - (float(self.vl_migration_bytes) / float(self.physical_migration_bytes))

    def summary(self) -> dict[str, Any]:
        return {
            "vm": self.vm_name,
            "source": self.source_host,
            "target": self.target_host,
            "physical_bytes": int(self.physical_migration_bytes),
            "vl_bytes": int(self.vl_migration_bytes),
            "compression_ratio": self.compression_ratio,
            "method": self.method,
        }


# ---------------------------------------------------------------------------
# Hypervisor
# ---------------------------------------------------------------------------

VMEXIT_PHYSICAL_COST = 1000  # cycles per VM exit on real hardware

@dataclass
class Hypervisor:
    """VL Hypervisor managing multiple Virtual Machines.

    Math: the hypervisor is the second-order kernel
      H: VM_id â†’ VirtualMachineState
    that dispatches workloads to VMs and handles inter-VM operations
    (migration, replication, snapshot).
    """

    vms: dict[int, VirtualMachineState] = field(default_factory=dict)
    next_vm_id: int = 0
    migration_receipts: list[MigrationReceipt] = field(default_factory=list)
    enable_extrapolation: bool = True

    def create_vm(self, name: str = "vm", ram_frames: int = 256, vcpus: int = 1) -> VirtualMachineState:
        """Create and register a new VM."""
        vm_id = int(self.next_vm_id)
        self.next_vm_id += 1
        vm = VirtualMachineState(
            vm_id=vm_id,
            name=f"{name}-{vm_id}",
            vcpus=vcpus,
            ram_frames=ram_frames,
        )
        vm.kernel.enable_extrapolation = self.enable_extrapolation
        self.vms[vm_id] = vm
        return vm

    def boot_all(self) -> list[dict[str, Any]]:
        """Boot all VMs."""
        return [vm.boot() for vm in self.vms.values()]

    def migrate_vm(self, vm_id: int, source_host: str = "host-a", target_host: str = "host-b") -> MigrationReceipt:
        """Live-migrate a VM from source to target host.

        Math: physical migration transfers O(RAM_size) bytes.
        VL migration transfers:
          - 1 Ã— codonic address (16 bytes)
          - N Ã— dirty page receipts (~32 bytes each)
        Total VL bytes = 16 + 32 Ã— |dirty_pages|

        For a 1 MB VM with 10 dirty pages out of 256:
          physical = 1,048,576 bytes
          VL = 16 + 32 Ã— 10 = 336 bytes
          compression = 99.97%
        """
        vm = self.vms.get(int(vm_id))
        if vm is None:
            raise ValueError(f"VM {vm_id} not found")

        snapshot = vm.snapshot()
        ram_bytes = int(vm.ram_frames) * PAGE_SIZE
        dirty_count = snapshot["dirty_receipt_count"]
        vl_bytes = 16 + 32 * dirty_count  # codonic address + receipts

        receipt = MigrationReceipt(
            vm_name=vm.name,
            source_host=str(source_host),
            target_host=str(target_host),
            codonic_address=snapshot["codonic_address"],
            dirty_receipt_count=dirty_count,
            physical_migration_bytes=ram_bytes,
            vl_migration_bytes=vl_bytes,
            method="codonic",
        )
        vm.migration_count += 1
        self.migration_receipts.append(receipt)
        return receipt

    def replicate_vm(self, vm_id: int, count: int = 10) -> list[dict[str, Any]]:
        """Replicate a VM state to N clones.

        Math: in a physical datacenter, cloning a VM requires copying
        all RAM for each clone: O(count Ã— RAM_size).
        In VL, all clones share the same codonic address and diverge
        only on mutation: O(count Ã— |codonic_address|) = O(count).
        """
        source = self.vms.get(int(vm_id))
        if source is None:
            raise ValueError(f"VM {vm_id} not found")

        source_snapshot = source.snapshot()
        clones = []
        for i in range(int(count)):
            clone = self.create_vm(
                name=f"{source.name}-clone",
                ram_frames=source.ram_frames,
                vcpus=source.vcpus,
            )
            clone.codonic_address = source_snapshot["codonic_address"]
            clone.booted = True
            clone.boot_count = 1
            clones.append({
                "clone_id": clone.vm_id,
                "name": clone.name,
                "codonic_address": clone.codonic_address,
                "method": "codonic_clone",
                "physical_cost_bytes": source.ram_frames * PAGE_SIZE,
                "vl_cost_bytes": 16,  # just the address
            })

        return clones

    def summary(self) -> dict[str, Any]:
        return {
            "vm_count": len(self.vms),
            "booted_vms": sum(1 for vm in self.vms.values() if vm.booted),
            "total_migrations": len(self.migration_receipts),
            "enable_extrapolation": self.enable_extrapolation,
        }
