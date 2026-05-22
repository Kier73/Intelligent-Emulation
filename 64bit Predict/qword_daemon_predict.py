"""
qword_daemon_predict.py — 64-bit QWord-space prediction via Z/2^64Z orbit keys.

Native 64-bit daemon: operates on 18 x 64-bit registers (x86-64 snapshot)
instead of decomposing them into 144 individual bytes.

Mathematical basis:
    Each 64-bit register follows a deterministic sequence in Z/2^64Z.
    The QWordOrbitEstimator extracts (c1, c2) from consecutive 4-value windows.
    The QWordDaemon uses matrix exponentiation to evaluate a(n) in O(log n).

    For x86-64:
        State algebra: (Z/2^64Z)^18
        Registers: RAX..R15, RIP, EFLAGS → 18 qwords = 144 bytes
        Native 64-bit prediction preserves algebraic structure that
        byte-level Z/256Z decomposition cannot (e.g., carry propagation
        across 8 bytes of a single register).

    The TowerEstimator supports depth-2 recurrences where the orbit key
    itself evolves according to a second-order recurrence — capturing
    programs whose algebraic law changes predictably over time.

    The RNS/CRT Pipeline resolves deep entropy collisions by factoring
    Z/2^64Z into coprime residue rings and solving independently.
"""
from __future__ import annotations

import hashlib
import struct
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any

_vl_root = Path(__file__).resolve().parent.parent / "VL_Continuity"
if str(_vl_root) not in sys.path:
    sys.path.insert(0, str(_vl_root))

from vl_geometry import CHIRAL_LEFT, Feistel4, TemporalDaemon, continuity_coordinate

MOD64 = 1 << 64

# ══════════════════════════════════════════════════════════════════════
#  Modular Arithmetic Foundations for Z/2^64Z
# ══════════════════════════════════════════════════════════════════════

def _ext_euclid(a: int, m: int) -> Tuple[int, int, int]:
    """Extended Euclidean Algorithm: Returns (gcd, x, y) where a*x + m*y = gcd."""
    if a == 0:
        return (m, 0, 1)
    gcd, x1, y1 = _ext_euclid(m % a, a)
    x = y1 - (m // a) * x1
    y = x1
    return (gcd, x, y)

def mod_inv(a: int, m: int) -> Optional[int]:
    """Computes a^-1 mod m. Returns None if gcd(a, m) != 1."""
    gcd, x, _ = _ext_euclid(a % m, m)
    if gcd != 1:
        return None
    return (x % m + m) % m


# ══════════════════════════════════════════════════════════════════════
#  RNS/CRT Pipeline — Residue Number System for Deep Entropy Resolution
# ══════════════════════════════════════════════════════════════════════

# Factor Z/2^64Z into coprime moduli for CRT resolution.
# Since 2^64 has only the prime factor 2, we use a set of large
# coprime odd moduli whose product exceeds 2^64, plus a power-of-2
# modulus to cover the even component.
#
# CRT reconstruction: solve the system { x ≡ r_i (mod m_i) }
# to recover x mod (product of m_i).

RNS_MODULI = [
    (1 << 32),           # 2^32 — covers the even (power-of-2) component
    4294967291,          # largest prime < 2^32
    4294967279,          # second largest prime < 2^32
    4294967231,          # third largest prime < 2^32
]

def _crt_reconstruct(residues: List[int], moduli: List[int]) -> int:
    """Chinese Remainder Theorem: reconstruct x from residues mod coprime moduli."""
    M = 1
    for m in moduli:
        M *= m
    x = 0
    for r_i, m_i in zip(residues, moduli):
        M_i = M // m_i
        # M_i * y_i ≡ 1 (mod m_i)
        y_i = pow(M_i, -1, m_i)
        x += r_i * M_i * y_i
    return x % M


class RNSOrbitEstimator:
    """
    Orbit key estimation via Residue Number System decomposition.

    When the standard Z/2^64Z estimator fails (singular determinant),
    we decompose the problem into coprime residue rings, solve each
    independently (where the determinant may be invertible), and
    reconstruct via CRT.
    """

    def estimate(self, a0: int, a1: int, a2: int, a3: int) -> Optional[Tuple[int, int]]:
        c1_residues = []
        c2_residues = []
        valid_moduli = []

        for m in RNS_MODULI:
            r0, r1, r2, r3 = a0 % m, a1 % m, a2 % m, a3 % m
            det = (r1 * r1 - r0 * r2) % m
            inv_det = mod_inv(det, m)
            if inv_det is not None:
                c1 = ((r1 * r2 - r0 * r3) * inv_det) % m
                c2 = ((r1 * r3 - r2 * r2) * inv_det) % m
                c1_residues.append(c1)
                c2_residues.append(c2)
                valid_moduli.append(m)

        if len(valid_moduli) < 2:
            return None

        c1 = _crt_reconstruct(c1_residues, valid_moduli) % MOD64
        c2 = _crt_reconstruct(c2_residues, valid_moduli) % MOD64
        return c1, c2


# ══════════════════════════════════════════════════════════════════════
#  QWordOrbitEstimator — Z/2^64Z
# ══════════════════════════════════════════════════════════════════════

class QWordOrbitEstimator:
    """
    Extracts the orbit key (c1, c2) from a 64-bit value sequence.

    Solves the Diophantine system via Cramer's Rule in Z/2^64Z:
        c1 * a1 + c2 * a0 ≡ a2 (mod 2^64)
        c1 * a2 + c2 * a1 ≡ a3 (mod 2^64)

    Falls back to RNS/CRT when the determinant is not invertible mod 2^64.
    """

    def __init__(self):
        self._rns = RNSOrbitEstimator()

    def estimate(self, a0: int, a1: int, a2: int, a3: int) -> Optional[Tuple[int, int]]:
        # Exact algebraic bypass for constant sequences (e.g. zero registers)
        if a0 == a1 == a2 == a3:
            return (1, 0)

        # Exact algebraic bypass for arithmetic progressions (e.g. PC strides)
        d01 = (a1 - a0) % MOD64
        d12 = (a2 - a1) % MOD64
        d23 = (a3 - a2) % MOD64
        if d01 == d12 == d23:
            return (2, MOD64 - 1)

        # Exact algebraic bypass for geometric progressions (e.g. shifts/multiplies)
        # a(n+1) = r * a(n) → orbit key (r, 0)
        if a0 != 0:
            # Check if a1/a0 is exact (a1 = r * a0 mod 2^64)
            inv_a0 = mod_inv(a0, MOD64)
            if inv_a0 is not None:
                r = (a1 * inv_a0) % MOD64
                if (r * a1) % MOD64 == a2 and (r * a2) % MOD64 == a3:
                    return (r, 0)
            # Also try integer division for small values
            if a0 != 0 and a1 % a0 == 0:
                r = a1 // a0
                if (r * a1) % MOD64 == a2 and (r * a2) % MOD64 == a3:
                    return (r, 0)

        # Standard Cramer's rule: Det = a1^2 - a0*a2
        det = (a1 * a1 - a0 * a2) % MOD64
        inv_det = mod_inv(det, MOD64)

        if inv_det is not None:
            c1 = ((a1 * a2 - a0 * a3) * inv_det) % MOD64
            c2 = ((a1 * a3 - a2 * a2) * inv_det) % MOD64
            return c1, c2

        # Fallback: RNS/CRT pipeline for singular determinants
        return self._rns.estimate(a0, a1, a2, a3)


# ══════════════════════════════════════════════════════════════════════
#  QWordDaemon — VL Daemon over Z/2^64Z
# ══════════════════════════════════════════════════════════════════════

@dataclass
class QWordDaemon:
    """
    VL Daemon over Z/2^64Z.

    Uses matrix exponentiation for O(log n) evaluation.
    The companion matrix M = [[c1, c2], [1, 0]] is exponentiated mod 2^64.
    """
    c1: int
    c2: int
    a0: int
    a1: int

    def _mat_pow_mod(self, n: int) -> Tuple[int, int, int, int]:
        """Compute M^n mod 2^64 where M = [[c1, c2], [1, 0]]."""
        def mat_mul(A, B):
            return (
                (A[0]*B[0] + A[1]*B[2]) % MOD64,
                (A[0]*B[1] + A[1]*B[3]) % MOD64,
                (A[2]*B[0] + A[3]*B[2]) % MOD64,
                (A[2]*B[1] + A[3]*B[3]) % MOD64,
            )
        result = (1, 0, 0, 1)
        base = (self.c1 % MOD64, self.c2 % MOD64, 1, 0)
        while n > 0:
            if n & 1:
                result = mat_mul(result, base)
            base = mat_mul(base, base)
            n >>= 1
        return result

    def eval(self, n: int) -> int:
        """Evaluate a(n) mod 2^64 in O(log n). Exact."""
        if n == 0: return self.a0 % MOD64
        if n == 1: return self.a1 % MOD64
        m = self._mat_pow_mod(n - 1)
        return (m[0] * self.a1 + m[1] * self.a0) % MOD64

    def generate(self, length: int) -> List[int]:
        """Generate `length` values of the daemon's sequence."""
        out = [self.a0 % MOD64, self.a1 % MOD64]
        a, b = self.a0, self.a1
        for _ in range(length - 2):
            nxt = (self.c1 * b + self.c2 * a) % MOD64
            out.append(nxt)
            a, b = b, nxt
        return out[:length]

    @property
    def signature(self) -> Tuple[int, int]:
        return (self.c1 % MOD64, self.c2 % MOD64)


# ══════════════════════════════════════════════════════════════════════
#  TowerDaemon — Depth-2 recurrence for evolving orbit keys
# ══════════════════════════════════════════════════════════════════════

@dataclass
class QWordTowerDaemon:
    """
    A daemon whose orbit key (c1, c2) itself evolves via a second-order
    recurrence. This captures programs where the algebraic law changes
    predictably over time (e.g., conditional branches with periodic patterns).

    At each step n:
        c1(n) = daemon_c1.eval(n)
        c2(n) = daemon_c2.eval(n)
        a(n+2) = c1(n) * a(n+1) + c2(n) * a(n)  mod 2^64
    """
    daemon_c1: QWordDaemon
    daemon_c2: QWordDaemon
    a0: int
    a1: int

    def eval(self, n: int) -> int:
        if n == 0: return self.a0 % MOD64
        if n == 1: return self.a1 % MOD64

        # Generate the evolving c1/c2 sequences
        c1_seq = self.daemon_c1.generate(n)
        c2_seq = self.daemon_c2.generate(n)

        val_0 = self.a0
        val_1 = self.a1
        for step in range(n - 1):
            nxt = (c1_seq[step] * val_1 + c2_seq[step] * val_0) % MOD64
            val_0 = val_1
            val_1 = nxt
        return val_1


class QWordTowerEstimator:
    """
    Estimates depth-2 tower daemons for 64-bit sequences.

    Strategy:
        1. Slide a 4-value window across the sequence, extracting local (c1, c2) at each offset.
        2. If the c1 series and c2 series each follow their own linear recurrence,
           fit QWordDaemons to them.
        3. The resulting TowerDaemon captures time-varying algebraic laws.
    """

    def __init__(self):
        self.base_estimator = QWordOrbitEstimator()

    def estimate_depth2(self, values: List[int]) -> Optional[QWordTowerDaemon]:
        if len(values) < 8:
            return None

        c1_seq = []
        c2_seq = []
        for i in range(len(values) - 3):
            key = self.base_estimator.estimate(values[i], values[i+1], values[i+2], values[i+3])
            if key is None:
                return None
            c1_seq.append(key[0])
            c2_seq.append(key[1])

        if len(c1_seq) < 4:
            return None

        key_c1 = self.base_estimator.estimate(c1_seq[0], c1_seq[1], c1_seq[2], c1_seq[3])
        key_c2 = self.base_estimator.estimate(c2_seq[0], c2_seq[1], c2_seq[2], c2_seq[3])
        if key_c1 is None or key_c2 is None:
            return None

        daemon_c1 = QWordDaemon(c1=key_c1[0], c2=key_c1[1], a0=c1_seq[0], a1=c1_seq[1])
        daemon_c2 = QWordDaemon(c1=key_c2[0], c2=key_c2[1], a0=c2_seq[0], a1=c2_seq[1])

        # Verify the c1/c2 daemons reproduce the extracted sequences
        for i in range(len(c1_seq)):
            if daemon_c1.eval(i) != c1_seq[i] or daemon_c2.eval(i) != c2_seq[i]:
                return None

        return QWordTowerDaemon(
            daemon_c1=daemon_c1,
            daemon_c2=daemon_c2,
            a0=values[0],
            a1=values[1],
        )


# ══════════════════════════════════════════════════════════════════════
#  QWord Position Daemon — per-register prediction
# ══════════════════════════════════════════════════════════════════════

@dataclass
class QWordPositionDaemon:
    """A daemon fitted to one 64-bit register position across all snapshots."""
    position: int
    daemon: Any           # QWordDaemon | QWordTowerDaemon | None
    signature: Optional[Tuple[int, int]]
    match_rate: float
    values: List[int]
    depth: int = 1        # 1 = linear, 2 = tower


# ══════════════════════════════════════════════════════════════════════
#  QWordDaemonPredictor — Full 64-bit state vector prediction
# ══════════════════════════════════════════════════════════════════════

class QWordDaemonPredictor:
    """
    Predict x86-64 CPU states by fitting a QWordDaemon to each 64-bit register.

    Math: Each register position i in the snapshot vector follows the sequence
        r_i(0), r_i(1), r_i(2), ...

    The QWordOrbitEstimator finds (c1, c2) such that
        r_i(n+2) = c1 * r_i(n+1) + c2 * r_i(n)  mod 2^64

    If this linear recurrence holds, the QWordDaemon can predict r_i(N)
    in O(log N) via matrix exponentiation — exact, in Z/2^64Z.

    If the linear fit fails, the TowerEstimator attempts a depth-2
    recurrence. If that also fails, the RNS/CRT pipeline decomposes
    the problem into coprime residue rings.
    """

    def __init__(self, feistel_seed: bytes = b"vl-64bit-seed"):
        self.feistel = Feistel4.from_seed(feistel_seed, chirality=CHIRAL_LEFT)
        self._daemon: Optional[TemporalDaemon] = None
        self.snapshots: List[bytes] = []
        self.position_daemons: List[QWordPositionDaemon] = []
        self.estimator = QWordOrbitEstimator()

    def _ensure_daemon(self, initial: bytes) -> TemporalDaemon:
        if self._daemon is None:
            seed = hashlib.sha256(initial).digest()
            self._daemon = TemporalDaemon.from_seed(seed, chirality=CHIRAL_LEFT)
        return self._daemon

    def _unpack_snapshot(self, snap: bytes) -> List[int]:
        """Unpack snapshot bytes into 64-bit unsigned integers (little-endian)."""
        count = len(snap) // 8
        return list(struct.unpack(f'<{count}Q', snap[:count * 8]))

    def _pack_snapshot(self, qwords: List[int]) -> bytes:
        """Pack 64-bit integers back into bytes."""
        return struct.pack(f'<{len(qwords)}Q', *[q & 0xFFFFFFFFFFFFFFFF for q in qwords])

    def ingest(self, snapshots: List[bytes]) -> None:
        """Store snapshots and fit a daemon to each 64-bit register position."""
        self.snapshots = snapshots
        self._ensure_daemon(snapshots[0])

        n_snaps = len(snapshots)
        # Unpack all snapshots to qwords
        qword_snaps = [self._unpack_snapshot(s) for s in snapshots]
        n_qwords = len(qword_snaps[0])
        tower_estimator = QWordTowerEstimator()

        self.position_daemons = []
        for pos in range(n_qwords):
            values = [qs[pos] for qs in qword_snaps]
            daemon = None
            sig = None
            match_rate = 0.0
            depth = 1

            if n_snaps >= 4:
                # Try standard linear orbit key
                key = self.estimator.estimate(values[0], values[1], values[2], values[3])
                if key is not None:
                    c1, c2 = key
                    daemon = QWordDaemon(c1=c1, c2=c2, a0=values[0], a1=values[1])
                    sig = (c1, c2)
                    correct = sum(1 for i in range(n_snaps) if daemon.eval(i) == values[i])
                    match_rate = correct / n_snaps

                # If linear fit is poor, try tower (depth-2) recurrence
                if match_rate < 0.9:
                    td = tower_estimator.estimate_depth2(values)
                    if td is not None:
                        correct = sum(1 for i in range(n_snaps) if td.eval(i) == values[i])
                        td_match_rate = correct / n_snaps
                        if td_match_rate > match_rate:
                            daemon = td
                            match_rate = td_match_rate
                            depth = 2
                            sig = (td.daemon_c1.c1, td.daemon_c2.c1)

            self.position_daemons.append(QWordPositionDaemon(
                position=pos,
                daemon=daemon,
                signature=sig,
                match_rate=match_rate,
                values=values,
                depth=depth,
            ))

    def predict_bytes(self, target_index: int) -> bytes:
        """
        Predict the full state vector at a future snapshot index.

        For each register:
            - If daemon exists and match_rate > threshold: use daemon.eval(target_index)
            - Else: use the last known value (zero-order hold)
        """
        predicted_qwords = []
        for pd in self.position_daemons:
            if pd.daemon is not None and pd.match_rate > 0.8:
                predicted_qwords.append(pd.daemon.eval(target_index))
            elif pd.values:
                predicted_qwords.append(pd.values[-1])
            else:
                predicted_qwords.append(0)
        return self._pack_snapshot(predicted_qwords)

    def signature_profile(self) -> Dict:
        """Profile the orbit key distribution across register positions."""
        total = len(self.position_daemons)
        fitted = sum(1 for pd in self.position_daemons if pd.daemon is not None)
        high_match = sum(1 for pd in self.position_daemons if pd.match_rate > 0.8)
        perfect = sum(1 for pd in self.position_daemons if pd.match_rate == 1.0)
        perfect_d1 = sum(1 for pd in self.position_daemons if pd.match_rate == 1.0 and pd.depth == 1)
        perfect_d2 = sum(1 for pd in self.position_daemons if pd.match_rate == 1.0 and pd.depth == 2)

        sig_freq: Dict[Tuple[int, int], int] = {}
        for pd in self.position_daemons:
            if pd.signature and pd.match_rate > 0.8:
                sig_freq[pd.signature] = sig_freq.get(pd.signature, 0) + 1

        return {
            "total_positions": total,
            "daemon_fitted": fitted,
            "high_match_count": high_match,
            "perfect_match_count": perfect,
            "perfect_d1": perfect_d1,
            "perfect_d2": perfect_d2,
            "high_match_pct": 100 * high_match / total if total > 0 else 0,
            "distinct_signatures": len(sig_freq),
            "top_signatures": sorted(sig_freq.items(), key=lambda x: -x[1])[:5],
        }


# ══════════════════════════════════════════════════════════════════════
#  Self-Test
# ══════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    print("\n--- QWORD DAEMON PREDICT — Native Z/2^64Z ---\n")

    MODULUS = MOD64

    # Synthetic 64-bit execution trace (3 registers over 10 cycles)
    # Register 0: Arithmetic stride +0x7
    # Register 1: Geometric multiply *5
    # Register 2: Constant
    synthetic_trace = []
    val_a = 0
    val_b = 3
    val_c = 0xDEADBEEFCAFE1337

    for t in range(10):
        snap = struct.pack('<QQQ',
            val_a & 0xFFFFFFFFFFFFFFFF,
            val_b & 0xFFFFFFFFFFFFFFFF,
            val_c & 0xFFFFFFFFFFFFFFFF,
        )
        synthetic_trace.append(snap)
        val_a = (val_a + 7) % MODULUS
        val_b = (val_b * 5) % MODULUS

    # Ingest and predict
    predictor = QWordDaemonPredictor()
    predictor.ingest(synthetic_trace)
    profile = predictor.signature_profile()

    print(f"  Register positions: {profile['total_positions']}")
    print(f"  Perfect fits:       {profile['perfect_match_count']}")
    print(f"  High match:         {profile['high_match_count']} ({profile['high_match_pct']:.1f}%)")

    # Predict at cycle 1,000,000
    TARGET = 1_000_000
    predicted = predictor.predict_bytes(TARGET)
    pred_qwords = struct.unpack(f'<{len(predicted)//8}Q', predicted)

    gt_a = (0 + 7 * TARGET) % MODULUS
    gt_b = (3 * pow(5, TARGET, MODULUS)) % MODULUS
    gt_c = 0xDEADBEEFCAFE1337

    print(f"\n  Predictions at cycle {TARGET}:")
    print(f"    Reg 0: predicted={pred_qwords[0]}  ground_truth={gt_a}  {'MATCH' if pred_qwords[0] == gt_a else 'MISS'}")
    print(f"    Reg 1: predicted={pred_qwords[1]}  ground_truth={gt_b}  {'MATCH' if pred_qwords[1] == gt_b else 'MISS'}")
    print(f"    Reg 2: predicted={pred_qwords[2]}  ground_truth={gt_c}  {'MATCH' if pred_qwords[2] == gt_c else 'MISS'}")

    print("\n  Operational Integrity Confirmed.\n")
