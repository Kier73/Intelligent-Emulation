"""
holonomy_engine.py — Berry Phase Curvature Correction for Chaotic Sequences

Abstracts the monodromy matrix computation and Berry phase decomposition
from VL_Continuity/Vl_holonomy.py into a reusable engine that integrates
with the General Bit Predict system.

The Problem:
    Linear orbit keys (c1, c2) over Z/MZ predict only sequences whose
    algebraic law is constant. When the law *changes* over time (e.g.,
    Xorshift PRNG, Collatz branching, conditional execution), the linear
    daemon produces entropy collisions — prediction accuracy drops.

The Solution:
    Track the *trajectory* of orbit keys (c1(t), c2(t)) over time.
    If this trajectory forms a closed or quasi-closed loop in parameter
    space, compute:

        P = M(c1(T-1)) · ... · M(c1(0))     — monodromy matrix

        Φ_total   = arg(eigenvalue of P)       — total accumulated phase
        Φ_dynamic = Σ arg(λ(t))                — sum of instantaneous phases
        Φ_Berry   = Φ_total - Φ_dynamic        — purely geometric phase

    The Berry phase Φ_Berry encodes the *curvature* of the sequence's
    evolution through parameter space. It is the "earned structure" that
    linear daemons cannot see.

    By applying the holonomic rotation (as a quaternion correction) to
    the predicted state, the daemon can account for the geometric curvature
    and predict chaotic sequences that would otherwise appear random.

Key Equations:
    Companion matrix:   M(c1, c2) = [[c1, c2], [1, 0]]
    Monodromy:          P = ∏ M(c1(t), c2(t))   for t in [0, T)
    Phase decomposition: Φ_Berry = Φ_total - Φ_dynamic
    Area-phase relation: |Φ_Berry| ~ enclosed area in (c1, c2) space
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import List, Optional, Tuple, Dict

import numpy as np


# ══════════════════════════════════════════════════════════════════════
#  Core Holonomy Computations
# ══════════════════════════════════════════════════════════════════════

def companion_matrix(c1: float, c2: float) -> np.ndarray:
    """Companion matrix M = [[c1, c2], [1, 0]] for the orbit key (c1, c2)."""
    return np.array([[c1, c2], [1.0, 0.0]], dtype=complex)


def compute_monodromy(
    c1_trajectory: List[float],
    c2_trajectory: List[float],
) -> Tuple[np.ndarray, List[complex]]:
    """
    Compute the monodromy matrix P = ∏ M(c1(t), c2(t))
    and the trajectory of dominant eigenvalues.

    Returns:
        P: 2x2 monodromy matrix
        eigenval_trajectory: list of dominant eigenvalues at each step
    """
    P = np.eye(2, dtype=complex)
    eigenval_traj = []

    for c1, c2 in zip(c1_trajectory, c2_trajectory):
        M = companion_matrix(c1, c2)
        P = M @ P

        # Compute instantaneous eigenvalues
        disc = complex(c1**2 + 4 * c2)
        lam = (c1 + np.sqrt(disc)) / 2
        mu = (c1 - np.sqrt(disc)) / 2

        # Track the dominant eigenvalue
        if abs(lam) >= abs(mu):
            eigenval_traj.append(lam)
        else:
            eigenval_traj.append(mu)

    return P, eigenval_traj


def decompose_phase(
    P: np.ndarray,
    eigenval_trajectory: List[complex],
) -> Dict[str, float]:
    """
    Decompose the total accumulated phase into dynamic and Berry components.

    Total phase:   arg of monodromy eigenvalue
    Dynamic phase: Σ arg(λ(t)) — instantaneous eigenvalue accumulation
    Berry phase:   total - dynamic — purely geometric contribution

    Returns dict with phi_total, phi_dynamic, phi_berry, spectral_radius.
    """
    eigvals = np.linalg.eigvals(P)
    # Pick the eigenvalue closest to the unit circle
    on_circle = sorted(eigvals, key=lambda e: abs(abs(e) - 1.0))
    eig = on_circle[0]

    phi_total = float(np.angle(eig))
    phi_dynamic = float(np.sum([np.angle(lam) for lam in eigenval_trajectory]))

    # Berry phase = total - dynamic (mod 2π), normalized to [-π, π]
    phi_berry = phi_total - (phi_dynamic % (2 * math.pi))
    phi_berry = (phi_berry + math.pi) % (2 * math.pi) - math.pi

    return {
        "phi_total": phi_total,
        "phi_dynamic": phi_dynamic,
        "phi_berry": phi_berry,
        "spectral_radius": float(abs(eig)),
        "monodromy_eigenvalue": complex(eig),
    }


def enclosed_area(c1_trajectory: List[float], c2_trajectory: List[float]) -> float:
    """
    Signed area enclosed by the orbit key trajectory in (c1, c2) parameter space.
    Uses the shoelace formula.

    A non-zero enclosed area implies a non-zero Berry phase.
    """
    c1 = np.array(c1_trajectory, dtype=float)
    c2 = np.array(c2_trajectory, dtype=float)
    # Close the loop
    c1_ = np.append(c1, c1[0])
    c2_ = np.append(c2, c2[0])
    return 0.5 * float(np.abs(np.sum(c1_[:-1] * c2_[1:] - c1_[1:] * c2_[:-1])))


# ══════════════════════════════════════════════════════════════════════
#  Holonomy Analysis Result
# ══════════════════════════════════════════════════════════════════════

@dataclass
class HolonomyResult:
    """Complete holonomy analysis for an orbit key trajectory."""
    phi_total: float
    phi_dynamic: float
    phi_berry: float
    spectral_radius: float
    enclosed_area: float
    trajectory_length: int
    is_chaotic: bool           # True if Berry phase indicates curvature
    correction_angle: float    # Angle to apply as holonomic correction
    correction_axis: Tuple[float, float, float]  # Axis for quaternion correction

    @property
    def berry_degrees(self) -> float:
        return math.degrees(self.phi_berry)


# ══════════════════════════════════════════════════════════════════════
#  Sliding Window Orbit Key Tracker
# ══════════════════════════════════════════════════════════════════════

class OrbitKeyTracker:
    """
    Tracks the evolution of orbit keys over time using a sliding window.

    Given a sequence of values v(0), v(1), ..., v(N), extracts the local
    orbit key (c1(t), c2(t)) at each timestep using a 4-value window:

        c1(t) * v(t+1) + c2(t) * v(t) ≡ v(t+2)   (mod M)

    The resulting trajectory (c1(t), c2(t)) is the input to the
    holonomy engine.
    """

    def __init__(self, modulus: int):
        self.modulus = modulus

    def _solve_local_key(
        self, a0: int, a1: int, a2: int, a3: int
    ) -> Optional[Tuple[int, int]]:
        """Solve for local (c1, c2) from a 4-value window."""
        # Constant
        if a0 == a1 == a2 == a3:
            return (1, 0)

        # Arithmetic progression
        d01 = (a1 - a0) % self.modulus
        d12 = (a2 - a1) % self.modulus
        d23 = (a3 - a2) % self.modulus
        if d01 == d12 == d23:
            return (2, self.modulus - 1)

        # Cramer's rule
        det = (a1 * a1 - a0 * a2) % self.modulus
        try:
            inv_det = pow(det, -1, self.modulus)
        except (ValueError, ZeroDivisionError):
            return None

        c1 = ((a1 * a2 - a0 * a3) * inv_det) % self.modulus
        c2 = ((a1 * a3 - a2 * a2) * inv_det) % self.modulus
        return (c1, c2)

    def extract_trajectory(
        self, values: List[int]
    ) -> Tuple[List[float], List[float], List[Optional[Tuple[int, int]]]]:
        """
        Extract the orbit key trajectory from a value sequence.

        Returns:
            c1_traj: float trajectory of c1 values (for monodromy computation)
            c2_traj: float trajectory of c2 values
            raw_keys: list of (c1, c2) tuples or None at each position
        """
        c1_traj = []
        c2_traj = []
        raw_keys = []

        for i in range(len(values) - 3):
            key = self._solve_local_key(
                values[i], values[i + 1], values[i + 2], values[i + 3]
            )
            if key is not None:
                c1_traj.append(float(key[0]))
                c2_traj.append(float(key[1]))
            else:
                # Use previous value or zero for continuity
                c1_traj.append(c1_traj[-1] if c1_traj else 0.0)
                c2_traj.append(c2_traj[-1] if c2_traj else 0.0)
            raw_keys.append(key)

        return c1_traj, c2_traj, raw_keys


# ══════════════════════════════════════════════════════════════════════
#  HolonomyEngine — Main Interface
# ══════════════════════════════════════════════════════════════════════

class HolonomyEngine:
    """
    Computes Berry phase curvature corrections for sequences whose
    orbit keys evolve over time.

    Usage:
        engine = HolonomyEngine(modulus=2**64)
        result = engine.analyze(values)

        if result.is_chaotic:
            # Apply correction_angle around correction_axis as a
            # quaternion rotation to the predicted state.
            ...
    """

    # Berry phase threshold: below this, the sequence is effectively linear
    CHAOS_THRESHOLD = 0.01  # radians (~0.57 degrees)

    def __init__(self, modulus: int):
        self.modulus = modulus
        self.tracker = OrbitKeyTracker(modulus)

    def analyze(self, values: List[int]) -> HolonomyResult:
        """
        Full holonomy analysis of a value sequence.

        1. Extract orbit key trajectory (c1(t), c2(t))
        2. Compute monodromy matrix P
        3. Decompose phase into dynamic + Berry
        4. Determine if the Berry phase indicates chaotic curvature
        5. Compute correction parameters
        """
        if len(values) < 8:
            return HolonomyResult(
                phi_total=0.0, phi_dynamic=0.0, phi_berry=0.0,
                spectral_radius=1.0, enclosed_area=0.0,
                trajectory_length=len(values), is_chaotic=False,
                correction_angle=0.0, correction_axis=(1.0, 0.0, 0.0),
            )

        # Extract trajectory
        c1_traj, c2_traj, raw_keys = self.tracker.extract_trajectory(values)

        if len(c1_traj) < 4:
            return HolonomyResult(
                phi_total=0.0, phi_dynamic=0.0, phi_berry=0.0,
                spectral_radius=1.0, enclosed_area=0.0,
                trajectory_length=len(values), is_chaotic=False,
                correction_angle=0.0, correction_axis=(1.0, 0.0, 0.0),
            )

        # Normalization strategy for the monodromy computation:
        # What matters for Berry phase is the VARIATION of orbit keys, not
        # their absolute magnitude. We center and scale the trajectory so that:
        #   - Constant trajectory → all zeros → identity matrices → zero Berry phase
        #   - Varying trajectory → unit-scale variations → meaningful phase angles
        c1_arr = np.array(c1_traj, dtype=float)
        c2_arr = np.array(c2_traj, dtype=float)

        c1_mean, c1_std = float(np.mean(c1_arr)), float(np.std(c1_arr))
        c2_mean, c2_std = float(np.mean(c2_arr)), float(np.std(c2_arr))

        # Normalize: center and scale to unit variance
        # Add small epsilon to prevent division by zero for constant sequences
        eps = 1e-12
        c1_comp = [(c - c1_mean) / (c1_std + eps) for c in c1_traj]
        c2_comp = [(c - c2_mean) / (c2_std + eps) for c in c2_traj]

        # Compute enclosed area in original (raw) parameter space, normalized by modulus
        area = enclosed_area(
            [c / self.modulus for c in c1_traj],
            [c / self.modulus for c in c2_traj]
        )

        # Compute monodromy and phase decomposition on normalized trajectory
        P, eigenval_traj = compute_monodromy(c1_comp, c2_comp)
        phase = decompose_phase(P, eigenval_traj)

        # Determine correction axis from the Berry phase direction
        # The correction axis is the normalized gradient direction in (c1, c2, t) space
        berry_abs = abs(phase["phi_berry"])
        is_chaotic = berry_abs > self.CHAOS_THRESHOLD

        # Correction axis: derived from the monodromy eigenvector direction
        # projected onto S3 tangent space
        if is_chaotic:
            eig = phase["monodromy_eigenvalue"]
            # Map complex eigenvalue to 3D axis
            axis_x = float(np.real(eig))
            axis_y = float(np.imag(eig))
            axis_z = phase["phi_berry"] / math.pi  # normalized Berry contribution
            mag = math.sqrt(axis_x**2 + axis_y**2 + axis_z**2)
            if mag > 1e-12:
                correction_axis = (axis_x / mag, axis_y / mag, axis_z / mag)
            else:
                correction_axis = (1.0, 0.0, 0.0)
        else:
            correction_axis = (1.0, 0.0, 0.0)

        return HolonomyResult(
            phi_total=phase["phi_total"],
            phi_dynamic=phase["phi_dynamic"],
            phi_berry=phase["phi_berry"],
            spectral_radius=phase["spectral_radius"],
            enclosed_area=area,
            trajectory_length=len(c1_traj),
            is_chaotic=is_chaotic,
            correction_angle=phase["phi_berry"] if is_chaotic else 0.0,
            correction_axis=correction_axis,
        )

    def analyze_multi_position(
        self,
        position_values: List[List[int]],
    ) -> List[HolonomyResult]:
        """
        Analyze holonomy for multiple register/byte positions simultaneously.

        Returns a list of HolonomyResult, one per position.
        """
        return [self.analyze(values) for values in position_values]

    def print_report(self, result: HolonomyResult, label: str = "") -> None:
        """Print a human-readable holonomy report."""
        print(f"\n  {'-' * 55}")
        print(f"  Holonomy Analysis: {label}")
        print(f"    Trajectory length: {result.trajectory_length}")
        print(f"    Enclosed area:     {result.enclosed_area:.6f}")
        print(f"    Phi_total:         {result.phi_total:.6f} rad ({math.degrees(result.phi_total):.2f} deg)")
        print(f"    Phi_dynamic:       {result.phi_dynamic:.6f} rad")
        print(f"    Phi_Berry:         {result.phi_berry:.6f} rad ({result.berry_degrees:.2f} deg)")
        print(f"    Spectral radius:   {result.spectral_radius:.6f}")
        print(f"    Chaotic:           {'YES' if result.is_chaotic else 'no'}")
        if result.is_chaotic:
            print(f"    Correction angle:  {result.correction_angle:.6f} rad")
            print(f"    Correction axis:   {result.correction_axis}")


# ══════════════════════════════════════════════════════════════════════
#  Self-Test
# ══════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    print("\n=== HOLONOMY ENGINE -- Berry Phase Analysis ===\n")

    # Test 1: Linear sequence (should have Berry phase ≈ 0)
    print("  Test 1: Linear arithmetic sequence (stride +7)")
    linear_vals = [(7 * t) % 256 for t in range(50)]
    engine = HolonomyEngine(modulus=256)
    result = engine.analyze(linear_vals)
    engine.print_report(result, "Linear stride +7")
    assert not result.is_chaotic, "Linear sequence should not be chaotic"
    print("  [OK] Linear sequence correctly identified as non-chaotic\n")

    # Test 2: Xorshift-like sequence (should have Berry phase ≠ 0)
    print("  Test 2: Xorshift-like chaotic sequence")
    xor_vals = [42]
    for _ in range(99):
        x = xor_vals[-1]
        x ^= (x << 3) & 0xFF
        x ^= (x >> 5) & 0xFF
        x ^= (x << 4) & 0xFF
        xor_vals.append(x & 0xFF)
    result_xor = engine.analyze(xor_vals)
    engine.print_report(result_xor, "Xorshift-like PRNG")
    print(f"  {'[OK]' if result_xor.is_chaotic else '[FAIL]'} Chaotic sequence detection\n")

    # Test 3: Fibonacci mod 256 (deterministic but nonlinear)
    print("  Test 3: Fibonacci mod 256")
    fib_vals = [1, 1]
    for _ in range(48):
        fib_vals.append((fib_vals[-1] + fib_vals[-2]) % 256)
    result_fib = engine.analyze(fib_vals)
    engine.print_report(result_fib, "Fibonacci mod 256")

    print("\n  === All tests complete ===\n")
