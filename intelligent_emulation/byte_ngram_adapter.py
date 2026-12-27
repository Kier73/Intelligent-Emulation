"""Independent adapter for the shared TEMP byte n-gram model registry.

The adapter exposes a statistical byte prior. It is deliberately distinct from
exact lane recurrence laws and must never be promoted as an invariant or
verified observation.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
import hashlib
import json
import math
from types import MappingProxyType
from typing import Iterable, Mapping, Sequence

BOS = 256
EOS = 257
VOCAB_SIZE = 258
SCHEMA = "tempsynth.byte-ngram.v1"


@dataclass(frozen=True)
class ByteNGramPrior:
    order: int
    counts: tuple[tuple[tuple[int, ...], int, int], ...]
    alpha_numerator: int = 1
    alpha_denominator: int = 256
    schema: str = SCHEMA
    _count_map: Mapping[tuple[tuple[int, ...], int], int] = field(
        init=False, repr=False, compare=False
    )
    _total_map: Mapping[tuple[int, ...], int] = field(
        init=False, repr=False, compare=False
    )

    def __post_init__(self) -> None:
        if self.schema != SCHEMA:
            raise ValueError("unsupported byte n-gram schema")
        if type(self.order) is not int or not 0 <= self.order <= 8:
            raise ValueError("order must be an integer in [0, 8]")
        if (type(self.alpha_numerator) is not int or self.alpha_numerator <= 0 or
                type(self.alpha_denominator) is not int or self.alpha_denominator <= 0):
            raise ValueError("smoothing alpha must be a positive rational")
        count_map: dict[tuple[tuple[int, ...], int], int] = {}
        total_map: Counter[tuple[int, ...]] = Counter()
        previous_key = None
        for context, symbol, count in self.counts:
            if not isinstance(context, tuple) or len(context) > self.order:
                raise ValueError("invalid context")
            if any(type(token) is not int or not 0 <= token < VOCAB_SIZE for token in context):
                raise ValueError("context token outside model vocabulary")
            if type(symbol) is not int or not 0 <= symbol < VOCAB_SIZE:
                raise ValueError("symbol outside model vocabulary")
            if type(count) is not int or count <= 0:
                raise ValueError("counts must be positive integers")
            key = (context, symbol)
            if key in count_map:
                raise ValueError("duplicate context/symbol count")
            if previous_key is not None and key < previous_key:
                raise ValueError("counts must be in canonical sorted order")
            previous_key = key
            count_map[key] = count
            total_map[context] += count
        if not count_map or () not in total_map:
            raise ValueError("a non-empty model with an empty-context distribution is required")
        object.__setattr__(self, "_count_map", MappingProxyType(count_map))
        object.__setattr__(self, "_total_map", MappingProxyType(dict(total_map)))

    @classmethod
    def from_manifest(cls, manifest: dict) -> "ByteNGramPrior":
        if not isinstance(manifest, dict) or manifest.get("schema") != SCHEMA:
            raise ValueError("unsupported byte n-gram manifest")
        if manifest.get("vocabulary_size") != VOCAB_SIZE:
            raise ValueError("unsupported byte n-gram vocabulary")
        if manifest.get("special_tokens") != {"BOS": BOS, "EOS": EOS}:
            raise ValueError("special-token contract mismatch")
        if manifest.get("training_state") != "integer_counts_only":
            raise ValueError("unsupported training-state claim")
        smoothing = manifest.get("smoothing")
        if not isinstance(smoothing, dict) or smoothing.get("kind") != "additive_rational":
            raise ValueError("unsupported smoothing contract")
        raw_counts = manifest.get("counts")
        if not isinstance(raw_counts, list):
            raise ValueError("model counts must be a list")
        rows = []
        for row in raw_counts:
            if not isinstance(row, list) or len(row) != 3 or not isinstance(row[0], list):
                raise ValueError("malformed context/symbol/count row")
            context, symbol, count = row
            rows.append((tuple(context), symbol, count))
        return cls(
            order=manifest.get("order"),
            counts=tuple(rows),
            alpha_numerator=smoothing.get("numerator"),
            alpha_denominator=smoothing.get("denominator"),
            schema=manifest["schema"],
        )

    @classmethod
    def from_json_bytes(cls, payload: bytes) -> "ByteNGramPrior":
        if not isinstance(payload, bytes):
            raise ValueError("model payload must be bytes")
        value = json.loads(payload.decode("utf-8"))
        return cls.from_manifest(value)

    def manifest(self) -> dict:
        return {
            "schema": self.schema,
            "order": self.order,
            "vocabulary_size": VOCAB_SIZE,
            "special_tokens": {"BOS": BOS, "EOS": EOS},
            "smoothing": {
                "kind": "additive_rational",
                "numerator": self.alpha_numerator,
                "denominator": self.alpha_denominator,
            },
            "training_state": "integer_counts_only",
            "counts": [[list(context), symbol, count] for context, symbol, count in self.counts],
        }

    def to_json_bytes(self) -> bytes:
        return json.dumps(
            self.manifest(), sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode("utf-8")

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(self.to_json_bytes()).hexdigest()

    @property
    def claim_boundary(self) -> str:
        return "statistical_prior_not_exact_invariant_or_verified_observation"

    def probability(self, history: Sequence[int], symbol: int) -> float:
        if type(symbol) is not int or not 0 <= symbol < VOCAB_SIZE:
            raise ValueError("symbol outside model vocabulary")
        if any(type(token) is not int or not 0 <= token < VOCAB_SIZE for token in history):
            raise ValueError("history token outside model vocabulary")
        maximum = min(self.order, len(history))
        for context_length in range(maximum, -1, -1):
            context = tuple(history[-context_length:]) if context_length else ()
            total = self._total_map.get(context, 0)
            if total:
                count = self._count_map.get((context, symbol), 0)
                numerator = count * self.alpha_denominator + self.alpha_numerator
                denominator = total * self.alpha_denominator + self.alpha_numerator * VOCAB_SIZE
                return numerator / denominator
        return 1.0 / VOCAB_SIZE

    def predict_next(self, history: Sequence[int]) -> tuple[int, float]:
        return max(
            ((token, self.probability(history, token)) for token in range(VOCAB_SIZE)),
            key=lambda item: (item[1], -item[0]),
        )

    def bits_per_token(self, document: bytes) -> float:
        if not isinstance(document, bytes):
            raise ValueError("evaluation document must be bytes")
        history = [BOS] * self.order
        total_loss = 0.0
        token_count = 0
        for symbol in (*document, EOS):
            total_loss -= math.log2(self.probability(history, symbol))
            token_count += 1
            history.append(symbol)
            if len(history) > self.order:
                history = history[-self.order:] if self.order else []
        return total_loss / token_count

    def evaluate(self, documents: Iterable[bytes]) -> dict:
        docs = tuple(documents)
        if not docs:
            raise ValueError("at least one evaluation document is required")
        weighted_bits = 0.0
        token_count = 0
        for document in docs:
            bits = self.bits_per_token(document)
            tokens = len(document) + 1
            weighted_bits += bits * tokens
            token_count += tokens
        mean_bits = weighted_bits / token_count
        return {
            "document_count": len(docs),
            "byte_count": sum(len(document) for document in docs),
            "token_count_including_eos": token_count,
            "bits_per_token": mean_bits,
            "perplexity": 2.0 ** mean_bits,
            "uniform_bits_per_token": math.log2(VOCAB_SIZE),
        }

    def generate(self, prefix: bytes = b"", *, max_new_tokens: int = 128) -> bytes:
        if not isinstance(prefix, bytes):
            raise ValueError("generation prefix must be bytes")
        if type(max_new_tokens) is not int or max_new_tokens < 0:
            raise ValueError("max_new_tokens must be a non-negative integer")
        history = [BOS] * self.order + list(prefix)
        output = bytearray()
        for _ in range(max_new_tokens):
            symbol, _ = self.predict_next(history)
            if symbol == EOS:
                break
            if symbol < 256:
                output.append(symbol)
            history.append(symbol)
            if len(history) > self.order:
                history = history[-self.order:] if self.order else []
        return bytes(output)
