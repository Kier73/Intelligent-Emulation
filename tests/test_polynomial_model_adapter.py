import copy
import unittest

from intelligent_emulation.kernel import EmulatedState, digest, execute_step
from intelligent_emulation.polynomial_model_adapter import (
    PolynomialModelAdapterError, import_verified_polynomial_model,
)


def _seal(document):
    result = copy.deepcopy(document)
    result["model_fingerprint"] = digest({
        key: value for key, value in result.items()
        if key != "model_fingerprint"
    })
    return result


def _envelope():
    receipt = {
        "schema": "tempsynth.verification-receipt.v1",
        "claim_identity": "1" * 64,
        "verifier_id": "heldout-transition-equality-oracle",
        "verifier_version": "1",
        "challenge_set_digest": "2" * 64,
        "outcome": "supports",
        "checked_evidence": ["3" * 64],
        "independence_basis": "held-out state excluded from training and read separately",
    }
    receipt["verification_fingerprint"] = digest(receipt)
    return _seal({
        "schema": "tempsynth.verified-polynomial-model.v1",
        "model_id": "affine-fixture",
        "version": "1",
        "prime": 2,
        "state_dimension": 2,
        "max_total_degree": 1,
        "actions": [{
            "name": "step",
            "coordinates": [
                {"terms": [
                    {"exponents": [0, 0], "coefficient": 1},
                    {"exponents": [1, 0], "coefficient": 1},
                    {"exponents": [0, 1], "coefficient": 1},
                ]},
                {"terms": [
                    {"exponents": [0, 0], "coefficient": 1},
                    {"exponents": [0, 1], "coefficient": 1},
                ]},
            ],
        }],
        "source_address_fingerprint": "4" * 64,
        "source_revision_strength": "strong",
        "training_observations": [{
            "byte_start": 0, "byte_end": 8, "sha256": "5" * 64,
        }],
        "heldout_verification": {
            "adjudicated_status": "verified",
            "receipt": receipt,
        },
        "epistemic_status": "verified_within_declared_hypothesis_class",
    })


class VerifiedPolynomialModelAdapterTests(unittest.TestCase):
    def test_imports_verified_affine_model_as_data_only_genome(self):
        imported = import_verified_polynomial_model(_envelope())
        self.assertEqual(imported.genome.system_id, "affine-fixture")
        self.assertEqual(imported.training_observation_count, 1)
        self.assertEqual(imported.system.operations.keys(), {"step"})

    def test_compiled_genome_matches_affine_transition_for_all_states(self):
        imported = import_verified_polynomial_model(_envelope())
        expected = {
            (0, 0): (1, 1),
            (0, 1): (0, 0),
            (1, 0): (0, 1),
            (1, 1): (1, 0),
        }
        for state, next_state in expected.items():
            initial = EmulatedState(
                revision=0,
                data={"state": list(state), "next_state": [0, 0]},
            )
            result = execute_step(imported.system, initial, "step")
            self.assertTrue(result.receipt.committed)
            self.assertEqual(tuple(result.state.data["next_state"]), next_state)

    def test_model_fingerprint_detects_tampering(self):
        document = _envelope()
        document["actions"][0]["coordinates"][0]["terms"][0]["coefficient"] = 0
        with self.assertRaises(PolynomialModelAdapterError):
            import_verified_polynomial_model(document)

    def test_unverified_claim_is_rejected(self):
        document = _envelope()
        document["heldout_verification"]["adjudicated_status"] = "observed"
        document = _seal(document)
        with self.assertRaises(PolynomialModelAdapterError):
            import_verified_polynomial_model(document)

    def test_verification_receipt_fingerprint_is_checked(self):
        document = _envelope()
        document["heldout_verification"]["receipt"]["outcome"] = "inconclusive"
        document = _seal(document)
        with self.assertRaises(PolynomialModelAdapterError):
            import_verified_polynomial_model(document)

    def test_only_gf2_affine_models_are_admitted(self):
        document = _envelope()
        document["prime"] = 3
        document = _seal(document)
        with self.assertRaises(PolynomialModelAdapterError):
            import_verified_polynomial_model(document)

    def test_higher_degree_terms_are_rejected(self):
        document = _envelope()
        document["actions"][0]["coordinates"][0]["terms"].append({
            "exponents": [1, 1], "coefficient": 1,
        })
        document = _seal(document)
        with self.assertRaises(PolynomialModelAdapterError):
            import_verified_polynomial_model(document)

    def test_invalid_coefficients_are_rejected(self):
        document = _envelope()
        document["actions"][0]["coordinates"][0]["terms"][0]["coefficient"] = 2
        document = _seal(document)
        with self.assertRaises(PolynomialModelAdapterError):
            import_verified_polynomial_model(document)

    def test_duplicate_monomials_are_rejected(self):
        document = _envelope()
        document["actions"][0]["coordinates"][0]["terms"].append({
            "exponents": [1, 0], "coefficient": 1,
        })
        document = _seal(document)
        with self.assertRaises(PolynomialModelAdapterError):
            import_verified_polynomial_model(document)

    def test_source_identity_and_training_evidence_are_required(self):
        document = _envelope()
        document["source_address_fingerprint"] = "bad"
        document = _seal(document)
        with self.assertRaises(PolynomialModelAdapterError):
            import_verified_polynomial_model(document)


if __name__ == "__main__":
    unittest.main()
