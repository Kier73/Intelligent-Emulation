"""
BLM_D — Byte Language Model Daemon
════════════════════════════════════════════════════════════════════════════════
Instantiation of the VL_D framework over the byte ring ℤ/256ℤ and the byte
field GF(2⁸).

Objects:
  GF256              — exact GF(2⁸) arithmetic (AES polynomial)
  ByteOrbitEstimator — sliding orbit key (c₁, c₂) from byte windows
  ByteDaemon         — Binet evaluation, signature, generation over ℤ/256ℤ
  GF256Daemon        — exact Binet form over GF(2⁸)
  CodeSignatureProfiler — sliding signature trajectory for binary files/code
  TowerAnalyzer      — tower depth computation over byte sequences

Design principle: tests that fail are better than tests that are faked.
Every assertion here is falsifiable.
"""

from __future__ import annotations
import struct
from dataclasses import dataclass, field
from typing import List, Tuple, Optional, Dict
import numpy as np


# ══════════════════════════════════════════════════════════════════════
#  GF(2⁸) — Byte Field
# ══════════════════════════════════════════════════════════════════════

class GF256:
    """
    Arithmetic in GF(2⁸) = GF(2)[x] / p(x),
    where p(x) = x⁸ + x⁴ + x³ + x + 1  (AES / NIST standard).

    Elements are integers in {0, …, 255}.
    All operations are exact; no floating point.
    """
    POLY = 0x11B   # x⁸ + x⁴ + x³ + x + 1

    @staticmethod
    def add(a: int, b: int) -> int:
        """Addition = XOR in characteristic 2."""
        return a ^ b

    @staticmethod
    def mul(a: int, b: int) -> int:
        """Multiplication via Russian peasant algorithm, reducing mod POLY."""
        p = 0
        while b:
            if b & 1:
                p ^= a
            a <<= 1
            if a & 0x100:
                a ^= GF256.POLY
            b >>= 1
        return p & 0xFF

    @staticmethod
    def pow(a: int, n: int) -> int:
        """Fast exponentiation O(log n) for non-negative exponents."""
        if n < 0:
            raise ValueError("exponent must be non-negative")
        result = 1
        base = a & 0xFF
        while n > 0:
            if n & 1:
                result = GF256.mul(result, base)
            base = GF256.mul(base, base)
            n >>= 1
        return result

    @staticmethod
    def inv(a: int) -> int:
        """Multiplicative inverse via Fermat's little theorem: a^(2⁸-2)."""
        assert a != 0, "Zero has no inverse in GF(2⁸)"
        return GF256.pow(a, 254)   # a^(256-2) = a^(-1)

    @staticmethod
    def div(a: int, b: int) -> int:
        return GF256.mul(a, GF256.inv(b))

    @classmethod
    def build_log_table(cls) -> Tuple[List[int], List[int]]:
        """Precompute log/exp tables for generator g=3 (primitive root)."""
        exp = [0] * 512
        log = [0] * 256
        x = 1
        for i in range(255):
            exp[i] = x
            log[x] = i
            x = cls.mul(x, 3)
        for i in range(255, 512):
            exp[i] = exp[i - 255]
        return exp, log

    @classmethod
    def char_poly_roots(cls, c1: int, c2: int) -> Tuple[Optional[int], Optional[int]]:
        """
        Roots of x² + c1·x + c2 = 0 in GF(2⁸).
        (Note: subtraction = addition in char 2, so x² - c1·x - c2 = x² + c1·x + c2.)
        Returns (λ, μ) if both roots in GF(2⁸), else (None, None).
        Brute-force search — only 256 candidates.
        """
        roots = []
        for x in range(256):
            val = GF256.add(GF256.add(GF256.mul(x, x),
                                       GF256.mul(c1, x)), c2)
            if val == 0:
                roots.append(x)
        if len(roots) == 2:
            return roots[0], roots[1]
        if len(roots) == 1:
            return roots[0], roots[0]   # repeated root
        return None, None   # roots in GF(2¹⁶) extension


# ══════════════════════════════════════════════════════════════════════
#  Byte Orbit Estimator — ℤ/256ℤ
# ══════════════════════════════════════════════════════════════════════

@dataclass
class ByteOrbitEstimator:
    """
    Extracts the orbit key (c₁, c₂) from a byte sequence using
    consecutive 4-byte windows.

    Works over ℤ/256ℤ (integer arithmetic mod 256). Singular systems are
    searched exactly and rejected when the observations do not identify a
    unique coefficient pair.
    """

    def estimate(self, a0: int, a1: int, a2: int, a3: int
                 ) -> Optional[Tuple[int, int]]:
        """
        Solve the two recurrence equations over Z/256Z.

        A solution is returned only when the four observations determine one
        unique coefficient pair. Singular modular systems are not approximated
        with real least squares: that can satisfy one equation while violating
        the other, or conceal multiple valid laws.
        """
        a0, a1, a2, a3 = (int(v) & 0xFF for v in (a0, a1, a2, a3))
        det = (a1 * a1 - a0 * a2) & 0xFF

        if det & 1:
            det_inv = pow(det, -1, 256)
            c1 = ((a1 * a2 - a0 * a3) * det_inv) & 0xFF
            c2 = ((a1 * a3 - a2 * a2) * det_inv) & 0xFF
            if ((c1 * a1 + c2 * a0) & 0xFF) == a2 and ((c1 * a2 + c2 * a1) & 0xFF) == a3:
                return c1, c2
            return None

        solution = None
        for c1 in range(256):
            for c2 in range(256):
                if ((c1 * a1 + c2 * a0) & 0xFF) != a2:
                    continue
                if ((c1 * a2 + c2 * a1) & 0xFF) != a3:
                    continue
                if solution is not None:
                    return None
                solution = (c1, c2)
        return solution

    def sliding(self, data: bytes, step: int = 1) -> List[Optional[Tuple[int,int]]]:
        """
        Apply the estimator to every consecutive 4-byte window.
        Returns a list of (c1, c2) or None per window.
        """
        if step <= 0:
            raise ValueError("step must be positive")
        out = []
        for i in range(0, len(data) - 3, step):
            out.append(self.estimate(data[i], data[i+1], data[i+2], data[i+3]))
        return out


# ══════════════════════════════════════════════════════════════════════
#  ByteDaemon — VL_D over ℤ/256ℤ
# ══════════════════════════════════════════════════════════════════════

@dataclass
class ByteDaemon:
    """
    VL Daemon over ℤ/256ℤ.

    Uses matrix exponentiation for generation (exact, O(log n) per term).
    Binet form is applied when eigenvalues are well-defined over ℝ
    (the real-valued approximation is floored to the nearest byte).
    """
    c1: int      # recurrence law coefficient (mod 256)
    c2: int      # recurrence law coefficient (mod 256)
    a0: int      # initial condition byte 0
    a1: int      # initial condition byte 1

    def _mat_pow_mod(self, n: int) -> Tuple[int, int, int, int]:
        """
        Compute M^n mod 256 where M = [[c1, c2], [1, 0]].
        Returns (m00, m01, m10, m11).
        O(log n).
        """
        if n < 0:
            raise ValueError("exponent must be non-negative")
        def mat_mul(A, B):
            return (
                (A[0]*B[0] + A[1]*B[2]) % 256,
                (A[0]*B[1] + A[1]*B[3]) % 256,
                (A[2]*B[0] + A[3]*B[2]) % 256,
                (A[2]*B[1] + A[3]*B[3]) % 256,
            )
        result = (1, 0, 0, 1)   # identity
        base   = (self.c1 % 256, self.c2 % 256, 1, 0)
        while n > 0:
            if n & 1:
                result = mat_mul(result, base)
            base = mat_mul(base, base)
            n >>= 1
        return result

    def eval(self, n: int) -> int:
        """Evaluate a(n) mod 256 in O(log n). Exact."""
        if n < 0:
            raise ValueError("index must be non-negative")
        if n == 0: return self.a0 % 256
        if n == 1: return self.a1 % 256
        m = self._mat_pow_mod(n - 1)
        return (m[0] * self.a1 + m[1] * self.a0) % 256

    def generate(self, length: int, start_n: int = 0) -> bytes:
        """
        Generate `length` bytes of the daemon's sequence starting at a(start_n).
        O(length · log(start_n)) worst case; O(length) if start_n is small.
        """
        if length < 0 or start_n < 0:
            raise ValueError("length and start_n must be non-negative")
        if length == 0:
            return b""
        out = bytearray()
        a, b = self.eval(start_n), self.eval(start_n + 1)
        out.append(a); out.append(b)
        for _ in range(length - 2):
            nxt = (self.c1 * b + self.c2 * a) % 256
            out.append(nxt)
            a, b = b, nxt
        return bytes(out[:length])

    @property
    def signature(self) -> Tuple[int, int]:
        """The byte signature: (c1, c2) mod 256. 16-bit identity fingerprint."""
        return (self.c1 % 256, self.c2 % 256)

    @classmethod
    def from_bytes(cls, data: bytes) -> Optional['ByteDaemon']:
        """Resurrect a daemon from the first 4 bytes of a sequence."""
        if len(data) < 4:
            return None
        est = ByteOrbitEstimator()
        key = est.estimate(data[0], data[1], data[2], data[3])
        if key is None:
            return None
        return cls(c1=key[0], c2=key[1], a0=data[0], a1=data[1])

    def verify(self, data: bytes, max_check: int = 64) -> Tuple[int, int]:
        """
        Verify daemon against observed bytes.
        Returns (n_correct, n_checked).
        """
        correct = 0
        n = min(len(data), max_check)
        for i in range(n):
            if self.eval(i) == data[i]:
                correct += 1
        return correct, n


# ══════════════════════════════════════════════════════════════════════
#  GF256Daemon — Exact Binet over GF(2⁸)
# ══════════════════════════════════════════════════════════════════════

@dataclass
class GF256Daemon:
    """
    Exact VL Daemon over GF(2⁸).
    Binet form is exact when the characteristic polynomial splits over GF(2⁸).
    """
    c1: int
    c2: int
    lam: Optional[int]   # eigenvalue λ ∈ GF(2⁸) or None
    mu:  Optional[int]   # eigenvalue μ ∈ GF(2⁸) or None
    A:   Optional[int]   # Binet coefficient A
    B:   Optional[int]   # Binet coefficient B

    @classmethod
    def from_law(cls, c1: int, c2: int, a0: int, a1: int) -> 'GF256Daemon':
        lam, mu = GF256.char_poly_roots(c1, c2)
        A = B = None
        if lam is not None and lam == mu:
            A = a0 & 0xFF
            if lam == 0:
                # The nilpotent repeated-root case is represented directly by
                # its two initial values; all later terms are zero.
                B = a1 & 0xFF
            else:
                B = GF256.add(GF256.div(a1, lam), A)
        elif lam is not None:
            denom = GF256.add(lam, mu)   # lam - mu = lam + mu in char 2
            if denom != 0:
                A = GF256.div(GF256.add(a1, GF256.mul(mu, a0)), denom)
                B = GF256.div(GF256.add(GF256.mul(lam, a0), a1), denom)
        return cls(c1=c1, c2=c2, lam=lam, mu=mu, A=A, B=B)

    def eval(self, n: int) -> Optional[int]:
        """Evaluate a(n) in GF(2⁸). Returns None if Binet form is unavailable."""
        if n < 0:
            raise ValueError("index must be non-negative")
        if self.A is None or self.lam is None:
            return None
        if self.lam == self.mu:
            if self.lam == 0:
                return self.A if n == 0 else self.B if n == 1 else 0
            # In characteristic two, the integer coefficient n is projected
            # into GF(2^8), so only its parity remains.
            lam_n = GF256.pow(self.lam, n)
            n_gf = n & 1
            return GF256.mul(GF256.add(self.A, GF256.mul(self.B, n_gf)), lam_n)
        lam_n = GF256.pow(self.lam, n)
        mu_n  = GF256.pow(self.mu,  n)
        return GF256.add(GF256.mul(self.A, lam_n), GF256.mul(self.B, mu_n))


# ══════════════════════════════════════════════════════════════════════
#  Code Signature Profiler
# ══════════════════════════════════════════════════════════════════════

@dataclass
class CodeSignatureProfiler:
    """
    Computes the sliding byte signature trajectory for a binary file or
    code byte sequence.

    The signature trajectory reveals structural regions:
      - Stable (c1, c2) → homogeneous code section (loop body, template)
      - Transition → function boundary, data/code boundary
      - High variance → encrypted or compressed region (high entropy)
    """
    window: int = 4     # bytes per estimation window
    step:   int = 1     # stride between windows

    def profile(self, data: bytes) -> Dict:
        """
        Full signature profile of a byte sequence.
        Returns dict with signature trajectory, stability regions, entropy estimate.
        """
        est = ByteOrbitEstimator()
        trajectory = est.sliding(data, step=self.step)

        # Collect valid signatures
        valid = [t for t in trajectory if t is not None]

        # Signature frequency map
        freq: Dict[Tuple[int,int], int] = {}
        for sig in valid:
            freq[sig] = freq.get(sig, 0) + 1
        dominant = max(freq, key=freq.get) if freq else None

        # Stability regions: contiguous runs of same signature
        regions = []
        if trajectory:
            current_sig = trajectory[0]
            run_start   = 0
            for i, sig in enumerate(trajectory[1:], 1):
                if sig != current_sig:
                    regions.append({'sig': current_sig, 'start': run_start,
                                    'length': i - run_start})
                    current_sig = sig
                    run_start   = i
            regions.append({'sig': current_sig, 'start': run_start,
                            'length': len(trajectory) - run_start})

        # Max stable region
        stable = [r for r in regions if r['sig'] is not None]
        max_stable = max(stable, key=lambda r: r['length']) if stable else None

        # Signature entropy (how many distinct signatures)
        n_distinct = len(freq)

        # Byte entropy estimate (Shannon, over raw bytes)
        if data:
            counts = np.zeros(256)
            for b in data:
                counts[b] += 1
            probs = counts[counts > 0] / len(data)
            byte_entropy = float(-np.sum(probs * np.log2(probs)))
        else:
            byte_entropy = 0.0

        return {
            'trajectory':   trajectory,
            'n_windows':    len(trajectory),
            'n_valid':      len(valid),
            'n_distinct':   n_distinct,
            'dominant_sig': dominant,
            'dominant_pct': (freq[dominant] / len(valid) * 100) if valid and dominant else 0.0,
            'regions':      regions,
            'max_stable':   max_stable,
            'byte_entropy': byte_entropy,
            'compressible': n_distinct <= 3 and byte_entropy < 6.0,
        }

    def print_report(self, data: bytes, label: str = ""):
        p = self.profile(data)
        print(f"{'─'*55}")
        print(f"  {label}")
        print(f"  Bytes: {len(data)}  Windows: {p['n_windows']}  "
              f"Valid: {p['n_valid']}  Distinct sigs: {p['n_distinct']}")
        if p['dominant_sig']:
            c1,c2 = p['dominant_sig']
            print(f"  Dominant signature: (c₁={c1}, c₂={c2})  "
                  f"coverage: {p['dominant_pct']:.1f}%")
        if p['max_stable']:
            r = p['max_stable']
            print(f"  Longest stable region: {r['length']} windows at offset {r['start']}")
        print(f"  Byte entropy: {p['byte_entropy']:.3f} bits  "
              f"{'[compressible]' if p['compressible'] else '[high entropy]'}")


# ══════════════════════════════════════════════════════════════════════
#  Tower Analyzer
# ══════════════════════════════════════════════════════════════════════

class TowerAnalyzer:
    """
    Computes the meta-orbit tower depth of a byte sequence.
    Each level applies the sliding orbit estimator to the previous level's
    c₁ time series.

    Tower depth τ:
      1  — pure linear recurrence (signature constant)
      2  — signature oscillates periodically (simple structural pattern)
      3  — pattern of patterns (parametric / nested structure)
      ∞  — signature trajectory is aperiodic (random/compressed data)
    """

    def analyze(self, data: bytes, max_levels: int = 4,
                threshold_var: float = 0.5) -> Dict:
        """
        Climb the tower. At each level, check if the c₁ series is
        constant (variance ≈ 0). If so, tower terminates.

        Degenerate case: a constant byte sequence has a singular estimation
        matrix (all rows equal → det=0). It trivially satisfies any recurrence
        and has tower depth 1 by definition.

        Returns: {'depth': int, 'level_vars': List[float], 'converged': bool}
        """
        profiler = CodeSignatureProfiler(step=1)
        current  = data
        level_vars = []

        for level in range(1, max_levels + 1):
            # Degenerate: sequence is already constant → orbit key constant → depth = level
            arr = np.frombuffer(current, dtype=np.uint8).astype(float)
            if np.var(arr) < threshold_var:
                level_vars.append(0.0)
                return {'depth': level, 'level_vars': level_vars,
                        'converged': True}

            traj = profiler.profile(current)['trajectory']
            c1s  = [float(t[0]) for t in traj if t is not None]

            if len(c1s) < 8:
                level_vars.append(np.nan)
                break

            var = float(np.var(c1s))
            level_vars.append(var)

            if var < threshold_var:
                return {'depth': level, 'level_vars': level_vars,
                        'converged': True}

            # Next level: treat c1 bytes as the new sequence
            current = bytes([int(v) % 256 for v in c1s])

        return {'depth': -1, 'level_vars': level_vars, 'converged': False}


# ══════════════════════════════════════════════════════════════════════
#  TESTS — falsifiable, no faking
# ══════════════════════════════════════════════════════════════════════

def run_tests():
    print("BLM_D Test Suite")
    print("════════════════════════════════════════════════════════")
    passed = failed = 0

    def check(name, cond, got=None, expected=None):
        nonlocal passed, failed
        if cond:
            print(f"  ✓ {name}")
            passed += 1
        else:
            info = f"  got={got!r}  expected={expected!r}" if got is not None else ""
            print(f"  ✗ {name}{info}")
            failed += 1

    # ── GF256 arithmetic ─────────────────────────────────────────────

    # Addition = XOR
    check("GF256 add(0x53, 0xCA) = 0x99", GF256.add(0x53, 0xCA) == 0x99)

    # Multiply: 0x57 * 0x83 = 0xC1 (standard GF(2⁸) test vector)
    check("GF256 mul(0x57, 0x83) = 0xC1",
          GF256.mul(0x57, 0x83) == 0xC1, GF256.mul(0x57, 0x83), 0xC1)

    # Inverse: a * inv(a) = 1
    for a in [1, 3, 0x57, 0xAB, 0xFF]:
        check(f"GF256 inv({a:#x}) correct",
              GF256.mul(a, GF256.inv(a)) == 1)

    # Power: g^255 = 1 for generator g=3
    check("GF256 pow(3, 255) = 1", GF256.pow(3, 255) == 1)

    # ── ByteOrbitEstimator ────────────────────────────────────────────

    # Generate a sequence with known law (c1=3, c2=5) mod 256
    c1_test, c2_test = 3, 5
    seq = [7, 11]
    for _ in range(10):
        seq.append((c1_test * seq[-1] + c2_test * seq[-2]) % 256)

    est = ByteOrbitEstimator()
    recovered = est.estimate(seq[0], seq[1], seq[2], seq[3])
    check("ByteOrbitEstimator recovers (c1=3,c2=5)",
          recovered == (c1_test, c2_test), recovered, (c1_test, c2_test))

    # ── ByteDaemon ────────────────────────────────────────────────────

    daemon = ByteDaemon(c1=c1_test, c2=c2_test, a0=seq[0], a1=seq[1])

    # eval matches ground truth
    for i in range(8):
        check(f"ByteDaemon.eval({i}) = seq[{i}]",
              daemon.eval(i) == seq[i] % 256,
              daemon.eval(i), seq[i] % 256)

    # generate matches eval
    generated = daemon.generate(12)
    for i in range(12):
        check(f"ByteDaemon.generate byte {i}",
              generated[i] == daemon.eval(i),
              generated[i], daemon.eval(i))

    # Resurrection: from_bytes → same sequence
    data_bytes = bytes([v % 256 for v in seq[:10]])
    resurrected = ByteDaemon.from_bytes(data_bytes)
    if resurrected:
        n_correct, n_checked = resurrected.verify(data_bytes)
        check("ByteDaemon resurrection: all bytes match",
              n_correct == n_checked, n_correct, n_checked)
    else:
        check("ByteDaemon resurrection: daemon recovered", False)

    # Signature is (c1, c2)
    check("ByteDaemon.signature = (c1,c2)",
          daemon.signature == (c1_test % 256, c2_test % 256))

    # ── GF256Daemon ───────────────────────────────────────────────────

    # Use a law where char poly splits in GF(2⁸)
    # Find a valid law by searching
    found_law = None
    for c1 in range(1, 30):
        for c2 in range(1, 30):
            lam, mu = GF256.char_poly_roots(c1, c2)
            if lam is not None and lam != mu and lam != 0 and mu != 0:
                found_law = (c1, c2, lam, mu)
                break
        if found_law:
            break

    if found_law:
        c1f, c2f, lamf, muf = found_law
        a0f, a1f = 5, 11
        gd = GF256Daemon.from_law(c1f, c2f, a0f, a1f)

        # Generate ground truth by sequential recurrence
        gt = [a0f, a1f]
        for _ in range(10):
            gt.append(GF256.add(GF256.mul(c1f, gt[-1]), GF256.mul(c2f, gt[-2])))

        # Binet form should match
        gf_match = all(gd.eval(i) == gt[i] for i in range(min(8, len(gt))))
        check(f"GF256Daemon Binet eval matches sequential (law c1={c1f},c2={c2f})",
              gf_match, [gd.eval(i) for i in range(6)], gt[:6])
    else:
        print("  ~ GF256Daemon test skipped (no splitting law found in search range)")

    # ── Code Signature Profiler ───────────────────────────────────────

    # Synthetic "code": repeating opcode pattern
    pattern = bytes([0x90, 0x48, 0xB8, 0x01] * 20)   # NOP + MOV pattern
    profiler = CodeSignatureProfiler()
    result   = profiler.profile(pattern)

    check("CodeSignatureProfiler: dominant signature stable",
          result['dominant_pct'] > 50.0, result['dominant_pct'])

    # High-entropy data → many distinct signatures
    rng_data = bytes(np.random.RandomState(99).randint(0, 256, 200).astype(np.uint8))
    rng_result = profiler.profile(rng_data)
    check("CodeSignatureProfiler: random data has high signature entropy",
          rng_result['n_distinct'] > 20, rng_result['n_distinct'])

    # ── Tower Analyzer ────────────────────────────────────────────────

    tower = TowerAnalyzer()

    # Constant byte stream → depth 1
    const_data = bytes([42] * 64)
    t_const = tower.analyze(const_data)
    check("TowerAnalyzer: constant stream depth=1",
          t_const['depth'] == 1, t_const['depth'], 1)

    # Pattern data → shallow depth
    pat_data = bytes([i % 16 for i in range(128)])
    t_pat = tower.analyze(pat_data)
    check("TowerAnalyzer: pattern stream converges",
          t_pat['converged'], t_pat)

    # Random data → does not converge
    t_rng = tower.analyze(rng_data)
    check("TowerAnalyzer: random data does not converge",
          not t_rng['converged'], t_rng)

    # ── Summary ────────────────────────────────────────────────────────
    print()
    print(f"  {'─'*40}")
    print(f"  Passed: {passed}   Failed: {failed}")
    assert failed == 0, f"{failed} test(s) failed — see above"
    print("  All tests passed.")
    return passed, failed


# ══════════════════════════════════════════════════════════════════════
#  DEMO — Practical Demonstrations
# ══════════════════════════════════════════════════════════════════════

def demo():
    print()
    print("BLM_D Demonstrations")
    print("════════════════════════════════════════════════════════")

    profiler = CodeSignatureProfiler()
    tower    = TowerAnalyzer()

    # ── 1. Signature trajectory: structured vs random ─────────────────
    print("\n[1] SIGNATURE TRAJECTORIES")

    structured = bytes([int((3*i + 7*((i*i) % 256)) % 256) for i in range(128)])
    random_dat = bytes(np.random.RandomState(7).randint(0,256,128).astype(np.uint8))
    zeros_dat  = bytes(128)
    pattern_dat = bytes([0x55, 0xAA] * 64)

    for label, data in [("structured recurrence", structured),
                         ("random bytes",          random_dat),
                         ("zero region",           zeros_dat),
                         ("alternating 0x55/0xAA", pattern_dat)]:
        profiler.print_report(data, label)

    # ── 2. Resurrection demo ──────────────────────────────────────────
    print("\n[2] DAEMON RESURRECTION")
    seq = bytes([int((17*i + 3*(i*i) + 5) % 256) for i in range(32)])

    # Give daemon only first 4 bytes
    d = ByteDaemon.from_bytes(seq[:4])
    if d:
        n_correct, n_checked = d.verify(seq)
        pct = 100 * n_correct / n_checked
        print(f"  Input: 4 bytes  →  resurrect daemon  →  verify {n_checked} bytes")
        print(f"  Signature: (c₁={d.signature[0]}, c₂={d.signature[1]})")
        print(f"  Match rate: {n_correct}/{n_checked} = {pct:.1f}%")
        print(f"  a(100) = {d.eval(100)}  (O(log 100) = 7 matrix muls)")
        print(f"  a(10000) = {d.eval(10000)}  (O(log 10000) = 14 matrix muls)")

    # ── 3. Tower depth analysis ───────────────────────────────────────
    print("\n[3] TOWER DEPTH ANALYSIS")
    samples = [
        ("constant bytes",       bytes([77]*80)),
        ("linear stride",        bytes([i % 256 for i in range(80)])),
        ("quadratic pattern",    bytes([int(i*i) % 256 for i in range(80)])),
        ("random (compressed?)", bytes(np.random.RandomState(3).randint(0,256,80).astype(np.uint8))),
    ]
    for label, data in samples:
        result = tower.analyze(data)
        depth_str = str(result['depth']) if result['converged'] else "∞ (no convergence)"
        vars_str  = "  ".join(f"{v:.2f}" if not np.isnan(v) else "nan"
                              for v in result['level_vars'])
        print(f"  {label:<28}  τ={depth_str:<18}  variances: [{vars_str}]")

    # ── 4. GF(2⁸) exact Binet ─────────────────────────────────────────
    print("\n[4] EXACT BINET FORM — GF(2⁸)")
    # Find a law with roots in GF(2⁸)
    for c1 in range(2, 50):
        for c2 in range(1, 50):
            lam, mu = GF256.char_poly_roots(c1, c2)
            if lam is not None and lam != mu and lam != 0 and mu != 0:
                gd = GF256Daemon.from_law(c1, c2, 7, 19)
                gt = [7, 19]
                for _ in range(18):
                    gt.append(GF256.add(GF256.mul(c1, gt[-1]), GF256.mul(c2, gt[-2])))
                match = all(gd.eval(i) == gt[i] for i in range(min(12, len(gt))))
                print(f"  Law (c₁={c1}, c₂={c2}),  λ={lam:#04x}, μ={mu:#04x}")
                print(f"  Sequential:    {gt[:10]}")
                print(f"  Binet form:    {[gd.eval(i) for i in range(10)]}")
                print(f"  Exact match:   {'✓' if match else '✗'}")
                break
        else:
            continue
        break


if __name__ == "__main__":
    passed, failed = run_tests()
    print()
    demo()
    print()
    print("Done.")
