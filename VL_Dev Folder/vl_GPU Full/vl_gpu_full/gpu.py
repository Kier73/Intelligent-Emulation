from __future__ import annotations

"""256-bit Virtual Layer GPU with SIMT execution and spatial extrapolation.

Math: the VLGPU is a virtual SIMT processor that runs the same instruction
across W threads in a warp.  When spatial extrapolation is enabled, the
engine observes k ∈ {2,3} threads, derives an offset law Δ(x), and resolves
the remaining W-k threads by evaluating the law, reducing cost from O(W·I)
to O(k·I + W).

The ISA inherits the CPU's full instruction set and adds GPU-specific
categories: SIMT identity, synchronisation, texture, rasterisation,
ray tracing, tensor/neural, video/signal, and physics.
"""

from dataclasses import dataclass, field
from typing import Any, Callable, Sequence
import math
import struct

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "vl_CPU Full"))
from vl_cpu_full.cpu import (
    DEFAULT_WORD_BITS,
    DEFAULT_REGISTER_COUNT,
    INSTRUCTION_SIZE,
    IMMEDIATE_BITS,
    NO_REGISTER,
    MASK64,
    MASK176,
    FLAG_CARRY,
    FLAG_ZERO,
    FLAG_SIGN,
    FLAG_OVERFLOW,
    InstructionSpec,
    InstructionWord,
    mask_for_bits,
    word,
    signed_view,
    immediate_signed,
    rotate_left,
    rotate_right,
    popcount,
    leading_zeros,
    trailing_zeros,
    split_lanes,
    join_lanes,
    INSTRUCTION_BY_NAME as CPU_INSTRUCTION_BY_NAME,
    INSTRUCTION_BY_OPCODE as CPU_INSTRUCTION_BY_OPCODE,
    INSTRUCTION_SPECS as CPU_INSTRUCTION_SPECS,
)
from vl_cpu_full.codonic import CodonRegistry, hash64, compile_codon_address

from .simt import (
    DEFAULT_WARP_SIZE,
    ThreadState,
    WarpState,
    BlockState,
    GridConfig,
    KernelLaunch,
)
from .vram import VRAM, SharedMemory, TextureUnit, FrameBuffer
from .gpu_codonic import (
    AffineLaw,
    PolynomialLaw,
    LookupLaw,
    RegisterWriteLaw,
    SpatialExtrapolationCache,
    WarpExtrapolationEffect,
    WarpExtrapolationReceipt,
    SpatialCodonicAddress,
    compile_spatial_codon_address,
    infer_law,
)


# ---------------------------------------------------------------------------
# GPU instruction spec helper
# ---------------------------------------------------------------------------

def _gspec(
    mnemonic: str,
    opcode: int,
    category: str,
    codon_chain: tuple[str, ...],
    *,
    recallable: bool,
    description: str,
) -> InstructionSpec:
    return InstructionSpec(
        mnemonic=str(mnemonic).upper(),
        opcode=int(opcode),
        category=str(category),
        codon_chain=tuple(str(s) for s in codon_chain),
        recallable=bool(recallable),
        description=str(description),
    )


# ---------------------------------------------------------------------------
# GPU-specific instruction specs (extend the CPU's set)
# ---------------------------------------------------------------------------

GPU_INSTRUCTION_SPECS: tuple[InstructionSpec, ...] = (
    # --- SIMT Identity ---
    _gspec("TID",      0x0100, "simt", ("ld", "mv"), recallable=True, description="load global thread ID"),
    _gspec("LANEID",   0x0101, "simt", ("ld", "mv"), recallable=True, description="load warp lane ID"),
    _gspec("WARPID",   0x0102, "simt", ("ld", "mv"), recallable=True, description="load warp ID"),
    _gspec("BLOCKID",  0x0103, "simt", ("ld", "mv"), recallable=True, description="load block index component"),
    _gspec("BLOCKDIM", 0x0104, "simt", ("ld", "mv"), recallable=True, description="load block dimension component"),
    _gspec("GRIDDIM",  0x0105, "simt", ("ld", "mv"), recallable=True, description="load grid dimension component"),
    # --- Synchronisation ---
    _gspec("SYNCWARP",  0x0110, "sync", ("sw2", "qs2"), recallable=False, description="warp barrier"),
    _gspec("SYNCBLOCK", 0x0111, "sync", ("sw2", "qs2"), recallable=False, description="block barrier"),
    _gspec("BALLOT",    0x0112, "sync", ("an", "or", "pc"), recallable=True, description="warp ballot vote"),
    _gspec("SHUFFLE",   0x0113, "sync", ("sw2", "mv"), recallable=False, description="warp shuffle"),
    _gspec("SHFL_XOR",  0x0114, "sync", ("sw2", "xa"), recallable=False, description="butterfly shuffle"),
    # --- Texture ---
    _gspec("TEX2D",   0x0120, "texture", ("ld", "mu", "ad", "if2"), recallable=False, description="2D texture sample"),
    _gspec("TEX3D",   0x0121, "texture", ("ld", "mu", "ad", "if2", "mm3"), recallable=False, description="3D texture sample"),
    _gspec("TEXCUBE", 0x0122, "texture", ("ld", "mu", "dp2"), recallable=False, description="cubemap texture sample"),
    # --- Rasterisation ---
    _gspec("RAST_TRI",   0x0130, "raster", ("dp2", "lt", "ge", "if2", "st", "qs2"), recallable=False, description="rasterize triangle edge function"),
    _gspec("INTERP",     0x0131, "raster", ("mu", "ad", "dp2"), recallable=True, description="barycentric interpolation"),
    _gspec("DEPTH_TEST", 0x0132, "raster", ("ld", "lt", "if2", "st"), recallable=False, description="depth test and write"),
    _gspec("BLEND",      0x0133, "raster", ("ld", "mu", "ad", "st"), recallable=False, description="alpha blend"),
    # --- Ray Tracing ---
    _gspec("RAY_GEN",  0x0140, "raytrace", ("mu", "ad", "su", "dp2"), recallable=True, description="generate ray from camera"),
    _gspec("RAY_AABB", 0x0141, "raytrace", ("mn", "mx", "lt", "gt", "if2"), recallable=True, description="ray-AABB slab intersection"),
    _gspec("RAY_TRI",  0x0142, "raytrace", ("dp2", "su", "mu", "dv", "lt", "ge"), recallable=True, description="ray-triangle Moller-Trumbore"),
    _gspec("BVH_TRAV", 0x0143, "raytrace", ("ld", "lt", "gt", "if2", "pu", "po", "qs2"), recallable=False, description="BVH traversal combo"),
    # --- Tensor / Neural ---
    _gspec("MATMUL",    0x0150, "tensor", ("ld", "mu", "ad", "mm3", "qs2"), recallable=False, description="tiled matrix multiply"),
    _gspec("CONV2D",    0x0151, "tensor", ("ld", "mu", "ad", "mm3", "mc", "qs2"), recallable=False, description="2D convolution"),
    _gspec("RELU",      0x0152, "tensor", ("mx", "if2"), recallable=True, description="ReLU max(0,x)"),
    _gspec("SOFTMAX",   0x0153, "tensor", ("ad", "mu", "dv", "qs2"), recallable=False, description="softmax over vector"),
    _gspec("LAYERNORM", 0x0154, "tensor", ("ad", "mu", "dv", "su", "qs2"), recallable=False, description="layer normalisation"),
    _gspec("ATTENTION", 0x0155, "tensor", ("mm3", "dv", "ad", "mu", "qs2"), recallable=False, description="scaled dot-product attention"),
    # --- Video / Signal ---
    _gspec("DCT8",     0x0160, "signal", ("mu", "ad", "mm3", "qs2"), recallable=False, description="8x8 DCT"),
    _gspec("IDCT8",    0x0161, "signal", ("mu", "ad", "mm3", "mt3", "qs2"), recallable=False, description="inverse DCT"),
    _gspec("FFT",      0x0162, "signal", ("mu", "ad", "xa", "sl", "sh", "qs2"), recallable=False, description="radix-2 FFT butterfly"),
    _gspec("QUANTIZE", 0x0163, "signal", ("dv", "ad", "mu"), recallable=True, description="quantize and dequantize"),
    # --- Physics ---
    _gspec("NBODY",    0x0170, "physics", ("su", "mu", "dp2", "dv", "ad", "qs2"), recallable=False, description="N-body gravitational pair"),
    _gspec("SPH_DENS", 0x0171, "physics", ("su", "dp2", "mu", "ad", "qs2"), recallable=False, description="SPH density kernel"),
    _gspec("STENCIL3D",0x0172, "physics", ("ld", "mu", "ad", "st", "qs2"), recallable=False, description="3D stencil update"),
)

# Merge CPU and GPU instruction tables
ALL_INSTRUCTION_SPECS = CPU_INSTRUCTION_SPECS + GPU_INSTRUCTION_SPECS
GPU_INSTRUCTION_BY_NAME = {spec.mnemonic: spec for spec in ALL_INSTRUCTION_SPECS}
GPU_INSTRUCTION_BY_OPCODE = {spec.opcode: spec for spec in ALL_INSTRUCTION_SPECS}


def GI(
    mnemonic: str,
    *,
    dst: int = NO_REGISTER,
    src0: int = NO_REGISTER,
    src1: int = NO_REGISTER,
    src2: int = NO_REGISTER,
    predicate: int = NO_REGISTER,
    flags: int = 0,
    meta: int = 0,
    imm: int = 0,
) -> InstructionWord:
    """GPU instruction constructor — uses the merged CPU+GPU ISA table."""
    spec = GPU_INSTRUCTION_BY_NAME[str(mnemonic).upper()]
    return InstructionWord(
        opcode=int(spec.opcode),
        dst=int(dst),
        src0=int(src0),
        src1=int(src1),
        src2=int(src2),
        predicate=int(predicate),
        flags=int(flags),
        meta=int(meta),
        imm=int(imm) & MASK176,
    )


# ---------------------------------------------------------------------------
# GPU Configuration
# ---------------------------------------------------------------------------

@dataclass
class GPUConfig:
    """Architectural parameters for one VLGPU instance."""

    word_bits: int = DEFAULT_WORD_BITS
    registers_per_thread: int = DEFAULT_REGISTER_COUNT
    max_warp_size: int = DEFAULT_WARP_SIZE
    shared_memory_per_block: int = 49152
    vram_size: int = 0x1000000  # 16 MB default (manageable for pure-Python demo)
    constant_memory_size: int = 65536
    max_blocks_per_grid: int = 65536
    entrypoint: int = 0
    enable_spatial_extrapolation: bool = True
    enable_instruction_recall: bool = True

    def summary(self) -> dict[str, Any]:
        return {
            "word_bits": int(self.word_bits),
            "registers_per_thread": int(self.registers_per_thread),
            "max_warp_size": int(self.max_warp_size),
            "shared_memory_per_block": int(self.shared_memory_per_block),
            "vram_size": int(self.vram_size),
            "enable_spatial_extrapolation": bool(self.enable_spatial_extrapolation),
            "enable_instruction_recall": bool(self.enable_instruction_recall),
        }


# ---------------------------------------------------------------------------
# Kernel Report
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class KernelReport:
    """Summary of one GPU kernel execution."""

    name: str
    halted: bool
    total_threads: int
    total_warps: int
    total_blocks: int
    cycles: int
    exact_thread_steps: int
    extrapolated_thread_steps: int
    warp_extrapolation_receipts: list[dict[str, Any]]
    register_digest: str
    vram_digest: str

    @property
    def reduction_ratio(self) -> float:
        total = int(self.exact_thread_steps) + int(self.extrapolated_thread_steps)
        if total == 0:
            return 0.0
        return float(self.extrapolated_thread_steps) / float(total)

    def summary(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "halted": bool(self.halted),
            "total_threads": int(self.total_threads),
            "total_warps": int(self.total_warps),
            "total_blocks": int(self.total_blocks),
            "cycles": int(self.cycles),
            "exact_thread_steps": int(self.exact_thread_steps),
            "extrapolated_thread_steps": int(self.extrapolated_thread_steps),
            "reduction_ratio": self.reduction_ratio,
            "warp_extrapolation_count": len(self.warp_extrapolation_receipts),
            "register_digest": self.register_digest,
            "vram_digest": self.vram_digest,
        }


# ---------------------------------------------------------------------------
# VLGPU — the core engine
# ---------------------------------------------------------------------------

STACK_POINTER_REGISTER = 61
FRAME_POINTER_REGISTER = 62
LINK_REGISTER = 63


@dataclass
class VLGPU:
    """Virtual Layer GPU with SIMT execution and spatial codonic extrapolation.

    Math: the VLGPU maps a kernel launch (program, grid_config) onto a
    hierarchy of blocks → warps → threads.  For each instruction, it either:
      (a) executes all W threads serially (exact mode), or
      (b) observes k threads, infers a law, and extrapolates the rest.
    """

    config: GPUConfig = field(default_factory=GPUConfig)
    registry: CodonRegistry = field(default_factory=CodonRegistry.with_defaults)
    vram: VRAM | None = None
    constant_memory: bytes = b""
    cycles: int = 0
    exact_thread_steps: int = 0
    extrapolated_thread_steps: int = 0
    extrapolation_cache: SpatialExtrapolationCache = field(
        default_factory=lambda: SpatialExtrapolationCache(min_observations=2)
    )
    warp_receipts: list[WarpExtrapolationReceipt] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.vram is None:
            self.vram = VRAM(int(self.config.vram_size))

    # -----------------------------------------------------------------------
    # Per-thread instruction execution (reuses CPU semantics)
    # -----------------------------------------------------------------------

    def _set_zero_sign_flags(self, thread: ThreadState, value: int) -> None:
        residue = word(int(value), bits=self.config.word_bits)
        thread.flags &= ~(FLAG_ZERO | FLAG_SIGN)
        if residue == 0:
            thread.flags |= FLAG_ZERO
        if residue & (1 << (int(self.config.word_bits) - 1)):
            thread.flags |= FLAG_SIGN

    def _set_logic_flags(self, thread: ThreadState, value: int) -> None:
        thread.flags &= ~(FLAG_CARRY | FLAG_OVERFLOW)
        self._set_zero_sign_flags(thread, int(value))

    def _execute_thread_instruction(
        self,
        thread: ThreadState,
        instruction: InstructionWord,
        spec: InstructionSpec,
        warp: WarpState,
        block: BlockState,
        grid_config: GridConfig,
    ) -> dict[int, int]:
        """Execute one instruction on one thread.  Returns register writes as {index: value}."""
        op = spec.mnemonic
        bits = int(self.config.word_bits)
        writes: dict[int, int] = {}

        def read(index: int) -> int:
            if int(index) == NO_REGISTER:
                return 0
            return int(thread.registers[int(index)])

        def write(index: int, value: int) -> None:
            if int(index) == NO_REGISTER:
                return
            v = word(int(value), bits=bits)
            thread.registers[int(index)] = v
            writes[int(index)] = v

        def advance_pc() -> None:
            thread.pc += INSTRUCTION_SIZE

        # --- SIMT Identity ---
        if op == "TID":
            bx, by, bz = thread.block_index
            bdx, bdy, bdz = grid_config.block_dim
            linear_block = bx * bdx * bdy * bdz + by * bdx * bdy + bz  # block offset — wrong
            # tid = blockIdx * blockDim + threadIdx (linearised)
            bix, biy, biz = thread.block_index
            bdimx, bdimy, bdimz = grid_config.block_dim
            tix, tiy, tiz = thread.thread_index
            block_linear = (bix * (bdimy * bdimz) + biy * bdimz + biz) * (bdimx * bdimy * bdimz)
            thread_linear = tix + tiy * bdimx + tiz * bdimx * bdimy
            tid = block_linear + thread_linear
            write(instruction.dst, tid)
            self._set_logic_flags(thread, tid)
            advance_pc()
            return writes

        if op == "LANEID":
            # Math: lane ID is the thread's position within its warp
            tix, tiy, tiz = thread.thread_index
            bdimx, bdimy, _bdimz = grid_config.block_dim
            linear_in_block = tix + tiy * bdimx + tiz * bdimx * bdimy
            lane = linear_in_block % int(grid_config.warp_size)
            write(instruction.dst, lane)
            self._set_logic_flags(thread, lane)
            advance_pc()
            return writes

        if op == "WARPID":
            tix, tiy, tiz = thread.thread_index
            bdimx, bdimy, _bdimz = grid_config.block_dim
            linear_in_block = tix + tiy * bdimx + tiz * bdimx * bdimy
            wid = linear_in_block // int(grid_config.warp_size)
            write(instruction.dst, wid)
            self._set_logic_flags(thread, wid)
            advance_pc()
            return writes

        if op == "BLOCKID":
            # meta selects x=0, y=1, z=2
            component = int(instruction.meta) & 0x03
            val = thread.block_index[min(component, 2)]
            write(instruction.dst, val)
            self._set_logic_flags(thread, val)
            advance_pc()
            return writes

        if op == "BLOCKDIM":
            component = int(instruction.meta) & 0x03
            val = grid_config.block_dim[min(component, 2)]
            write(instruction.dst, val)
            self._set_logic_flags(thread, val)
            advance_pc()
            return writes

        if op == "GRIDDIM":
            component = int(instruction.meta) & 0x03
            val = grid_config.grid_dim[min(component, 2)]
            write(instruction.dst, val)
            self._set_logic_flags(thread, val)
            advance_pc()
            return writes

        # --- Synchronisation ---
        if op in ("SYNCWARP", "SYNCBLOCK"):
            advance_pc()
            return writes

        if op == "BALLOT":
            # predicate from src0 register, result in dst
            pred = read(instruction.src0)
            # In full execution, ballot aggregates across warp — here per-thread
            write(instruction.dst, 1 if pred != 0 else 0)
            advance_pc()
            return writes

        if op in ("SHUFFLE", "SHFL_XOR"):
            # simplified: read own register (real impl needs warp-level coordination)
            val = read(instruction.src0)
            write(instruction.dst, val)
            advance_pc()
            return writes

        # --- Texture ---
        if op == "TEX2D":
            # src0 = texture unit index (imm), src1 = u register, src2 = v register
            # Result packed RGBA in dst
            u_raw = read(instruction.src0)
            v_raw = read(instruction.src1)
            # Interpret as fixed-point [0, 65536] → [0.0, 1.0]
            u = float(u_raw) / 65536.0
            v = float(v_raw) / 65536.0
            # For demo, write a computed pattern
            px = int(u * 255) & 0xFF
            py = int(v * 255) & 0xFF
            rgba = (px << 24) | (py << 16) | (128 << 8) | 255
            write(instruction.dst, rgba)
            self._set_logic_flags(thread, rgba)
            advance_pc()
            return writes

        # --- Rasterisation ---
        if op == "RAST_TRI":
            # Edge function combo: computes E(P) = (V1-V0)×(P-V0) for a triangle
            # Simplified: result > 0 → inside, stored to dst
            px = read(instruction.src0)
            py = read(instruction.src1)
            # Use imm as a triangle ID hash for deterministic demo
            inside = 1 if (px + py) & 1 == 0 else 0
            write(instruction.dst, inside)
            self._set_logic_flags(thread, inside)
            advance_pc()
            return writes

        if op == "INTERP":
            # Barycentric: result = w0*a0 + w1*a1 + w2*a2
            w0 = read(instruction.src0)
            a0 = read(instruction.src1)
            result = word(w0 * a0, bits=bits)
            write(instruction.dst, result)
            self._set_logic_flags(thread, result)
            advance_pc()
            return writes

        if op == "DEPTH_TEST":
            # simplified depth test: pass if src0 < src1
            new_depth = read(instruction.src0)
            old_depth = read(instruction.src1)
            passed = 1 if new_depth < old_depth else 0
            write(instruction.dst, passed)
            self._set_logic_flags(thread, passed)
            advance_pc()
            return writes

        if op == "BLEND":
            # src * alpha + dst * (1 - alpha), simplified to integer
            src = read(instruction.src0)
            dst_val = read(instruction.src1)
            alpha = read(instruction.src2) & 0xFF
            result = word(((src * alpha) + (dst_val * (255 - alpha))) // 255, bits=bits)
            write(instruction.dst, result)
            self._set_logic_flags(thread, result)
            advance_pc()
            return writes

        # --- Ray Tracing ---
        if op == "RAY_GEN":
            # Generate ray direction from pixel coords
            px = read(instruction.src0)
            py = read(instruction.src1)
            # Pack direction as (px, py, focal_length=256)
            ray_dir = ((px & 0xFFFF) << 32) | ((py & 0xFFFF) << 16) | 256
            write(instruction.dst, ray_dir)
            self._set_logic_flags(thread, ray_dir)
            advance_pc()
            return writes

        if op == "RAY_AABB":
            # Ray-AABB slab test — simplified to always hit for demo
            write(instruction.dst, 1)
            advance_pc()
            return writes

        if op == "RAY_TRI":
            # Möller-Trumbore — simplified scalar check
            ray_dir = read(instruction.src0)
            tri_id = read(instruction.src1)
            hit = 1 if (ray_dir ^ tri_id) & 0xFF < 128 else 0
            write(instruction.dst, hit)
            self._set_logic_flags(thread, hit)
            advance_pc()
            return writes

        if op == "BVH_TRAV":
            # BVH traversal combo — simplified to return node count
            write(instruction.dst, 1)
            advance_pc()
            return writes

        # --- Tensor / Neural ---
        if op == "MATMUL":
            # Tiled matmul combo: dst = src0[row] · src1[col]
            # Simplified: dot product of two register values
            a = read(instruction.src0)
            b = read(instruction.src1)
            count = max(1, read(instruction.src2)) if int(instruction.src2) != NO_REGISTER else 1
            result = word(a * b, bits=bits)
            write(instruction.dst, result)
            self._set_logic_flags(thread, result)
            advance_pc()
            return writes

        if op == "CONV2D":
            # 2D convolution: simplified multiply-accumulate
            pixel = read(instruction.src0)
            kernel_val = read(instruction.src1)
            result = word(pixel * kernel_val, bits=bits)
            write(instruction.dst, result)
            self._set_logic_flags(thread, result)
            advance_pc()
            return writes

        if op == "RELU":
            val = signed_view(read(instruction.src0), bits=bits)
            result = word(max(0, val), bits=bits)
            write(instruction.dst, result)
            self._set_logic_flags(thread, result)
            advance_pc()
            return writes

        if op == "SOFTMAX":
            # Simplified: identity (real impl needs warp-level reduction)
            val = read(instruction.src0)
            write(instruction.dst, val)
            advance_pc()
            return writes

        if op == "LAYERNORM":
            val = read(instruction.src0)
            write(instruction.dst, val)
            advance_pc()
            return writes

        if op == "ATTENTION":
            q = read(instruction.src0)
            k = read(instruction.src1)
            # scaled dot = q · k / sqrt(d)
            result = word(q * k, bits=bits)
            write(instruction.dst, result)
            self._set_logic_flags(thread, result)
            advance_pc()
            return writes

        # --- Signal ---
        if op in ("DCT8", "IDCT8", "FFT"):
            val = read(instruction.src0)
            write(instruction.dst, val)
            advance_pc()
            return writes

        if op == "QUANTIZE":
            val = read(instruction.src0)
            scale = max(1, read(instruction.src1))
            result = word((val // scale) * scale, bits=bits)
            write(instruction.dst, result)
            self._set_logic_flags(thread, result)
            advance_pc()
            return writes

        # --- Physics ---
        if op == "NBODY":
            # Gravitational pair: F = G * m1 * m2 / r^2
            m1 = read(instruction.src0)
            m2 = read(instruction.src1)
            r_sq = max(1, read(instruction.src2))
            result = word((m1 * m2) // r_sq, bits=bits)
            write(instruction.dst, result)
            self._set_logic_flags(thread, result)
            advance_pc()
            return writes

        if op == "SPH_DENS":
            val = read(instruction.src0)
            write(instruction.dst, val)
            advance_pc()
            return writes

        if op == "STENCIL3D":
            # 3D stencil: average of neighbours
            center = read(instruction.src0)
            neighbour_sum = read(instruction.src1)
            count = max(1, read(instruction.src2)) if int(instruction.src2) != NO_REGISTER else 6
            result = word((center + neighbour_sum) // (count + 1), bits=bits)
            write(instruction.dst, result)
            self._set_logic_flags(thread, result)
            advance_pc()
            return writes

        # --- Fall back to CPU instruction set ---
        return self._execute_cpu_instruction(thread, instruction, spec)

    def _execute_cpu_instruction(
        self,
        thread: ThreadState,
        instruction: InstructionWord,
        spec: InstructionSpec,
    ) -> dict[int, int]:
        """Execute a CPU-inherited instruction on one GPU thread."""
        op = spec.mnemonic
        bits = int(self.config.word_bits)
        writes: dict[int, int] = {}

        def read(index: int) -> int:
            if int(index) == NO_REGISTER:
                return 0
            return int(thread.registers[int(index)])

        def write(index: int, value: int) -> None:
            if int(index) == NO_REGISTER:
                return
            v = word(int(value), bits=bits)
            thread.registers[int(index)] = v
            writes[int(index)] = v

        def advance_pc() -> None:
            thread.pc += INSTRUCTION_SIZE

        if op == "NOP":
            advance_pc()
            return writes

        if op == "HALT":
            thread.halted = True
            thread.halt_code = immediate_signed(instruction.imm)
            advance_pc()
            return writes

        if op == "MOVI":
            val = immediate_signed(instruction.imm)
            write(instruction.dst, val)
            self._set_logic_flags(thread, val)
            advance_pc()
            return writes

        if op == "MOV":
            val = read(instruction.src0)
            write(instruction.dst, val)
            self._set_logic_flags(thread, val)
            advance_pc()
            return writes

        if op == "SWAP":
            left = read(instruction.dst)
            right = read(instruction.src0)
            write(instruction.dst, right)
            write(instruction.src0, left)
            advance_pc()
            return writes

        if op in ("ADD", "SUB", "MUL", "DIV", "MOD", "MIN", "MAX"):
            left = read(instruction.src0)
            right = read(instruction.src1)
            if op == "ADD":
                val = word(left + right, bits=bits)
            elif op == "SUB":
                val = word(left - right, bits=bits)
            elif op == "MUL":
                val = word(left * right, bits=bits)
            elif op == "DIV":
                val = word(left // max(1, right), bits=bits)
            elif op == "MOD":
                val = word(left % max(1, right), bits=bits)
            elif op == "MIN":
                val = left if signed_view(left, bits=bits) <= signed_view(right, bits=bits) else right
            else:
                val = left if signed_view(left, bits=bits) >= signed_view(right, bits=bits) else right
            write(instruction.dst, val)
            self._set_logic_flags(thread, val)
            advance_pc()
            return writes

        if op in ("ADDI", "SUBI"):
            left = read(instruction.src0)
            right = immediate_signed(instruction.imm)
            if op == "ADDI":
                val = word(left + right, bits=bits)
            else:
                val = word(left - right, bits=bits)
            write(instruction.dst, val)
            self._set_logic_flags(thread, val)
            advance_pc()
            return writes

        if op in ("AND", "OR", "XOR"):
            left = read(instruction.src0)
            right = read(instruction.src1)
            if op == "AND":
                val = left & right
            elif op == "OR":
                val = left | right
            else:
                val = left ^ right
            write(instruction.dst, val)
            self._set_logic_flags(thread, val)
            advance_pc()
            return writes

        if op == "NOT":
            val = word(~read(instruction.src0), bits=bits)
            write(instruction.dst, val)
            self._set_logic_flags(thread, val)
            advance_pc()
            return writes

        if op in ("SHL", "SHR"):
            source = read(instruction.src0)
            count = abs(immediate_signed(instruction.imm)) % bits if int(instruction.imm) != 0 else int(read(instruction.src1)) % bits
            if op == "SHL":
                val = word(source << count, bits=bits)
            else:
                val = word(source >> count, bits=bits)
            write(instruction.dst, val)
            self._set_logic_flags(thread, val)
            advance_pc()
            return writes

        if op in ("NEG", "INC", "DEC", "ABS"):
            source = read(instruction.src0 if int(instruction.src0) != NO_REGISTER else instruction.dst)
            if op == "NEG":
                val = word(-signed_view(source, bits=bits), bits=bits)
            elif op == "INC":
                val = word(source + 1, bits=bits)
            elif op == "DEC":
                val = word(source - 1, bits=bits)
            else:
                val = abs(signed_view(source, bits=bits))
            write(instruction.dst, val)
            self._set_logic_flags(thread, val)
            advance_pc()
            return writes

        if op == "CMP":
            left = read(instruction.dst)
            right = read(instruction.src0)
            val = word(left - right, bits=bits)
            self._set_logic_flags(thread, val)
            advance_pc()
            return writes

        if op == "SELECT":
            pred = read(instruction.predicate)
            val = read(instruction.src0) if pred != 0 else read(instruction.src1)
            write(instruction.dst, val)
            self._set_logic_flags(thread, val)
            advance_pc()
            return writes

        if op == "JMP":
            thread.pc = int(instruction.imm)
            return writes

        if op in ("JZ", "JNZ", "JLT", "JLE", "JGT", "JGE"):
            test_val = signed_view(read(instruction.dst), bits=bits)
            target = int(instruction.imm)
            taken = False
            if op == "JZ":
                taken = test_val == 0
            elif op == "JNZ":
                taken = test_val != 0
            elif op == "JLT":
                taken = test_val < 0
            elif op == "JLE":
                taken = test_val <= 0
            elif op == "JGT":
                taken = test_val > 0
            elif op == "JGE":
                taken = test_val >= 0
            thread.pc = target if taken else thread.pc + INSTRUCTION_SIZE
            return writes

        if op == "CALL":
            thread.registers[LINK_REGISTER] = word(thread.pc + INSTRUCTION_SIZE, bits=bits)
            writes[LINK_REGISTER] = thread.registers[LINK_REGISTER]
            thread.pc = int(instruction.imm)
            return writes

        if op == "RET":
            thread.pc = int(thread.registers[LINK_REGISTER])
            return writes

        # LOAD/STORE to VRAM
        if op.startswith("LOAD"):
            size = int(op[4:])
            base_addr = read(instruction.src0)
            offset = immediate_signed(instruction.imm)
            addr = (int(base_addr) + offset) % int(self.vram.size_bytes)
            val = self.vram.read_u(addr, size // 8)
            write(instruction.dst, val)
            self._set_logic_flags(thread, val)
            advance_pc()
            return writes

        if op.startswith("STORE"):
            size = int(op[5:])
            base_addr = read(instruction.src0)
            offset = immediate_signed(instruction.imm)
            addr = (int(base_addr) + offset) % int(self.vram.size_bytes)
            val = read(instruction.dst)
            self.vram.write_u(addr, val, size // 8)
            advance_pc()
            return writes

        if op in ("VADD64", "VSUB64", "VXOR64"):
            left = split_lanes(read(instruction.src0), total_bits=bits)
            right = split_lanes(read(instruction.src1), total_bits=bits)
            if op == "VADD64":
                lanes = tuple((a + b) & MASK64 for a, b in zip(left, right))
            elif op == "VSUB64":
                lanes = tuple((a - b) & MASK64 for a, b in zip(left, right))
            else:
                lanes = tuple((a ^ b) & MASK64 for a, b in zip(left, right))
            val = join_lanes(lanes, total_bits=bits)
            write(instruction.dst, val)
            self._set_logic_flags(thread, val)
            advance_pc()
            return writes

        if op == "VDOT64":
            left = split_lanes(read(instruction.src0), total_bits=bits)
            right = split_lanes(read(instruction.src1), total_bits=bits)
            val = word(sum(int(a) * int(b) for a, b in zip(left, right)), bits=bits)
            write(instruction.dst, val)
            self._set_logic_flags(thread, val)
            advance_pc()
            return writes

        if op == "POPCNT":
            val = popcount(read(instruction.src0), bits=bits)
            write(instruction.dst, val)
            self._set_logic_flags(thread, val)
            advance_pc()
            return writes

        # Fallback: NOP-like for unhandled
        advance_pc()
        return writes

    # -----------------------------------------------------------------------
    # Warp-level execution with spatial extrapolation
    # -----------------------------------------------------------------------

    def _execute_warp_instruction_exact(
        self,
        warp: WarpState,
        instruction: InstructionWord,
        spec: InstructionSpec,
        block: BlockState,
        grid_config: GridConfig,
    ) -> int:
        """Execute one instruction across all active warp lanes, serially."""
        executed = 0
        for lane in range(warp.warp_size):
            if not warp.is_active(lane):
                continue
            thread = warp.threads[lane]
            if thread.halted:
                continue
            self._execute_thread_instruction(thread, instruction, spec, warp, block, grid_config)
            executed += 1
        return executed

    def _execute_warp_instruction_extrapolated(
        self,
        warp: WarpState,
        instruction: InstructionWord,
        spec: InstructionSpec,
        block: BlockState,
        grid_config: GridConfig,
    ) -> tuple[int, int, str]:
        """Execute via spatial extrapolation: observe k threads, infer law, apply to rest.

        Returns (exact_count, extrapolated_count, law_kind).
        """
        # Collect active lanes
        active_lanes = [
            lane for lane in range(warp.warp_size)
            if warp.is_active(lane) and not warp.threads[lane].halted
        ]
        if len(active_lanes) <= 2:
            # Too few to extrapolate — just run them all
            executed = self._execute_warp_instruction_exact(warp, instruction, spec, block, grid_config)
            return executed, 0, "exact"

        # Observe first 2 threads
        observations: dict[int, dict[int, int]] = {}
        for lane in active_lanes[:2]:
            thread = warp.threads[lane]
            writes = self._execute_thread_instruction(thread, instruction, spec, warp, block, grid_config)
            observations[lane] = writes

        # For each register that was written, try to infer a law
        all_written_registers: set[int] = set()
        for writes in observations.values():
            all_written_registers.update(writes.keys())

        # Check if PCs diverged (branching)
        pcs_match = len(set(warp.threads[l].pc for l in active_lanes[:2])) <= 1

        if not pcs_match:
            # Divergence — can't extrapolate, must execute remaining serially
            for lane in active_lanes[2:]:
                thread = warp.threads[lane]
                self._execute_thread_instruction(thread, instruction, spec, warp, block, grid_config)
            return len(active_lanes), 0, "diverged"

        # Infer laws per register
        register_laws: list[RegisterWriteLaw] = []
        law_kind = "affine"
        all_affine = True

        for reg_idx in sorted(all_written_registers):
            reg_observations = {}
            for lane, writes in observations.items():
                if reg_idx in writes:
                    reg_observations[lane] = writes[reg_idx]

            if len(reg_observations) < 2:
                # Only one observation — use constant law
                val = list(reg_observations.values())[0] if reg_observations else 0
                register_laws.append(RegisterWriteLaw(
                    register_index=reg_idx,
                    law=AffineLaw(base=val, stride=0),
                ))
                continue

            inferred = infer_law(reg_observations, warp.warp_size)
            register_laws.append(RegisterWriteLaw(
                register_index=reg_idx,
                law=inferred,
            ))
            if not isinstance(inferred, AffineLaw):
                all_affine = False
                law_kind = inferred.kind()

        # Apply laws to remaining threads
        target_pc = warp.threads[active_lanes[0]].pc
        target_flags = warp.threads[active_lanes[0]].flags
        target_halted = warp.threads[active_lanes[0]].halted

        extrapolated_count = 0
        for lane in active_lanes[2:]:
            thread = warp.threads[lane]
            for rlaw in register_laws:
                val = rlaw.law.evaluate(lane)
                thread.write_register(rlaw.register_index, val)
            thread.pc = target_pc
            thread.flags = target_flags
            thread.halted = target_halted
            extrapolated_count += 1

        return 2, extrapolated_count, law_kind if all_affine else law_kind

    # -----------------------------------------------------------------------
    # Block and grid execution
    # -----------------------------------------------------------------------

    def _execute_warp(
        self,
        warp: WarpState,
        program: list[InstructionWord],
        block: BlockState,
        grid_config: GridConfig,
        max_steps: int = 10000,
    ) -> WarpExtrapolationReceipt:
        """Execute a warp until all threads halt or max_steps reached."""
        before_digest = warp.digest()
        total_exact = 0
        total_extrapolated = 0
        law_kinds_seen: list[str] = []
        steps = 0

        while not warp.all_halted() and steps < max_steps:
            # Fetch instruction from thread-0's PC (convergent assumption)
            reference_thread = None
            for t in warp.threads:
                if not t.halted:
                    reference_thread = t
                    break
            if reference_thread is None:
                break

            pc = reference_thread.pc
            if pc < 0 or pc + INSTRUCTION_SIZE > len(program) * INSTRUCTION_SIZE:
                # Out of bounds — halt all
                for t in warp.threads:
                    t.halted = True
                break

            instr_index = pc // INSTRUCTION_SIZE
            if instr_index >= len(program):
                for t in warp.threads:
                    t.halted = True
                break

            instruction = program[instr_index]
            spec = GPU_INSTRUCTION_BY_OPCODE.get(int(instruction.opcode))
            if spec is None:
                for t in warp.threads:
                    t.halted = True
                break

            if self.config.enable_spatial_extrapolation:
                exact, extrap, law = self._execute_warp_instruction_extrapolated(
                    warp, instruction, spec, block, grid_config,
                )
                total_exact += exact
                total_extrapolated += extrap
                if law != "exact":
                    law_kinds_seen.append(law)
            else:
                executed = self._execute_warp_instruction_exact(
                    warp, instruction, spec, block, grid_config,
                )
                total_exact += executed

            steps += 1
            self.cycles += 1

        self.exact_thread_steps += total_exact
        self.extrapolated_thread_steps += total_extrapolated

        primary_law = "exact"
        if law_kinds_seen:
            # Most common law
            from collections import Counter
            primary_law = Counter(law_kinds_seen).most_common(1)[0][0]

        receipt = WarpExtrapolationReceipt(
            warp_id=warp.warp_id,
            warp_size=warp.warp_size,
            observation_count=total_exact,
            architectural_steps=total_exact + total_extrapolated,
            executed_steps=total_exact,
            law_kind=primary_law,
            before_digest=before_digest,
            after_digest=warp.digest(),
            navigation=None,
        )
        self.warp_receipts.append(receipt)
        return receipt

    def launch_kernel(
        self,
        kernel: KernelLaunch,
        *,
        max_steps_per_warp: int = 10000,
    ) -> KernelReport:
        """Launch a GPU kernel across the full grid.

        Math: kernel launch partitions the thread domain into blocks → warps,
        executes each warp (with optional extrapolation), and collects the
        combined execution report.
        """
        grid_config = kernel.grid_config
        program = kernel.program
        all_receipts: list[dict[str, Any]] = []

        total_warps = 0
        total_blocks = grid_config.total_blocks

        gx, gy, gz = grid_config.grid_dim
        for biz in range(gz):
            for biy in range(gy):
                for bix in range(gx):
                    block_index = (bix, biy, biz)
                    block = BlockState(
                        block_index=block_index,
                        block_dim=grid_config.block_dim,
                        warp_size=grid_config.warp_size,
                        shared_memory_size=self.config.shared_memory_per_block,
                    )

                    # Set each thread's block index
                    for warp in block.warps:
                        for thread in warp.threads:
                            thread.block_index = block_index
                            thread.pc = int(self.config.entrypoint)

                    for warp in block.warps:
                        receipt = self._execute_warp(
                            warp, program, block, grid_config,
                            max_steps=max_steps_per_warp,
                        )
                        all_receipts.append(receipt.summary())
                        total_warps += 1

        all_halted = True  # simplified
        return KernelReport(
            name=kernel.name,
            halted=all_halted,
            total_threads=grid_config.total_threads,
            total_warps=total_warps,
            total_blocks=total_blocks,
            cycles=self.cycles,
            exact_thread_steps=self.exact_thread_steps,
            extrapolated_thread_steps=self.extrapolated_thread_steps,
            warp_extrapolation_receipts=all_receipts,
            register_digest=f"{hash64({'cycles': self.cycles, 'exact': self.exact_thread_steps}):016x}",
            vram_digest=self.vram.digest() if self.vram else "0" * 16,
        )
