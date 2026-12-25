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


def _envelope_tbool2_12bit() -> dict:
    """Build a valid 12-bit TBOOL2 (2-byte rows, 4,096 states) ANF evidence envelope."""
    import hashlib
    dim = 12
    row_bytes = 2
    header_bytes = 12
    object_size = header_bytes + (1 << dim) * row_bytes
    locator = "https://example.invalid/fixtures/nonlinear-12bit.tbool2"
    revision = '"etag-tbool2-12bit"'
    media_type = "application/octet-stream"
    strength = "strong"
    header_bytes_raw = b"TBOOL2\x00\x00" + dim.to_bytes(2, "little") + row_bytes.to_bytes(2, "little")
    header_sha = hashlib.sha256(header_bytes_raw).hexdigest()

    def _ref(start: int, end: int, sha: str) -> tuple[str, str, str]:
        scope = f"bytes:{start}-{end}/{object_size}"
        content = digest({
            "schema": "tempsynth.source-content.v1",
            "sha256": sha,
            "byte_length": end - start + 1,
            "media_type": media_type,
            "scope": scope,
        })
        addr = digest({
            "schema": "tempsynth.source-address.v1",
            "locator": locator,
            "revision": revision,
            "media_type": media_type,
            "revision_strength": strength,
        })
        ref = digest({
            "schema": "tempsynth.source-ref.v3",
            "address_fingerprint": addr,
            "content_fingerprint": content,
        })
        return addr, content, ref

    addr_fp, header_cfp, header_rfp = _ref(0, header_bytes - 1, header_sha)

    def _fn(s: tuple[int, ...]) -> tuple[int, ...]:
        fb = s[11] ^ (s[0] & s[3]) ^ (s[5] & s[9])
        return (fb,) + s[:11]

    expressions = [
        {
            "op": "xor",
            "left": {"op": "var", "index": 11},
            "right": {
                "op": "xor",
                "left": {"op": "and", "left": {"op": "var", "index": 0}, "right": {"op": "var", "index": 3}},
                "right": {"op": "and", "left": {"op": "var", "index": 5}, "right": {"op": "var", "index": 9}},
            },
        },
        *[{"op": "var", "index": i} for i in range(11)],
    ]
    lib_fp = digest({"schema": "tempsynth.anf-basis.v1", "dimension": dim, "max_degree": 2, "basis_size": 79})
    model_body = {
        "schema": "tempsynth.boolean-transition-model.v1",
        "dimension": dim,
        "expressions": expressions,
        "node_counts": [9] + [1] * 11,
        "library_fingerprint": lib_fp,
        "library_truncated": False,
        "epistemic_scope": "unique_within_gf2_anf_degree_le_2",
    }
    model = {**model_body, "model_fingerprint": digest(model_body)}

    def _make_receipt(state: tuple[int, ...], heldout: bool = False) -> dict:
        out = _fn(state)
        mask = sum((b << i) for i, b in enumerate(out))
        raw = mask.to_bytes(row_bytes, "little")
        idx = 0
        for b in state:
            idx = (idx << 1) | b
        start = header_bytes + idx * row_bytes
        end = start + row_bytes - 1
        sha = hashlib.sha256(raw).hexdigest()
        _, cfp, rfp = _ref(start, end, sha)
        rec = {
            "state": list(state),
            "output": list(out),
            "source_address_fingerprint": addr_fp,
            "source_revision": revision,
            "revision_strength": strength,
            "range": {
                "start": start, "end": end, "total_length": object_size,
                "sha256": sha, "source_ref_fingerprint": rfp, "content_fingerprint": cfp,
            },
        }
        if heldout:
            rec["predicted_output"] = list(out)
            rec["matches_model"] = True
        return rec

    from itertools import combinations
    train_states = []
    for deg in range(3):
        for subset in combinations(range(dim), deg):
            vec = [0] * dim
            for pos in subset:
                vec[pos] = 1
            train_states.append(tuple(vec))
    held_states = [tuple(1 for _ in range(dim)), tuple(1 if i in (0, 3, 5, 9, 11) else 0 for i in range(dim))]
    training = [_make_receipt(s) for s in train_states]
    heldout = [_make_receipt(s, heldout=True) for s in held_states]
    body = {
        "schema": "tempsynth.boolean-anf-source-ground.v2",
        "source": {
            "locator": locator, "revision": revision, "revision_strength": strength,
            "media_type": media_type, "object_size": object_size,
            "address_fingerprint": addr_fp,
            "header_range": {
                "start": 0, "end": header_bytes - 1, "total_length": object_size,
                "scope": f"bytes:0-{header_bytes - 1}/{object_size}",
                "sha256": header_sha, "source_ref_fingerprint": header_rfp,
                "content_fingerprint": header_cfp,
            },
        },
        "wire_format": {
            "name": "TBOOL2", "dimension": dim, "header_bytes": header_bytes,
            "row_count": 1 << dim, "row_bytes": row_bytes,
            "state_order": "lexicographic_binary",
            "output_bit_order": "least_significant_bit_first",
        },
        "search": {
            "strategy": "counterexample_guided_gf2_anf_ladder.v1",
            "library_fingerprint": lib_fp,
            "max_degree": 2,
            "basis_size": 79,
            "training_observations": len(training),
        },
        "model": model,
        "training_receipts": training,
        "heldout_receipts": heldout,
        "verification": {
            "heldout_count": len(heldout),
            "heldout_passed": True,
            "all_domain_states_observed": False,
        },
        "retention": {"raw_source_bytes_retained": 0},
    }
    return {**body, "envelope_fingerprint": digest(body)}


def test_tbool2_12bit_anf_evidence_compiles_and_executes_safely():
    env = _envelope_tbool2_12bit()
    verified = validate_boolean_evidence(env)
    assert verified["dimension"] == 12
    assert verified["domain_size"] == 4096
    genome = boolean_evidence_to_genome(env)
    system = compile_genome(genome)
    for sample in (
        (0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0),
        (1, 0, 0, 1, 0, 1, 0, 0, 0, 1, 0, 1),
        (1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1),
        (1, 0, 1, 1, 0, 0, 1, 0, 1, 0, 0, 1),
    ):
        result = execute_step(
            system, EmulatedState.initial(system), "evaluate",
            {f"x{i}": sample[i] for i in range(12)},
        )
        assert result.receipt.committed
        fb = sample[11] ^ (sample[0] & sample[3]) ^ (sample[5] & sample[9])
        assert tuple(result.state.data["outputs"]) == (fb,) + sample[:11]


def test_tbool2_v2_rejects_empty_heldout_and_tampered_range():
    env = _envelope_tbool2_12bit()
    env["heldout_receipts"] = []
    env["verification"]["heldout_count"] = 0
    env["envelope_fingerprint"] = digest({k: v for k, v in env.items() if k != "envelope_fingerprint"})
    with pytest.raises(EmulationFault, match="held-out challenge receipt is required"):
        validate_boolean_evidence(env)

    env2 = _envelope_tbool2_12bit()
    env2["heldout_receipts"][0]["range"]["start"] += 2
    env2["envelope_fingerprint"] = digest({k: v for k, v in env2.items() if k != "envelope_fingerprint"})
    with pytest.raises(EmulationFault, match="does not match its input state"):
        validate_boolean_evidence(env2)


def test_tbool2_v2_rejects_underdetermined_rank_deficient_and_degree_exceeding_forgeries():
    # 1. Underdetermined forgery (only 2 training receipts for basis_size=79)
    env_under = _envelope_tbool2_12bit()
    env_under["training_receipts"] = env_under["training_receipts"][:2]
    env_under["search"]["training_observations"] = 2
    env_under["envelope_fingerprint"] = digest({k: v for k, v in env_under.items() if k != "envelope_fingerprint"})
    with pytest.raises(EmulationFault, match="required ANF basis size"):
        validate_boolean_evidence(env_under)

    # 2. Rank-deficient forgery: 79 distinct states all having x_11 == 0 (never spans x_11)
    env_rank = _envelope_tbool2_12bit()
    import hashlib
    from itertools import combinations
    dim = 12
    row_bytes = 2
    header_bytes = 12
    object_size = header_bytes + (1 << dim) * row_bytes
    src = env_rank["source"]
    def _fn(s):
        return (s[11] ^ (s[0] & s[3]) ^ (s[5] & s[9]),) + s[:11]
    rank_def_states = []
    for deg in range(4):
        for subset in combinations(range(11), deg):
            vec = [0] * dim
            for pos in subset:
                vec[pos] = 1
            rank_def_states.append(tuple(vec))
            if len(rank_def_states) == 79:
                break
        if len(rank_def_states) == 79:
            break
    bad_training = []
    for st in rank_def_states:
        out = _fn(st)
        raw = sum(b << i for i, b in enumerate(out)).to_bytes(row_bytes, "little")
        idx = 0
        for b in st:
            idx = (idx << 1) | b
        start = header_bytes + idx * row_bytes
        end = start + row_bytes - 1
        sha = hashlib.sha256(raw).hexdigest()
        cfp = digest({
            "schema": "tempsynth.source-content.v1", "sha256": sha,
            "byte_length": row_bytes, "media_type": src["media_type"],
            "scope": f"bytes:{start}-{end}/{object_size}",
        })
        rfp = digest({
            "schema": "tempsynth.source-ref.v3",
            "address_fingerprint": src["address_fingerprint"],
            "content_fingerprint": cfp,
        })
        bad_training.append({
            "state": list(st), "output": list(out),
            "source_address_fingerprint": src["address_fingerprint"],
            "source_revision": src["revision"], "revision_strength": src["revision_strength"],
            "range": {
                "start": start, "end": end, "total_length": object_size,
                "sha256": sha, "source_ref_fingerprint": rfp, "content_fingerprint": cfp,
            },
        })
    env_rank["training_receipts"] = bad_training
    env_rank["search"]["training_observations"] = len(bad_training)
    env_rank["envelope_fingerprint"] = digest({k: v for k, v in env_rank.items() if k != "envelope_fingerprint"})
    with pytest.raises(EmulationFault, match="rank-deficient"):
        validate_boolean_evidence(env_rank)

    # 3. Smuggled degree-3 AST under claimed max_degree=2
    env_deg = _envelope_tbool2_12bit()
    env_deg["model"]["expressions"][0] = {
        "op": "and",
        "left": {"op": "and", "left": {"op": "var", "index": 0}, "right": {"op": "var", "index": 1}},
        "right": {"op": "var", "index": 2},
    }
    env_deg["model"]["model_fingerprint"] = digest({k: v for k, v in env_deg["model"].items() if k != "model_fingerprint"})
    env_deg["envelope_fingerprint"] = digest({k: v for k, v in env_deg.items() if k != "envelope_fingerprint"})
    with pytest.raises(EmulationFault, match="algebraic degree exceeds"):
        validate_boolean_evidence(env_deg)


def test_tbool2_v2_accepts_exhaustive_full_degree_envelope_with_empty_heldout():
    import hashlib
    dim, row_bytes, header_bytes = 1, 1, 12
    object_size = header_bytes + 2 * row_bytes
    locator = "https://example.invalid/fixtures/inv1.tbool2"
    revision = '"etag-tbool2-inv1"'
    media_type = "application/octet-stream"
    strength = "strong"
    hdr_sha = hashlib.sha256(b"TBOOL2\x00\x00\x01\x00\x01\x00").hexdigest()
    addr_fp = digest({
        "schema": "tempsynth.source-address.v1",
        "locator": locator, "revision": revision,
        "media_type": media_type, "revision_strength": strength,
    })

    def _mk_range(start: int, end: int, sha: str) -> dict:
        scope = f"bytes:{start}-{end}/{object_size}"
        cfp = digest({
            "schema": "tempsynth.source-content.v1", "sha256": sha,
            "byte_length": end - start + 1, "media_type": media_type, "scope": scope,
        })
        rfp = digest({
            "schema": "tempsynth.source-ref.v3",
            "address_fingerprint": addr_fp, "content_fingerprint": cfp,
        })
        return {
            "start": start, "end": end, "total_length": object_size,
            "sha256": sha, "source_ref_fingerprint": rfp, "content_fingerprint": cfp,
        }

    lib_fp = digest({"schema": "tempsynth.anf-basis.v1", "dimension": 1, "max_degree": 1, "basis_size": 2})
    expressions = [{"op": "xor", "left": {"op": "const", "value": 1}, "right": {"op": "var", "index": 0}}]
    model_body = {
        "schema": "tempsynth.boolean-transition-model.v1",
        "dimension": 1, "expressions": expressions, "node_counts": [3],
        "library_fingerprint": lib_fp, "library_truncated": False,
        "epistemic_scope": "unique_within_gf2_anf_degree_le_1",
    }
    training = []
    for x in (0, 1):
        out = 1 - x
        sha = hashlib.sha256(bytes([out])).hexdigest()
        training.append({
            "state": [x], "output": [out],
            "source_address_fingerprint": addr_fp,
            "source_revision": revision, "revision_strength": strength,
            "range": _mk_range(header_bytes + x, header_bytes + x, sha),
        })
    hdr_range = {**_mk_range(0, header_bytes - 1, hdr_sha), "scope": f"bytes:0-{header_bytes - 1}/{object_size}"}
    body = {
        "schema": "tempsynth.boolean-anf-source-ground.v2",
        "source": {
            "locator": locator, "revision": revision, "revision_strength": strength,
            "media_type": media_type, "object_size": object_size,
            "address_fingerprint": addr_fp, "header_range": hdr_range,
        },
        "wire_format": {
            "name": "TBOOL2", "dimension": 1, "header_bytes": header_bytes,
            "row_count": 2, "row_bytes": 1,
            "state_order": "lexicographic_binary",
            "output_bit_order": "least_significant_bit_first",
        },
        "search": {
            "strategy": "counterexample_guided_gf2_anf_ladder.v1",
            "library_fingerprint": lib_fp, "max_degree": 1, "basis_size": 2,
            "training_observations": 2,
        },
        "anf_monomials": [[[], [0]]],
        "model": {**model_body, "model_fingerprint": digest(model_body)},
        "training_receipts": training,
        "heldout_receipts": [],
        "verification": {
            "heldout_count": 0, "heldout_passed": True,
            "all_domain_states_observed": True,
        },
        "retention": {"raw_source_bytes_retained": 0},
    }
    env = {**body, "envelope_fingerprint": digest(body)}
    verified = validate_boolean_evidence(env)
    assert verified["dimension"] == 1 and verified["training_count"] == 2 and verified["heldout_count"] == 0
    sys1 = compile_genome(boolean_evidence_to_genome(env))
    for x in (0, 1):
        res = execute_step(sys1, EmulatedState.initial(sys1), "evaluate", {"x0": x})
        assert res.receipt.committed and res.state.data["outputs"] == [1 - x]
