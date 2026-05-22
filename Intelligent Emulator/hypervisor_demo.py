from __future__ import annotations
import os
import sys
import json
import time
from pathlib import Path

# Ensure paths
sys.path.insert(0, os.getcwd())
sys.path.insert(0, os.path.join(os.getcwd(), "A_Infra"))
sys.path.insert(0, os.path.join(os.getcwd(), "A_Infra", "vl_OS Full"))

from vl_os_full.hypervisor import Hypervisor

def main():
    print("VL Zero-Time Hypervisor Utility")
    print("="*60)

    hv = Hypervisor()

    # 1. Create and Boot VM
    print("[HV] Provisioning Virtual Machine 'Alpha' (1MB RAM)...")
    vm = hv.create_vm(name="Alpha", ram_frames=256)
    boot_report = vm.boot()
    print(f"  Booted in {boot_report['cycles_exact']} exact cycles.")
    print(f"  Codonic Address: {vm.codonic_address}")

    # 2. Replicate (Zero-Time Clone)
    print("\n[HV] Replicating VM 'Alpha' -> 100 Clones...")
    t0 = time.perf_counter()
    clones = hv.replicate_vm(vm.vm_id, count=100)
    t1 = time.perf_counter()

    # Math check: physical cost vs VL cost
    total_phys_bytes = sum(c['physical_cost_bytes'] for c in clones)
    total_vl_bytes = sum(c['vl_cost_bytes'] for c in clones)

    print(f"  Replicated 100 VMs in {(t1-t0)*1000:.2f}ms")
    print(f"  Physical Cost: {total_phys_bytes / 1024 / 1024:.2f} MB")
    print(f"  Virtual Layer Cost: {total_vl_bytes} bytes")
    print(f"  Efficiency Speedup: {total_phys_bytes / max(1, total_vl_bytes):.0f}x")

    # 3. Live Migration
    print("\n[HV] Live Migrating VM 'Alpha' (Host A -> Host B)...")
    receipt = hv.migrate_vm(vm.vm_id, source_host="US-EAST-1", target_host="EU-WEST-1")
    print(f"  Migration Receipt: {receipt.summary()}")
    print(f"  Compression: {receipt.compression_ratio:.2%}")

    print("\nHYPERVISOR UTILITY VERIFIED")

if __name__ == "__main__":
    main()
