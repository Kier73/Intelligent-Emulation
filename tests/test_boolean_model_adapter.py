from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
from itertools import product

import pytest

from intelligent_emulation.boolean_model_adapter import (
    boolean_evidence_to_genome, validate_boolean_evidence,
)
from intelligent_emulation.genome import EmulationGenome, compile_genome
from intelligent_emulation.kernel import EmulatedState, EmulationFault, digest, execute_step


def _ref_fingerprints(locator, revision, strength, media, size, start, end, sha):
    scope = f"bytes:{start}-{end}/{size}"
    content = digest({
        "schema": "tempsynth.source-content.v1", "sha256": sha,
        "byte_length": end - start + 1, "media_type": media, "scope": scope,
    })
    address = digest({
        "schema": "tempsynth.source-address.v1", "locator": locator,
        "revision": revision, "media_type": media, "revision_strength": strength,
    })
    ref = digest({
        "schema": "tempsynth.source-ref.v3",
        "address_fingerprint": address, "content_fingerprint": content,
    })
    return address, ref, content, scope


def _envelope():
    dimension = 2
    locator, revision, strength, media = (
        "fixture://nonlinear-transition", "rev-17", "strong", "application/x-tbool1"
    )
    size = 8 + (1 << dimension)
    header_sha = sha256(b"TBOOL1\0\x02").hexdigest()
    address, header_ref, header_content, header_scope = _ref_fingerprints(
        locator, revision, strength, media, size, 0, 7, header_sha,
    )
    expressions = [
        {"op": "and", "left": {"op": "var", "index": 0},
         "right": {"op": "var", "index": 1}},
        {"op": "xor", "left": {"op": "not", "arg": {"op": "var", "index": 0}},
         "right": {"op": "var", "index": 1}},
    ]
    model_body = {
        "schema": "tempsynth.boolean-transition-model.v1",
        "dimension": dimension, "expressions": expressions,
        "node_counts": [3, 5], "library_fingerprint": "b" * 64,
        "library_truncated": False,
        "epistemic_scope": "unique_within_bounded_boolean_grammar",
    }
    model = {**model_body, "model_fingerprint": digest(model_body)}
    training, heldout = [], []
    states = list(product((0, 1), repeat=dimension))
    for i, state in enumerate(states):
        output = (
            state[0] & state[1],
            (1 - state[0]) ^ state[1],
        )
        start = 8 + i
        mask = output[0] | (output[1] << 1)
        row_sha = sha256(bytes([mask])).hexdigest()
        row_address, row_ref, row_content, _ = _ref_fingerprints(
            locator, revision, strength, media, size, start, start, row_sha,
        )
        receipt = {
            "state": list(state), "output": list(output),
            "source_address_fingerprint": row_address,
            "source_revision": revision, "revision_strength": strength,
            "range": {
                "start": start, "end": start, "total_length": size,
                "sha256": row_sha, "source_ref_fingerprint": row_ref,
                "content_fingerprint": row_content,
            },
        }
        if i < 2:
            training.append(receipt)
        else:
            receipt["predicted_output"] = list(output)
            receipt["matches_model"] = True
            heldout.append(receipt)
    body = {
        "schema": "tempsynth.boolean-source-ground.v1",
        "source": {
            "locator": locator, "revision": revision,
            "revision_strength": strength, "media_type": media,
            "object_size": size, "address_fingerprint": address,
            "header_range": {
                "start": 0, "end": 7, "total_length": size,
                "scope": header_scope, "sha256": header_sha,
                "source_ref_fingerprint": header_ref,
                "content_fingerprint": header_content,
            },
        },
        "wire_format": {
            "name": "TBOOL1", "dimension": dimension,
            "header_bytes": 8, "row_count": 4, "row_bytes": 1,
            "state_order": "lexicographic_binary",
            "output_bit_order": "least_significant_bit_first",
        },
        "search": {
            "library_fingerprint": "b" * 64, "expression_count": 17,
            "max_nodes": 5, "operators": ["not", "and", "or", "xor"],
            "truncated": False, "training_observations": len(training),
            "candidate_counts": [1, 1],
        },
        "model": model, "training_receipts": training,
        "heldout_receipts": heldout,
        "verification": {
            "heldout_count": len(heldout), "heldout_passed": True,
            "all_domain_states_observed": True,
        },
        "retention": {"raw_source_bytes_retained": 0,
                      "retained_items": ["revision", "range digests", "model"]},
        "limitations": ["finite-domain validation only"],
    }
    return {**body, "envelope_fingerprint": digest(body)}


def test_verified_temp_envelope_compiles_and_executes_as_genome():
    envelope = _envelope()
    evidence = validate_boolean_evidence(envelope)
    assert evidence["domain_size"] == 4
    genome = boolean_evidence_to_genome(envelope)
    assert isinstance(EmulationGenome.from_dict(genome.to_dict()), EmulationGenome)
    system = compile_genome(genome)
    for x0, x1 in product((0, 1), repeat=2):
        result = execute_step(
            system, EmulatedState.initial(system), "evaluate",
            {"x0": x0, "x1": x1},
        )
        assert result.receipt.committed
        assert list(result.state.data["outputs"]) == [
            x0 & x1, (1 - x0) ^ x1,
        ]


def test_import_rejects_envelope_digest_tampering():
    envelope = _envelope()
    envelope["source"]["revision"] = "rev-forged"
    with pytest.raises(EmulationFault, match="envelope fingerprint"):
        validate_boolean_evidence(envelope)


def test_import_rejects_model_digest_tampering_even_with_outer_digest_repaired():
    envelope = _envelope()
    envelope["model"]["expressions"][0]["op"] = "exec"
    body = {key: value for key, value in envelope.items()
            if key != "envelope_fingerprint"}
    envelope["envelope_fingerprint"] = digest(body)
    with pytest.raises(EmulationFault, match="model fingerprint"):
        validate_boolean_evidence(envelope)


def test_import_rejects_unsupported_ast_even_when_model_digest_is_recomputed():
    envelope = _envelope()
    envelope["model"]["expressions"][0]["op"] = "exec"
    model_body = {key: value for key, value in envelope["model"].items()
                  if key != "model_fingerprint"}
    envelope["model"]["model_fingerprint"] = digest(model_body)
    body = {key: value for key, value in envelope.items()
            if key != "envelope_fingerprint"}
    envelope["envelope_fingerprint"] = digest(body)
    with pytest.raises(EmulationFault, match="unsupported Boolean AST"):
        validate_boolean_evidence(envelope)


def test_import_rejects_missing_finite_domain_state():
    envelope = _envelope()
    envelope["heldout_receipts"].pop()
    envelope["verification"]["heldout_count"] = len(envelope["heldout_receipts"])
    body = {key: value for key, value in envelope.items()
            if key != "envelope_fingerprint"}
    envelope["envelope_fingerprint"] = digest(body)
    with pytest.raises(EmulationFault, match="complete finite domain"):
        validate_boolean_evidence(envelope)


def test_import_rejects_source_row_digest_substitution():
    envelope = _envelope()
    envelope["training_receipts"][0]["range"]["sha256"] = "c" * 64
    body = {key: value for key, value in envelope.items()
            if key != "envelope_fingerprint"}
    envelope["envelope_fingerprint"] = digest(body)
    with pytest.raises(EmulationFault, match="source-reference fingerprint"):
        validate_boolean_evidence(envelope)


def test_boolean_genome_primitives_reject_non_bits():
    genome = boolean_evidence_to_genome(_envelope())
    system = compile_genome(genome)
    with pytest.raises(EmulationFault, match="Boolean operands"):
        execute_step(
            system, EmulatedState.initial(system), "evaluate",
            {"x0": 2, "x1": 0},
        )
