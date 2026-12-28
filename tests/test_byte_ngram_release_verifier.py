from __future__ import annotations

import math
import unittest

from scripts.verify_byte_ngram_release import summarize_held_out


class ByteNGramReleaseVerifierTests(unittest.TestCase):
    def test_reports_weighted_cross_repository_loss_against_uniform_baseline(self):
        report = summarize_held_out({
            "readme": {"bits_per_token": 4.0, "byte_count": 9},
            "code": {"bits_per_token": 10.0, "byte_count": 19},
        })
        self.assertEqual(report["document_count"], 2)
        self.assertEqual(report["token_count_including_eos"], 30)
        self.assertAlmostEqual(
            report["weighted_bits_per_token"],
            (4.0 * 10 + 10.0 * 20) / 30,
        )
        self.assertAlmostEqual(report["uniform_bits_per_token"], math.log2(258))
        self.assertEqual(report["better_than_uniform_documents"], ["readme"])
        self.assertEqual(report["worse_than_uniform_documents"], ["code"])
        self.assertFalse(report["aggregate_better_than_uniform"])
        self.assertEqual(
            report["interpretation_status"],
            "cross_repository_generalization_diagnostic_only",
        )

    def test_empty_held_out_set_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "at least one"):
            summarize_held_out({})


if __name__ == "__main__":
    unittest.main()
