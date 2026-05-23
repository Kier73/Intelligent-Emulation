from __future__ import annotations

"""Byte-trace prediction expansion for the Virtual Layer.

This module generalizes the existing 8/16/32/64-bit predictors into a small
API that accepts arbitrary equal-length byte snapshots.  It first tries
linear recurrence navigation over Z/MZ, then falls back to finite-state cycle
navigation, then finally returns the last observed value with an explicit
fallback label.
"""

import base64
import hashlib
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence


ROOT = Path(__file__).resolve().parents[1]
GENERAL_BIT_PREDICT = ROOT / "General Bit Predict"
if str(GENERAL_BIT_PREDICT) not in sys.path:
    sys.path.insert(0, str(GENERAL_BIT_PREDICT))

from general_bit_predict import GeneralBitDaemon, GeneralOrbitEstimator, OrbitKey


SCHEMA = "intelligent_emulation.bit_predict_expansion.v1"


def jsonable(value: Any) -> Any:
    # Math: JSON projection J(x) gives each model/proof a stable coordinate.
    if isinstance(value, Mapping):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(item) for item in value]
    if isinstance(value, bytes):
        return {"encoding": "hex", "data": value.hex()}
    if isinstance(value, Path):
        return str(value)
    return value


def canonical_json(value: Any) -> str:
    # Math: canonical ordering makes digest(J(x)) invariant under dict order.
    return json.dumps(jsonable(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=repr)


def digest_payload(value: Any, *, size: int = 24) -> str:
    # Math: BLAKE2b(J(x)) is the compact address for prediction evidence.
    return hashlib.blake2b(canonical_json(value).encode("utf-8"), digest_size=size).hexdigest()


def decode_bytes(value: Any) -> bytes:
    # Math: every accepted carrier is projected into the same byte vector b.
    if isinstance(value, bytes):
        return value
    if isinstance(value, bytearray):
        return bytes(value)
    if isinstance(value, str):
        text = value.strip()
        if text.startswith("hex:"):
            return bytes.fromhex(text[4:])
        if text.startswith("base64:"):
            return base64.b64decode(text[7:].encode("ascii"))
        try:
            if len(text) % 2 == 0 and all(ch in "0123456789abcdefABCDEF" for ch in text):
                return bytes.fromhex(text)
        except ValueError:
            pass
        return text.encode("utf-8")
    if isinstance(value, Sequence):
        return bytes(int(item) & 0xFF for item in value)
    if isinstance(value, Mapping):
        return canonical_json(value).encode("utf-8")
    return repr(value).encode("utf-8")


def _word_bytes(word_bits: int) -> int:
    # Math: one lane has w/8 bytes when w is an 8-multiple bit width.
    bits = int(word_bits)
    if bits <= 0 or bits % 8 != 0:
        raise ValueError("word_bits must be a positive multiple of 8")
    return bits // 8


def _modulus_for_bits(word_bits: int) -> int:
    # Math: each lane is modeled in the modular ring Z/(2^w)Z.
    return 1 << int(word_bits)


def bytes_to_words(payload: bytes, *, word_bits: int) -> tuple[list[int], int]:
    # Math: chunking maps byte vector b to little-endian coordinates in Z/2^wZ.
    step = _word_bytes(word_bits)
    padded_length = ((len(payload) + step - 1) // step) * step
    padded = payload + bytes(padded_length - len(payload))
    words = [
        int.from_bytes(padded[index:index + step], "little")
        for index in range(0, padded_length, step)
    ]
    return words, padded_length


def words_to_bytes(words: Sequence[int], *, word_bits: int, original_length: int) -> bytes:
    # Math: inverse projection writes each lane modulo 2^w and truncates pad.
    step = _word_bytes(word_bits)
    modulus = _modulus_for_bits(word_bits)
    data = b"".join((int(word) % modulus).to_bytes(step, "little") for word in words)
    return data[:int(original_length)]


def parse_snapshots(raw_snapshots: Sequence[Any], *, word_bits: int = 8) -> tuple[list[list[int]], int, int]:
    # Math: snapshots become a T x L matrix over Z/2^wZ for time T and lanes L.
    if not raw_snapshots:
        raise ValueError("trace_snapshots must contain at least one snapshot")
    decoded = [decode_bytes(item) for item in raw_snapshots]
    original_length = max(len(item) for item in decoded)
    if original_length == 0:
        raise ValueError("snapshots must not be empty")
    matrix: list[list[int]] = []
    padded_length = 0
    for item in decoded:
        if len(item) != original_length:
            item = item + bytes(original_length - len(item))
        words, padded_length = bytes_to_words(item, word_bits=word_bits)
        matrix.append(words)
    return matrix, original_length, padded_length


def detect_cycle(values: Sequence[int]) -> tuple[int, int] | None:
    # Math: find earliest (mu, lambda) where a[n+lambda] = a[n] on the
    # observed suffix and at least two periods are present.
    n = len(values)
    for mu in range(n):
        max_period = (n - mu) // 2
        for period in range(1, max_period + 1):
            ok = True
            for index in range(mu, n - period):
                if int(values[index]) != int(values[index + period]):
                    ok = False
                    break
            if ok:
                return mu, period
    return None


@dataclass(frozen=True)
class LaneModel:
    """One byte/word lane model over time."""

    lane_index: int
    modulus: int
    model_kind: str
    coefficients: tuple[int, ...] = ()
    initial_conditions: tuple[int, ...] = ()
    cycle_mu: int = 0
    cycle_lambda: int = 0
    observed_values: tuple[int, ...] = ()
    match_rate: float = 0.0

    def predict(self, target_cycle: int) -> int:
        # Math: recurrence uses A^t over Z/MZ; cycle uses mu+(t-mu) mod lambda.
        t = int(target_cycle)
        if self.model_kind in {"constant", "recurrence"} and self.coefficients:
            key = OrbitKey(
                modulus=int(self.modulus),
                coefficients=list(self.coefficients),
                initial_conditions=list(self.initial_conditions),
            )
            return int(GeneralBitDaemon(key).predict_state(t)) % int(self.modulus)
        if self.model_kind == "cycle" and self.cycle_lambda > 0:
            if t < len(self.observed_values) and t < self.cycle_mu:
                return int(self.observed_values[t]) % int(self.modulus)
            idx = self.cycle_mu + ((t - self.cycle_mu) % self.cycle_lambda)
            return int(self.observed_values[idx]) % int(self.modulus)
        if t < len(self.observed_values):
            return int(self.observed_values[t]) % int(self.modulus)
        return int(self.observed_values[-1]) % int(self.modulus) if self.observed_values else 0

    def summary(self) -> dict[str, Any]:
        # Math: summary exposes the finite law coordinates needed to replay.
        return {
            "lane_index": int(self.lane_index),
            "model_kind": self.model_kind,
            "coefficients": list(self.coefficients),
            "initial_condition_count": len(self.initial_conditions),
            "cycle_mu": int(self.cycle_mu),
            "cycle_lambda": int(self.cycle_lambda),
            "match_rate": float(self.match_rate),
        }


def fit_lane(values: Sequence[int], *, lane_index: int, modulus: int) -> LaneModel:
    # Math: lane fitting searches from strongest closed law to weakest fallback.
    observed = tuple(int(value) % int(modulus) for value in values)
    if not observed:
        raise ValueError("lane values must not be empty")
    if len(set(observed)) == 1:
        return LaneModel(
            lane_index=lane_index,
            modulus=modulus,
            model_kind="constant",
            coefficients=(1,),
            initial_conditions=(observed[0],),
            observed_values=observed,
            match_rate=1.0,
        )
    if len(observed) >= 4:
        estimator = GeneralOrbitEstimator(int(modulus))
        coeffs = estimator.estimate_sequence(list(observed))
        if coeffs:
            key = OrbitKey(modulus=int(modulus), coefficients=list(coeffs), initial_conditions=list(observed[:len(coeffs)]))
            daemon = GeneralBitDaemon(key)
            correct = sum(1 for t, value in enumerate(observed) if daemon.predict_state(t) == value)
            match_rate = correct / len(observed)
            if match_rate == 1.0:
                return LaneModel(
                    lane_index=lane_index,
                    modulus=modulus,
                    model_kind="recurrence",
                    coefficients=tuple(int(c) % int(modulus) for c in coeffs),
                    initial_conditions=tuple(observed[:len(coeffs)]),
                    observed_values=observed,
                    match_rate=match_rate,
                )
    cycle = detect_cycle(observed)
    if cycle is not None:
        mu, period = cycle
        return LaneModel(
            lane_index=lane_index,
            modulus=modulus,
            model_kind="cycle",
            cycle_mu=mu,
            cycle_lambda=period,
            observed_values=observed,
            match_rate=1.0,
        )
    return LaneModel(
        lane_index=lane_index,
        modulus=modulus,
        model_kind="fallback_last_observed",
        observed_values=observed,
        match_rate=1.0 / max(1, len(set(observed))),
    )


@dataclass(frozen=True)
class ByteTraceModel:
    """A fitted model for a byte-snapshot trace."""

    word_bits: int
    original_length: int
    padded_length: int
    lane_models: tuple[LaneModel, ...]
    training_snapshots: int

    def predict_words(self, target_cycle: int) -> list[int]:
        # Math: full-state prediction is the product of independent lane maps.
        return [model.predict(int(target_cycle)) for model in self.lane_models]

    def predict_bytes(self, target_cycle: int) -> bytes:
        # Math: lane prediction followed by word-to-byte projection yields b_t.
        return words_to_bytes(
            self.predict_words(int(target_cycle)),
            word_bits=self.word_bits,
            original_length=self.original_length,
        )

    def summary(self) -> dict[str, Any]:
        # Math: model counts describe coverage of recurrence/cycle/fallback laws.
        counts: dict[str, int] = {}
        for model in self.lane_models:
            counts[model.model_kind] = counts.get(model.model_kind, 0) + 1
        return {
            "word_bits": int(self.word_bits),
            "original_length": int(self.original_length),
            "padded_length": int(self.padded_length),
            "training_snapshots": int(self.training_snapshots),
            "lane_count": len(self.lane_models),
            "model_counts": counts,
            "all_lanes_modeled": counts.get("fallback_last_observed", 0) == 0,
            "lane_models": [model.summary() for model in self.lane_models[:16]],
        }


def fit_byte_trace(raw_snapshots: Sequence[Any], *, word_bits: int = 8) -> ByteTraceModel:
    # Math: fitting maps a T x L matrix into L independent temporal laws.
    matrix, original_length, padded_length = parse_snapshots(raw_snapshots, word_bits=word_bits)
    modulus = _modulus_for_bits(word_bits)
    lane_count = len(matrix[0])
    models = []
    for lane in range(lane_count):
        values = [row[lane] for row in matrix]
        models.append(fit_lane(values, lane_index=lane, modulus=modulus))
    return ByteTraceModel(
        word_bits=int(word_bits),
        original_length=int(original_length),
        padded_length=int(padded_length),
        lane_models=tuple(models),
        training_snapshots=len(matrix),
    )


def predict_byte_trace(payload: Mapping[str, Any]) -> dict[str, Any]:
    # Math: prediction receipt compares modeled b_t with an observed/expected
    # byte vector when one is available, otherwise reports the navigated state.
    snapshots = payload.get("trace_snapshots", payload.get("snapshots"))
    if not isinstance(snapshots, Sequence) or isinstance(snapshots, (str, bytes, bytearray)):
        raise ValueError("payload requires trace_snapshots as a sequence")
    word_bits = int(payload.get("word_bits", 8))
    target_cycle = int(payload.get("target_cycle", payload.get("target_timestamp", len(snapshots) - 1)))
    model = fit_byte_trace(snapshots, word_bits=word_bits)
    predicted = model.predict_bytes(target_cycle)
    expected_raw = payload.get("expected_snapshot")
    observed_match_available = False
    if expected_raw is not None:
        expected = decode_bytes(expected_raw)
        observed_match_available = True
    elif 0 <= target_cycle < len(snapshots):
        expected = decode_bytes(snapshots[target_cycle])
        observed_match_available = True
    else:
        expected = b""
    byte_matches = 0
    byte_total = 0
    exact = False
    if observed_match_available:
        byte_total = min(len(predicted), len(expected))
        byte_matches = sum(1 for left, right in zip(predicted[:byte_total], expected[:byte_total]) if left == right)
        exact = byte_matches == byte_total and len(predicted) == len(expected)
    summary = model.summary()
    proof = {
        "proven": bool(summary["all_lanes_modeled"] and (exact or not observed_match_available)),
        "expected_available": observed_match_available,
        "exact_match": exact,
        "byte_matches": int(byte_matches),
        "byte_total": int(byte_total),
        "byte_accuracy": (float(byte_matches) / float(byte_total)) if byte_total else None,
        "modeled_lane_count": int(summary["lane_count"] - summary["model_counts"].get("fallback_last_observed", 0)),
        "fallback_lane_count": int(summary["model_counts"].get("fallback_last_observed", 0)),
    }
    result = {
        "schema": SCHEMA,
        "kind": "byte_trace_prediction",
        "target_cycle": int(target_cycle),
        "predicted_snapshot_hex": predicted.hex(),
        "predicted_digest": digest_payload(predicted, size=24),
        "model": summary,
        "proof": proof,
    }
    result["prediction_digest"] = digest_payload({key: value for key, value in result.items() if key != "prediction_digest"}, size=24)
    return result


__all__ = [name for name in globals() if not name.startswith("_")]
