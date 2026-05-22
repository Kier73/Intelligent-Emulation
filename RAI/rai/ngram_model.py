"""Laplace-smoothed byte n-gram model with greedy generation."""

from __future__ import annotations

import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path
from typing import Iterable, Iterator, Sequence

from rai.byte_codec import LANE, prompt_prefix


def _contexts(seq: bytes, width: int) -> Iterator[tuple[tuple[int, ...], int]]:
    if len(seq) <= width:
        return
    for i in range(width, len(seq)):
        yield tuple(seq[i - width : i]), seq[i]


class ByteNGram:
    def __init__(self, *, context_width: int = 6, alpha: float = 0.08) -> None:
        self.context_width = int(context_width)
        self.alpha = float(alpha)
        self._counts: dict[tuple[int, ...], Counter[int]] = defaultdict(Counter)
        self._unigram: Counter[int] = Counter()
        self._total = 0

    def train(self, sequences: Iterable[bytes]) -> None:
        w = self.context_width
        for seq in sequences:
            for ctx, b in _contexts(seq, w):
                self._counts[ctx][b] += 1
                self._unigram[b] += 1
                self._total += 1

    def prob(self, ctx: tuple[int, ...], byte: int) -> float:
        alpha = self.alpha
        active = self._counts.get(ctx)
        if active:
            denom = sum(active.values()) + 256.0 * alpha
            return (active.get(byte, 0) + alpha) / denom
        denom = self._total + 256.0 * alpha
        return (self._unigram.get(byte, 0) + alpha) / denom

    def greedy_extend(self, prefix: bytes, output_len: int) -> bytes:
        w = self.context_width
        buf = bytearray(prefix)
        for _ in range(output_len):
            if len(buf) < w:
                ctx = tuple(bytes(w - len(buf)) + bytes(buf))
            else:
                ctx = tuple(buf[-w:])
            best_b, best_p = 0, -1.0
            for b in range(256):
                p = self.prob(ctx, b)
                if p > best_p:
                    best_p, best_b = p, b
            buf.append(best_b)
        return bytes(buf[len(prefix) :])

    def eval_bits_per_byte(self, sequences: Sequence[bytes]) -> float:
        w = self.context_width
        nll = 0.0
        n = 0
        for seq in sequences:
            for ctx, b in _contexts(seq, w):
                nll += -math.log2(max(self.prob(ctx, b), 1e-12))
                n += 1
        return (nll / n) if n else 8.0

    def to_dict(self) -> dict:
        rows = []
        for ctx, ctr in sorted(self._counts.items(), key=lambda kv: -sum(kv[1].values()))[:4096]:
            rows.append({"ctx": list(ctx), "counts": {str(k): v for k, v in ctr.items()}})
        return {
            "schema": "rai.byte_ngram.v1",
            "context_width": self.context_width,
            "alpha": self.alpha,
            "total_train_bytes": self._total,
            "unigram": {str(k): v for k, v in self._unigram.items()},
            "context_rows": rows,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ByteNGram":
        m = cls(context_width=int(data["context_width"]), alpha=float(data["alpha"]))
        m._total = int(data.get("total_train_bytes", 0))
        for b, c in data.get("unigram", {}).items():
            m._unigram[int(b)] = int(c)
        for row in data.get("context_rows", []):
            ctx = tuple(int(x) for x in row["ctx"])
            for b, c in row.get("counts", {}).items():
                m._counts[ctx][int(b)] = int(c)
        return m


def save_model(path: Path, model: ByteNGram) -> None:
    path.write_text(json.dumps(model.to_dict(), indent=2), encoding="utf-8")


def load_model(path: Path) -> ByteNGram:
    return ByteNGram.from_dict(json.loads(path.read_text(encoding="utf-8")))


def train_val_split(rows: list[bytes], *, val_ratio: float = 0.15, rng: random.Random | None = None):
    rng = rng or random.Random(0)
    idx = list(range(len(rows)))
    rng.shuffle(idx)
    cut = int(len(idx) * (1.0 - val_ratio))
    train_idx, val_idx = idx[:cut], idx[cut:]
    return [rows[i] for i in train_idx], [rows[i] for i in val_idx]
