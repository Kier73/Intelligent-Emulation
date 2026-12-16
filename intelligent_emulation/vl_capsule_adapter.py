"""Importer for The Virtual Layer's JSON Key State Capsule v1 envelopes.

The adapter verifies the capsule's canonical domain-separated digest and the
GTNS/vDNA substrate contracts. It preserves claimed epistemic status as data;
a capsule cannot certify its own underlying artifact or Ground truth.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Any, Mapping

from .interchange import (
    InterchangeError,
    ModelEnvelope,
    ObservationEnvelope,
    VerificationOutcome,
    VerificationRecord,
)


CAPSULE_SCHEMA = "vl.key-state-capsule.v1"
CAPSULE_SEAL_TAGS = {
    "istar8_2i_u64",
    "sl2_z32_lane8",
    "arx_involution_u32x8",
    "vl_holonomy_envelope_v1",
}
CAPSULE_ANCHOR_SCOPES = {
    "COMPLETE",
    "PARTIAL_CAPTURE",
    "OBSERVED_RANGE",
    "VERIFIED_RANGE",
    "SYNTHETIC",
}
CAPSULE_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
CAPSULE_TOP_LEVEL_KEYS = {
    "capsule_digest",
    "capsule_id",
    "epistemic_status",
    "external_anchors",
    "intention_scope",
    "law",
    "local_memory_budget",
    "observable_time",
    "parent_capsule_digest",
    "schema",
    "state",
    "substrate",
}


class VLCapsuleAdapterError(InterchangeError):
    """A Virtual Layer Key State Capsule is malformed or fails canonical verification."""


@dataclass(frozen=True, slots=True)
class VLCapsuleImport:
    capsule_id: str
    substrate: str
    claimed_epistemic_status: str
    capsule_digest: str
    source_digest: str
    document: Mapping[str, Any]
    artifact_bound: bool
    artifact_digest: str
    model: ModelEnvelope
    observation: ObservationEnvelope
    verification: VerificationRecord


def _safe_int(value: Any, label: str) -> int:
    if type(value) is not int or abs(value) > (1 << 53) - 1:
        raise VLCapsuleAdapterError(f"{label} must be a safe integer (not bool)")
    return value


def _hex64(value: Any, label: str) -> str:
    if type(value) is not str or not CAPSULE_SHA256_RE.fullmatch(value):
        raise VLCapsuleAdapterError(f"{label} must be a lowercase SHA-256 digest")
    return value


def _nonempty_text(value: Any, label: str) -> str:
    if type(value) is not str or not value.strip():
        raise VLCapsuleAdapterError(f"{label} must be non-empty text")
    return value


def _canonical_json(value: Any) -> bytes:
    try:
        return json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8", errors="strict")
    except (TypeError, ValueError, UnicodeEncodeError) as exc:
        raise VLCapsuleAdapterError(f"capsule is not canonical-JSON representable: {exc}") from exc


def _validate_observable_time(value: Any) -> dict[str, Any]:
    if type(value) is not dict or set(value) != {"clock_id", "origin", "stride", "tick"}:
        raise VLCapsuleAdapterError("observable_time must have exact clock_id/origin/stride/tick keys")
    clock_id = _nonempty_text(value["clock_id"], "observable_time.clock_id")
    origin = _safe_int(value["origin"], "observable_time.origin")
    stride = _safe_int(value["stride"], "observable_time.stride")
    tick = _safe_int(value["tick"], "observable_time.tick")
    if stride <= 0 or (tick - origin) % stride != 0:
        raise VLCapsuleAdapterError("observable_time violates its positive-stride coordinate frame")
    return {"clock_id": clock_id, "origin": origin, "stride": stride, "tick": tick}


def _validate_anchors(value: Any) -> list[dict[str, Any]]:
    if type(value) is not list:
        raise VLCapsuleAdapterError("external_anchors must be a list")
    result = []
    expected = {"length", "offset", "scope", "sha256", "space_id"}
    for index, anchor in enumerate(value):
        if type(anchor) is not dict or set(anchor) != expected:
            raise VLCapsuleAdapterError(f"external_anchors[{index}] has invalid fields")
        space_id = _nonempty_text(anchor["space_id"], f"external_anchors[{index}].space_id")
        offset = _safe_int(anchor["offset"], f"external_anchors[{index}].offset")
        length = _safe_int(anchor["length"], f"external_anchors[{index}].length")
        if offset < 0 or length < 0:
            raise VLCapsuleAdapterError("external anchor offset and length must be non-negative")
        scope = anchor["scope"]
        if type(scope) is not str or scope not in CAPSULE_ANCHOR_SCOPES:
            raise VLCapsuleAdapterError(f"external_anchors[{index}] has unsupported scope")
        sha = _hex64(anchor["sha256"], f"external_anchors[{index}].sha256")
        result.append({
            "space_id": space_id,
            "offset": offset,
            "length": length,
            "sha256": sha,
            "scope": scope,
        })
    return result


def _validate_memory_budget(value: Any) -> dict[str, int]:
    if type(value) is not dict or set(value) != {"max_local_bytes", "resident_bytes"}:
        raise VLCapsuleAdapterError("local_memory_budget has invalid fields")
    maximum = _safe_int(value["max_local_bytes"], "local_memory_budget.max_local_bytes")
    resident = _safe_int(value["resident_bytes"], "local_memory_budget.resident_bytes")
    if maximum < 1 or resident < 0 or resident > maximum:
        raise VLCapsuleAdapterError("local memory budget invariant is violated")
    return {"max_local_bytes": maximum, "resident_bytes": resident}


def _validate_substrate(substrate: str, state: Any, law: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    if type(state) is not dict or type(law) is not dict:
        raise VLCapsuleAdapterError("capsule state and law must be JSON objects")

    if substrate == "vdnat_strand":
        state_keys = {
            "atp_used", "conflict_h1", "k3_status",
            "lineage_hi32", "lineage_lo32", "state_digest",
        }
        law_keys = {"profile", "seal_tag", "strand_length", "strand_sha256"}
        if set(state) != state_keys or set(law) != law_keys:
            raise VLCapsuleAdapterError("vdnat_strand state or law has invalid fields")
        _safe_int(state["atp_used"], "state.atp_used")
        hi = _safe_int(state["lineage_hi32"], "state.lineage_hi32")
        lo = _safe_int(state["lineage_lo32"], "state.lineage_lo32")
        if not (0 <= hi <= 0xFFFFFFFF and 0 <= lo <= 0xFFFFFFFF):
            raise VLCapsuleAdapterError("vDNA lineage coordinates must be u32")
        if type(state["conflict_h1"]) is not bool:
            raise VLCapsuleAdapterError("state.conflict_h1 must be a strict boolean")
        if type(state["k3_status"]) is not str or state["k3_status"] not in {"false", "unknown", "true"}:
            raise VLCapsuleAdapterError("state.k3_status is not canonical K3")
        _hex64(state["state_digest"], "state.state_digest")
        if type(law["profile"]) is not str or law["profile"] not in {"A", "B", "C"}:
            raise VLCapsuleAdapterError("law.profile must be A, B, or C")
        if type(law["seal_tag"]) is not str or law["seal_tag"] not in CAPSULE_SEAL_TAGS:
            raise VLCapsuleAdapterError("law.seal_tag is not registered")
        if _safe_int(law["strand_length"], "law.strand_length") <= 0:
            raise VLCapsuleAdapterError("law.strand_length must be positive")
        _hex64(law["strand_sha256"], "law.strand_sha256")

    elif substrate == "gtns_container":
        state_keys = {"conflict_h1", "k3_status", "rho_ppm", "state_digest"}
        law_keys = {
            "codec_profile", "container_version", "five_adic_bucket",
            "seal_tag", "triple_seal_digest",
        }
        if set(state) != state_keys or set(law) != law_keys:
            raise VLCapsuleAdapterError("gtns_container state or law has invalid fields")
        _safe_int(state["rho_ppm"], "state.rho_ppm")
        if type(state["conflict_h1"]) is not bool:
            raise VLCapsuleAdapterError("state.conflict_h1 must be a strict boolean")
        if type(state["k3_status"]) is not str or state["k3_status"] not in {"false", "unknown", "true"}:
            raise VLCapsuleAdapterError("state.k3_status is not canonical K3")
        _hex64(state["state_digest"], "state.state_digest")
        _nonempty_text(law["codec_profile"], "law.codec_profile")
        _nonempty_text(law["container_version"], "law.container_version")
        bucket = _safe_int(law["five_adic_bucket"], "law.five_adic_bucket")
        if not 0 <= bucket < 25:
            raise VLCapsuleAdapterError("law.five_adic_bucket must be in [0, 24]")
        if type(law["seal_tag"]) is not str or law["seal_tag"] not in CAPSULE_SEAL_TAGS:
            raise VLCapsuleAdapterError("law.seal_tag is not registered")
        _hex64(law["triple_seal_digest"], "law.triple_seal_digest")
    else:
        raise VLCapsuleAdapterError("only gtns_container and vdnat_strand capsules are supported")

    if state["conflict_h1"] and state["k3_status"] != "unknown":
        raise VLCapsuleAdapterError("conflict_h1 requires canonical K3 status 'unknown'")
    return state, law


def import_vl_key_state_capsule(
    document: Mapping[str, Any],
    *,
    source_revision: str,
    source_repository: str = "Kier73/The-Virtual-Layer",
    source_path: str = "The Virtual Layer/python/vl/capsule.py",
    source_locator: str = "inline:vl-key-state-capsule",
    vdnat_strand_bytes: bytes | None = None,
) -> VLCapsuleImport:
    """Verify a JSON Key State Capsule and optionally bind its raw vDNA strand bytes."""
    for value, label in (
        (source_revision, "source_revision"),
        (source_repository, "source_repository"),
        (source_path, "source_path"),
        (source_locator, "source_locator"),
    ):
        _nonempty_text(value, label)
    if not isinstance(document, Mapping):
        raise VLCapsuleAdapterError("capsule document must be a mapping")
    if set(document) != CAPSULE_TOP_LEVEL_KEYS:
        raise VLCapsuleAdapterError("capsule document has missing or unexpected top-level keys")

    if document["schema"] != CAPSULE_SCHEMA:
        raise VLCapsuleAdapterError("unsupported Key State Capsule schema")
    capsule_id = _nonempty_text(document["capsule_id"], "capsule_id")
    substrate = _nonempty_text(document["substrate"], "substrate")
    epistemic_status = document["epistemic_status"]
    if type(epistemic_status) is not str or epistemic_status not in {"certified_ground", "observed"}:
        raise VLCapsuleAdapterError("epistemic_status must be certified_ground or observed")
    intention_scope = _nonempty_text(document["intention_scope"], "intention_scope")
    observable_time = _validate_observable_time(document["observable_time"])
    state, law = _validate_substrate(substrate, document["state"], document["law"])
    anchors = _validate_anchors(document["external_anchors"])
    memory_budget = _validate_memory_budget(document["local_memory_budget"])
    parent_digest = document["parent_capsule_digest"]
    if parent_digest is not None:
        _hex64(parent_digest, "parent_capsule_digest")

    body = {
        "capsule_id": capsule_id,
        "epistemic_status": epistemic_status,
        "external_anchors": anchors,
        "intention_scope": intention_scope,
        "law": law,
        "local_memory_budget": memory_budget,
        "observable_time": observable_time,
        "parent_capsule_digest": parent_digest,
        "schema": CAPSULE_SCHEMA,
        "state": state,
        "substrate": substrate,
    }
    capsule_digest = _hex64(document["capsule_digest"], "capsule_digest")
    canonical_body = _canonical_json(body)
    expected_capsule_digest = hashlib.sha256(
        CAPSULE_SCHEMA.encode("utf-8") + b"\x00" + canonical_body
    ).hexdigest()
    if capsule_digest != expected_capsule_digest:
        raise VLCapsuleAdapterError("Key State Capsule domain-separated digest mismatch")

    artifact_bound = False
    artifact_digest = ""
    if vdnat_strand_bytes is not None:
        if substrate != "vdnat_strand":
            raise VLCapsuleAdapterError("vdnat_strand_bytes can only bind a vdnat_strand capsule")
        if type(vdnat_strand_bytes) is not bytes:
            raise VLCapsuleAdapterError("vdnat_strand_bytes must be immutable bytes")
        artifact_digest = hashlib.sha256(vdnat_strand_bytes).hexdigest()
        if len(vdnat_strand_bytes) != law["strand_length"] or artifact_digest != law["strand_sha256"]:
            raise VLCapsuleAdapterError("raw vDNA strand does not match capsule length/SHA-256")
        artifact_bound = True

    source_document = dict(body)
    source_document["capsule_digest"] = capsule_digest
    source_digest = hashlib.sha256(_canonical_json(source_document)).hexdigest()
    target_id = f"vl-key-state-capsule:{capsule_id}"
    model = ModelEnvelope(
        model_id="the-virtual-layer.key-state-capsule",
        version="1",
        target_id=target_id,
        model_class=f"virtual-layer-{substrate}",
        domain={
            "substrate": substrate,
            "intention_scope": intention_scope,
            "observable_time": observable_time,
            "external_anchor_count": len(anchors),
            "local_memory_budget": memory_budget,
        },
        semantics={
            "claimed_epistemic_status": epistemic_status,
            "state": state,
            "law": law,
            "capsule_digest": capsule_digest,
            "artifact_bound": artifact_bound,
            "artifact_sha256": artifact_digest,
            "parent_capsule_digest": parent_digest,
            "ground_truth_established": False,
        },
        assumptions=(
            "the source Key State Capsule digest binds the exact canonical capsule body",
            "the capsule's epistemic_status is preserved as a source claim, not accepted as an independent Ground proof",
            "underlying GTNS/vDNA artifact semantics require separate verification",
        ),
        origin={
            "repository": source_repository,
            "path": source_path,
            "revision": source_revision,
            "source_digest": source_digest,
        },
        status="hypothesis",
    )
    observation = ObservationEnvelope(
        target_id=target_id,
        source_revision=source_revision,
        observer_id="intelligent-emulation.vl-key-state-capsule-importer",
        observer_version="1.0.0",
        source_digest=source_digest,
        source_locator={
            "kind": "vl-key-state-capsule",
            "locator": source_locator,
            "capsule_id": capsule_id,
            "substrate": substrate,
            "capsule_digest": capsule_digest,
        },
        value={
            "claimed_epistemic_status": epistemic_status,
            "state": state,
            "law": law,
            "observable_time": observable_time,
            "external_anchors": anchors,
            "local_memory_budget": memory_budget,
            "artifact_bound": artifact_bound,
            "artifact_sha256": artifact_digest,
        },
        units="canonical-capsule-state",
        uncertainty={
            "capsule_digest_verified": True,
            "substrate_schema_verified": True,
            "underlying_artifact_bound": artifact_bound,
            "claimed_epistemic_status_independently_verified": False,
            "ground_truth_established": False,
        },
    )
    evidence_digests = tuple(dict.fromkeys(
        (capsule_digest, source_digest) + ((artifact_digest,) if artifact_digest else ())
    ))
    verification = VerificationRecord(
        subject_digest=capsule_digest,
        verifier_id="intelligent-emulation.vl-key-state-capsule-verifier",
        verifier_version="1.0.0",
        method="independent-canonical-key-state-capsule-verification",
        outcome=VerificationOutcome.SUPPORTED,
        scope={
            "checks": [
                "exact Key State Capsule v1 top-level schema",
                "canonical domain-separated capsule digest",
                "GTNS/vDNA substrate state and law fields",
                "Observable Time coordinate frame",
                "external anchor schema and local memory ceiling",
                "parent digest format",
            ] + (["raw vDNA strand length and SHA-256 binding"] if artifact_bound else []),
            "claimed_epistemic_status": epistemic_status,
            "artifact_bound": artifact_bound,
            "excludes": [
                "underlying model or strand semantic correctness",
                "native cross-interpreter execution parity",
                "publisher authentication",
                "physical execution",
                "mathematical Ground truth",
            ],
        },
        evidence_digests=evidence_digests,
        assumptions=(
            "verification applies to this exact capsule document",
            "a valid capsule digest authenticates internal consistency, not the truth of its claims",
        ),
    )
    return VLCapsuleImport(
        capsule_id=capsule_id,
        substrate=substrate,
        claimed_epistemic_status=epistemic_status,
        capsule_digest=capsule_digest,
        source_digest=source_digest,
        document=source_document,
        artifact_bound=artifact_bound,
        artifact_digest=artifact_digest,
        model=model,
        observation=observation,
        verification=verification,
    )


__all__ = [
    "VLCapsuleAdapterError",
    "VLCapsuleImport",
    "import_vl_key_state_capsule",
]
