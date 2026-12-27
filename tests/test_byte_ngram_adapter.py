from __future__ import annotations

import hashlib

import pytest

from intelligent_emulation.byte_ngram_adapter import (
    BOS, EOS, SCHEMA, VOCAB_SIZE, ByteNGramPrior,
)


def _manifest() -> dict:
    return {
        "schema": SCHEMA,
        "order": 2,
        "vocabulary_size": VOCAB_SIZE,
        "special_tokens": {"BOS": BOS, "EOS": EOS},
        "smoothing": {
            "kind": "additive_rational",
            "numerator": 1,
            "denominator": 256,
        },
        "training_state": "integer_counts_only",
        "counts": [
            [[], 65, 3],
            [[], 66, 1],
            [[BOS], 65, 2],
            [[BOS, 65], 66, 1],
        ],
    }


def test_manifest_round_trip_and_content_fingerprint() -> None:
    model = ByteNGramPrior.from_manifest(_manifest())
    restored = ByteNGramPrior.from_json_bytes(model.to_json_bytes())
    assert restored == model
    assert restored.fingerprint == hashlib.sha256(restored.to_json_bytes()).hexdigest()
    assert restored.claim_boundary.startswith("statistical_prior")


def test_probability_uses_longest_available_context_and_rational_smoothing() -> None:
    model = ByteNGramPrior.from_manifest(_manifest())
    assert model.probability([BOS, 65], 66) == pytest.approx(0.5)
    assert model.probability([BOS], 65) == pytest.approx((2 * 256 + 1) / (2 * 256 + 258))


def test_predictor_and_generation_are_bounded() -> None:
    model = ByteNGramPrior.from_manifest(_manifest())
    token, probability = model.predict_next([BOS, 65])
    assert token == 66
    assert probability == pytest.approx(0.5)
    assert len(model.generate(b"A", max_new_tokens=7)) <= 7
    assert model.generate(b"", max_new_tokens=0) == b""


def test_rejects_wrong_schema_vocabulary_and_training_claim() -> None:
    bad = _manifest()
    bad["schema"] = "other"
    with pytest.raises(ValueError, match="unsupported byte n-gram manifest"):
        ByteNGramPrior.from_manifest(bad)
    bad = _manifest()
    bad["vocabulary_size"] = 256
    with pytest.raises(ValueError, match="vocabulary"):
        ByteNGramPrior.from_manifest(bad)
    bad = _manifest()
    bad["training_state"] = "floating_point_updates"
    with pytest.raises(ValueError, match="training-state"):
        ByteNGramPrior.from_manifest(bad)


def test_rejects_duplicate_unsorted_and_out_of_range_counts() -> None:
    bad = _manifest()
    bad["counts"] = [bad["counts"][0], bad["counts"][0]]
    with pytest.raises(ValueError, match="duplicate"):
        ByteNGramPrior.from_manifest(bad)
    bad = _manifest()
    bad["counts"] = list(reversed(bad["counts"]))
    with pytest.raises(ValueError, match="sorted"):
        ByteNGramPrior.from_manifest(bad)
    bad = _manifest()
    bad["counts"][0][1] = 999
    with pytest.raises(ValueError, match="outside"):
        ByteNGramPrior.from_manifest(bad)


def test_rejects_empty_or_invalid_evaluation_inputs() -> None:
    model = ByteNGramPrior.from_manifest(_manifest())
    with pytest.raises(ValueError, match="at least one"):
        model.evaluate([])
    with pytest.raises(ValueError, match="bytes"):
        model.bits_per_token("not bytes")
    with pytest.raises(ValueError, match="history token"):
        model.probability([999], 1)
