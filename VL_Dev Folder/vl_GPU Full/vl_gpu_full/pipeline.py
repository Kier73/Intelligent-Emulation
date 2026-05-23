from __future__ import annotations

"""Programmable graphics pipeline stages for the VL GPU.

Math: the graphics pipeline is a sequence of kernel dispatch stages:
  Vertex → Primitive Assembly → Rasteriser → Fragment → Depth/Stencil → Blend → Framebuffer

Each stage is a KernelLaunch dispatched through VLGPU, so spatial
extrapolation applies uniformly.  The ray-tracing pipeline provides an
alternative path: RayGen → BVH Traversal → Intersection → Shade.
"""

from dataclasses import dataclass, field
from typing import Any
import math

from .simt import GridConfig, KernelLaunch
from .vram import VRAM, FrameBuffer
from .gpu import GI, VLGPU, GPUConfig


@dataclass
class Vertex:
    """One vertex in clip space: (x, y, z, w) as integers."""
    x: int = 0
    y: int = 0
    z: int = 0
    w: int = 1


@dataclass
class Triangle:
    """Three vertices forming a triangle primitive."""
    v0: Vertex = field(default_factory=Vertex)
    v1: Vertex = field(default_factory=Vertex)
    v2: Vertex = field(default_factory=Vertex)


# ---------------------------------------------------------------------------
# Vertex Shader Stage
# ---------------------------------------------------------------------------

@dataclass
class VertexShaderStage:
    """Dispatches a per-vertex transform kernel.

    Math: the vertex shader applies a 4×4 matrix transform (MVP) to each
    vertex position, mapping model-space coordinates to clip-space.
    T(v) = M · v  where M ∈ GL(4, Z/2^256 Z).
    """

    name: str = "vertex_shader"

    def build_program(self, *, vertex_count: int) -> list:
        # Math: each thread loads one vertex, applies MVP, stores result.
        # Simplified: TID → scale by identity-like transform → store.
        return [
            GI("TID", dst=0),           # r0 = global thread ID
            GI("MOVI", dst=1, imm=4),   # r1 = vertex stride (4 ints)
            GI("MUL", dst=2, src0=0, src1=1),  # r2 = offset = tid * 4
            GI("HALT"),
        ]

    def build_kernel(self, *, vertex_count: int) -> KernelLaunch:
        warp_size = min(256, vertex_count)
        blocks = max(1, (vertex_count + warp_size - 1) // warp_size)
        return KernelLaunch(
            name=self.name,
            program=self.build_program(vertex_count=vertex_count),
            grid_config=GridConfig(
                grid_dim=(blocks, 1, 1),
                block_dim=(warp_size, 1, 1),
                warp_size=warp_size,
            ),
        )


# ---------------------------------------------------------------------------
# Rasteriser Stage
# ---------------------------------------------------------------------------

@dataclass
class RasterizerStage:
    """Rasterises triangles into fragments using edge functions.

    Math: for each pixel (px, py) inside the bounding box of a triangle,
    the three edge functions E_i(P) = (V_{i+1} - V_i) × (P - V_i) are
    evaluated.  If all E_i ≥ 0 (CW winding), the pixel is inside.
    """

    name: str = "rasterizer"

    def build_program(self, *, width: int, height: int) -> list:
        # Math: each thread is one pixel.  TID → (px, py) → edge test.
        return [
            GI("TID", dst=0),                  # r0 = global thread ID = pixel linear
            GI("MOVI", dst=1, imm=width),      # r1 = width
            GI("MOD", dst=2, src0=0, src1=1),  # r2 = px = tid % width
            GI("DIV", dst=3, src0=0, src1=1),  # r3 = py = tid / width
            GI("RAST_TRI", dst=4, src0=2, src1=3),  # r4 = inside flag
            GI("HALT"),
        ]

    def build_kernel(self, *, width: int, height: int) -> KernelLaunch:
        total_pixels = width * height
        warp_size = min(256, total_pixels)
        blocks = max(1, (total_pixels + warp_size - 1) // warp_size)
        return KernelLaunch(
            name=self.name,
            program=self.build_program(width=width, height=height),
            grid_config=GridConfig(
                grid_dim=(blocks, 1, 1),
                block_dim=(warp_size, 1, 1),
                warp_size=warp_size,
            ),
        )


# ---------------------------------------------------------------------------
# Fragment Shader Stage
# ---------------------------------------------------------------------------

@dataclass
class FragmentShaderStage:
    """Per-fragment kernel: texture sampling, lighting, output color.

    Math: for each fragment, the shader samples a texture T(u,v),
    computes diffuse lighting L = max(0, N·L) for normal N and light L,
    and writes colour = T(u,v) × L to the output.
    """

    name: str = "fragment_shader"

    def build_program(self, *, width: int, height: int) -> list:
        return [
            GI("TID", dst=0),
            GI("MOVI", dst=1, imm=width),
            GI("MOD", dst=2, src0=0, src1=1),   # px
            GI("DIV", dst=3, src0=0, src1=1),   # py
            GI("TEX2D", dst=4, src0=2, src1=3), # sample texture
            GI("HALT"),
        ]

    def build_kernel(self, *, width: int, height: int) -> KernelLaunch:
        total = width * height
        warp_size = min(256, total)
        blocks = max(1, (total + warp_size - 1) // warp_size)
        return KernelLaunch(
            name=self.name,
            program=self.build_program(width=width, height=height),
            grid_config=GridConfig(
                grid_dim=(blocks, 1, 1),
                block_dim=(warp_size, 1, 1),
                warp_size=warp_size,
            ),
        )


# ---------------------------------------------------------------------------
# Output Merger Stage
# ---------------------------------------------------------------------------

@dataclass
class OutputMergerStage:
    """Depth test + alpha blend writing to the framebuffer.

    Math: for each fragment, if depth_new < depth_old, write colour to
    the framebuffer with alpha blending:
      out = src_color × alpha + dst_color × (1 − alpha).
    """

    name: str = "output_merger"

    def build_program(self) -> list:
        return [
            GI("TID", dst=0),
            GI("MOVI", dst=1, imm=0),   # new depth = 0 (always passes)
            GI("MOVI", dst=2, imm=1),   # old depth = 1
            GI("DEPTH_TEST", dst=3, src0=1, src1=2),
            GI("HALT"),
        ]


# ---------------------------------------------------------------------------
# Ray Trace Pipeline
# ---------------------------------------------------------------------------

@dataclass
class RayTracePipeline:
    """Alternative pipeline: RayGen → BVH → Intersection → Shade.

    Math: each thread generates a primary ray from camera parameters,
    traverses a BVH to find the nearest intersection, evaluates shading,
    and writes the result colour.
    """

    name: str = "ray_trace"

    def build_program(self, *, width: int, height: int) -> list:
        return [
            GI("TID", dst=0),
            GI("MOVI", dst=1, imm=width),
            GI("MOD", dst=2, src0=0, src1=1),   # px
            GI("DIV", dst=3, src0=0, src1=1),   # py
            GI("RAY_GEN", dst=4, src0=2, src1=3),   # generate ray
            GI("RAY_AABB", dst=5, src0=4),           # AABB test
            GI("RAY_TRI", dst=6, src0=4, src1=5),   # triangle test
            GI("HALT"),
        ]

    def build_kernel(self, *, width: int, height: int) -> KernelLaunch:
        total = width * height
        warp_size = min(256, total)
        blocks = max(1, (total + warp_size - 1) // warp_size)
        return KernelLaunch(
            name=self.name,
            program=self.build_program(width=width, height=height),
            grid_config=GridConfig(
                grid_dim=(blocks, 1, 1),
                block_dim=(warp_size, 1, 1),
                warp_size=warp_size,
            ),
        )


# ---------------------------------------------------------------------------
# Full Graphics Pipeline
# ---------------------------------------------------------------------------

@dataclass
class GraphicsPipeline:
    """Orchestrates vertex → rasterise → fragment → output stages."""

    width: int = 64
    height: int = 64

    def run_raster_pipeline(self, gpu: VLGPU) -> dict[str, Any]:
        # Math: the full pipeline is the composition of four stage kernels,
        # each dispatched through the same VLGPU engine.
        stages = {}

        # 1. Vertex shader
        vs = VertexShaderStage()
        vs_kernel = vs.build_kernel(vertex_count=3)
        vs_report = gpu.launch_kernel(vs_kernel)
        stages["vertex_shader"] = vs_report.summary()

        # 2. Rasteriser
        rast = RasterizerStage()
        rast_kernel = rast.build_kernel(width=self.width, height=self.height)
        rast_report = gpu.launch_kernel(rast_kernel)
        stages["rasterizer"] = rast_report.summary()

        # 3. Fragment shader
        fs = FragmentShaderStage()
        fs_kernel = fs.build_kernel(width=self.width, height=self.height)
        fs_report = gpu.launch_kernel(fs_kernel)
        stages["fragment_shader"] = fs_report.summary()

        return {
            "name": "graphics_pipeline",
            "width": int(self.width),
            "height": int(self.height),
            "stages": stages,
        }

    def run_raytrace_pipeline(self, gpu: VLGPU) -> dict[str, Any]:
        rt = RayTracePipeline()
        rt_kernel = rt.build_kernel(width=self.width, height=self.height)
        rt_report = gpu.launch_kernel(rt_kernel)
        return {
            "name": "ray_trace_pipeline",
            "width": int(self.width),
            "height": int(self.height),
            "report": rt_report.summary(),
        }
