from __future__ import annotations

import hashlib
import unittest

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


class ByteNGramAdapterTests(unittest.TestCase):
    def test_manifest_round_trip_and_content_fingerprint(self):
        model = ByteNGramPrior.from_manifest(_manifest())
        restored = ByteNGramPrior.from_json_bytes(model.to_json_bytes())
        self.assertEqual(restored, model)
        self.assertEqual(
            restored.fingerprint,
            hashlib.sha256(restored.to_json_bytes()).hexdigest(),
        )
        self.assertTrue(restored.claim_boundary.startswith("statistical_prior"))

    def test_probability_uses_longest_context_and_rational_smoothing(self):
        model = ByteNGramPrior.from_manifest(_manifest())
        self.assertAlmostEqual(model.probability([BOS, 65], 66), 0.5)
        self.assertAlmostEqual(
            model.probability([BOS], 65),
            (2 * 256 + 1) / (2 * 256 + 258),
        )

    def test_predictor_and_generation_are_bounded(self):
        model = ByteNGramPrior.from_manifest(_manifest())
        token, probability = model.predict_next([BOS, 65])
        self.assertEqual(token, 66)
        self.assertAlmostEqual(probability, 0.5)
        self.assertLessEqual(len(model.generate(b"A", max_new_tokens=7)), 7)
        self.assertEqual(model.generate(b"", max_new_tokens=0), b"")

    def test_rejects_wrong_schema_vocabulary_and_training_claim(self):
        bad = _manifest()
        bad["schema"] = "other"
        with self.assertRaisesRegex(ValueError, "unsupported byte n-gram manifest"):
            ByteNGramPrior.from_manifest(bad)
        bad = _manifest()
        bad["vocabulary_size"] = 256
        with self.assertRaisesRegex(ValueError, "vocabulary"):
            ByteNGramPrior.from_manifest(bad)
        bad = _manifest()
        bad["training_state"] = "floating_point_updates"
        with self.assertRaisesRegex(ValueError, "training-state"):
            ByteNGramPrior.from_manifest(bad)

    def test_rejects_duplicate_unsorted_and_out_of_range_counts(self):
        bad = _manifest()
        bad["counts"] = [bad["counts"][0], bad["counts"][0]]
        with self.assertRaisesRegex(ValueError, "duplicate"):
            ByteNGramPrior.from_manifest(bad)
        bad = _manifest()
        bad["counts"] = list(reversed(bad["counts"]))
        with self.assertRaisesRegex(ValueError, "sorted"):
            ByteNGramPrior.from_manifest(bad)
        bad = _manifest()
        bad["counts"][0][1] = 999
        with self.assertRaisesRegex(ValueError, "outside"):
            ByteNGramPrior.from_manifest(bad)

    def test_rejects_empty_or_invalid_evaluation_inputs(self):
        model = ByteNGramPrior.from_manifest(_manifest())
        with self.assertRaisesRegex(ValueError, "at least one"):
            model.evaluate([])
        with self.assertRaisesRegex(ValueError, "bytes"):
            model.bits_per_token("not bytes")
        with self.assertRaisesRegex(ValueError, "history token"):
            model.probability([999], 1)


if __name__ == "__main__":
    unittest.main()
