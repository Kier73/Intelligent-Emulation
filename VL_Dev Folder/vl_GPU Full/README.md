# VL_GPU Full

`VL_GPU Full` is a standalone 256-bit Virtual Layer GPU that circumvents the need for hardware GPU silicon by using **spatial codonic extrapolation** to collapse SIMT thread-parallel workloads into mathematically derived end-states.

## Core Concept

A GPU runs the same instruction across N parallel threads.  VL's codonic navigation already collapses N temporal iterations into O(1).  The GPU extends this to **spatial** domains: instead of executing all W threads in a warp serially, the engine observes k ∈ {2,3} threads, derives an **offset law** (affine, polynomial, or lookup), and extrapolates the remaining W−k threads by evaluating the law.

$$\text{cost}_{\text{exact}} = O(W \cdot I) \quad\longrightarrow\quad \text{cost}_{\text{navigated}} = O(k \cdot I + W)$$

## Architecture

- **256-bit registers**, 64 per thread, 256 threads per warp (maximum)
- **SIMT hierarchy**: Grid → Block → Warp → Thread
- **Full ISA**: Inherits all CPU instructions + 40 GPU-specific instructions spanning:
  - SIMT identity & synchronisation
  - Texture sampling (2D, 3D, cubemap)
  - Rasterisation (edge functions, barycentric, depth, blend)
  - Ray tracing (ray generation, AABB/triangle intersection, BVH traversal)
  - Tensor/Neural (matmul, convolution, ReLU, softmax, layer norm, attention)
  - Video/Signal (DCT, IDCT, FFT, quantise)
  - Physics (N-body, SPH density, 3D stencil)
- **Graphics pipeline**: Vertex → Rasterise → Fragment → Output Merger
- **Ray tracing pipeline**: RayGen → BVH → Intersection → Shade

## Files

- [vl_gpu_full/gpu.py](vl_gpu_full/gpu.py) — VLGPU engine + ISA
- [vl_gpu_full/simt.py](vl_gpu_full/simt.py) — Thread/Warp/Block/Grid state
- [vl_gpu_full/vram.py](vl_gpu_full/vram.py) — VRAM, texture, framebuffer
- [vl_gpu_full/gpu_codonic.py](vl_gpu_full/gpu_codonic.py) — Spatial extrapolation
- [vl_gpu_full/pipeline.py](vl_gpu_full/pipeline.py) — Graphics pipeline stages
- [vl_gpu_full/gpu_programs.py](vl_gpu_full/gpu_programs.py) — Demo kernels

## Run

```powershell
python run_demo.py --pretty
pytest -q
```
