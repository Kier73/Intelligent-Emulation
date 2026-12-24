"""Import a verified TEMP polynomial model as a safe Emulation Genome.

Only the explicitly supported affine GF(2) subset is compiled. The adapter
consumes data-only coefficients and a challenge-bound verification receipt;
it never executes source-supplied code or accepts unverified model claims.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from .genome import EmulationGenome, compile_genome
from .kernel import EmulationFault, SystemDefinition, digest


SCHEMA = "tempsynth.verified-polynomial-model.v1"
VERIFICATION_SCHEMA = "tempsynth.verification-receipt.v1"


class PolynomialModelAdapterError(EmulationFault):
    """A verified polynomial model is outside the supported import contract."""


def _text(value: Any, label: str) -> str:
    if type(value) is not str or not value.strip():
        raise PolynomialModelAdapterError(f"{label} must be non-empty text")
    return value


def _integer(value: Any, label: str, minimum: int = 0) -> int:
    if type(value) is not int or value < minimum:
        raise PolynomialModelAdapterError(f"{label} must be an integer >= {minimum}")
    return value


def _sha256(value: Any, label: str) -> str:
    if type(value) is not str or len(value) != 64 or value.lower() != value:
        raise PolynomialModelAdapterError(f"{label} must be lowercase SHA-256 hex")
    try:
        int(value, 16)
    except ValueError as exc:
        raise PolynomialModelAdapterError(f"{label} must be lowercase SHA-256 hex") from exc
    return value


@dataclass(frozen=True, slots=True)
class VerifiedPolynomialModelImport:
    genome: EmulationGenome
    system: SystemDefinition
    model_fingerprint: str
    source_address_fingerprint: str
    verification_fingerprint: str
    training_observation_count: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": "intelligent-emulation.verified-polynomial-import.v1",
            "genome": self.genome.to_dict(),
            "genome_digest": self.genome.genome_digest,
            "system_contract_digest": self.system.contract_digest,
            "model_fingerprint": self.model_fingerprint,
            "source_address_fingerprint": self.source_address_fingerprint,
            "verification_fingerprint": self.verification_fingerprint,
            "training_observation_count": self.training_observation_count,
            "execution_scope": "affine-GF(2)-polynomial-to-allowlisted-XOR-genome",
        }


def import_verified_polynomial_model(
    document: Mapping[str, Any],
) -> VerifiedPolynomialModelImport:
    """Validate a TEMP model envelope and compile it into safe XOR primitives."""
    if not isinstance(document, Mapping):
        raise PolynomialModelAdapterError("model envelope must be a mapping")
    required = {
        "schema", "model_id", "version", "prime", "state_dimension",
        "max_total_degree", "actions", "source_address_fingerprint",
        "source_revision_strength", "training_observations",
        "heldout_verification", "epistemic_status", "model_fingerprint",
    }
    if set(document) != required:
        raise PolynomialModelAdapterError("model envelope has unsupported or missing fields")
    if document["schema"] != SCHEMA:
        raise PolynomialModelAdapterError("unsupported verified polynomial model schema")

    model_fingerprint = _sha256(document["model_fingerprint"], "model_fingerprint")
    unsigned = dict(document)
    del unsigned["model_fingerprint"]
    if digest(unsigned) != model_fingerprint:
        raise PolynomialModelAdapterError("model fingerprint does not match canonical envelope")
    model_id = _text(document["model_id"], "model_id")
    version = _text(document["version"], "version")
    prime = _integer(document["prime"], "prime", 2)
    dimension = _integer(document["state_dimension"], "state_dimension", 1)
    degree = _integer(document["max_total_degree"], "max_total_degree", 0)
    if prime != 2 or degree != 1:
        raise PolynomialModelAdapterError("only affine GF(2) models are currently supported")
    if dimension > 64:
        raise PolynomialModelAdapterError("state dimension exceeds adapter limit")

    source_fingerprint = _sha256(
        document["source_address_fingerprint"], "source_address_fingerprint",
    )
    revision_strength = document["source_revision_strength"]
    if revision_strength not in ("strong", "weak", "unknown"):
        raise PolynomialModelAdapterError("invalid source revision strength")
    if document["epistemic_status"] != "verified_within_declared_hypothesis_class":
        raise PolynomialModelAdapterError("model is not verified within its declared hypothesis class")

    training = document["training_observations"]
    if not isinstance(training, list) or not training:
        raise PolynomialModelAdapterError("training_observations must be a non-empty array")
    for index, item in enumerate(training):
        if not isinstance(item, Mapping) or set(item) != {"byte_start", "byte_end", "sha256"}:
            raise PolynomialModelAdapterError(f"training observation {index} has an invalid shape")
        start = _integer(item["byte_start"], f"training[{index}].byte_start")
        end = _integer(item["byte_end"], f"training[{index}].byte_end", 1)
        if end < start:
            raise PolynomialModelAdapterError(f"training observation {index} has a reversed range")
        _sha256(item["sha256"], f"training[{index}].sha256")

    heldout = document["heldout_verification"]
    if not isinstance(heldout, Mapping) or set(heldout) != {"adjudicated_status", "receipt"}:
        raise PolynomialModelAdapterError("heldout_verification has an invalid shape")
    if heldout["adjudicated_status"] != "verified":
        raise PolynomialModelAdapterError("held-out challenge was not adjudicated verified")
    receipt = heldout["receipt"]
    receipt_fields = {
        "schema", "claim_identity", "verifier_id", "verifier_version",
        "challenge_set_digest", "outcome", "checked_evidence",
        "independence_basis", "verification_fingerprint",
    }
    if not isinstance(receipt, Mapping) or set(receipt) != receipt_fields:
        raise PolynomialModelAdapterError("verification receipt has unsupported or missing fields")
    if receipt["schema"] != VERIFICATION_SCHEMA or receipt["outcome"] != "supports":
        raise PolynomialModelAdapterError("verification receipt does not support the claim")
    _sha256(receipt["claim_identity"], "verification.claim_identity")
    _text(receipt["verifier_id"], "verification.verifier_id")
    _text(receipt["verifier_version"], "verification.verifier_version")
    _sha256(receipt["challenge_set_digest"], "verification.challenge_set_digest")
    _text(receipt["independence_basis"], "verification.independence_basis")
    checked = receipt["checked_evidence"]
    if not isinstance(checked, list) or not checked:
        raise PolynomialModelAdapterError("verification must check at least one evidence item")
    for index, item in enumerate(checked):
        _sha256(item, f"verification.checked_evidence[{index}]")
    verification_fingerprint = _sha256(
        receipt["verification_fingerprint"], "verification.verification_fingerprint",
    )
    receipt_body = dict(receipt)
    del receipt_body["verification_fingerprint"]
    if digest(receipt_body) != verification_fingerprint:
        raise PolynomialModelAdapterError("verification receipt fingerprint mismatch")

    actions = document["actions"]
    if not isinstance(actions, list) or not actions:
        raise PolynomialModelAdapterError("actions must be a non-empty array")
    action_names = []
    genome_operations = []
    for action_index, action in enumerate(actions):
        if not isinstance(action, Mapping) or set(action) != {"name", "coordinates"}:
            raise PolynomialModelAdapterError(f"action {action_index} has an invalid shape")
        name = _text(action["name"], f"action[{action_index}].name")
        if name in action_names:
            raise PolynomialModelAdapterError("action names must be unique")
        action_names.append(name)
        coordinates = action["coordinates"]
        if not isinstance(coordinates, list) or len(coordinates) != dimension:
            raise PolynomialModelAdapterError(f"action {name!r} must have one polynomial per state coordinate")

        steps = []
        for coordinate_index, polynomial in enumerate(coordinates):
            if not isinstance(polynomial, Mapping) or set(polynomial) != {"terms"}:
                raise PolynomialModelAdapterError("polynomial coordinate must contain terms")
            terms = polynomial["terms"]
            if not isinstance(terms, list):
                raise PolynomialModelAdapterError("polynomial terms must be an array")
            seen = set()
            constant = 0
            variable_indices = []
            for term_index, term in enumerate(terms):
                if not isinstance(term, Mapping) or set(term) != {"exponents", "coefficient"}:
                    raise PolynomialModelAdapterError("polynomial term has an invalid shape")
                exponents = term["exponents"]
                if not isinstance(exponents, list) or len(exponents) != dimension:
                    raise PolynomialModelAdapterError("polynomial exponent vector has the wrong dimension")
                exponents = tuple(_integer(value, "monomial exponent") for value in exponents)
                coefficient = _integer(term["coefficient"], "polynomial coefficient")
                if coefficient not in (0, 1):
                    raise PolynomialModelAdapterError("GF(2) coefficients must be zero or one")
                if sum(exponents) > 1 or any(value not in (0, 1) for value in exponents):
                    raise PolynomialModelAdapterError("only constant and first-degree monomials are supported")
                if exponents in seen:
                    raise PolynomialModelAdapterError("duplicate monomial in polynomial coordinate")
                seen.add(exponents)
                if not coefficient:
                    continue
                if sum(exponents) == 0:
                    constant = 1
                else:
                    variable_indices.append(exponents.index(1))
            steps.append({
                "op": "set_literal",
                "target": ["next_state", coordinate_index],
                "value": constant,
            })
            for variable_index in variable_indices:
                steps.append({
                    "op": "xor",
                    "target": ["next_state", coordinate_index],
                    "left": ["next_state", coordinate_index],
                    "right": ["state", variable_index],
                })
        genome_operations.append({
            "id": name,
            "description": "Verified affine polynomial transition imported from TEMP",
            "steps": steps,
        })

    genome = EmulationGenome(
        system_id=model_id,
        version=version,
        initial_state={
            "state": [0] * dimension,
            "next_state": [0] * dimension,
        },
        operations=genome_operations,
        invariants=(
            {"id": "state_dimension", "kind": "list_length", "path": ["state"], "length": dimension},
            {"id": "state_domain", "kind": "all_int_range", "path": ["state"], "minimum": 0, "maximum": 1},
            {"id": "next_state_dimension", "kind": "list_length", "path": ["next_state"], "length": dimension},
            {"id": "next_state_domain", "kind": "all_int_range", "path": ["next_state"], "minimum": 0, "maximum": 1},
        ),
    )
    system = compile_genome(genome)
    return VerifiedPolynomialModelImport(
        genome=genome,
        system=system,
        model_fingerprint=model_fingerprint,
        source_address_fingerprint=source_fingerprint,
        verification_fingerprint=verification_fingerprint,
        training_observation_count=len(training),
    )


__all__ = [
    "PolynomialModelAdapterError", "VerifiedPolynomialModelImport",
    "import_verified_polynomial_model",
]
