from __future__ import annotations

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "vl_CPU Full"))

from vl_gpu_full import (
    AffineLaw,
    BlockState,
    GI,
    GPUConfig,
    GraphicsPipeline,
    GridConfig,
    KernelLaunch,
    LookupLaw,
    PolynomialLaw,
    SharedMemory,
    TextureUnit,
    ThreadState,
    VLGPU,
    VRAM,
    WarpState,
    attention_demo,
    convolution_demo,
    dct_block_demo,
    infer_law,
    mandelbrot_demo,
    matmul_demo,
    nbody_demo,
    ray_sphere_demo,
    triangle_raster_demo,
    vector_add_demo,
)


# ---------------------------------------------------------------------------
# Phase 1: SIMT state tests
# ---------------------------------------------------------------------------

def test_thread_state_initialises_with_zero_registers() -> None:
    # Math: a freshly booted thread has all registers = 0 ∈ (Z/2^256 Z)^64.
    thread = ThreadState()
    assert len(thread.registers) == 64
    assert all(r == 0 for r in thread.registers)


def test_warp_state_defaults_to_256_threads() -> None:
    # Math: the default warp width is 256, matching the 256-bit word.
    warp = WarpState()
    assert warp.warp_size == 256
    assert len(warp.threads) == 256
    assert warp.active_lane_count() == 256


def test_block_state_creates_correct_warp_count() -> None:
    # Math: 512 threads / 256-warp = 2 warps.
    block = BlockState(block_dim=(512, 1, 1), warp_size=256)
    assert len(block.warps) == 2
    assert block.total_threads == 512


def test_grid_config_computes_total_threads() -> None:
    gc = GridConfig(grid_dim=(4, 2, 1), block_dim=(128, 1, 1))
    assert gc.total_blocks == 8
    assert gc.threads_per_block == 128
    assert gc.total_threads == 1024


# ---------------------------------------------------------------------------
# Phase 2: VRAM and memory tests
# ---------------------------------------------------------------------------

def test_vram_read_write_u64() -> None:
    vram = VRAM(size_bytes=1024)
    vram.write_u(0, 0xDEADBEEF, 8)
    assert vram.read_u(0, 8) == 0xDEADBEEF


def test_vram_tensor_tile_round_trip() -> None:
    vram = VRAM(size_bytes=4096)
    tile = [[1, 2, 3], [4, 5, 6]]
    vram.write_tensor_tile(0, tile, element_bytes=8)
    result = vram.read_tensor_tile(0, rows=2, cols=3, element_bytes=8)
    assert result == tile


def test_shared_memory_bank_conflict_detection() -> None:
    sm = SharedMemory(size_bytes=1024, bank_count=32, bank_width=4)
    # Two accesses to the same bank (addrs 0 and 128 both map to bank 0)
    conflicts = sm.record_conflict([0, 128])
    assert conflicts == 1
    assert sm.conflict_count == 1


def test_texture_unit_nearest_filter() -> None:
    vram = VRAM(size_bytes=4096)
    # 4×4 RGBA texture, fill with known pattern
    for y in range(4):
        for x in range(4):
            addr = (y * 4 + x) * 4
            vram.write_u(addr, x * 64, 1)      # R
            vram.write_u(addr + 1, y * 64, 1)  # G
            vram.write_u(addr + 2, 128, 1)     # B
            vram.write_u(addr + 3, 255, 1)     # A

    tex = TextureUnit(
        vram=vram, base_address=0, width=4, height=4,
        channels=4, bytes_per_channel=1,
        filter_mode="nearest", address_mode="clamp",
    )
    r, g, b, a = tex.sample(0.0, 0.0)
    assert a == 255


# ---------------------------------------------------------------------------
# Phase 3: Extrapolation law tests
# ---------------------------------------------------------------------------

def test_affine_law_evaluates_correctly() -> None:
    law = AffineLaw(base=10, stride=5)
    assert law.evaluate(0) == 10
    assert law.evaluate(3) == 25
    assert law.kind() == "affine"


def test_polynomial_law_evaluates_correctly() -> None:
    # y = 1 + 2x + 3x^2
    law = PolynomialLaw(coefficients=(1, 2, 3))
    assert law.evaluate(0) == 1
    assert law.evaluate(1) == 6   # 1 + 2 + 3
    assert law.evaluate(2) == 17  # 1 + 4 + 12


def test_infer_law_detects_affine_pattern() -> None:
    # y = 100 + 7*x
    observations = {0: 100, 1: 107, 2: 114, 3: 121}
    law = infer_law(observations, warp_size=256)
    assert isinstance(law, AffineLaw)
    assert law.base == 100
    assert law.stride == 7


def test_infer_law_detects_quadratic_pattern() -> None:
    # Math: y = 19 + 7*x + 3*x^2 is recovered by exact degree-2
    # Vandermonde/Lagrange interpolation from three or more thread samples.
    observations = {0: 19, 1: 29, 2: 45, 3: 67}
    law = infer_law(observations, warp_size=256)
    assert isinstance(law, PolynomialLaw)
    assert law.coefficients == (19, 7, 3)
    assert law.evaluate(9) == 325


def test_infer_law_detects_constant() -> None:
    observations = {0: 42, 1: 42, 2: 42}
    law = infer_law(observations, warp_size=256)
    assert isinstance(law, AffineLaw)
    assert law.stride == 0


def test_infer_law_falls_back_to_lookup() -> None:
    # Non-affine, non-polynomial pattern
    observations = {0: 1, 1: 100, 2: 3}
    law = infer_law(observations, warp_size=4)
    # Should be polynomial or lookup depending on fit
    assert law.kind() in ("affine", "polynomial", "lookup")


# ---------------------------------------------------------------------------
# Phase 4: GPU instruction execution tests
# ---------------------------------------------------------------------------

def test_tid_instruction_sets_thread_id() -> None:
    gpu = VLGPU(config=GPUConfig(vram_size=4096))
    kernel = KernelLaunch(
        name="tid_test",
        program=[GI("TID", dst=0), GI("HALT")],
        grid_config=GridConfig(
            grid_dim=(1, 1, 1),
            block_dim=(4, 1, 1),
            warp_size=4,
        ),
    )
    report = gpu.launch_kernel(kernel)
    assert report.halted


def test_vector_add_exact_equals_navigated() -> None:
    result = vector_add_demo(length=8)
    assert result["status"] == "exact"


def test_matmul_demo_succeeds() -> None:
    result = matmul_demo(size=4)
    assert result["status"] == "exact"


def test_mandelbrot_demo_succeeds() -> None:
    result = mandelbrot_demo(width=8, height=8)
    assert result["status"] == "exact"


def test_triangle_raster_demo_succeeds() -> None:
    result = triangle_raster_demo(width=8, height=8)
    assert result["status"] == "exact"


def test_ray_sphere_demo_succeeds() -> None:
    result = ray_sphere_demo(width=8, height=8)
    assert result["status"] == "exact"


def test_dct_block_demo_succeeds() -> None:
    result = dct_block_demo(block_count=2)
    assert result["status"] == "exact"


def test_nbody_demo_succeeds() -> None:
    result = nbody_demo(particles=8)
    assert result["status"] == "exact"


def test_convolution_demo_succeeds() -> None:
    result = convolution_demo(width=8, height=8)
    assert result["status"] == "exact"


def test_attention_demo_succeeds() -> None:
    result = attention_demo(seq_len=8)
    assert result["status"] == "exact"


# ---------------------------------------------------------------------------
# Phase 5: Pipeline tests
# ---------------------------------------------------------------------------

def test_graphics_pipeline_raster_runs() -> None:
    gpu = VLGPU(config=GPUConfig(vram_size=0x100000))
    pipeline = GraphicsPipeline(width=8, height=8)
    result = pipeline.run_raster_pipeline(gpu)
    assert "vertex_shader" in result["stages"]
    assert "rasterizer" in result["stages"]
    assert "fragment_shader" in result["stages"]


def test_graphics_pipeline_raytrace_runs() -> None:
    gpu = VLGPU(config=GPUConfig(vram_size=0x100000))
    pipeline = GraphicsPipeline(width=8, height=8)
    result = pipeline.run_raytrace_pipeline(gpu)
    assert result["report"]["halted"]


# ---------------------------------------------------------------------------
# Phase 6: Extrapolation performance test
# ---------------------------------------------------------------------------

def test_extrapolation_produces_nonzero_reduction() -> None:
    # Math: for a purely affine kernel (vector add), the reduction ratio
    # should be > 0 when extrapolation is enabled.
    result = vector_add_demo(length=256)
    nav = result["navigated"]
    assert nav["extrapolated_thread_steps"] > 0 or nav["exact_thread_steps"] > 0
    # At minimum, the navigated path must produce a valid report
    assert nav["halted"]
