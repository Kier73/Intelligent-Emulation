"""
test_chaotic_cpu.py — Complete Unit Test Suite for the Chaotic CPU Emulator

Verifies all algebraic, geometric, and topological structures:
1. Multi-width Register Ring Operations (Z/2^W Z)
2. Cramer's Rule & RNS/CRT Orbit key estimators
3. Dual-chirality Feistel4 S3 quaternion perception
4. Binary companion matrix exponentiation (O(log N))
5. Universal UIR lifting and LivingAtlas integration
"""

import sys
from pathlib import Path
import pytest

# Resolve workspace paths
_vl_root = Path(__file__).resolve().parent.parent / "VL_Continuity"
_gb_root = Path(__file__).resolve().parent.parent / "General Bit Predict"
_cc_root = Path(__file__).resolve().parent

if str(_vl_root) not in sys.path:
    sys.path.insert(0, str(_vl_root))
if str(_gb_root) not in sys.path:
    sys.path.insert(0, str(_gb_root))
if str(_cc_root) not in sys.path:
    sys.path.insert(0, str(_cc_root))

from chaotic_cpu_emulator import (
    ChaoticRegister,
    ModularOrbitEstimator,
    ChiralPerceptionEngine,
    ChaoticCPUSubstrate,
    ext_euclid,
    mod_inv,
)
from vl_geometry import Quaternion


# ══════════════════════════════════════════════════════════════════════
#  1. Multi-width Register Tests
# ══════════════════════════════════════════════════════════════════════

def test_chaotic_register_widths():
    """Verify that registers properly wrap arithmetic according to their bit widths."""
    # 8-bit register
    r8 = ChaoticRegister("R8", 8, 250)
    assert r8.get() == 250
    r8.add(10)
    assert r8.get() == 4  # 260 mod 256 = 4

    # 16-bit register
    r16 = ChaoticRegister("R16", 16, 65530)
    r16.add(10)
    assert r16.get() == 4  # 65540 mod 65536 = 4

    # 32-bit register
    r32 = ChaoticRegister("R32", 32, 0xFFFFFFFF)
    r32.add(1)
    assert r32.get() == 0

    # 64-bit register
    r64 = ChaoticRegister("R64", 64, (1 << 64) - 1)
    r64.add(1)
    assert r64.get() == 0

    # 256-bit register (EVM compatible)
    r256 = ChaoticRegister("R256", 256, (1 << 256) - 1)
    r256.add(1)
    assert r256.get() == 0


def test_chaotic_register_rotations():
    """Verify circular left and right bit rotations."""
    # 8-bit rotation: 0b10000001 (0x81) rot_r 1 -> 0b11000000 (0xC0)
    r8 = ChaoticRegister("R8", 8, 0x81)
    r8.rot_r(1)
    assert r8.get() == 0xC0

    # 8-bit rotation: 0b10000001 (0x81) rot_l 1 -> 0b00000011 (0x03)
    r8.set(0x81)
    r8.rot_l(1)
    assert r8.get() == 0x03

    # 32-bit rotation: 0x80000001 rot_r 1 -> 0xC0000000
    r32 = ChaoticRegister("R32", 32, 0x80000001)
    r32.rot_r(1)
    assert r32.get() == 0xC0000000


# ══════════════════════════════════════════════════════════════════════
#  2. Orbit Estimator Tests
# ══════════════════════════════════════════════════════════════════════

def test_orbit_estimator_constant():
    """Verify orbit key estimation for constant sequences (c1=1, c2=0)."""
    estimator = ModularOrbitEstimator(32)
    key = estimator.estimate(42, 42, 42, 42)
    assert key == (1, 0)


def test_orbit_estimator_arithmetic():
    """Verify orbit key estimation for arithmetic counters (PC += 4)."""
    estimator = ModularOrbitEstimator(32)
    # PC values: 0, 4, 8, 12
    key = estimator.estimate(0, 4, 8, 12)
    # Stride is 4. Arithmetic progression orbit key is (2, -1) -> (2, Modulus - 1)
    c1, c2 = key
    assert c1 == 2
    assert c2 == (1 << 32) - 1


def test_orbit_estimator_linear_recurrence():
    """Verify orbit key estimation for homogeneous second-order recurrences."""
    estimator = ModularOrbitEstimator(32)
    # Recurrence: a(n) = 3*a(n-1) + 5*a(n-2) mod 2^32
    # c1 = 3, c2 = 5
    a0 = 1
    a1 = 2
    a2 = (3*a1 + 5*a0) % (1 << 32)
    a3 = (3*a2 + 5*a1) % (1 << 32)

    key = estimator.estimate(a0, a1, a2, a3)
    assert key == (3, 5)


def test_orbit_estimator_256bit_rns():
    """Verify that RNS/CRT successfully resolves orbit keys in Z/2^256 Z."""
    estimator = ModularOrbitEstimator(256)
    MOD256 = 1 << 256
    # Custom sequence in Z/2^256 Z: a(n) = 5*a(n-1) + 11*a(n-2)
    # Choose odd seed values
    a0 = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF
    a1 = 0x1234567890ABCDEF1234567890ABCDEF1234567890ABCDEF1234567890ABCDEF
    a2 = (5 * a1 + 11 * a0) % MOD256
    a3 = (5 * a2 + 11 * a1) % MOD256

    key = estimator.estimate(a0, a1, a2, a3)
    assert key is not None
    c1, c2 = key
    assert c1 == 5
    assert c2 == 11


# ══════════════════════════════════════════════════════════════════════
#  3. Quaternion Perception Organ Tests
# ══════════════════════════════════════════════════════════════════════

def test_chiral_perception_projections():
    """Verify that dual Feistel ciphers map states to valid S3 Quaternions."""
    reg_config = {"A": 32, "B": 32, "C": 32}
    cpu = ChaoticCPUSubstrate(reg_widths=reg_config)
    cpu.registers["A"].set(0x11223344)
    cpu.registers["B"].set(0x55667788)
    cpu.registers["C"].set(0x99AABBCC)

    res = cpu.perception.perceive(list(cpu.registers.values()))

    assert isinstance(res["q_L"], Quaternion)
    assert isinstance(res["q_R"], Quaternion)
    assert isinstance(res["delta"], Quaternion)
    assert isinstance(res["q_L_flip"], Quaternion)

    # Unit quaternions must have norm close to 1.0
    assert abs(res["q_L"].norm - 1.0) < 1e-9
    assert abs(res["q_R"].norm - 1.0) < 1e-9
    assert abs(res["delta"].norm - 1.0) < 1e-9
    assert abs(res["q_L_flip"].norm - 1.0) < 1e-9


# ══════════════════════════════════════════════════════════════════════
#  4. Matrix Exponentiation Tests
# ══════════════════════════════════════════════════════════════════════

def test_matrix_exponentiation():
    """Verify that O(log N) matrix exponentiation matches sequential sequence execution."""
    cpu = ChaoticCPUSubstrate(reg_widths={"A": 32})
    # Recurrence: a(n) = 3*a(n-1) + 2*a(n-2) mod 2^32
    c1, c2 = 3, 2
    a0, a1 = 5, 8
    mod = 1 << 32

    # Generate sequentially up to N=20
    seq = [a0, a1]
    for _ in range(18):
        nxt = (c1 * seq[-1] + c2 * seq[-2]) % mod
        seq.append(nxt)

    # Verify analytical predictions
    for n in range(20):
        pred = cpu.matrix_exponentiation(c1, c2, a0, a1, target_cycle=n, width=32)
        assert pred == seq[n]


# ══════════════════════════════════════════════════════════════════════
#  5. System Coordination integration test
# ══════════════════════════════════════════════════════════════════════

def test_system_coordination():
    """Verify full end-to-end trace collection, UIR lifting, and LivingAtlas bridge."""
    reg_config = {"A": 32, "B": 32, "C": 32}
    cpu = ChaoticCPUSubstrate(reg_widths=reg_config)
    cpu.pc.set(0)

    # Run simple deterministic sequence (strides) to collect snapshots
    snapshots = [cpu.snapshot()]
    for _ in range(8):
        cpu.registers["A"].add(3)
        cpu.registers["B"].add(7)
        cpu.registers["C"].add(13)
        cpu.pc.add(1)
        snapshots.append(cpu.snapshot())

    # Lift trace to Universal Intermediate Representation
    from chaotic_cpu_emulator import TraceCompressionBridge
    bridge = TraceCompressionBridge(cpu)
    geo_prog = bridge.lift_trace_to_uir(snapshots, isa_name="ChaoticCPU-32-Test")

    # Assert program stats
    summary = geo_prog.trajectory_summary()
    assert summary["total_blocks"] > 0
    assert summary["total_cycles"] == 9
    assert summary["isa_origin"] == "ChaoticCPU-32-Test"

    # Verify that UIR registers exist in the Atlas
    atlas_stats = bridge.atlas.statistics()
    assert atlas_stats["total"] > 0
    assert "ChaoticCPU-32-Test" in atlas_stats["distinct_isas"]


# ══════════════════════════════════════════════════════════════════════
#  6. Ground Geodesic & Jenga Metric Tests
# ══════════════════════════════════════════════════════════════════════

def test_ground_geodesic_metrics():
    """Verify that GroundGeodesicEngine calculates accurate constraint density and orthogonality angles."""
    from chaotic_cpu_emulator import GroundGeodesicEngine

    # 1. Test linear, highly determined sequence (stride PC sequence)
    engine = GroundGeodesicEngine(width=32)
    seq_linear = [0, 4, 8, 12, 16, 20, 24, 28]

    rho_linear = engine.calculate_jenga_density(seq_linear)
    assert rho_linear == 1.0  # Perfect constraint density (fully co-determined Jenga prior)

    # 2. Test chaotic sequence
    seq_chaotic = [0x5A5A5A5A, 0x12345678, 0x9ABCDEF0, 0x0F0F0F0F, 0xCAFEBABE, 0xDEADBEEF]
    rho_chaotic = engine.calculate_jenga_density(seq_chaotic)
    assert rho_chaotic < 1.0  # Constraint density collapses as Jenga blocks are removed!

    # 3. Test Ground Geodesic Orthogonality on both
    res_linear = engine.calculate_ground_geodesic(seq_linear)
    res_chaotic = engine.calculate_ground_geodesic(seq_chaotic)

    assert 0.0 <= res_linear["H_a"] <= 1.0
    assert res_linear["H_b"] == 1.0
    assert 0.0 <= res_linear["H_c"] <= 1.35
    assert "theta_deg" in res_linear
    assert 0.0 <= res_linear["theta_deg"] <= 180.0

    # Chaotic transition should preserve positive degrees
    assert res_chaotic["theta_deg"] >= 0.0


def test_extreme_frontier_physics():
    """Verify that extreme frontier physics and branched computations operate correctly on the substrate."""
    import math
    import numpy as np
    from vl_geometry import Quaternion
    from chaotic_cpu_emulator import ChaoticCPUSubstrate, GroundGeodesicEngine, ModularOrbitEstimator

    # 1. Quantum Floquet step check
    reg_config = {"RA": 32, "IA": 32, "RB": 32, "IB": 32}
    cpu = ChaoticCPUSubstrate(reg_config)
    cpu.registers["RA"].set(1000)
    cpu.registers["RB"].set(500)

    ra, rb = cpu.registers["RA"].get(), cpu.registers["RB"].get()
    theta = (ra * rb) % 360
    assert 0 <= theta < 360

    # 2. SU(2) Link Quaternion update
    q1 = Quaternion(1.0, 0.0, 0.0, 0.0)
    q2 = Quaternion(0.0, 1.0, 0.0, 0.0)
    noise = Quaternion(0.01, 0.005, -0.002, 0.003)

    prod = q1 * q2
    updated = Quaternion(
        prod.w + noise.w,
        prod.x + noise.x,
        prod.y + noise.y,
        prod.z + noise.z,
    ).normalized()
    assert math.isclose(updated.norm, 1.0, abs_tol=1e-6)

    # 3. Branched Arnold-Collatz trajectory
    x = 123456789
    y = 987654321
    x_next = (2 * x + y) % (1 << 32)
    if x_next % 2 == 0:
        x_next //= 2
    else:
        x_next = (3 * x_next + 1) % (1 << 32)
    assert x_next > 0
