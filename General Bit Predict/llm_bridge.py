"""
llm_bridge.py — The Semantic Organ: LLM Bridge to Geometric Execution

Stage 6 of the Universality Pipeline.

Connects the S3 geometric coordinate streams from the Universal Emulator
to LLM-compatible embedding spaces. The LLM doesn't read assembly code;
it "feels" the topology of the executing program via the S3 coordinate
streams and orbit key signatures.

This enables:
    1. Semantic program understanding from geometric trajectories
    2. Anomaly detection (unexpected trajectory = bug or attack)
    3. Program classification (sorting, crypto, compression, etc.)
    4. Structural optimization suggestions

Architecture:
    TrajectoryEncoder:  Encodes S3 trajectory windows into fixed-size vectors
    ProgramFingerprint: Compact semantic fingerprint of a program's behavior
    SemanticClassifier: Classifies programs by their geometric topology
    LLMBridge:          Main interface for LLM-compatible output

Key Equations:
    Encoding: E(gamma) = [mean(q), var(q), curvature, entropy, periodicity]
    Distance: d(P1, P2) = ||E(gamma_1) - E(gamma_2)||
    Classification: argmin_c d(E(gamma), centroid_c)
"""
from __future__ import annotations

import math
import hashlib
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from living_atlas import AtlasQuaternion
from geometric_isa import InstructionBlock, GeometricProgram


# ======================================================================
#  TrajectoryEncoder — Encodes S3 trajectories into fixed-size vectors
# ======================================================================

class TrajectoryEncoder:
    """
    Encodes a sequence of S3 quaternion coordinates into a fixed-size
    feature vector suitable for LLM embedding or classical ML.

    Features extracted:
        1. Mean quaternion (4 floats) — centroid of the trajectory
        2. Variance (4 floats) — spread of the trajectory
        3. Curvature (1 float) — average geodesic step size
        4. Entropy (1 float) — Shannon entropy of quaternion component distribution
        5. Periodicity (1 float) — autocorrelation peak period
        6. Total geodesic length (1 float) — path length on S3
        7. Block count (1 float) — number of distinct instruction blocks
        8. Chaotic fraction (1 float) — fraction of chaotic blocks

    Total: 14-dimensional feature vector.
    """

    FEATURE_DIM = 14

    def encode(self, program: GeometricProgram) -> List[float]:
        """Encode a GeometricProgram into a 14-D feature vector."""
        positions = [b.position for b in program.blocks]
        if not positions:
            return [0.0] * self.FEATURE_DIM

        n = len(positions)

        # 1. Mean quaternion (4D)
        w_mean = sum(p.w for p in positions) / n
        x_mean = sum(p.x for p in positions) / n
        y_mean = sum(p.y for p in positions) / n
        z_mean = sum(p.z for p in positions) / n

        # 2. Variance (4D)
        w_var = sum((p.w - w_mean)**2 for p in positions) / n
        x_var = sum((p.x - x_mean)**2 for p in positions) / n
        y_var = sum((p.y - y_mean)**2 for p in positions) / n
        z_var = sum((p.z - z_mean)**2 for p in positions) / n

        # 3. Curvature — average geodesic step between consecutive blocks
        curvature = 0.0
        if n > 1:
            total_dist = sum(
                positions[i].geodesic_distance(positions[i+1])
                for i in range(n - 1)
            )
            curvature = total_dist / (n - 1)

        # 4. Entropy — Shannon entropy across all 4 quaternion components
        # Discretize each component into 16 bins and average the entropies
        entropy = 0.0
        for component_getter in [
            lambda p: p.w, lambda p: p.x, lambda p: p.y, lambda p: p.z
        ]:
            bins = [0] * 16
            for p in positions:
                val = component_getter(p)
                idx = min(15, max(0, int((val + 1.0) * 8)))
                bins[idx] += 1
            comp_entropy = 0.0
            for count in bins:
                if count > 0:
                    prob = count / n
                    comp_entropy -= prob * math.log2(prob)
            entropy += comp_entropy
        entropy /= 4.0  # Average across 4 components

        # 5. Periodicity — simple autocorrelation check
        periodicity = 0.0
        if n >= 4:
            w_seq = [p.w for p in positions]
            best_corr = 0.0
            best_period = 0
            for period in range(1, min(n // 2, 32)):
                corr = 0.0
                count = 0
                for i in range(n - period):
                    corr += w_seq[i] * w_seq[i + period]
                    count += 1
                if count > 0:
                    corr /= count
                    if corr > best_corr:
                        best_corr = corr
                        best_period = period
            periodicity = float(best_period) / n if best_period > 0 else 0.0

        # 6. Total geodesic length
        total_length = 0.0
        if n > 1:
            total_length = sum(
                positions[i].geodesic_distance(positions[i+1])
                for i in range(n - 1)
            )

        # 7. Block count (normalized)
        block_count = float(n) / max(program.total_cycles, 1)

        # 8. Chaotic fraction
        chaotic = sum(1 for b in program.blocks if b.is_chaotic)
        chaotic_frac = chaotic / n if n > 0 else 0.0

        return [
            w_mean, x_mean, y_mean, z_mean,
            w_var, x_var, y_var, z_var,
            curvature, entropy, periodicity,
            total_length, block_count, chaotic_frac,
        ]

    def feature_names(self) -> List[str]:
        return [
            "w_mean", "x_mean", "y_mean", "z_mean",
            "w_var", "x_var", "y_var", "z_var",
            "curvature", "entropy", "periodicity",
            "total_length", "block_density", "chaotic_frac",
        ]


# ======================================================================
#  ProgramFingerprint — Compact semantic identity
# ======================================================================

@dataclass
class ProgramFingerprint:
    """
    A compact semantic fingerprint of a program's geometric behavior.

    The fingerprint encodes the program's topology into a form that
    can be compared, clustered, and searched.
    """
    name: str
    isa_origin: str
    features: List[float]
    n_blocks: int
    n_cycles: int
    category: str = ""  # Auto-classified category

    @property
    def feature_norm(self) -> float:
        return math.sqrt(sum(f**2 for f in self.features))

    def distance(self, other: 'ProgramFingerprint') -> float:
        """Euclidean distance between two fingerprints."""
        return math.sqrt(sum(
            (a - b)**2 for a, b in zip(self.features, other.features)
        ))

    def to_dict(self) -> Dict:
        return {
            "name": self.name,
            "isa": self.isa_origin,
            "blocks": self.n_blocks,
            "cycles": self.n_cycles,
            "category": self.category,
            "norm": f"{self.feature_norm:.4f}",
        }


# ======================================================================
#  SemanticClassifier — Program classification by topology
# ======================================================================

class SemanticClassifier:
    """
    Classifies programs by their geometric fingerprints.

    Known categories are defined by prototype fingerprints.
    New programs are classified to the nearest prototype.
    """

    def __init__(self):
        self.prototypes: Dict[str, ProgramFingerprint] = {}

    def register_prototype(self, fingerprint: ProgramFingerprint) -> None:
        """Register a known program as a category prototype."""
        self.prototypes[fingerprint.category] = fingerprint

    def classify(self, fingerprint: ProgramFingerprint) -> Tuple[str, float]:
        """
        Classify a program by finding the nearest prototype.
        Returns (category, distance).
        """
        if not self.prototypes:
            return ("unknown", float('inf'))

        best_cat = "unknown"
        best_dist = float('inf')
        for cat, proto in self.prototypes.items():
            d = fingerprint.distance(proto)
            if d < best_dist:
                best_dist = d
                best_cat = cat
        return best_cat, best_dist


# ======================================================================
#  LLMBridge — Main interface
# ======================================================================

class LLMBridge:
    """
    The Semantic Organ: connects geometric execution to LLM understanding.

    Provides:
        1. encode(): Program -> 14-D feature vector
        2. fingerprint(): Program -> ProgramFingerprint
        3. classify(): Program -> category label
        4. describe(): Program -> natural language description
        5. compare(): Program x Program -> similarity score
    """

    def __init__(self):
        self.encoder = TrajectoryEncoder()
        self.classifier = SemanticClassifier()
        self.fingerprint_db: List[ProgramFingerprint] = []

    def encode(self, program: GeometricProgram) -> List[float]:
        """Encode a program into a feature vector."""
        return self.encoder.encode(program)

    def fingerprint(
        self, program: GeometricProgram, name: str = ""
    ) -> ProgramFingerprint:
        """Create a semantic fingerprint for a program."""
        features = self.encode(program)
        fp = ProgramFingerprint(
            name=name,
            isa_origin=program.isa_origin,
            features=features,
            n_blocks=len(program.blocks),
            n_cycles=program.total_cycles,
        )
        self.fingerprint_db.append(fp)
        return fp

    def classify(self, program: GeometricProgram) -> Tuple[str, float]:
        """Classify a program by its geometric topology."""
        fp = ProgramFingerprint(
            name="query", isa_origin=program.isa_origin,
            features=self.encode(program),
            n_blocks=len(program.blocks),
            n_cycles=program.total_cycles,
        )
        return self.classifier.classify(fp)

    def compare(
        self, prog_a: GeometricProgram, prog_b: GeometricProgram
    ) -> float:
        """Compute similarity between two programs (0=identical, inf=different)."""
        fa = self.encode(prog_a)
        fb = self.encode(prog_b)
        return math.sqrt(sum((a - b)**2 for a, b in zip(fa, fb)))

    def describe(self, program: GeometricProgram) -> str:
        """Generate a natural language description of the program's topology."""
        features = self.encode(program)
        names = self.encoder.feature_names()
        summary = program.trajectory_summary()

        curvature = features[8]
        entropy = features[9]
        chaotic_frac = features[13]
        block_density = features[12]

        lines = [
            f"Program ({summary['isa_origin'] or 'unknown ISA'}):",
            f"  {summary['total_blocks']} instruction blocks across {summary['total_cycles']} cycles.",
        ]

        if chaotic_frac > 0.5:
            lines.append("  The program is predominantly CHAOTIC -- Berry phase corrections are active.")
        elif chaotic_frac > 0.1:
            lines.append("  The program has some chaotic sections requiring holonomic correction.")
        else:
            lines.append("  The program is predominantly LINEAR -- algebraically predictable.")

        if entropy > 3.0:
            lines.append("  High topological entropy: diverse orbit key signatures.")
        elif entropy > 1.0:
            lines.append("  Moderate topological entropy: several distinct computational phases.")
        else:
            lines.append("  Low topological entropy: repetitive structure (likely a tight loop).")

        if curvature > 1.0:
            lines.append("  High curvature: frequent transitions between algebraic laws.")
        elif curvature > 0.1:
            lines.append("  Moderate curvature: periodic phase changes.")
        else:
            lines.append("  Low curvature: stable, continuous execution.")

        return "\n".join(lines)

    def print_report(self) -> None:
        """Print all known fingerprints."""
        print("\n  =============================================")
        print("  LLM BRIDGE -- Semantic Organ")
        print("  =============================================")
        print(f"    Known fingerprints: {len(self.fingerprint_db)}")
        print(f"    Prototypes:         {len(self.classifier.prototypes)}")

        if self.fingerprint_db:
            print(f"\n    {'Name':<20} {'ISA':<10} {'Blocks':>6} {'Cycles':>7} {'Category':<15} {'Norm':>8}")
            print(f"    {'-'*20} {'-'*10} {'-'*6} {'-'*7} {'-'*15} {'-'*8}")
            for fp in self.fingerprint_db:
                print(
                    f"    {fp.name:<20} {fp.isa_origin:<10} "
                    f"{fp.n_blocks:>6} {fp.n_cycles:>7} "
                    f"{fp.category:<15} {fp.feature_norm:>8.4f}"
                )
        print()


# ======================================================================
#  Self-Test
# ======================================================================

if __name__ == "__main__":
    print("\n=== LLM BRIDGE -- Semantic Organ ===\n")

    from geometric_isa import ProgramLifter

    MODULUS = 256
    lifter = ProgramLifter(MODULUS)
    bridge = LLMBridge()

    # --- Program 1: Linear counter ---
    trace_linear = []
    val = 0
    for t in range(80):
        trace_linear.append([val, t % 256])
        val = (val + 3) % MODULUS

    prog_linear = lifter.lift(trace_linear, isa_origin="6502")
    fp_linear = bridge.fingerprint(prog_linear, name="linear_counter")
    fp_linear.category = "counter"
    bridge.classifier.register_prototype(fp_linear)

    # --- Program 2: Fibonacci ---
    trace_fib = []
    a, b = 1, 1
    for t in range(80):
        trace_fib.append([a, b])
        a, b = b, (a + b) % MODULUS

    prog_fib = lifter.lift(trace_fib, isa_origin="6502")
    fp_fib = bridge.fingerprint(prog_fib, name="fibonacci")
    fp_fib.category = "recurrence"
    bridge.classifier.register_prototype(fp_fib)

    # --- Program 3: XOR noise ---
    trace_xor = []
    x = 42
    for t in range(80):
        trace_xor.append([x, t % 256])
        x ^= (x << 3) & 0xFF
        x ^= (x >> 5) & 0xFF
        x ^= (x << 4) & 0xFF
        x &= 0xFF

    prog_xor = lifter.lift(trace_xor, isa_origin="6502")
    fp_xor = bridge.fingerprint(prog_xor, name="xorshift")
    fp_xor.category = "prng"
    bridge.classifier.register_prototype(fp_xor)

    # --- Test 1: Semantic descriptions ---
    print("  Test 1: Semantic descriptions")
    for prog, name in [(prog_linear, "linear"), (prog_fib, "fibonacci"), (prog_xor, "xorshift")]:
        desc = bridge.describe(prog)
        print(f"\n  [{name}]")
        for line in desc.split("\n"):
            print(f"    {line}")

    # --- Test 2: Program classification ---
    print("\n\n  Test 2: Program classification")
    # Create a new linear counter (different stride) and classify it
    trace_new = []
    val = 0
    for t in range(80):
        trace_new.append([val, t % 256])
        val = (val + 7) % MODULUS  # Different stride

    prog_new = lifter.lift(trace_new, isa_origin="rv32i")
    cat, dist = bridge.classify(prog_new)
    print(f"    New program (stride +7, rv32i): classified as '{cat}' (dist={dist:.4f})")

    # --- Test 3: Cross-program similarity ---
    print("\n  Test 3: Cross-program similarity")
    pairs = [
        ("linear vs fibonacci", prog_linear, prog_fib),
        ("linear vs xorshift", prog_linear, prog_xor),
        ("fibonacci vs xorshift", prog_fib, prog_xor),
        ("linear vs linear+7", prog_linear, prog_new),
    ]
    for label, pa, pb in pairs:
        sim = bridge.compare(pa, pb)
        print(f"    {label:<30} distance={sim:.4f}")

    # --- Report ---
    bridge.print_report()

    print("  === LLM Bridge tests complete ===\n")
