"""Data-only importer for portable REA Evidence records.

The envelope records that REA produced a particular evidence record about a
pinned file artifact. It does not treat REA's normalized result as ground truth,
recompute REA's semantic evidence ID, grant execution authority, or certify an
emulation.
"""
from __future__ import annotations

import hashlib
import re
from typing import Any, Mapping, Sequence

from .interchange import InterchangeError, ObservationEnvelope
from .kernel import canonical_bytes, digest


REA_EVIDENCE_FORMAT = 2
REA_EVIDENCE_ID = re.compile(r"^ev_[0-9a-f]{64}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_REA_CONFIDENCE = {"observed", "derived", "inferred"}
_REA_AUTHORITY = {
    "shipped-artifact",
    "controlled-replay",
    "historical-reference",
    "external-service",
    "analyst-inference",
}


class REAEvidenceAdapterError(InterchangeError):
    """A REA Evidence record is incomplete, unsupported, or inconsistent."""


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(type(key) is not str for key in value):
        raise REAEvidenceAdapterError(f"{label} must be an object with string keys")
    return value


def _text(value: Any, label: str) -> str:
    if type(value) is not str or not value.strip():
        raise REAEvidenceAdapterError(f"{label} must be non-empty text")
    return value


def _sha256(value: Any, label: str) -> str:
    if type(value) is not str or not _SHA256.fullmatch(value):
        raise REAEvidenceAdapterError(f"{label} must be a lowercase SHA-256 digest")
    return value


def _string_list(value: Any, label: str, *, unique: bool = False) -> tuple[str, ...]:
    if not isinstance(value, (list, tuple)):
        raise REAEvidenceAdapterError(f"{label} must be an array")
    items = tuple(value)
    if any(type(item) is not str or not item.strip() for item in items):
        raise REAEvidenceAdapterError(f"{label} must contain non-empty text entries")
    if unique and len(items) != len(set(items)):
        raise REAEvidenceAdapterError(f"{label} entries must be unique")
    return items


def import_rea_evidence_record(
    record: Mapping[str, Any],
    *,
    target_label: str,
    source_revision: str,
    artifact_bytes: bytes | None = None,
    parent_observation_digests: Sequence[str] = (),
) -> ObservationEnvelope:
    """Import one REA format-2 file-target Evidence record as a data-only observation.

    If artifact_bytes are supplied, their SHA-256 must match the target identity
    recorded by REA. Without bytes, the target digest remains a source assertion
    and is explicitly marked unverified. Local paths from the REA subject are
    deliberately omitted from the portable envelope.
    """
    record = _mapping(record, "REA Evidence record")
    required_fields = (
        "evidence_id", "evidence_format", "subject", "provider",
        "analysis_profile", "predicate_type", "operation", "parameters",
        "raw_result", "normalized_result", "confidence", "authority",
        "environment", "limitations", "relationship_coverage", "locations",
        "evidence_links",
    )
    missing_fields = [field for field in required_fields if field not in record]
    if missing_fields:
        raise REAEvidenceAdapterError(
            f"REA Evidence record is missing required fields: {', '.join(missing_fields)}"
        )
    if record.get("evidence_format") != REA_EVIDENCE_FORMAT:
        raise REAEvidenceAdapterError(
            f"unsupported REA evidence_format: expected {REA_EVIDENCE_FORMAT}"
        )

    evidence_id = record.get("evidence_id")
    if type(evidence_id) is not str or not REA_EVIDENCE_ID.fullmatch(evidence_id):
        raise REAEvidenceAdapterError("evidence_id must be an ev_-prefixed SHA-256 identifier")

    subject = _mapping(record.get("subject"), "subject")
    identity = _mapping(subject.get("identity"), "subject.identity")
    _text(subject.get("name"), "subject.name")
    local_path = subject.get("local_path")
    if type(local_path) is not str or "\x00" in local_path:
        raise REAEvidenceAdapterError("subject.local_path must be NUL-free text")
    if identity.get("kind") != "file":
        raise REAEvidenceAdapterError(
            "v1 REA adapter accepts file subjects only; directory and session subjects need dedicated identity adapters"
        )
    artifact_digest = _sha256(identity.get("sha256"), "subject.identity.sha256")
    artifact_format = _text(identity.get("format"), "subject.identity.format")
    selection = identity.get("selection")
    if selection is not None:
        selection = _mapping(selection, "subject.identity.selection")
    architecture = identity.get("architecture")
    if architecture is not None and (type(architecture) is not str or not architecture.strip()):
        raise REAEvidenceAdapterError("subject.identity.architecture must be text or null")

    label = _text(target_label, "target_label")
    if "/" in label or "\\" in label or "\\x00" in label:
        raise REAEvidenceAdapterError("target_label must be a non-path, NUL-free label")
    revision = _text(source_revision, "source_revision")
    if artifact_bytes is not None:
        if type(artifact_bytes) is not bytes:
            raise REAEvidenceAdapterError("artifact_bytes must be immutable bytes")
        actual_digest = hashlib.sha256(artifact_bytes).hexdigest()
        if actual_digest != artifact_digest:
            raise REAEvidenceAdapterError(
                "supplied artifact bytes do not match REA subject identity"
            )
        artifact_identity_verified = True
    else:
        artifact_identity_verified = False

    provider = _mapping(record.get("provider"), "provider")
    provider_id = _text(provider.get("id"), "provider.id")
    provider_name = _text(provider.get("name"), "provider.name")
    provider_version = provider.get("version")
    if provider_version is not None:
        provider_version = _text(provider_version, "provider.version")

    analysis_profile = record.get("analysis_profile")
    if analysis_profile is not None:
        analysis_profile = _mapping(analysis_profile, "analysis_profile")

    operation = _text(record.get("operation"), "operation")
    predicate_type = _text(record.get("predicate_type"), "predicate_type")
    confidence = record.get("confidence")
    if confidence not in _REA_CONFIDENCE:
        raise REAEvidenceAdapterError("confidence must be observed, derived, or inferred")
    authority = record.get("authority")
    if authority not in _REA_AUTHORITY:
        raise REAEvidenceAdapterError("authority is not a recognized REA authority class")

    parameters = _mapping(record.get("parameters"), "parameters")
    normalized_result = record.get("normalized_result")
    raw_result = record.get("raw_result")
    try:
        canonical_bytes(normalized_result)
        canonical_bytes(raw_result)
        canonical_bytes(dict(parameters))
    except (TypeError, ValueError) as exc:
        raise REAEvidenceAdapterError(f"REA result is not canonical JSON: {exc}") from exc

    limitations = _string_list(record.get("limitations"), "limitations")
    evidence_links = _string_list(record.get("evidence_links"), "evidence_links")
    for linked_id in evidence_links:
        if not REA_EVIDENCE_ID.fullmatch(linked_id):
            raise REAEvidenceAdapterError("evidence_links must contain ev_-prefixed SHA-256 identifiers")

    locations = record.get("locations")
    if not isinstance(locations, list):
        raise REAEvidenceAdapterError("locations must be an array")
    for index, location in enumerate(locations):
        _mapping(location, f"locations[{index}]")

    relationship_coverage = record.get("relationship_coverage")
    if relationship_coverage is not None:
        relationship_coverage = _mapping(relationship_coverage, "relationship_coverage")

    environment = record.get("environment")
    if environment is not None:
        environment = _mapping(environment, "environment")

    # Remove known caller-local path fields before carrying the record forward.
    # The portable digest is reproducible from the embedded portable_record.
    portable_record = dict(record)
    portable_subject = dict(subject)
    portable_subject.pop("local_path", None)
    portable_subject["name"] = label
    portable_record["subject"] = portable_subject
    portable_record.pop("caller_input_path", None)
    portable_record.pop("caller_input_paths", None)

    # This digest identifies the portable REA record, not the target artifact.
    # REA's ev_ identifier is preserved but not independently recomputed here.
    try:
        record_digest = digest(portable_record)
    except (TypeError, ValueError) as exc:
        raise REAEvidenceAdapterError(f"portable REA record is not canonical JSON: {exc}") from exc
    return ObservationEnvelope(
        target_id=artifact_digest,
        source_revision=revision,
        observer_id="rea",
        observer_version=f"evidence-format/{REA_EVIDENCE_FORMAT}",
        source_digest=record_digest,
        source_locator={
            "kind": "rea-evidence-record",
            "rea_evidence_id": evidence_id,
            "rea_evidence_format": REA_EVIDENCE_FORMAT,
            "target_kind": "file",
            "target_label": label,
            "artifact_sha256": artifact_digest,
            "artifact_format": artifact_format,
            "architecture": architecture,
            "selection": selection,
            "artifact_identity_verified": artifact_identity_verified,
            "local_path_omitted": True,
            "operation": operation,
            "predicate_type": predicate_type,
        },
        value={
            "rea_record": portable_record,
            "rea_evidence_id": evidence_id,
            "rea_evidence_format": REA_EVIDENCE_FORMAT,
            "operation": operation,
            "predicate_type": predicate_type,
            "rea_confidence": confidence,
            "rea_authority": authority,
            "provider": {
                "id": provider_id,
                "name": provider_name,
                "version": provider_version,
            },
            "analysis_profile": analysis_profile,
            "parameters": dict(parameters),
            "normalized_result": normalized_result,
            "raw_result": raw_result,
            "environment": environment,
            "limitations": list(limitations),
            "relationship_coverage": relationship_coverage,
            "locations": locations,
            "evidence_links": list(evidence_links),
        },
        units="rea-evidence-record",
        uncertainty={
            "artifact_identity_verified": artifact_identity_verified,
            "artifact_identity_check": (
                "sha256-recomputed-from-caller-supplied-bytes"
                if artifact_identity_verified
                else "not-performed-target-digest-remains-source-assertion"
            ),
            "rea_evidence_id_recomputed": False,
            "rea_confidence_is_source_assertion": True,
            "rea_authority_is_source_assertion": True,
            "rea_inferences_are_not_independent_verification": True,
            "evidence_link_closure_complete": len(evidence_links) == 0,
            "unresolved_evidence_links": list(evidence_links),
            "execution_authority_granted": False,
            "source_limitations": list(limitations),
        },
        parent_observation_digests=tuple(parent_observation_digests),
    )
