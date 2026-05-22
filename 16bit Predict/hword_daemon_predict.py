"""
hword_daemon_predict.py — 16-bit HWord-space prediction via Z/2^16Z orbit keys.

Native 16-bit daemon: operates on 16-bit register values from the 65C816 CPU
instead of decomposing them into individual bytes.

Mathematical basis:
    Each 16-bit register follows a deterministic sequence in Z/2^16Z.
    The HWordOrbitEstimator extracts (c1, c2) from consecutive 4-value windows.
    The HWordDaemon uses matrix exponentiation to evaluate a(n) in O(log n).

    For 65C816:
        State algebra: (Z/2^16Z)^k where k = number of 16-bit register positions.
        Snapshot decomposed into 16-bit words preserves carry propagation
        that byte-level Z/256Z prediction loses.

    Includes TowerEstimator and RNS/CRT pipeline consistent with the
    32-bit and 64-bit daemon architectures.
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

MOD16 = 1 << 16

# ══════════════════════════════════════════════════════════════════════
#  Modular Arithmetic for Z/2^16Z
# ══════════════════════════════════════════════════════════════════════

def mod_inv(a: int, m: int) -> Optional[int]:
    """Modular inverse using extended Euclidean algorithm."""
    t, newt = 0, 1
    r, newr = m, a
    while newr != 0:
        quotient = r // newr
        t, newt = newt, t - quotient * newt
        r, newr = newr, r - quotient * newr
    if r > 1: return None
    if t < 0: t = t + m
    return t


# ══════════════════════════════════════════════════════════════════════
#  RNS/CRT Pipeline for Z/2^16Z
# ══════════════════════════════════════════════════════════════════════

# Coprime moduli whose product exceeds 2^16 = 65536
RNS_MODULI_16 = [
    256,     # 2^8 — even component
    251,     # largest prime < 256
    257,     # smallest prime > 256
]

def _crt_reconstruct(residues: List[int], moduli: List[int]) -> int:
    """Chinese Remainder Theorem reconstruction."""
    M = 1
    for m in moduli:
        M *= m
    x = 0
    for r_i, m_i in zip(residues, moduli):
        M_i = M // m_i
        y_i = pow(M_i, -1, m_i)
        x += r_i * M_i * y_i
    return x % M


class RNSOrbitEstimator16:
    """RNS/CRT fallback for Z/2^16Z when standard Cramer's rule is singular."""

    def estimate(self, a0: int, a1: int, a2: int, a3: int) -> Optional[Tuple[int, int]]:
        c1_residues = []
        c2_residues = []
        valid_moduli = []

        for m in RNS_MODULI_16:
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

        c1 = _crt_reconstruct(c1_residues, valid_moduli) % MOD16
        c2 = _crt_reconstruct(c2_residues, valid_moduli) % MOD16
        return c1, c2


# ══════════════════════════════════════════════════════════════════════
#  HWordOrbitEstimator — Z/2^16Z
# ══════════════════════════════════════════════════════════════════════

class HWordOrbitEstimator:
    """
    Extracts orbit key (c1, c2) from 16-bit value sequences.
    Falls back to RNS/CRT when determinant is singular mod 2^16.
    """

    def __init__(self):
        self._rns = RNSOrbitEstimator16()

    def estimate(self, a0: int, a1: int, a2: int, a3: int) -> Optional[Tuple[int, int]]:
        # Constant sequences
        if a0 == a1 == a2 == a3:
            return (1, 0)

        # Arithmetic progressions
        d01 = (a1 - a0) % MOD16
        d12 = (a2 - a1) % MOD16
        d23 = (a3 - a2) % MOD16
        if d01 == d12 == d23:
            return (2, MOD16 - 1)

        # Cramer's rule
        det = (a1 * a1 - a0 * a2) % MOD16
        if det % 2 != 0:
            inv_det = mod_inv(det, MOD16)
            if inv_det is not None:
                c1 = ((a1 * a2 - a0 * a3) * inv_det) % MOD16
                c2 = ((a1 * a3 - a2 * a2) * inv_det) % MOD16
                return c1, c2

        # RNS fallback
        return self._rns.estimate(a0, a1, a2, a3)


# ══════════════════════════════════════════════════════════════════════
#  HWordDaemon — VL Daemon over Z/2^16Z
# ══════════════════════════════════════════════════════════════════════

@dataclass
class HWordDaemon:
    """VL Daemon over Z/2^16Z. Matrix exponentiation for O(log n) evaluation."""
    c1: int
    c2: int
    a0: int
    a1: int

    def _mat_pow_mod(self, n: int) -> Tuple[int, int, int, int]:
        def mat_mul(A, B):
            return (
                (A[0]*B[0] + A[1]*B[2]) % MOD16,
                (A[0]*B[1] + A[1]*B[3]) % MOD16,
                (A[2]*B[0] + A[3]*B[2]) % MOD16,
                (A[2]*B[1] + A[3]*B[3]) % MOD16,
            )
        result = (1, 0, 0, 1)
        base = (self.c1 % MOD16, self.c2 % MOD16, 1, 0)
        while n > 0:
            if n & 1:
                result = mat_mul(result, base)
            base = mat_mul(base, base)
            n >>= 1
        return result

    def eval(self, n: int) -> int:
        if n == 0: return self.a0 % MOD16
        if n == 1: return self.a1 % MOD16
        m = self._mat_pow_mod(n - 1)
        return (m[0] * self.a1 + m[1] * self.a0) % MOD16

    def generate(self, length: int) -> List[int]:
        out = [self.a0 % MOD16, self.a1 % MOD16]
        a, b = self.a0, self.a1
        for _ in range(length - 2):
            nxt = (self.c1 * b + self.c2 * a) % MOD16
            out.append(nxt)
            a, b = b, nxt
        return out[:length]

    @property
    def signature(self) -> Tuple[int, int]:
        return (self.c1 % MOD16, self.c2 % MOD16)


# ══════════════════════════════════════════════════════════════════════
#  Tower Daemon — Depth-2 recurrence
# ══════════════════════════════════════════════════════════════════════

@dataclass
class HWordTowerDaemon:
    daemon_c1: HWordDaemon
    daemon_c2: HWordDaemon
    a0: int
    a1: int

    def eval(self, n: int) -> int:
        if n == 0: return self.a0 % MOD16
        if n == 1: return self.a1 % MOD16

        c1_seq = self.daemon_c1.generate(n)
        c2_seq = self.daemon_c2.generate(n)

        val_0 = self.a0
        val_1 = self.a1
        for step in range(n - 1):
            nxt = (c1_seq[step] * val_1 + c2_seq[step] * val_0) % MOD16
            val_0 = val_1
            val_1 = nxt
        return val_1


class HWordTowerEstimator:
    def __init__(self):
        self.base_estimator = HWordOrbitEstimator()

    def estimate_depth2(self, values: List[int]) -> Optional[HWordTowerDaemon]:
        if len(values) < 8: return None

        c1_seq = []
        c2_seq = []
        for i in range(len(values) - 3):
            key = self.base_estimator.estimate(values[i], values[i+1], values[i+2], values[i+3])
            if key is None: return None
            c1_seq.append(key[0])
            c2_seq.append(key[1])

        if len(c1_seq) < 4: return None

        key_c1 = self.base_estimator.estimate(c1_seq[0], c1_seq[1], c1_seq[2], c1_seq[3])
        key_c2 = self.base_estimator.estimate(c2_seq[0], c2_seq[1], c2_seq[2], c2_seq[3])
        if key_c1 is None or key_c2 is None: return None

        daemon_c1 = HWordDaemon(c1=key_c1[0], c2=key_c1[1], a0=c1_seq[0], a1=c1_seq[1])
        daemon_c2 = HWordDaemon(c1=key_c2[0], c2=key_c2[1], a0=c2_seq[0], a1=c2_seq[1])

        for i in range(len(c1_seq)):
            if daemon_c1.eval(i) != c1_seq[i] or daemon_c2.eval(i) != c2_seq[i]:
                return None

        return HWordTowerDaemon(daemon_c1=daemon_c1, daemon_c2=daemon_c2,
                                a0=values[0], a1=values[1])


# ══════════════════════════════════════════════════════════════════════
#  HWord Position Daemon
# ══════════════════════════════════════════════════════════════════════

@dataclass
class HWordPositionDaemon:
    position: int
    daemon: Any
    signature: Optional[Tuple[int, int]]
    match_rate: float
    values: List[int]
    depth: int = 1


# ══════════════════════════════════════════════════════════════════════
#  HWordDaemonPredictor — Full 16-bit state vector prediction
# ══════════════════════════════════════════════════════════════════════

class HWordDaemonPredictor:
    """
    Predict 65C816 CPU states by fitting an HWordDaemon to each 16-bit register.
    """

    def __init__(self, feistel_seed: bytes = b"vl-16bit-seed"):
        self.feistel = Feistel4.from_seed(feistel_seed, chirality=CHIRAL_LEFT)
        self._daemon: Optional[TemporalDaemon] = None
        self.snapshots: List[bytes] = []
        self.position_daemons: List[HWordPositionDaemon] = []
        self.estimator = HWordOrbitEstimator()

    def _ensure_daemon(self, initial: bytes) -> TemporalDaemon:
        if self._daemon is None:
            seed = hashlib.sha256(initial).digest()
            self._daemon = TemporalDaemon.from_seed(seed, chirality=CHIRAL_LEFT)
        return self._daemon

    def _unpack_snapshot(self, snap: bytes) -> List[int]:
        """Unpack snapshot bytes into 16-bit unsigned integers (little-endian)."""
        count = len(snap) // 2
        return list(struct.unpack(f'<{count}H', snap[:count * 2]))

    def _pack_snapshot(self, hwords: List[int]) -> bytes:
        return struct.pack(f'<{len(hwords)}H', *[h & 0xFFFF for h in hwords])

    def ingest(self, snapshots: List[bytes]) -> None:
        self.snapshots = snapshots
        self._ensure_daemon(snapshots[0])

        n_snaps = len(snapshots)
        hword_snaps = [self._unpack_snapshot(s) for s in snapshots]
        n_hwords = len(hword_snaps[0])
        tower_estimator = HWordTowerEstimator()

        self.position_daemons = []
        for pos in range(n_hwords):
            values = [hs[pos] for hs in hword_snaps]
            daemon = None
            sig = None
            match_rate = 0.0
            depth = 1

            if n_snaps >= 4:
                key = self.estimator.estimate(values[0], values[1], values[2], values[3])
                if key is not None:
                    c1, c2 = key
                    daemon = HWordDaemon(c1=c1, c2=c2, a0=values[0], a1=values[1])
                    sig = (c1, c2)
                    correct = sum(1 for i in range(n_snaps) if daemon.eval(i) == values[i])
                    match_rate = correct / n_snaps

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

            self.position_daemons.append(HWordPositionDaemon(
                position=pos,
                daemon=daemon,
                signature=sig,
                match_rate=match_rate,
                values=values,
                depth=depth,
            ))

    def predict_bytes(self, target_index: int) -> bytes:
        predicted_hwords = []
        for pd in self.position_daemons:
            if pd.daemon is not None and pd.match_rate > 0.8:
                predicted_hwords.append(pd.daemon.eval(target_index))
            elif pd.values:
                predicted_hwords.append(pd.values[-1])
            else:
                predicted_hwords.append(0)
        return self._pack_snapshot(predicted_hwords)

    def signature_profile(self) -> Dict:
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
