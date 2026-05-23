from __future__ import annotations

"""VRAM, shared memory, texture units, and framebuffer for the VL GPU.

Math: the GPU memory hierarchy is a layered address space:
  Global VRAM ⊃ Texture views ⊃ Framebuffer
  SharedMemory is per-block scratch in (Z/256 Z)^S
  Constant memory is a read-only broadcast lane.
All accesses produce receipts for deterministic replay.
"""

from dataclasses import dataclass, field
from typing import Any
import math

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "vl_CPU Full"))
from vl_cpu_full.codonic import hash64
from vl_cpu_full.memory import ByteMemory, MemoryReceipt


@dataclass
class VRAM(ByteMemory):
    """Global video memory with strided tensor access methods.

    Math: VRAM is the byte vector V ∈ (Z/256Z)^N extended with tensor
    addressing: read_tensor_tile interprets a subregion as a row-major
    matrix of elements of a given byte width.
    """

    def read_tensor_tile(
        self,
        base_address: int,
        rows: int,
        cols: int,
        element_bytes: int,
        row_stride: int | None = None,
    ) -> list[list[int]]:
        # Math: the tile is the matrix T[r][c] = read_u(base + r*stride + c*elem, elem)
        # where stride defaults to cols * element_bytes (packed row-major).
        stride = int(row_stride) if row_stride is not None else int(cols) * int(element_bytes)
        tile = []
        for r in range(int(rows)):
            row = []
            for c in range(int(cols)):
                addr = int(base_address) + r * stride + c * int(element_bytes)
                row.append(self.read_u(addr, int(element_bytes)))
            tile.append(row)
        return tile

    def write_tensor_tile(
        self,
        base_address: int,
        tile: list[list[int]],
        element_bytes: int,
        row_stride: int | None = None,
    ) -> None:
        # Math: inverse of read_tensor_tile — scatter the matrix entries back
        # into row-major memory coordinates.
        rows = len(tile)
        cols = len(tile[0]) if rows > 0 else 0
        stride = int(row_stride) if row_stride is not None else cols * int(element_bytes)
        for r in range(rows):
            for c in range(cols):
                addr = int(base_address) + r * stride + c * int(element_bytes)
                self.write_u(addr, int(tile[r][c]), int(element_bytes))

    def read_f32(self, address: int) -> float:
        # Math: IEEE 754 binary32 read — 4-byte little-endian to float.
        import struct
        raw = self.read_bytes(int(address), 4)
        return struct.unpack("<f", raw)[0]

    def write_f32(self, address: int, value: float) -> None:
        # Math: IEEE 754 binary32 write — float to 4-byte little-endian.
        import struct
        self.write_bytes(int(address), struct.pack("<f", float(value)))

    def read_f32_vector(self, address: int, count: int) -> list[float]:
        return [self.read_f32(int(address) + i * 4) for i in range(int(count))]

    def write_f32_vector(self, address: int, values: list[float] | tuple[float, ...]) -> None:
        for i, v in enumerate(values):
            self.write_f32(int(address) + i * 4, float(v))


@dataclass
class SharedMemory:
    """Per-block shared memory with bank-conflict tracking.

    Math: shared memory is (Z/256Z)^S partitioned into B banks of width 4.
    Concurrent accesses to the same bank (from different lanes) produce
    serialised receipts; conflict_count tracks this pressure metric.
    """

    size_bytes: int = 49152  # 48 KB
    bank_count: int = 32
    bank_width: int = 4
    data: bytearray = field(default_factory=bytearray)
    receipts: list[MemoryReceipt] = field(default_factory=list)
    conflict_count: int = 0

    def __post_init__(self) -> None:
        if not self.data:
            self.data = bytearray(int(self.size_bytes))

    def _bank_index(self, address: int) -> int:
        # Math: bank(a) = ⌊a / bank_width⌋ mod B maps byte addresses to banks.
        return (int(address) // int(self.bank_width)) % int(self.bank_count)

    def read_u(self, address: int, size: int) -> int:
        start = int(address)
        width = int(size)
        if start < 0 or start + width > self.size_bytes:
            raise IndexError(f"shared memory access outside range: {start}+{width}")
        data = bytes(self.data[start:start + width])
        value = int.from_bytes(data, "little")
        self.receipts.append(MemoryReceipt("read", start, width, value))
        return value

    def write_u(self, address: int, value: int, size: int) -> None:
        start = int(address)
        width = int(size)
        if start < 0 or start + width > self.size_bytes:
            raise IndexError(f"shared memory access outside range: {start}+{width}")
        modulo = 1 << (8 * width)
        raw = (int(value) % modulo).to_bytes(width, "little")
        self.data[start:start + width] = raw
        self.receipts.append(MemoryReceipt("write", start, width, int(value) % modulo))

    def record_conflict(self, lane_addresses: list[int]) -> int:
        # Math: conflicts = |{(i,j) : bank(a_i) = bank(a_j), i≠j}| / 2
        banks_used: dict[int, int] = {}
        for addr in lane_addresses:
            b = self._bank_index(addr)
            banks_used[b] = banks_used.get(b, 0) + 1
        conflicts = sum(max(0, c - 1) for c in banks_used.values())
        self.conflict_count += conflicts
        return conflicts

    def digest(self) -> str:
        return f"{hash64({'data_hex': self.data.hex(), 'conflicts': self.conflict_count}):016x}"

    def summary(self) -> dict[str, Any]:
        return {
            "size_bytes": int(self.size_bytes),
            "bank_count": int(self.bank_count),
            "conflict_count": int(self.conflict_count),
            "receipt_count": len(self.receipts),
            "digest": self.digest(),
        }


@dataclass
class TextureUnit:
    """2D texture view backed by VRAM with filtering and address modes.

    Math: a texture is a function T: [0,1]² → Z/2^32 Z that samples a
    row-major image in VRAM with bilinear interpolation and configurable
    wrap/clamp/mirror address modes.
    """

    vram: VRAM | None = None
    base_address: int = 0
    width: int = 0
    height: int = 0
    channels: int = 4  # RGBA
    bytes_per_channel: int = 1
    filter_mode: str = "nearest"  # "nearest" or "bilinear"
    address_mode: str = "clamp"  # "clamp", "wrap", "mirror"

    @property
    def pixel_bytes(self) -> int:
        return int(self.channels) * int(self.bytes_per_channel)

    @property
    def row_stride(self) -> int:
        return int(self.width) * self.pixel_bytes

    def _apply_address_mode(self, coord: float, size: int) -> float:
        # Math: address modes project arbitrary reals onto [0, size):
        #   clamp:  max(0, min(coord, size-1))
        #   wrap:   coord mod size
        #   mirror: |((coord mod 2*size) - size)| reflected
        if self.address_mode == "wrap":
            return float(coord) % float(size)
        elif self.address_mode == "mirror":
            period = 2 * float(size)
            c = float(coord) % period
            return abs(c - float(size)) if c >= float(size) else c
        else:  # clamp
            return max(0.0, min(float(coord), float(size) - 1.0))

    def _read_texel(self, ix: int, iy: int) -> tuple[int, ...]:
        # Math: texel read at integer coordinate (ix, iy) fetches channels
        # bytes from VRAM at base + iy * row_stride + ix * pixel_bytes.
        if self.vram is None:
            return tuple(0 for _ in range(self.channels))
        cix = int(max(0, min(int(ix), self.width - 1)))
        ciy = int(max(0, min(int(iy), self.height - 1)))
        addr = int(self.base_address) + ciy * self.row_stride + cix * self.pixel_bytes
        return tuple(
            self.vram.read_u(addr + c * int(self.bytes_per_channel), int(self.bytes_per_channel))
            for c in range(self.channels)
        )

    def sample(self, u: float, v: float) -> tuple[int, ...]:
        # Math: sample(u, v) maps normalised [0,1]² coordinates to texel
        # values, applying filtering and address modes.
        fx = float(u) * float(self.width)
        fy = float(v) * float(self.height)
        fx = self._apply_address_mode(fx, self.width)
        fy = self._apply_address_mode(fy, self.height)

        if self.filter_mode == "bilinear":
            x0 = int(math.floor(fx - 0.5))
            y0 = int(math.floor(fy - 0.5))
            x1 = x0 + 1
            y1 = y0 + 1
            sx = fx - 0.5 - float(x0)
            sy = fy - 0.5 - float(y0)
            t00 = self._read_texel(x0, y0)
            t10 = self._read_texel(x1, y0)
            t01 = self._read_texel(x0, y1)
            t11 = self._read_texel(x1, y1)
            result = []
            for c in range(self.channels):
                val = (
                    float(t00[c]) * (1.0 - sx) * (1.0 - sy)
                    + float(t10[c]) * sx * (1.0 - sy)
                    + float(t01[c]) * (1.0 - sx) * sy
                    + float(t11[c]) * sx * sy
                )
                result.append(int(round(val)))
            return tuple(result)
        else:
            # nearest
            return self._read_texel(int(round(fx)), int(round(fy)))

    def summary(self) -> dict[str, Any]:
        return {
            "base_address": int(self.base_address),
            "width": int(self.width),
            "height": int(self.height),
            "channels": int(self.channels),
            "filter_mode": self.filter_mode,
            "address_mode": self.address_mode,
        }


@dataclass
class FrameBuffer:
    """Render target backed by VRAM — color, depth, and stencil planes.

    Math: a framebuffer is three parallel 2-D arrays:
      color  ∈ (Z/256 Z)^(W×H×4)   — RGBA per pixel
      depth  ∈ [0,1]^(W×H)          — normalised depth per pixel (as f32)
      stencil ∈ (Z/256 Z)^(W×H)     — 8-bit stencil per pixel
    """

    vram: VRAM | None = None
    color_base: int = 0
    depth_base: int = 0
    stencil_base: int = 0
    width: int = 0
    height: int = 0

    @property
    def color_pixel_bytes(self) -> int:
        return 4  # RGBA8

    @property
    def color_row_stride(self) -> int:
        return int(self.width) * self.color_pixel_bytes

    @property
    def color_size(self) -> int:
        return int(self.width) * int(self.height) * self.color_pixel_bytes

    @property
    def depth_pixel_bytes(self) -> int:
        return 4  # f32

    @property
    def depth_size(self) -> int:
        return int(self.width) * int(self.height) * self.depth_pixel_bytes

    @property
    def stencil_size(self) -> int:
        return int(self.width) * int(self.height)

    def _pixel_offset(self, x: int, y: int) -> int:
        return int(y) * int(self.width) + int(x)

    def read_color(self, x: int, y: int) -> tuple[int, int, int, int]:
        if self.vram is None:
            return (0, 0, 0, 0)
        addr = int(self.color_base) + self._pixel_offset(x, y) * self.color_pixel_bytes
        r = self.vram.read_u(addr, 1)
        g = self.vram.read_u(addr + 1, 1)
        b = self.vram.read_u(addr + 2, 1)
        a = self.vram.read_u(addr + 3, 1)
        return (r, g, b, a)

    def write_color(self, x: int, y: int, r: int, g: int, b: int, a: int = 255) -> None:
        if self.vram is None:
            return
        addr = int(self.color_base) + self._pixel_offset(x, y) * self.color_pixel_bytes
        self.vram.write_u(addr, int(r) & 0xFF, 1)
        self.vram.write_u(addr + 1, int(g) & 0xFF, 1)
        self.vram.write_u(addr + 2, int(b) & 0xFF, 1)
        self.vram.write_u(addr + 3, int(a) & 0xFF, 1)

    def read_depth(self, x: int, y: int) -> float:
        if self.vram is None:
            return 1.0
        addr = int(self.depth_base) + self._pixel_offset(x, y) * self.depth_pixel_bytes
        return self.vram.read_f32(addr)

    def write_depth(self, x: int, y: int, depth: float) -> None:
        if self.vram is None:
            return
        addr = int(self.depth_base) + self._pixel_offset(x, y) * self.depth_pixel_bytes
        self.vram.write_f32(addr, float(depth))

    def read_stencil(self, x: int, y: int) -> int:
        if self.vram is None:
            return 0
        addr = int(self.stencil_base) + self._pixel_offset(x, y)
        return self.vram.read_u(addr, 1)

    def write_stencil(self, x: int, y: int, value: int) -> None:
        if self.vram is None:
            return
        addr = int(self.stencil_base) + self._pixel_offset(x, y)
        self.vram.write_u(addr, int(value) & 0xFF, 1)

    def clear_color(self, r: int = 0, g: int = 0, b: int = 0, a: int = 255) -> None:
        # Math: fill the entire color plane with one constant RGBA value.
        if self.vram is None:
            return
        pixel = bytes([int(r) & 0xFF, int(g) & 0xFF, int(b) & 0xFF, int(a) & 0xFF])
        for y in range(int(self.height)):
            for x in range(int(self.width)):
                addr = int(self.color_base) + self._pixel_offset(x, y) * self.color_pixel_bytes
                self.vram.write_bytes(addr, pixel)

    def clear_depth(self, depth: float = 1.0) -> None:
        import struct
        if self.vram is None:
            return
        packed = struct.pack("<f", float(depth))
        for y in range(int(self.height)):
            for x in range(int(self.width)):
                addr = int(self.depth_base) + self._pixel_offset(x, y) * self.depth_pixel_bytes
                self.vram.write_bytes(addr, packed)

    def summary(self) -> dict[str, Any]:
        return {
            "width": int(self.width),
            "height": int(self.height),
            "color_base": int(self.color_base),
            "depth_base": int(self.depth_base),
            "stencil_base": int(self.stencil_base),
            "color_size": self.color_size,
            "depth_size": self.depth_size,
            "stencil_size": self.stencil_size,
        }
