
# VL_Emulation_Monolith_V0.1.0

This monolith combines the current CPU, GPU, compiler, and compute-node scaffold into one directly callable source bundle.
It is intentionally patchier than `VL_Perception`: core packages install in memory, while tests, docs, pyproject files, and scaffold resources are embedded for extraction.

## Commands

```powershell
python VL_Emulation_Monolith\VL_Emulation_Monolith_V0_1_0.py status
python VL_Emulation_Monolith\VL_Emulation_Monolith_V0_1_0.py smoke
python VL_Emulation_Monolith\VL_Emulation_Monolith_V0_1_0.py vm-smoke
python VL_Emulation_Monolith\VL_Emulation_Monolith_V0_1_0.py vm-rpc --packet-json "{\"command\":\"vm_create\",\"session_id\":\"agent_vm\"}" --pretty
python VL_Emulation_Monolith\VL_Emulation_Monolith_V0_1_0.py serve-stdio
python VL_Emulation_Monolith\VL_Emulation_Monolith_V0_1_0.py compile-source --source "x = 1`ny = x + 2`n"
python VL_Emulation_Monolith\VL_Emulation_Monolith_V0_1_0.py rpc-vector-add --left "[1,2]" --right "[3,4]"
python VL_Emulation_Monolith\VL_Emulation_Monolith_V0_1_0.py extract --target extracted_emulation_scaffold
```

The core installed packages are `vl_cpu_full`, `vl_gpu_full`, `vl_Compiler`, `vl_compute_node`, and the runtime-patched `vl_machine.substrate`.

## VM Substrate

`agent_vm_substrate_v0_1_0` adds in-process VM sessions with segmented `ram`, `vram`, `mmio`, and artifact metadata; explicit DMA; byte and i64 array reads/writes; CPU source loading/running; byte-backed `vector_add_i64` and `matmul_i64` kernels; and exact-shadow proof receipts under `VL_Emulation_Monolith/state/vm_receipts`.
