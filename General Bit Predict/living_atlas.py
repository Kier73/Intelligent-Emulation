"""
living_atlas.py — S³ Geodesic Index of Confirmed Structural Laws

The Living Atlas is a persistent, dynamically maintained geometric structure
that indexes confirmed orbit key signatures by their S³ coordinates and
holonomic properties.

When a new execution trace is ingested, the predictors query the Atlas.
If a geodesic match is found (a previously confirmed structural law with
matching monodromy signature), the system adopts the known holonomic
structure instantly instead of re-computing it.

Architecture:
    - Each entry is a GroundCoordinate: an orbit key + holonomy metadata
      + S³ quaternion position + ISA origin tag.
    - The index uses a k-d tree adapted for S³ geodesic distance.
    - Cross-architecture equivalence: an x86 fibonacci and a RISC-V
      fibonacci will map to nearby S³ coordinates, allowing the Atlas
      to recognize structural isomorphisms across ISAs.

Key Equations:
    Geodesic distance on S³:  d(q₁, q₂) = arccos(|q₁ · q₂|)
    Nearest neighbor query:   argmin_i d(q_query, q_i)  for q_i in Atlas
    Match threshold:          d < ε  → adopt known law
"""
from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from datetime import datetime


# ══════════════════════════════════════════════════════════════════════
#  Quaternion (lightweight, self-contained for Atlas independence)
# ══════════════════════════════════════════════════════════════════════

@dataclass
class AtlasQuaternion:
    """Minimal quaternion for S³ operations within the Atlas."""
    w: float
    x: float
    y: float
    z: float

    def dot(self, other: 'AtlasQuaternion') -> float:
        return self.w * other.w + self.x * other.x + self.y * other.y + self.z * other.z

    def geodesic_distance(self, other: 'AtlasQuaternion') -> float:
        """Geodesic distance on S³: arccos(|q₁ · q₂|)."""
        d = abs(self.dot(other))
        d = min(d, 1.0)  # numerical clamp
        return math.acos(d)

    def normalized(self) -> 'AtlasQuaternion':
        mag = math.sqrt(self.w**2 + self.x**2 + self.y**2 + self.z**2)
        if mag < 1e-15:
            return AtlasQuaternion(1.0, 0.0, 0.0, 0.0)
        return AtlasQuaternion(self.w / mag, self.x / mag, self.y / mag, self.z / mag)

    def to_list(self) -> List[float]:
        return [self.w, self.x, self.y, self.z]

    @classmethod
    def from_list(cls, lst: List[float]) -> 'AtlasQuaternion':
        return cls(lst[0], lst[1], lst[2], lst[3])

    @classmethod
    def from_orbit_key(cls, c1: int, c2: int, modulus: int) -> 'AtlasQuaternion':
        """
        Map an orbit key (c1, c2) to a quaternion on S³.

        Math: Normalize (c1, c2) to [0, 1] using the modulus,
        then map to S³ via Hopf-like coordinates.
        """
        theta = 2 * math.pi * (c1 / modulus)
        phi = math.pi * (c2 / modulus)
        w = math.cos(theta / 2) * math.cos(phi / 2)
        x = math.sin(theta / 2) * math.cos(phi / 2)
        y = math.cos(theta / 2) * math.sin(phi / 2)
        z = math.sin(theta / 2) * math.sin(phi / 2)
        return cls(w, x, y, z).normalized()


# ══════════════════════════════════════════════════════════════════════
#  Ground Coordinate — A confirmed structural law in the Atlas
# ══════════════════════════════════════════════════════════════════════

@dataclass
class GroundCoordinate:
    """
    A confirmed structural law indexed by its S³ position.

    Fields:
        orbit_key:   (c1, c2, modulus) — the algebraic law
        position:    S³ quaternion coordinate
        isa_origin:  instruction set architecture tag (e.g., "x86-64", "rv32i", "6502")
        program_tag: human label for the source program (e.g., "fibonacci")
        berry_phase: Berry phase if holonomy was computed (radians)
        spectral_radius: monodromy spectral radius
        timestamp:   when this ground was confirmed
        match_count: how many times this ground has been matched by queries
    """
    c1: int
    c2: int
    modulus: int
    position: AtlasQuaternion
    isa_origin: str = ""
    program_tag: str = ""
    berry_phase: float = 0.0
    spectral_radius: float = 1.0
    timestamp: str = ""
    match_count: int = 0

    def to_dict(self) -> Dict:
        return {
            "c1": self.c1,
            "c2": self.c2,
            "modulus": self.modulus,
            "position": self.position.to_list(),
            "isa_origin": self.isa_origin,
            "program_tag": self.program_tag,
            "berry_phase": self.berry_phase,
            "spectral_radius": self.spectral_radius,
            "timestamp": self.timestamp,
            "match_count": self.match_count,
        }

    @classmethod
    def from_dict(cls, d: Dict) -> 'GroundCoordinate':
        return cls(
            c1=d["c1"],
            c2=d["c2"],
            modulus=d["modulus"],
            position=AtlasQuaternion.from_list(d["position"]),
            isa_origin=d.get("isa_origin", ""),
            program_tag=d.get("program_tag", ""),
            berry_phase=d.get("berry_phase", 0.0),
            spectral_radius=d.get("spectral_radius", 1.0),
            timestamp=d.get("timestamp", ""),
            match_count=d.get("match_count", 0),
        )


# ══════════════════════════════════════════════════════════════════════
#  Living Atlas — S³ Geodesic Index
# ══════════════════════════════════════════════════════════════════════

class LivingAtlas:
    """
    A persistent, dynamically growing index of confirmed structural laws.

    The Atlas grows richer over time: each confirmed ground becomes a
    permanent feature of an increasingly navigable landscape.

    For N entries, nearest-neighbor search is O(N) brute-force.
    For large N (>10000), this should be upgraded to a BVH/k-d tree
    adapted for S³ geodesics.
    """

    # Geodesic distance threshold for "match" (radians)
    # π/180 = ~1 degree — two grounds must be this close on S³ to match
    MATCH_THRESHOLD = math.pi / 90   # ~2 degrees

    def __init__(self, storage_path: Optional[str] = None):
        self.grounds: List[GroundCoordinate] = []
        self.storage_path = storage_path
        if storage_path and os.path.exists(storage_path):
            self._load()

    def _load(self) -> None:
        """Load the Atlas from disk (JSONL format)."""
        try:
            with open(self.storage_path, 'r') as f:
                for line in f:
                    line = line.strip()
                    if line:
                        self.grounds.append(GroundCoordinate.from_dict(json.loads(line)))
        except (json.JSONDecodeError, KeyError) as e:
            print(f"  [Atlas] Warning: failed to load some entries: {e}")

    def _save(self) -> None:
        """Persist the Atlas to disk (JSONL format)."""
        if self.storage_path:
            os.makedirs(os.path.dirname(self.storage_path) or '.', exist_ok=True)
            with open(self.storage_path, 'w') as f:
                for g in self.grounds:
                    f.write(json.dumps(g.to_dict()) + '\n')

    def confirm_ground(
        self,
        c1: int,
        c2: int,
        modulus: int,
        isa_origin: str = "",
        program_tag: str = "",
        berry_phase: float = 0.0,
        spectral_radius: float = 1.0,
    ) -> GroundCoordinate:
        """
        Add a confirmed structural law to the Atlas.

        The ground's S³ position is computed from (c1, c2, modulus).
        If a near-duplicate already exists, the existing entry is updated
        rather than duplicated.
        """
        position = AtlasQuaternion.from_orbit_key(c1, c2, modulus)
        timestamp = datetime.now().isoformat()

        # Check for near-duplicate
        existing = self.query_nearest(position)
        if existing is not None:
            dist = position.geodesic_distance(existing.position)
            if dist < self.MATCH_THRESHOLD:
                existing.match_count += 1
                # Merge metadata if new info is available
                if isa_origin and isa_origin not in existing.isa_origin:
                    existing.isa_origin += f",{isa_origin}" if existing.isa_origin else isa_origin
                if program_tag and program_tag not in existing.program_tag:
                    existing.program_tag += f",{program_tag}" if existing.program_tag else program_tag
                self._save()
                return existing

        ground = GroundCoordinate(
            c1=c1, c2=c2, modulus=modulus,
            position=position,
            isa_origin=isa_origin,
            program_tag=program_tag,
            berry_phase=berry_phase,
            spectral_radius=spectral_radius,
            timestamp=timestamp,
            match_count=1,
        )
        self.grounds.append(ground)
        self._save()
        return ground

    def query_nearest(
        self, query: AtlasQuaternion, threshold: Optional[float] = None,
    ) -> Optional[GroundCoordinate]:
        """
        Find the nearest ground coordinate to the query on S³.

        Returns None if no ground is within the threshold distance.
        """
        if not self.grounds:
            return None

        thresh = threshold if threshold is not None else self.MATCH_THRESHOLD
        best = None
        best_dist = float('inf')

        for g in self.grounds:
            d = query.geodesic_distance(g.position)
            if d < best_dist:
                best_dist = d
                best = g

        if best_dist <= thresh:
            return best
        return None

    def query_by_signature(
        self, c1: int, c2: int, modulus: int,
    ) -> Optional[GroundCoordinate]:
        """Direct lookup by orbit key signature."""
        for g in self.grounds:
            if g.c1 == c1 and g.c2 == c2 and g.modulus == modulus:
                return g
        return None

    def query_by_isa(self, isa: str) -> List[GroundCoordinate]:
        """Find all grounds originating from a specific ISA."""
        return [g for g in self.grounds if isa in g.isa_origin]

    def cross_architecture_matches(
        self, isa_a: str, isa_b: str, threshold: Optional[float] = None,
    ) -> List[Tuple[GroundCoordinate, GroundCoordinate, float]]:
        """
        Find pairs of grounds from different ISAs that are geodesically close.

        This detects structural isomorphisms across architectures:
        e.g., a 6502 fibonacci and a RISC-V fibonacci mapping to nearby
        S³ coordinates.
        """
        thresh = threshold if threshold is not None else self.MATCH_THRESHOLD * 2
        grounds_a = self.query_by_isa(isa_a)
        grounds_b = self.query_by_isa(isa_b)
        matches = []

        for ga in grounds_a:
            for gb in grounds_b:
                d = ga.position.geodesic_distance(gb.position)
                if d < thresh:
                    matches.append((ga, gb, d))

        return sorted(matches, key=lambda x: x[2])

    def statistics(self) -> Dict:
        """Atlas statistics summary."""
        if not self.grounds:
            return {
                "total": 0,
                "distinct_isas": [],
                "distinct_programs": [],
                "chaotic_count": 0,
                "linear_count": 0,
                "total_matches": 0,
            }

        isas = set()
        programs = set()
        chaotic = 0
        for g in self.grounds:
            for isa in g.isa_origin.split(','):
                if isa: isas.add(isa)
            for prog in g.program_tag.split(','):
                if prog: programs.add(prog)
            if abs(g.berry_phase) > 0.01:
                chaotic += 1

        return {
            "total": len(self.grounds),
            "distinct_isas": sorted(isas),
            "distinct_programs": sorted(programs),
            "chaotic_count": chaotic,
            "linear_count": len(self.grounds) - chaotic,
            "total_matches": sum(g.match_count for g in self.grounds),
        }

    def print_report(self) -> None:
        """Print the Atlas contents."""
        stats = self.statistics()
        print(f"\n  =============================================")
        print(f"  LIVING ATLAS -- S3 Geodesic Index")
        print(f"  =============================================")
        print(f"    Total grounds:     {stats['total']}")
        print(f"    ISAs:              {', '.join(stats.get('distinct_isas', []))}")
        print(f"    Programs:          {', '.join(stats.get('distinct_programs', []))}")
        print(f"    Linear:            {stats.get('linear_count', 0)}")
        print(f"    Chaotic (+Berry):  {stats.get('chaotic_count', 0)}")
        print(f"    Total matches:     {stats.get('total_matches', 0)}")

        if self.grounds:
            print(f"\n    {'c1':>12}  {'c2':>12}  {'mod':>8}  {'Berry':>8}  {'ISA':>10}  {'Program':>15}  {'Matches':>8}")
            print(f"    {'-'*12}  {'-'*12}  {'-'*8}  {'-'*8}  {'-'*10}  {'-'*15}  {'-'*8}")
            for g in self.grounds[:20]:  # Cap display at 20
                print(
                    f"    {g.c1:>12}  {g.c2:>12}  {g.modulus:>8}  "
                    f"{g.berry_phase:>8.4f}  {g.isa_origin:>10}  "
                    f"{g.program_tag:>15}  {g.match_count:>8}"
                )
            if len(self.grounds) > 20:
                print(f"    ... and {len(self.grounds) - 20} more")
        print()


# ══════════════════════════════════════════════════════════════════════
#  Self-Test
# ══════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    print("\n=== LIVING ATLAS -- S3 Geodesic Index ===\n")

    # Create an in-memory atlas (no disk persistence for test)
    atlas = LivingAtlas()

    # Confirm some grounds from different ISAs
    atlas.confirm_ground(2, 255, 256, isa_origin="6502", program_tag="linear_counter")
    atlas.confirm_ground(1, 1, 256, isa_origin="6502", program_tag="fibonacci")
    atlas.confirm_ground(5, 0, 256, isa_origin="6502", program_tag="geometric_mult")

    # Same algebraic laws from RISC-V
    atlas.confirm_ground(2, 4294967295, 2**32, isa_origin="rv32i", program_tag="linear_counter")
    atlas.confirm_ground(1, 1, 2**32, isa_origin="rv32i", program_tag="fibonacci")

    # Same from x86-64
    atlas.confirm_ground(2, 2**64 - 1, 2**64, isa_origin="x86-64", program_tag="linear_counter")
    atlas.confirm_ground(1, 1, 2**64, isa_origin="x86-64", program_tag="fibonacci")

    # A chaotic ground
    atlas.confirm_ground(42, 137, 256, isa_origin="x86-64", program_tag="xorshift",
                         berry_phase=0.314, spectral_radius=1.02)

    atlas.print_report()

    # Test cross-architecture matching
    print("  Cross-architecture matches (6502 <-> rv32i):")
    matches = atlas.cross_architecture_matches("6502", "rv32i", threshold=math.pi / 4)
    for ga, gb, d in matches:
        print(f"    {ga.program_tag} <-> {gb.program_tag}  geodesic={d:.4f} rad  ({math.degrees(d):.1f} deg)")

    # Test nearest-neighbor query
    query_q = AtlasQuaternion.from_orbit_key(1, 1, 256)
    result = atlas.query_nearest(query_q, threshold=math.pi / 4)
    if result:
        print(f"\n  Nearest to (c1=1,c2=1,mod=256): {result.program_tag} ({result.isa_origin})")
    else:
        print(f"\n  No match found for query.")

    print("\n  === Atlas test complete ===\n")
