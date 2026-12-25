"""Verified TEMP Boolean evidence import and safe Genome compilation.

The importer accepts only the versioned, digest-bound TBOOL1 evidence envelope.
It rechecks source/range identities, finite-domain coverage, model identity,
and every observed transition before compiling the declarative AST into the
Intelligent Emulation allow-listed primitive interpreter.
"""
from __future__ import annotations

import math
import re
from collections.abc import Mapping
from itertools import combinations, product
from typing import Any

from .genome import EmulationGenome
from .kernel import EmulationFault, digest

SCHEMA = "tempsynth.boolean-source-ground.v1"
SCHEMA_V2 = "tempsynth.boolean-anf-source-ground.v2"
MODEL_SCHEMA = "tempsynth.boolean-transition-model.v1"
MAX_ANF_BASIS_SIZE = 4096


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise EmulationFault(message)


def _bit_vector(value: Any, dimension: int, label: str) -> tuple[int, ...]:
    _require(isinstance(value, (list, tuple)) and len(value) == dimension,
             f"{label} must contain exactly {dimension} bits")
    _require(all(type(bit) is int and bit in (0, 1) for bit in value),
             f"{label} must contain only integer bits")
    return tuple(value)


def _source_ref_fingerprints(
    *, locator: str, revision: str, revision_strength: str,
    media_type: str, source_size: int, start: int, end: int, sha256: str,
) -> tuple[str, str]:
    byte_length = end - start + 1
    scope = f"bytes:{start}-{end}/{source_size}"
    content = digest({
        "schema": "tempsynth.source-content.v1",
        "sha256": sha256,
        "byte_length": byte_length,
        "media_type": media_type,
        "scope": scope,
    })
    address = digest({
        "schema": "tempsynth.source-address.v1",
        "locator": locator,
        "revision": revision,
        "media_type": media_type,
        "revision_strength": revision_strength,
    })
    reference = digest({
        "schema": "tempsynth.source-ref.v3",
        "address_fingerprint": address,
        "content_fingerprint": content,
    })
    return address, reference


def _evaluate(ast: Mapping[str, Any], state: tuple[int, ...], depth: int = 32) -> int:
    _require(isinstance(ast, Mapping) and isinstance(ast.get("op"), str),
             "model expression must be a data-only AST")
    _require(depth >= 0, "model expression exceeds maximum depth")
    op = ast["op"]
    if op == "var":
        _require(set(ast) == {"op", "index"}, "variable AST fields are invalid")
        index = ast["index"]
        _require(type(index) is int and 0 <= index < len(state),
                 "variable AST index is out of range")
        return state[index]
    if op == "const":
        _require(set(ast) == {"op", "value"}, "constant AST fields are invalid")
        _require(type(ast["value"]) is int and ast["value"] in (0, 1),
                 "constant AST value is not a bit")
        return ast["value"]
    if op == "not":
        _require(set(ast) == {"op", "arg"}, "NOT AST fields are invalid")
        return 1 - _evaluate(ast["arg"], state, depth - 1)
    if op in ("and", "or", "xor"):
        _require(set(ast) == {"op", "left", "right"},
                 "binary AST fields are invalid")
        left = _evaluate(ast["left"], state, depth - 1)
        right = _evaluate(ast["right"], state, depth - 1)
        if op == "and":
            return left & right
        if op == "or":
            return left | right
        return left ^ right
    raise EmulationFault(f"unsupported Boolean AST operator: {op!r}")


def _ast_degree_upper_bound(ast: Mapping[str, Any], depth: int = 64) -> int:
    """Compute a sound structural upper bound on the GF(2) algebraic degree of a Boolean AST."""
    _require(isinstance(ast, Mapping) and isinstance(ast.get("op"), str),
             "model expression must be a data-only AST")
    _require(depth >= 0, "model expression exceeds maximum depth")
    op = ast["op"]
    if op == "const":
        return 0
    if op == "var":
        return 1
    if op == "not":
        return _ast_degree_upper_bound(ast["arg"], depth - 1)
    if op == "xor":
        return max(
            _ast_degree_upper_bound(ast["left"], depth - 1),
            _ast_degree_upper_bound(ast["right"], depth - 1),
        )
    if op in ("and", "or"):
        return (
            _ast_degree_upper_bound(ast["left"], depth - 1)
            + _ast_degree_upper_bound(ast["right"], depth - 1)
        )
    raise EmulationFault(f"unsupported Boolean AST operator: {op!r}")


def _verify_gf2_anf_full_rank(
    dimension: int,
    max_degree: int,
    training_states: list[tuple[int, ...]],
    basis_size: int,
) -> None:
    """Independently verify that training states span the full degree-<=max_degree GF(2) monomial basis."""
    basis: list[tuple[int, ...]] = []
    for deg in range(max_degree + 1):
        basis.extend(combinations(range(dimension), deg))
    _require(len(basis) == basis_size, "ANF basis size mismatch")
    pivots: dict[int, int] = {}
    for st in training_states:
        if len(pivots) == basis_size:
            break
        row = 0
        for idx, subset in enumerate(basis):
            if all(st[pos] == 1 for pos in subset):
                row |= 1 << idx
        while row:
            pivot = row.bit_length() - 1
            entry = pivots.get(pivot)
            if entry is None:
                pivots[pivot] = row
                break
            row ^= entry
    _require(len(pivots) == basis_size,
             "training receipts are rank-deficient for claimed ANF degree")


def validate_boolean_evidence(envelope: Mapping[str, Any]) -> dict[str, Any]:
    """Validate a complete TEMP source-ground envelope (TBOOL1 v1 or TBOOL2 v2) without trusting its claims."""
    _require(isinstance(envelope, Mapping), "evidence envelope must be a mapping")
    schema = envelope.get("schema")
    if schema == SCHEMA_V2:
        return _validate_boolean_anf_v2(envelope)
    _require(schema == SCHEMA, "unsupported TEMP evidence schema")
    _require("envelope_fingerprint" in envelope, "evidence fingerprint is missing")
    body = {key: value for key, value in envelope.items()
            if key != "envelope_fingerprint"}
    _require(digest(body) == envelope["envelope_fingerprint"],
             "evidence envelope fingerprint mismatch")

    source = envelope.get("source")
    wire = envelope.get("wire_format")
    search = envelope.get("search")
    model = envelope.get("model")
    _require(all(isinstance(item, Mapping) for item in (source, wire, search, model)),
             "evidence envelope is missing source, wire, search, or model metadata")
    dimension = wire.get("dimension")
    _require(type(dimension) is int and 1 <= dimension <= 8,
             "wire dimension must be in [1, 8]")
    object_size = 8 + (1 << dimension)
    _require(wire.get("name") == "TBOOL1" and wire.get("header_bytes") == 8
             and wire.get("row_count") == (1 << dimension)
             and wire.get("row_bytes") == 1
             and wire.get("state_order") == "lexicographic_binary"
             and wire.get("output_bit_order") == "least_significant_bit_first",
             "unsupported TBOOL1 wire contract")
    _require(source.get("object_size") == object_size,
             "source object size does not match TBOOL1 dimension")
    locator, revision = source.get("locator"), source.get("revision")
    strength, media_type = (source.get("revision_strength"),
                            source.get("media_type"))
    _require(all(isinstance(value, str) and value for value in
                 (locator, revision, strength, media_type)),
             "source identity fields must be non-empty strings")
    _require(strength in ("strong", "weak", "unknown"),
             "source revision strength is invalid")

    header = source.get("header_range")
    _require(isinstance(header, Mapping), "source header range receipt is missing")
    _require(header.get("start") == 0 and header.get("end") == 7
             and header.get("total_length") == object_size
             and header.get("scope") == f"bytes:0-7/{object_size}",
             "source header range coordinates are invalid")
    header_sha = header.get("sha256")
    _require(isinstance(header_sha, str)
             and re.fullmatch(r"[0-9a-f]{64}", header_sha) is not None,
             "source header SHA-256 is invalid")
    address_fp, header_ref_fp = _source_ref_fingerprints(
        locator=locator, revision=revision, revision_strength=strength,
        media_type=media_type, source_size=object_size,
        start=0, end=7, sha256=header_sha,
    )
    _require(source.get("address_fingerprint") == address_fp,
             "source address fingerprint mismatch")
    _require(header.get("source_ref_fingerprint") == header_ref_fp,
             "header source-reference fingerprint mismatch")
    _require(header.get("content_fingerprint") == digest({
        "schema": "tempsynth.source-content.v1", "sha256": header_sha,
        "byte_length": 8, "media_type": media_type,
        "scope": f"bytes:0-7/{object_size}",
    }), "header content fingerprint mismatch")

    _require(model.get("schema") == MODEL_SCHEMA
             and model.get("dimension") == dimension,
             "Boolean model schema or dimension mismatch")
    model_body = {key: value for key, value in model.items()
                  if key != "model_fingerprint"}
    _require(model.get("model_fingerprint") == digest(model_body),
             "Boolean model fingerprint mismatch")
    _require(model.get("library_fingerprint") == search.get("library_fingerprint"),
             "model and search grammar fingerprints disagree")
    expressions = model.get("expressions")
    _require(isinstance(expressions, list) and len(expressions) == dimension,
             "model must define one expression per output bit")
    # Validate AST shape before accepting the model, independent of any samples.
    for expression in expressions:
        _evaluate(expression, tuple(0 for _ in range(dimension)))

    training = envelope.get("training_receipts")
    heldout = envelope.get("heldout_receipts")
    _require(isinstance(training, list) and isinstance(heldout, list),
             "training and held-out receipts must be lists")
    _require(bool(training), "at least one training receipt is required")
    _require(search.get("training_observations") == len(training),
             "training observation count mismatch")
    _require(search.get("candidate_counts") == [1] * dimension,
             "model was not unique within the recorded candidate library")
    _require(envelope.get("retention", {}).get("raw_source_bytes_retained") == 0,
             "source retention claim is not compatible with this importer")

    receipts = []
    seen = set()
    for collection_name, collection in (("training", training), ("heldout", heldout)):
        for receipt in collection:
            _require(isinstance(receipt, Mapping),
                     f"{collection_name} receipt must be a mapping")
            state = _bit_vector(receipt.get("state"), dimension, "receipt state")
            output = _bit_vector(receipt.get("output"), dimension, "receipt output")
            _require(state not in seen, "duplicate source state receipt")
            seen.add(state)
            _require(receipt.get("source_revision") == revision
                     and receipt.get("revision_strength") == strength
                     and receipt.get("source_address_fingerprint") == address_fp,
                     "receipt is not bound to the declared source revision")
            region = receipt.get("range")
            _require(isinstance(region, Mapping), "receipt range evidence is missing")
            start = 8 + int("".join(str(bit) for bit in state), 2)
            _require(region.get("start") == start and region.get("end") == start
                     and region.get("total_length") == object_size,
                     "receipt row range does not match its input state")
            row_sha = region.get("sha256")
            _require(isinstance(row_sha, str)
                     and re.fullmatch(r"[0-9a-f]{64}", row_sha) is not None,
                     "receipt row SHA-256 is invalid")
            expected_address, expected_ref = _source_ref_fingerprints(
                locator=locator, revision=revision, revision_strength=strength,
                media_type=media_type, source_size=object_size,
                start=start, end=start, sha256=row_sha,
            )
            _require(expected_address == address_fp
                     and region.get("source_ref_fingerprint") == expected_ref,
                     "receipt source-reference fingerprint mismatch")
            _require(region.get("content_fingerprint") == digest({
                "schema": "tempsynth.source-content.v1", "sha256": row_sha,
                "byte_length": 1, "media_type": media_type,
                "scope": f"bytes:{start}-{start}/{object_size}",
            }), "receipt content fingerprint mismatch")
            predicted = tuple(_evaluate(item, state) for item in expressions)
            _require(predicted == output,
                     f"model disagrees with source observation at {state}")
            if collection_name == "heldout":
                _require(receipt.get("matches_model") is True
                         and receipt.get("predicted_output") == list(predicted),
                         "held-out prediction receipt is invalid")
            receipts.append((state, output))

    expected_states = set(product((0, 1), repeat=dimension))
    _require(seen == expected_states, "evidence does not cover the complete finite domain")
    verification = envelope.get("verification")
    _require(isinstance(verification, Mapping)
             and verification.get("heldout_count") == len(heldout)
             and verification.get("heldout_passed") is True
             and verification.get("all_domain_states_observed") is True,
             "finite-domain verification claim is incomplete")
    _require(len(training) + len(heldout) == (1 << dimension),
             "training and held-out receipt counts do not cover the finite domain")
    return {
        "dimension": dimension,
        "source_address_fingerprint": address_fp,
        "model_fingerprint": model["model_fingerprint"],
        "expressions": expressions,
        "training_count": len(training),
        "heldout_count": len(heldout),
        "domain_size": 1 << dimension,
    }


def _validate_boolean_anf_v2(envelope: Mapping[str, Any]) -> dict[str, Any]:
    """Validate an arbitrary-width TBOOL2 GF(2) ANF TEMP evidence envelope."""
    _require("envelope_fingerprint" in envelope, "evidence fingerprint is missing")
    body = {key: value for key, value in envelope.items()
            if key != "envelope_fingerprint"}
    _require(digest(body) == envelope["envelope_fingerprint"],
             "evidence envelope fingerprint mismatch")

    source = envelope.get("source")
    wire = envelope.get("wire_format")
    search = envelope.get("search")
    model = envelope.get("model")
    _require(all(isinstance(item, Mapping) for item in (source, wire, search, model)),
             "evidence envelope is missing source, wire, search, or model metadata")
    dimension = wire.get("dimension")
    _require(type(dimension) is int and 1 <= dimension <= 65535,
             "TBOOL2 wire dimension must be in [1, 65535]")
    row_bytes = (dimension + 7) // 8
    header_bytes = 12
    row_count = 1 << dimension
    object_size = header_bytes + row_count * row_bytes
    _require(wire.get("name") == "TBOOL2"
             and wire.get("header_bytes") == header_bytes
             and wire.get("row_count") == row_count
             and wire.get("row_bytes") == row_bytes
             and wire.get("state_order") == "lexicographic_binary"
             and wire.get("output_bit_order") == "least_significant_bit_first",
             "unsupported TBOOL2 wire contract")
    _require(source.get("object_size") == object_size,
             "source object size does not match TBOOL2 dimension")
    locator, revision = source.get("locator"), source.get("revision")
    strength, media_type = (source.get("revision_strength"),
                            source.get("media_type"))
    _require(all(isinstance(value, str) and value for value in
                 (locator, revision, strength, media_type)),
             "source identity fields must be non-empty strings")
    _require(strength in ("strong", "weak", "unknown"),
             "source revision strength is invalid")

    header = source.get("header_range")
    _require(isinstance(header, Mapping), "source header range receipt is missing")
    _require(header.get("start") == 0 and header.get("end") == header_bytes - 1
             and header.get("total_length") == object_size
             and header.get("scope") == f"bytes:0-{header_bytes - 1}/{object_size}",
             "source header range coordinates are invalid")
    header_sha = header.get("sha256")
    _require(isinstance(header_sha, str)
             and re.fullmatch(r"[0-9a-f]{64}", header_sha) is not None,
             "source header SHA-256 is invalid")
    address_fp, header_ref_fp = _source_ref_fingerprints(
        locator=locator, revision=revision, revision_strength=strength,
        media_type=media_type, source_size=object_size,
        start=0, end=header_bytes - 1, sha256=header_sha,
    )
    _require(source.get("address_fingerprint") == address_fp,
             "source address fingerprint mismatch")
    _require(header.get("source_ref_fingerprint") == header_ref_fp,
             "header source-reference fingerprint mismatch")
    _require(header.get("content_fingerprint") == digest({
        "schema": "tempsynth.source-content.v1", "sha256": header_sha,
        "byte_length": header_bytes, "media_type": media_type,
        "scope": f"bytes:0-{header_bytes - 1}/{object_size}",
    }), "header content fingerprint mismatch")

    _require(model.get("schema") == MODEL_SCHEMA
             and model.get("dimension") == dimension,
             "Boolean model schema or dimension mismatch")
    model_body = {key: value for key, value in model.items()
                  if key != "model_fingerprint"}
    _require(model.get("model_fingerprint") == digest(model_body),
             "Boolean model fingerprint mismatch")
    max_degree = search.get("max_degree")
    _require(type(max_degree) is int and 0 <= max_degree <= dimension,
             "TBOOL2 max_degree must be an integer in [0, dimension]")
    basis_size = 0
    for deg in range(max_degree + 1):
        basis_size += math.comb(dimension, deg)
        _require(basis_size <= MAX_ANF_BASIS_SIZE,
                 "TBOOL2 ANF basis size exceeds bounded verifier limit")
    _require(search.get("basis_size") == basis_size,
             "TBOOL2 basis_size disagrees with dimension and max_degree")
    expected_lib_fp = digest({
        "schema": "tempsynth.anf-basis.v1",
        "dimension": dimension,
        "max_degree": max_degree,
        "basis_size": basis_size,
    })
    _require(search.get("library_fingerprint") == expected_lib_fp
             and model.get("library_fingerprint") == expected_lib_fp,
             "model and search ANF basis fingerprints disagree with declared degree")
    expressions = model.get("expressions")
    _require(isinstance(expressions, list) and len(expressions) == dimension,
             "model must define one expression per output bit")
    for expression in expressions:
        _evaluate(expression, tuple(0 for _ in range(dimension)), depth=64)
        _require(_ast_degree_upper_bound(expression, depth=64) <= max_degree,
                 "model expression algebraic degree exceeds claimed ANF max_degree")

    anf_monomials = envelope.get("anf_monomials")
    parsed_monomials: list[tuple[tuple[int, ...], ...]] | None = None
    if anf_monomials is not None:
        _require(isinstance(anf_monomials, list) and len(anf_monomials) == dimension,
                 "anf_monomials must define one monomial list per output bit")
        parsed_monomials = []
        for out_terms in anf_monomials:
            _require(isinstance(out_terms, list), "anf_monomials entry must be a list")
            seen_terms: set[tuple[int, ...]] = set()
            clean_terms: list[tuple[int, ...]] = []
            for term in out_terms:
                _require(isinstance(term, list) and len(term) <= max_degree,
                         "ANF monomial exceeds claimed max_degree")
                _require(all(type(idx) is int and 0 <= idx < dimension for idx in term),
                         "ANF monomial variable index is out of range")
                _require(all(term[i] < term[i + 1] for i in range(len(term) - 1)),
                         "ANF monomial variable indices must be strictly increasing")
                t_tuple = tuple(term)
                _require(t_tuple not in seen_terms, "duplicate ANF monomial in output coordinate")
                seen_terms.add(t_tuple)
                clean_terms.append(t_tuple)
            parsed_monomials.append(tuple(clean_terms))

    training = envelope.get("training_receipts")
    heldout = envelope.get("heldout_receipts")
    _require(isinstance(training, list) and isinstance(heldout, list),
             "training and held-out receipts must be lists")
    _require(bool(training), "at least one training receipt is required")
    _require(len(training) >= basis_size,
             "training receipts do not meet required ANF basis size")
    _require(search.get("training_observations") == len(training),
             "training observation count mismatch")
    all_observed = (len(training) + len(heldout) == row_count)
    _require(bool(heldout) or all_observed,
             "at least one held-out challenge receipt is required")
    _require(envelope.get("retention", {}).get("raw_source_bytes_retained") == 0,
             "source retention claim is not compatible with this importer")

    seen = set()
    training_states: list[tuple[int, ...]] = []
    for collection_name, collection in (("training", training), ("heldout", heldout)):
        for receipt in collection:
            _require(isinstance(receipt, Mapping),
                     f"{collection_name} receipt must be a mapping")
            state = _bit_vector(receipt.get("state"), dimension, "receipt state")
            output = _bit_vector(receipt.get("output"), dimension, "receipt output")
            _require(state not in seen, "duplicate source state receipt")
            seen.add(state)
            if collection_name == "training":
                training_states.append(state)
            _require(receipt.get("source_revision") == revision
                     and receipt.get("revision_strength") == strength
                     and receipt.get("source_address_fingerprint") == address_fp,
                     "receipt is not bound to the declared source revision")
            region = receipt.get("range")
            _require(isinstance(region, Mapping), "receipt range evidence is missing")
            row_index = 0
            for bit in state:
                row_index = (row_index << 1) | bit
            start = header_bytes + row_index * row_bytes
            end = start + row_bytes - 1
            _require(region.get("start") == start and region.get("end") == end
                     and region.get("total_length") == object_size,
                     "receipt row range does not match its input state")
            row_sha = region.get("sha256")
            _require(isinstance(row_sha, str)
                     and re.fullmatch(r"[0-9a-f]{64}", row_sha) is not None,
                     "receipt row SHA-256 is invalid")
            expected_address, expected_ref = _source_ref_fingerprints(
                locator=locator, revision=revision, revision_strength=strength,
                media_type=media_type, source_size=object_size,
                start=start, end=end, sha256=row_sha,
            )
            _require(expected_address == address_fp
                     and region.get("source_ref_fingerprint") == expected_ref,
                     "receipt source-reference fingerprint mismatch")
            _require(region.get("content_fingerprint") == digest({
                "schema": "tempsynth.source-content.v1", "sha256": row_sha,
                "byte_length": row_bytes, "media_type": media_type,
                "scope": f"bytes:{start}-{end}/{object_size}",
            }), "receipt content fingerprint mismatch")
            predicted = tuple(_evaluate(item, state, depth=64) for item in expressions)
            _require(predicted == output,
                     f"model disagrees with source observation at {state}")
            if parsed_monomials is not None:
                anf_pred = tuple(
                    sum(1 for term in out_terms if all(state[pos] == 1 for pos in term)) & 1
                    for out_terms in parsed_monomials
                )
                _require(anf_pred == output,
                         f"anf_monomials disagrees with source observation at {state}")
            if collection_name == "heldout":
                _require(receipt.get("matches_model") is True
                         and receipt.get("predicted_output") == list(predicted),
                         "held-out prediction receipt is invalid")

    _verify_gf2_anf_full_rank(dimension, max_degree, training_states, basis_size)

    verification = envelope.get("verification")
    _require(isinstance(verification, Mapping)
             and verification.get("heldout_count") == len(heldout)
             and verification.get("heldout_passed") is True
             and verification.get("all_domain_states_observed") is all_observed,
             "TBOOL2 held-out verification claim is incomplete")
    return {
        "dimension": dimension,
        "source_address_fingerprint": address_fp,
        "model_fingerprint": model["model_fingerprint"],
        "expressions": expressions,
        "training_count": len(training),
        "heldout_count": len(heldout),
        "domain_size": row_count,
    }


def boolean_evidence_to_genome(envelope: Mapping[str, Any]) -> EmulationGenome:
    """Validate TEMP evidence and compile its model into safe Genome primitives."""
    verified = validate_boolean_evidence(envelope)
    dimension = verified["dimension"]
    expressions = verified["expressions"]
    steps: list[dict[str, Any]] = []
    scratch_count = 0

    def emit(node: Mapping[str, Any]) -> int:
        nonlocal scratch_count
        slot = scratch_count
        scratch_count += 1
        op = node["op"]
        target = ["scratch", slot]
        if op == "var":
            steps.append({"op": "set_input", "input": f"x{node['index']}",
                          "target": target})
        elif op == "const":
            steps.append({"op": "set_literal", "target": target,
                          "value": node["value"]})
        elif op == "not":
            child = emit(node["arg"])
            steps.append({"op": "bit_not", "target": target,
                          "value": ["scratch", child]})
        else:
            left = emit(node["left"])
            right = emit(node["right"])
            primitive = {"and": "bit_and", "or": "bit_or",
                         "xor": "bit_xor"}[op]
            steps.append({"op": primitive, "target": target,
                          "left": ["scratch", left],
                          "right": ["scratch", right]})
        return slot

    for output_index, expression in enumerate(expressions):
        slot = emit(expression)
        steps.append({"op": "copy", "target": ["outputs", output_index],
                      "value": ["scratch", slot]})

    return EmulationGenome(
        system_id=f"temp-boolean:{verified['model_fingerprint'][:16]}",
        version="1",
        initial_state={
            "scratch": [0] * scratch_count,
            "outputs": [0] * dimension,
        },
        operations=[{"id": "evaluate", "description":
                     "Evaluate a verified bounded TEMP Boolean transition model.",
                     "steps": steps}],
        invariants=[
            {"id": "outputs-are-bits", "kind": "all_int_range",
             "path": ["outputs"], "minimum": 0, "maximum": 1},
            {"id": "scratch-are-bits", "kind": "all_int_range",
             "path": ["scratch"], "minimum": 0, "maximum": 1},
            {"id": "output-width", "kind": "list_length",
             "path": ["outputs"], "length": dimension},
            {"id": "scratch-width", "kind": "list_length",
             "path": ["scratch"], "length": scratch_count},
        ],
    )


__all__ = ["SCHEMA", "SCHEMA_V2", "boolean_evidence_to_genome", "validate_boolean_evidence"]
