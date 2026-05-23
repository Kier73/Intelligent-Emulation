"""Shape observation and information metrics for C_AGI."""

from __future__ import annotations

import math
import re
import zlib
from collections import Counter
from pathlib import Path
from typing import Any, Mapping

from .types import canonical_json, stable_id


TOKEN_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*|[0-9]+|[^\sA-Za-z0-9_]")


def coerce_text(value: Any) -> str:
    # Math: every source is projected onto one text carrier so token frequency,
    # entropy, and compression ratios share a common measurement space.
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    if isinstance(value, Path):
        return value.read_text(encoding="utf-8", errors="replace")
    if isinstance(value, str):
        return value
    return canonical_json(value)


def tokenize(text: str) -> list[str]:
    # Math: tokenization maps a character sequence into a discrete multiset,
    # letting shape be approximated by token counts c_i.
    return [token.lower() for token in TOKEN_RE.findall(text)]


def shannon_entropy_from_counts(counts: Mapping[str, int]) -> float:
    # Math: H(X) = -sum_i p_i log2(p_i), where p_i = c_i / sum_j c_j.
    total = float(sum(max(0, int(value)) for value in counts.values()))
    if total <= 0.0:
        return 0.0
    entropy = 0.0
    for value in counts.values():
        count = max(0.0, float(value))
        if count == 0.0:
            continue
        p = count / total
        entropy -= p * math.log2(p)
    return float(entropy)


def byte_entropy(data: bytes) -> float:
    # Math: byte entropy is Shannon entropy over the 256-symbol byte alphabet.
    return shannon_entropy_from_counts(Counter(data))


def compression_ratio(text: str) -> float:
    # Math: ratio = compressed_bytes / raw_bytes; lower values mean repeated
    # structure is being captured by the compressor.
    raw = text.encode("utf-8", errors="replace")
    if not raw:
        return 0.0
    return float(len(zlib.compress(raw, level=9)) / max(len(raw), 1))


def simhash64(counts: Mapping[str, int]) -> str:
    # Math: SimHash accumulates signed token weights in 64 dimensions, then the
    # sign of each dimension becomes one locality-sensitive bit.
    lanes = [0] * 64
    for token, count in counts.items():
        digest = int(stable_id("tok", token, size=8).split("_", 1)[1], 16)
        weight = int(count)
        for bit in range(64):
            lanes[bit] += weight if (digest >> bit) & 1 else -weight
    value = 0
    for bit, lane in enumerate(lanes):
        if lane >= 0:
            value |= 1 << bit
    return f"{value:016x}"


def top_ngrams(tokens: list[str], *, n: int = 2, limit: int = 12) -> list[tuple[str, int]]:
    # Math: n-gram counts approximate local transition shape P(t_i...t_i+n)
    # without storing the whole sequence.
    if n <= 0 or len(tokens) < n:
        return []
    counts = Counter(" ".join(tokens[index : index + n]) for index in range(len(tokens) - n + 1))
    return [(key, int(value)) for key, value in counts.most_common(limit)]


def shape_signature(value: Any, *, top_k: int = 24) -> dict[str, Any]:
    # Math: a shape signature is a low-dimensional statistic vector over text:
    # counts, entropy, compression, top tokens, n-grams, and a SimHash address.
    text = coerce_text(value)
    tokens = tokenize(text)
    counts = Counter(tokens)
    raw = text.encode("utf-8", errors="replace")
    unique = len(counts)
    token_count = len(tokens)
    entropy = shannon_entropy_from_counts(counts)
    return {
        "token_count": token_count,
        "unique_token_count": unique,
        "byte_count": len(raw),
        "token_entropy": entropy,
        "byte_entropy": byte_entropy(raw),
        "compression_ratio": compression_ratio(text),
        "simhash64": simhash64(counts),
        "top_tokens": [(key, int(value)) for key, value in counts.most_common(top_k)],
        "top_bigrams": top_ngrams(tokens, n=2, limit=12),
        "top_trigrams": top_ngrams(tokens, n=3, limit=8),
    }


def signature_metrics(signature: Mapping[str, Any]) -> dict[str, float]:
    # Math: derived metrics normalize shape into scalar channels used by task
    # scoring and compression pressure estimates.
    token_count = float(signature.get("token_count", 0.0))
    unique_count = float(signature.get("unique_token_count", 0.0))
    byte_count = float(signature.get("byte_count", 0.0))
    entropy = float(signature.get("token_entropy", 0.0))
    ratio = float(signature.get("compression_ratio", 0.0))
    diversity = unique_count / max(token_count, 1.0)
    structure = max(0.0, 1.0 - min(ratio, 1.0))
    information_density = entropy / max(math.log2(max(unique_count, 2.0)), 1.0)
    return {
        "token_count": token_count,
        "unique_token_count": unique_count,
        "byte_count": byte_count,
        "diversity": diversity,
        "structure": structure,
        "information_density": information_density,
    }


def hamming_distance_hex(left: str, right: str) -> int:
    # Math: Hamming distance counts differing SimHash bits, approximating angular
    # distance between high-dimensional token-count vectors.
    return int((int(left, 16) ^ int(right, 16)).bit_count())


def novelty(signature: Mapping[str, Any], prior_signatures: list[Mapping[str, Any]]) -> float:
    # Math: novelty = min_distance / 64 over SimHash space; empty memory gives
    # maximal novelty so the first observation is retained.
    active = str(signature.get("simhash64", "0" * 16))
    if not prior_signatures:
        return 1.0
    distances = [
        hamming_distance_hex(active, str(prior.get("simhash64", "0" * 16)))
        for prior in prior_signatures
    ]
    return float(min(distances) / 64.0)
