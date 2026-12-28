from __future__ import annotations

import hashlib
import unittest

from scripts.publish_temp_anf_capability import (
    CAPABILITY_ID,
    publication_bundle,
    validate_receipt,
)


def _receipt() -> dict:
    return {
        "schema": "kier73.cross-repo-capability-receipt.v1",
        "capability_id": CAPABILITY_ID,
        "source": {
            "repository": "Kier73/temp",
            "commit": "d5f97cfd093be33d2b3985b32045e01559f3c4fb",
            "schema": "tempsynth.boolean-anf-source-ground.v2",
            "source_revision": '"fixture-revision"',
            "revision_strength": "strong",
            "address_fingerprint": "a" * 64,
            "model_fingerprint": "b" * 64,
            "envelope_fingerprint": "c" * 64,
            "payload_sha256": "d" * 64,
            "payload_bytes": 8204,
        },
        "consumer": {
            "repository": "Kier73/Intelligent-Emulation",
            "operation": "boolean_evidence_to_genome",
            "dimension": 12,
            "domain_size": 4096,
            "genome_system_id": "temp-boolean:0123456789abcdef",
        },
        "execution": {
            "verified_samples": 4,
            "committed": True,
            "source_range_reads": 97,
            "http_requests": 98,
            "if_match_on_every_range": True,
        },
        "verification": {
            "heldout_passed": True,
            "heldout_count": 16,
            "max_degree": 2,
            "bytes_transferred": 206,
            "transfer_compression_milli": 39825,
            "independent_genome_execution": True,
        },
        "limitations": ["synthetic TBOOL2 fixture", "finite held-out checks"],
    }


class PublishTempANFCapabilityTests(unittest.TestCase):
    def test_valid_receipt_gets_content_addressed_publication(self):
        receipt = _receipt()
        validate_receipt(
            receipt,
            repository="Kier73/Intelligent-Emulation",
            expected_temp_commit="d5f97cfd093be33d2b3985b32045e01559f3c4fb",
        )
        tag, manifest, notes = publication_bundle(
            receipt,
            repository="Kier73/Intelligent-Emulation",
            run_id="123",
            run_attempt="1",
            workflow_commit="e" * 40,
        )
        expected = hashlib.sha256(
            __import__("json").dumps(
                receipt, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
            ).encode("utf-8")
        ).hexdigest()
        self.assertEqual(tag, f"temp-anf-capability-{expected[:24]}")
        self.assertEqual(manifest["receipt_sha256"], expected)
        self.assertIn("not a claim about arbitrary external sources", notes)

    def test_rejects_failed_heldout_verification(self):
        receipt = _receipt()
        receipt["verification"]["heldout_passed"] = False
        with self.assertRaisesRegex(ValueError, "held-out source checks"):
            validate_receipt(
                receipt,
                repository="Kier73/Intelligent-Emulation",
                expected_temp_commit="d5f97cfd093be33d2b3985b32045e01559f3c4fb",
            )

    def test_rejects_unpinned_producer_commit(self):
        receipt = _receipt()
        receipt["source"]["commit"] = "f" * 40
        with self.assertRaisesRegex(ValueError, "pinned revision"):
            validate_receipt(
                receipt,
                repository="Kier73/Intelligent-Emulation",
                expected_temp_commit="d5f97cfd093be33d2b3985b32045e01559f3c4fb",
            )

    def test_rejects_missing_revision_precondition(self):
        receipt = _receipt()
        receipt["execution"]["if_match_on_every_range"] = False
        with self.assertRaisesRegex(ValueError, "revision precondition"):
            validate_receipt(
                receipt,
                repository="Kier73/Intelligent-Emulation",
                expected_temp_commit="d5f97cfd093be33d2b3985b32045e01559f3c4fb",
            )


if __name__ == "__main__":
    unittest.main()
