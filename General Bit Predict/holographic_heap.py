"""
holographic_heap.py — Memory as Geometric Structure on S3

Stage 3 of the Universality Pipeline.

Traditional emulators treat memory as a flat array: mem[addr] = byte.
The Holographic Heap treats memory as a geometric field where:

    1. Each address region is an orbit key trajectory (same algebra as registers)
    2. Pointers are geodesic links between S3 coordinates
    3. Read/Write operations are trajectory evaluations, not bus operations

This means the entire 64KB address space of a 6502 (or 4GB of x86-64)
can be compressed into a small set of orbit keys — one per contiguous
region that follows a deterministic law.

Architecture:
    MemoryRegion:     A contiguous address range governed by one orbit key
    PointerLink:      A geodesic connection between two regions on S3
    HolographicHeap:  The complete memory model — regions + pointers
    MemoryLifter:     Extracts regions from raw memory snapshots

Key Equations:
    Region prediction:  mem[addr + t] = daemon.eval(t)  in O(log t)
    Pointer geodesic:   d(q_src, q_dst) = arccos(|q_src . q_dst|)
    Region boundary:    orbit key changes => new region
    Compression ratio:  R = raw_bytes / (n_regions * sizeof(OrbitKey))
"""
from __future__ import annotations

import math
import struct
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from general_bit_predict import GeneralOrbitEstimator, OrbitKey, GeneralBitDaemon
from living_atlas import AtlasQuaternion


# ======================================================================
#  MemoryRegion — A contiguous run of memory with a single orbit key
# ======================================================================

@dataclass
class MemoryRegion:
    """
    A contiguous address range where byte values follow a single orbit key.

    For example, a zero-page counter that increments by 3 each cycle
    becomes a MemoryRegion with orbit key (2, 255) over Z/256Z.

    The region can predict the value at any address offset and any time
    step via matrix exponentiation — O(log N) in both dimensions.

    Fields:
        base_addr:    start address of this region
        length:       number of bytes in this region
        orbit_key:    the algebraic law governing this region
        position:     S3 quaternion coordinate
        match_rate:   accuracy of the orbit key against observed data
        temporal_keys: if the region evolves over time, per-timestep keys
    """
    base_addr: int
    length: int
    orbit_key: Optional[OrbitKey]
    position: AtlasQuaternion
    match_rate: float = 1.0
    is_static: bool = True  # True if the region doesn't change over time

    def predict_byte(self, offset: int) -> int:
        """Predict the byte at base_addr + offset using the spatial orbit key."""
        if self.orbit_key is None:
            return 0
        daemon = GeneralBitDaemon(self.orbit_key)
        return daemon.predict_state(offset)

    def predict_range(self, start: int, end: int) -> bytes:
        """Predict bytes in [start, end) relative to base_addr."""
        if self.orbit_key is None:
            return bytes(end - start)
        daemon = GeneralBitDaemon(self.orbit_key)
        return bytes(daemon.predict_state(i) & 0xFF for i in range(start, end))

    @property
    def compression_ratio(self) -> float:
        """How much this region compresses the raw data."""
        if self.length == 0:
            return 1.0
        # An orbit key is 4 integers (c1, c2, a0, a1) = 32 bytes
        return self.length / 32.0

    def to_dict(self) -> Dict:
        return {
            "base_addr": f"0x{self.base_addr:04X}",
            "length": self.length,
            "orbit_key": (self.orbit_key.c1, self.orbit_key.c2) if self.orbit_key else None,
            "match_rate": self.match_rate,
            "is_static": self.is_static,
            "compression_ratio": f"{self.compression_ratio:.1f}x",
        }


# ======================================================================
#  TemporalMemoryRegion — Memory that evolves over time
# ======================================================================

@dataclass
class TemporalMemoryRegion:
    """
    A memory region that changes over time (e.g., a loop counter in zero-page).

    The spatial structure (across addresses) is one orbit key.
    The temporal structure (across timesteps) is another orbit key.
    Together they form a 2D algebraic surface on S3.

    Prediction: mem[addr][time] = spatial_daemon.eval(addr_offset)
                                  composed with temporal_daemon.eval(time)
    """
    base_addr: int
    length: int
    spatial_key: Optional[OrbitKey]   # Structure across addresses
    temporal_key: Optional[OrbitKey]  # Structure across time
    position: AtlasQuaternion
    snapshots: List[bytes] = field(default_factory=list)

    def predict_at(self, addr_offset: int, timestep: int) -> int:
        """Predict the byte at (base_addr + offset) at the given timestep."""
        if self.temporal_key is not None:
            # Temporal key governs evolution — evaluate at timestep
            daemon = GeneralBitDaemon(self.temporal_key)
            return daemon.predict_state(timestep) & 0xFF
        elif self.spatial_key is not None:
            daemon = GeneralBitDaemon(self.spatial_key)
            return daemon.predict_state(addr_offset) & 0xFF
        elif self.snapshots and timestep < len(self.snapshots):
            data = self.snapshots[timestep]
            if addr_offset < len(data):
                return data[addr_offset]
        return 0


# ======================================================================
#  PointerLink — Geodesic connection between memory regions
# ======================================================================

@dataclass
class PointerLink:
    """
    A pointer is a geodesic link between two memory regions on S3.

    When a register holds an address that points into a memory region,
    a PointerLink connects the register's S3 coordinate to the target
    region's S3 coordinate. The geodesic distance quantifies how
    "structurally close" the pointer and target are.

    Fields:
        source_addr:   address of the pointer
        target_addr:   address the pointer references
        source_region: index of the source region
        target_region: index of the target region
        geodesic_dist: S3 distance between source and target
    """
    source_addr: int
    target_addr: int
    source_region: int
    target_region: int
    geodesic_dist: float

    @property
    def is_near(self) -> bool:
        """True if the pointer and target are geodesically proximate."""
        return self.geodesic_dist < math.pi / 4  # ~45 degrees


# ======================================================================
#  HolographicHeap — The complete geometric memory model
# ======================================================================

class HolographicHeap:
    """
    The complete memory model for VL-native execution.

    Replaces the flat bytearray with a structured geometric representation:
        - Regions: contiguous address ranges with algebraic laws
        - Temporal regions: regions that evolve across timesteps
        - Pointer links: geodesic connections between regions

    The heap can predict the value at any (address, time) coordinate
    without storing the full memory array.
    """

    def __init__(self, modulus: int = 256):
        self.modulus = modulus
        self.estimator = GeneralOrbitEstimator(modulus)
        self.regions: List[MemoryRegion] = []
        self.temporal_regions: List[TemporalMemoryRegion] = []
        self.pointer_links: List[PointerLink] = []
        self._addr_to_region: Dict[int, int] = {}

    def ingest_spatial(self, memory_snapshot: bytes, base_addr: int = 0) -> None:
        """
        Analyze a single memory snapshot and extract spatial regions.

        Slides a window across the memory, fitting orbit keys to contiguous
        byte sequences. Regions are split wherever the orbit key changes.
        """
        self.regions = []
        self._addr_to_region = {}
        data = list(memory_snapshot)
        n = len(data)
        if n < 4:
            return

        region_start = 0
        i = 0

        while i <= n - 4:
            a0, a1, a2, a3 = data[i], data[i+1], data[i+2], data[i+3]
            key_vals = self.estimator.estimate(a0, a1, a2, a3)

            if key_vals is not None:
                c1, c2 = key_vals
                key = OrbitKey(c1=c1, c2=c2, a0=a0, a1=a1, modulus=self.modulus)
                daemon = GeneralBitDaemon(key)

                # Extend region as far as the key holds
                end = i + 4
                while end < n and daemon.predict_state(end - i) == data[end]:
                    end += 1

                region_len = end - i
                if region_len >= 4:
                    position = AtlasQuaternion.from_orbit_key(c1, c2, self.modulus)
                    correct = sum(
                        1 for j in range(region_len)
                        if daemon.predict_state(j) == data[i + j]
                    )
                    region = MemoryRegion(
                        base_addr=base_addr + i,
                        length=region_len,
                        orbit_key=key,
                        position=position,
                        match_rate=correct / region_len,
                    )
                    region_idx = len(self.regions)
                    self.regions.append(region)
                    for addr in range(i, end):
                        self._addr_to_region[base_addr + addr] = region_idx
                    i = end
                    continue

            i += 1

    def ingest_temporal(
        self,
        memory_snapshots: List[bytes],
        addr_range: Tuple[int, int],
    ) -> None:
        """
        Analyze how a memory region evolves across timesteps.

        For each address in the range, extract the temporal sequence
        across all snapshots and fit a temporal orbit key.
        """
        start_addr, end_addr = addr_range
        self.temporal_regions = []

        for addr in range(start_addr, end_addr):
            values = []
            for snap in memory_snapshots:
                if addr < len(snap):
                    values.append(snap[addr])
                else:
                    values.append(0)

            if len(values) < 4:
                continue

            # Check if the address is static (constant across time)
            if len(set(values)) == 1:
                continue  # Static — no temporal region needed

            # Try to fit a temporal orbit key
            key_vals = self.estimator.estimate(
                values[0], values[1], values[2], values[3]
            )
            if key_vals is not None:
                c1, c2 = key_vals
                temporal_key = OrbitKey(
                    c1=c1, c2=c2, a0=values[0], a1=values[1],
                    modulus=self.modulus,
                )
                daemon = GeneralBitDaemon(temporal_key)
                correct = sum(
                    1 for t in range(len(values))
                    if daemon.predict_state(t) == values[t]
                )
                if correct / len(values) >= 0.9:
                    position = AtlasQuaternion.from_orbit_key(
                        c1, c2, self.modulus
                    )
                    self.temporal_regions.append(TemporalMemoryRegion(
                        base_addr=addr,
                        length=1,
                        spatial_key=None,
                        temporal_key=temporal_key,
                        position=position,
                    ))

    def detect_pointers(self, register_values: List[int]) -> None:
        """
        Detect pointer relationships between register values and memory regions.

        If a register value falls within a known memory region's address range,
        create a PointerLink connecting them.
        """
        self.pointer_links = []
        for reg_idx, val in enumerate(register_values):
            if val in self._addr_to_region:
                target_idx = self._addr_to_region[val]
                target_region = self.regions[target_idx]
                # Find which region the register itself belongs to (if any)
                # Use a synthetic position for the register
                reg_position = AtlasQuaternion.from_orbit_key(
                    val, reg_idx, self.modulus
                )
                dist = reg_position.geodesic_distance(target_region.position)
                self.pointer_links.append(PointerLink(
                    source_addr=reg_idx,
                    target_addr=val,
                    source_region=reg_idx,
                    target_region=target_idx,
                    geodesic_dist=dist,
                ))

    def read(self, addr: int, timestep: int = 0) -> int:
        """
        Read a byte at (addr, timestep) from the geometric memory model.

        Priority:
            1. Temporal region (if addr has time-varying data)
            2. Spatial region (if addr is within a static region)
            3. Return 0 (uninitialized)
        """
        # Check temporal regions first
        for tr in self.temporal_regions:
            if tr.base_addr == addr:
                return tr.predict_at(0, timestep)

        # Check spatial regions
        if addr in self._addr_to_region:
            region = self.regions[self._addr_to_region[addr]]
            offset = addr - region.base_addr
            return region.predict_byte(offset)

        return 0

    def read_range(self, start: int, end: int) -> bytes:
        """Read a range of bytes from the spatial model."""
        result = bytearray()
        for addr in range(start, end):
            result.append(self.read(addr))
        return bytes(result)

    def statistics(self) -> Dict:
        """Summary statistics."""
        total_bytes_covered = sum(r.length for r in self.regions)
        total_compression = sum(r.compression_ratio for r in self.regions)
        avg_compression = (
            total_compression / len(self.regions) if self.regions else 0
        )
        return {
            "spatial_regions": len(self.regions),
            "temporal_regions": len(self.temporal_regions),
            "pointer_links": len(self.pointer_links),
            "bytes_covered": total_bytes_covered,
            "avg_compression": f"{avg_compression:.1f}x",
            "avg_match_rate": (
                sum(r.match_rate for r in self.regions) / len(self.regions)
                if self.regions else 0
            ),
        }

    def print_report(self) -> None:
        """Print the heap analysis."""
        stats = self.statistics()
        print("\n  =============================================")
        print("  HOLOGRAPHIC HEAP -- Geometric Memory Model")
        print("  =============================================")
        print(f"    Spatial regions:    {stats['spatial_regions']}")
        print(f"    Temporal regions:   {stats['temporal_regions']}")
        print(f"    Pointer links:      {stats['pointer_links']}")
        print(f"    Bytes covered:      {stats['bytes_covered']}")
        print(f"    Avg compression:    {stats['avg_compression']}")
        print(f"    Avg match rate:     {stats['avg_match_rate']:.4f}")

        if self.regions:
            print(f"\n    {'Addr':>8}  {'Len':>5}  {'Key':>16}  {'Match':>6}  {'Compress':>8}")
            print(f"    {'-'*8}  {'-'*5}  {'-'*16}  {'-'*6}  {'-'*8}")
            for r in self.regions[:15]:
                key_str = (
                    f"({r.orbit_key.c1},{r.orbit_key.c2})"
                    if r.orbit_key else "None"
                )
                print(
                    f"    0x{r.base_addr:04X}    {r.length:>3}  "
                    f"{key_str:>16}  {r.match_rate:>5.2f}  "
                    f"{r.compression_ratio:>6.1f}x"
                )
            if len(self.regions) > 15:
                print(f"    ... and {len(self.regions) - 15} more")
        print()


# ======================================================================
#  Self-Test
# ======================================================================

if __name__ == "__main__":
    print("\n=== HOLOGRAPHIC HEAP -- Geometric Memory Model ===\n")

    # --- Test 1: Spatial region extraction ---
    print("  Test 1: Extract spatial regions from memory snapshot")

    # Simulate zero-page: addresses 0x00-0x0F have a linear pattern,
    # 0x10-0x1F have a different pattern, 0x20+ are zeros
    memory = bytearray(256)
    for i in range(16):
        memory[i] = (i * 3 + 5) & 0xFF       # Linear: stride 3, offset 5
    for i in range(16, 32):
        memory[i] = ((i - 16) * 7) & 0xFF    # Linear: stride 7
    # 0x20+ remains zero

    heap = HolographicHeap(modulus=256)
    heap.ingest_spatial(bytes(memory))
    heap.print_report()

    # Verify reads
    for addr in [0, 5, 10, 16, 20]:
        predicted = heap.read(addr)
        actual = memory[addr]
        status = "MATCH" if predicted == actual else "MISS"
        print(f"    Read 0x{addr:02X}: predicted={predicted}  actual={actual}  {status}")

    # --- Test 2: Temporal memory evolution ---
    print("\n  Test 2: Temporal memory evolution")
    snapshots = []
    for t in range(20):
        snap = bytearray(256)
        snap[0x10] = (t * 5) & 0xFF     # Counter at 0x10
        snap[0x11] = (t * 3 + 1) & 0xFF # Counter at 0x11
        snap[0x20] = 42                   # Static value
        snapshots.append(bytes(snap))

    heap2 = HolographicHeap(modulus=256)
    heap2.ingest_temporal(snapshots, addr_range=(0x00, 0x30))

    print(f"    Temporal regions found: {len(heap2.temporal_regions)}")
    for tr in heap2.temporal_regions:
        print(f"      Addr 0x{tr.base_addr:02X}: temporal key ({tr.temporal_key.c1}, {tr.temporal_key.c2})")

    # Predict at future timestep
    pred_t50 = heap2.read(0x10, timestep=50)
    gt_t50 = (50 * 5) & 0xFF
    print(f"    Predict 0x10 at t=50: {pred_t50}  gt={gt_t50}  {'MATCH' if pred_t50 == gt_t50 else 'MISS'}")

    # --- Test 3: Compression ratio ---
    print("\n  Test 3: Memory compression")
    big_mem = bytearray(1024)
    for i in range(1024):
        big_mem[i] = (i * 11 + 7) & 0xFF  # Single linear law across 1KB

    heap3 = HolographicHeap(modulus=256)
    heap3.ingest_spatial(bytes(big_mem))
    stats = heap3.statistics()
    print(f"    Raw bytes:    1024")
    print(f"    Regions:      {stats['spatial_regions']}")
    print(f"    Compression:  {stats['avg_compression']}")

    print("\n  === Holographic Heap tests complete ===\n")
