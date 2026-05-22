"""
word_daemon_predict.py — 32-bit Word-space prediction via Z/2^32Z orbit keys.
"""
from __future__ import annotations

import hashlib
import struct
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any
import numpy as np

_vl_root = Path(__file__).resolve().parent.parent / "VL_Continuity"
if str(_vl_root) not in sys.path:
    sys.path.insert(0, str(_vl_root))

from vl_geometry import CHIRAL_LEFT, Feistel4, TemporalDaemon, continuity_coordinate

MOD32 = 1 << 32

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

class WordOrbitEstimator:
    def estimate(self, a0: int, a1: int, a2: int, a3: int) -> Optional[Tuple[int, int]]:
        # Solve [[a1, a0], [a2, a1]] [c1, c2]^T = [a2, a3]^T mod 2^32
        # Check for constant sequence
        if a0 == a1 == a2 == a3:
            return (1, 0)

        # Check for arithmetic progression (e.g. PC += 4)
        if (a1 - a0) % MOD32 == (a2 - a1) % MOD32 == (a3 - a2) % MOD32:
            return (2, MOD32 - 1)

        det = (a1 * a1 - a0 * a2) % MOD32
        if det % 2 != 0:
            # Invertible mod 2^32 (since det is odd)
            inv_det = mod_inv(det, MOD32)
            c1 = ((a1 * a2 - a0 * a3) * inv_det) % MOD32
            c2 = ((a1 * a3 - a2 * a2) * inv_det) % MOD32
            return c1, c2
        else:
            # Try float least squares and round as a last resort
            A = np.array([[a1, a0], [a2, a1]], dtype=np.float64)
            b = np.array([a2, a3], dtype=np.float64)
            try:
                sol = np.linalg.lstsq(A, b, rcond=None)[0]
                c1 = int(round(sol[0])) % MOD32
                c2 = int(round(sol[1])) % MOD32
                if (c1 * a1 + c2 * a0) % MOD32 == a2 % MOD32:
                    return c1, c2
            except Exception:
                pass
            return None

@dataclass
class WordDaemon:
    c1: int
    c2: int
    a0: int
    a1: int

    def _mat_pow_mod(self, n: int) -> Tuple[int, int, int, int]:
        def mat_mul(A, B):
            return (
                (A[0]*B[0] + A[1]*B[2]) % MOD32,
                (A[0]*B[1] + A[1]*B[3]) % MOD32,
                (A[2]*B[0] + A[3]*B[2]) % MOD32,
                (A[2]*B[1] + A[3]*B[3]) % MOD32,
            )
        result = (1, 0, 0, 1)
        base = (self.c1, self.c2, 1, 0)
        while n > 0:
            if n & 1:
                result = mat_mul(result, base)
            base = mat_mul(base, base)
            n >>= 1
        return result

    def eval(self, n: int) -> int:
        if n == 0: return self.a0 % MOD32
        if n == 1: return self.a1 % MOD32
        m = self._mat_pow_mod(n - 1)
        return (m[0] * self.a1 + m[1] * self.a0) % MOD32

    def generate(self, length: int) -> List[int]:
        out = [self.a0, self.a1]
        a, b = self.a0, self.a1
        for _ in range(length - 2):
            nxt = (self.c1 * b + self.c2 * a) % MOD32
            out.append(nxt)
            a, b = b, nxt
        return out[:length]

@dataclass
class TowerDaemon:
    daemon_c1: WordDaemon
    daemon_c2: WordDaemon
    a0: int
    a1: int

    def eval(self, n: int) -> int:
        if n == 0: return self.a0 % MOD32
        if n == 1: return self.a1 % MOD32

        # Optimize O(n log n) repeated evaluation into O(n) sequential generation
        c1_seq = self.daemon_c1.generate(n)
        c2_seq = self.daemon_c2.generate(n)

        val_0 = self.a0
        val_1 = self.a1
        for step in range(n - 1):
            nxt = (c1_seq[step] * val_1 + c2_seq[step] * val_0) % MOD32
            val_0 = val_1
            val_1 = nxt
        return val_1

class TowerEstimator:
    def __init__(self):
        self.base_estimator = WordOrbitEstimator()

    def estimate_depth2(self, values: List[int]) -> Optional[TowerDaemon]:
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
        daemon_c1 = WordDaemon(c1=key_c1[0], c2=key_c1[1], a0=c1_seq[0], a1=c1_seq[1])
        daemon_c2 = WordDaemon(c1=key_c2[0], c2=key_c2[1], a0=c2_seq[0], a1=c2_seq[1])
        for i in range(len(c1_seq)):
            if daemon_c1.eval(i) != c1_seq[i] or daemon_c2.eval(i) != c2_seq[i]:
                return None
        return TowerDaemon(daemon_c1=daemon_c1, daemon_c2=daemon_c2, a0=values[0], a1=values[1])

@dataclass
class WordPositionDaemon:
    position: int
    daemon: Any
    signature: Optional[Tuple[int, int]]
    match_rate: float
    values: List[int]
    depth: int = 1

class WordDaemonPredictor:
    def __init__(self, feistel_seed: bytes = b"vl-32bit-seed"):
        self.feistel = Feistel4.from_seed(feistel_seed, chirality=CHIRAL_LEFT)
        self._daemon: Optional[TemporalDaemon] = None
        self.snapshots: List[bytes] = []
        self.position_daemons: List[WordPositionDaemon] = []
        self.estimator = WordOrbitEstimator()

    def _ensure_daemon(self, initial: bytes) -> TemporalDaemon:
        if self._daemon is None:
            seed = hashlib.sha256(initial).digest()
            self._daemon = TemporalDaemon.from_seed(seed, chirality=CHIRAL_LEFT)
        return self._daemon

    def _unpack_snapshot(self, snap: bytes) -> List[int]:
        # Unpack 132 bytes into 33 32-bit little-endian unsigned ints
        count = len(snap) // 4
        return list(struct.unpack(f'<{count}I', snap))

    def _pack_snapshot(self, words: List[int]) -> bytes:
        return struct.pack(f'<{len(words)}I', *words)

    def ingest(self, snapshots: List[bytes]) -> None:
        self.snapshots = snapshots
        self._ensure_daemon(snapshots[0])

        n_snaps = len(snapshots)
        # Unpack all snapshots to words
        word_snaps = [self._unpack_snapshot(s) for s in snapshots]
        n_words = len(word_snaps[0])
        tower_estimator = TowerEstimator()

        self.position_daemons = []
        for pos in range(n_words):
            values = [ws[pos] for ws in word_snaps]
            daemon = None
            sig = None
            match_rate = 0.0
            depth = 1

            if n_snaps >= 4:
                key = self.estimator.estimate(values[0], values[1], values[2], values[3])
                if key is not None:
                    c1, c2 = key
                    daemon = WordDaemon(c1=c1, c2=c2, a0=values[0], a1=values[1])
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

            self.position_daemons.append(WordPositionDaemon(
                position=pos,
                daemon=daemon,
                signature=sig,
                match_rate=match_rate,
                values=values,
                depth=depth
            ))

    def predict_bytes(self, target_index: int) -> bytes:
        predicted_words = []
        for pd in self.position_daemons:
            if pd.daemon is not None and pd.match_rate > 0.8:
                predicted_words.append(pd.daemon.eval(target_index))
            elif pd.values:
                predicted_words.append(pd.values[-1])
            else:
                predicted_words.append(0)
        return self._pack_snapshot(predicted_words)

    def signature_profile(self) -> Dict:
        total = len(self.position_daemons)
        fitted = sum(1 for pd in self.position_daemons if pd.daemon is not None)
        high_match = sum(1 for pd in self.position_daemons if pd.match_rate > 0.8)
        perfect = sum(1 for pd in self.position_daemons if pd.match_rate == 1.0)
        perfect_d1 = sum(1 for pd in self.position_daemons if pd.match_rate == 1.0 and pd.depth == 1)
        perfect_d2 = sum(1 for pd in self.position_daemons if pd.match_rate == 1.0 and pd.depth == 2)

        sig_freq = {}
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
