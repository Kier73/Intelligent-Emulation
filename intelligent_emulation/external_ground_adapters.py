"""Thin, evidence-preserving import adapters for sibling Virtual Layer Grounds.

Adapters normalize only the declared contracts they understand. They do not
install sibling runtimes, infer missing semantics, or grant execution authority.
"""
from __future__ import annotations

import base64
import hashlib
import json
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from .interchange import (
    InterchangeError, ModelEnvelope, ObservationEnvelope,
    VerificationOutcome, VerificationRecord,
)


class ExternalGroundAdapterError(InterchangeError):
    """A sibling Ground cannot be safely imported under its declared contract."""


def _canonical_ascii(value: Any) -> bytes:
    try:
        return json.dumps(
            value, sort_keys=True, separators=(",", ":"),
            ensure_ascii=True, allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ExternalGroundAdapterError(f"source document is not canonical JSON: {exc}") from exc


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _domain_digest(domain: str, payload: Any) -> str:
    raw = payload if isinstance(payload, bytes) else _canonical_ascii(payload)
    return hashlib.sha256(domain.encode("utf-8") + b"\x00" + raw).hexdigest()


def _required_text(value: Any, label: str) -> str:
    if type(value) is not str or not value.strip():
        raise ExternalGroundAdapterError(f"{label} must be non-empty text")
    return value


def _required_int(value: Any, label: str, minimum: int = 0) -> int:
    if type(value) is not int or value < minimum:
        raise ExternalGroundAdapterError(f"{label} must be an integer >= {minimum}")
    return value


def _required_digest(value: Any, label: str) -> str:
    if type(value) is not str or len(value) != 64:
        raise ExternalGroundAdapterError(f"{label} must be a SHA-256 hex digest")
    try:
        int(value, 16)
    except ValueError as exc:
        raise ExternalGroundAdapterError(f"{label} must be a SHA-256 hex digest") from exc
    if value.lower() != value:
        raise ExternalGroundAdapterError(f"{label} must use lowercase hexadecimal")
    return value


@dataclass(frozen=True, slots=True)
class GroundImportResult:
    source_schema: str
    model: ModelEnvelope
    observations: tuple[ObservationEnvelope, ...] = ()
    verification: VerificationRecord | None = None


def import_vgi_signal8_ground(
    document: Mapping[str, Any],
    *,
    source_repository: str,
    source_path: str,
    source_revision: str,
    source_digest: str,
) -> GroundImportResult:
    """Import VGI's declarative Signal8 Ground as a hypothesis, not execution proof."""
    if not isinstance(document, Mapping):
        raise ExternalGroundAdapterError("VGI Ground document must be a mapping")
    if set(document) != {"fingerprint", "ground"}:
        raise ExternalGroundAdapterError("VGI document contains unsupported top-level fields")
    ground = document.get("ground")
    if not isinstance(ground, Mapping):
        raise ExternalGroundAdapterError("VGI document is missing its Ground object")
    expected_ground_fields = {
        "ground_id", "version", "domain_id", "observer_profiles", "instruction_set",
        "branch_ambiguity_policy", "assumptions", "evidence",
    }
    if set(ground) != expected_ground_fields:
        raise ExternalGroundAdapterError("VGI Ground contains unsupported or missing fields")
    fingerprint = document.get("fingerprint")
    if type(fingerprint) is not str or len(fingerprint) != 64:
        raise ExternalGroundAdapterError("VGI fingerprint must be a SHA-256 digest")
    computed = _sha256(_canonical_ascii(dict(ground)))
    if computed != fingerprint:
        raise ExternalGroundAdapterError("VGI Ground fingerprint does not match its canonical declaration")
    _required_digest(source_digest, "source_digest")
    _required_text(source_repository, "source_repository")
    _required_text(source_path, "source_path")
    _required_text(source_revision, "source_revision")

    ground_id = _required_text(ground.get("ground_id"), "ground_id")
    version = _required_text(ground.get("version"), "version")
    domain_id = _required_text(ground.get("domain_id"), "domain_id")
    observers = ground.get("observer_profiles")
    instructions = ground.get("instruction_set")
    assumptions = ground.get("assumptions")
    evidence_claims = ground.get("evidence")
    if not isinstance(observers, list) or not observers:
        raise ExternalGroundAdapterError("VGI observer_profiles must be a non-empty array")
    if any(type(item) is not int for item in observers) or len(observers) != len(set(observers)):
        raise ExternalGroundAdapterError("VGI observer_profiles must be unique exact integers")
    if domain_id == "signal.phase.cyclic.z8.v1" and tuple(observers) != (1, 3, 5, 7):
        raise ExternalGroundAdapterError("Signal8 observer profiles must be the four odd units modulo eight")
    if not isinstance(instructions, list) or not instructions or any(
        type(item) is not str or not item for item in instructions
    ):
        raise ExternalGroundAdapterError("VGI instruction_set must be non-empty text entries")
    if len(instructions) != len(set(instructions)):
        raise ExternalGroundAdapterError("VGI instruction_set entries must be unique")
    if not isinstance(assumptions, list) or any(type(item) is not str or not item for item in assumptions):
        raise ExternalGroundAdapterError("VGI assumptions must be text entries")
    if not isinstance(evidence_claims, list) or any(
        type(item) is not str or not item for item in evidence_claims
    ):
        raise ExternalGroundAdapterError("VGI evidence claims must be text entries")
    ambiguity = ground.get("branch_ambiguity_policy")
    if ambiguity != "trap":
        raise ExternalGroundAdapterError("unsupported VGI branch ambiguity policy")

    model = ModelEnvelope(
        model_id=ground_id,
        version=version,
        target_id=ground_id,
        model_class="signal8-observer-covariant-task-ground",
        domain={
            "domain_id": domain_id,
            "carrier": "finite-cyclic-Z/8Z",
            "observer_profiles": list(observers),
            "runtime_value": "unit-complex-phasor-plus-observer-plus-phase-error-bound",
        },
        semantics={
            "instruction_set": list(instructions),
            "branch_ambiguity_policy": ambiguity,
            "declared_evidence_claims": list(evidence_claims),
            "execution_scope": "bounded VGI Signal8 interpreter",
        },
        assumptions=tuple(assumptions),
        ground_digest=fingerprint,
        origin={
            "repository": source_repository,
            "path": source_path,
            "revision": source_revision,
            "source_digest": source_digest,
        },
        status="hypothesis",
    )
    return GroundImportResult(
        source_schema="vgi.signal8-ground.v1",
        model=model,
    )


def _decode_span(frame: bytes, interpreter: Mapping[str, Any]) -> int:
    offset = _required_int(interpreter.get("offset"), "interpreter.offset")
    width = _required_int(interpreter.get("width"), "interpreter.width", 1)
    encoding = interpreter.get("encoding")
    if width > 16 or offset + width > len(frame):
        raise ExternalGroundAdapterError("interpreter span is outside the snapshot")
    part = frame[offset:offset + width]
    if encoding == "ascii-decimal":
        if width > 16 or any(byte < 48 or byte > 57 for byte in part):
            raise ExternalGroundAdapterError("ASCII decimal span contains invalid bytes")
        return int(part.decode("ascii"))
    if encoding in {"u-le", "u-be"}:
        if width > 8:
            raise ExternalGroundAdapterError("unsigned integer span width exceeds eight bytes")
        return int.from_bytes(part, "little" if encoding == "u-le" else "big")
    raise ExternalGroundAdapterError("unsupported VL-64 span encoding")


def _blank_span(frame: bytes, interpreter: Mapping[str, Any]) -> bytes:
    offset = _required_int(interpreter.get("offset"), "interpreter.offset")
    width = _required_int(interpreter.get("width"), "interpreter.width", 1)
    if offset + width > len(frame):
        raise ExternalGroundAdapterError("interpreter span is outside the snapshot")
    return frame[:offset] + (b"\x00" * width) + frame[offset + width:]


def import_vl64_affine_ground(
    document: Mapping[str, Any],
    *,
    training_frames: Sequence[bytes],
    heldout_frames: Sequence[bytes],
    target_id: str,
    source_revision: str,
    source_repository: str = "Kier73/VL-64",
    source_path: str = "experiments/byte_fabric/orbit_ground.py",
) -> GroundImportResult:
    """Independently replay a VL-64 fixed-template affine Ground over supplied frames."""
    if not isinstance(document, Mapping):
        raise ExternalGroundAdapterError("VL-64 Ground document must be a mapping")
    _required_text(target_id, "target_id")
    _required_text(source_revision, "source_revision")
    _required_text(source_repository, "source_repository")
    _required_text(source_path, "source_path")
    descriptor = document.get("ground", document)
    if not isinstance(descriptor, Mapping):
        raise ExternalGroundAdapterError("VL-64 Ground descriptor must be a mapping")
    ground = dict(descriptor)
    if ground.get("schema") != "vl64.compressive-orbit-ground.v1":
        raise ExternalGroundAdapterError("unsupported VL-64 Ground schema")
    if ground.get("scope") != "single-fixed-template-affine-observed-hypothesis":
        raise ExternalGroundAdapterError("unsupported VL-64 Ground scope")
    expected_fields = {
        "schema", "scope", "interpreter", "template_b64", "template_length",
        "initial_state", "modulus", "a", "b", "training_frames", "heldout_frames",
        "training_evidence_digest", "heldout_evidence_digest", "ground_digest",
    }
    if set(ground) != expected_fields:
        raise ExternalGroundAdapterError("VL-64 Ground contains unsupported or missing fields")
    supplied_digest = ground.get("ground_digest")
    unsigned = {key: value for key, value in ground.items() if key != "ground_digest"}
    if supplied_digest != _domain_digest("vl64.compressive-orbit-ground.v1", unsigned):
        raise ExternalGroundAdapterError("VL-64 Ground descriptor digest mismatch")

    training = tuple(training_frames)
    heldout = tuple(heldout_frames)
    if len(training) < 5 or len(heldout) < 3:
        raise ExternalGroundAdapterError("VL-64 import requires at least five training and three held-out frames")
    if any(type(frame) is not bytes for frame in training + heldout):
        raise ExternalGroundAdapterError("VL-64 snapshots must be bytes")
    frames = training + heldout
    interpreter = ground.get("interpreter")
    if not isinstance(interpreter, Mapping):
        raise ExternalGroundAdapterError("VL-64 Ground is missing its span interpreter")
    template_length = _required_int(ground.get("template_length"), "template_length", 1)
    if template_length > 65536:
        raise ExternalGroundAdapterError("VL-64 snapshot exceeds the 64 KiB adapter limit")
    if set(interpreter) != {"offset", "width", "encoding"}:
        raise ExternalGroundAdapterError("VL-64 span interpreter contains unsupported or missing fields")
    try:
        template = base64.b64decode(ground.get("template_b64", ""), validate=True)
    except (ValueError, TypeError) as exc:
        raise ExternalGroundAdapterError("VL-64 template is invalid base64") from exc
    if len(template) != template_length:
        raise ExternalGroundAdapterError("VL-64 template length does not match descriptor")
    if any(len(frame) != template_length or _blank_span(frame, interpreter) != template for frame in frames):
        raise ExternalGroundAdapterError("snapshot does not preserve the declared fixed template")

    modulus = _required_int(ground.get("modulus"), "modulus", 2)
    a = _required_int(ground.get("a"), "a")
    b = _required_int(ground.get("b"), "b")
    if a >= modulus or b >= modulus:
        raise ExternalGroundAdapterError("affine coefficients must be reduced modulo the Ground modulus")
    values = tuple(_decode_span(frame, interpreter) for frame in frames)
    if any(value >= modulus for value in values):
        raise ExternalGroundAdapterError("observed state exceeds the declared modulus")
    initial_state = _required_int(ground.get("initial_state"), "initial_state")
    if initial_state != values[0]:
        raise ExternalGroundAdapterError("initial state does not match the first supplied snapshot")
    if ground.get("training_frames") != len(training) or ground.get("heldout_frames") != len(heldout):
        raise ExternalGroundAdapterError("training/held-out frame counts do not match the descriptor")
    if modulus > (10 ** interpreter["width"] if interpreter.get("encoding") == "ascii-decimal"
                  else 1 << (8 * interpreter["width"])):
        raise ExternalGroundAdapterError("modulus exceeds the span interpreter capacity")

    for index, (left, right) in enumerate(zip(values, values[1:])):
        predicted = (a * left + b) % modulus
        if predicted != right:
            partition = "training" if index < len(training) - 1 else "held-out"
            raise ExternalGroundAdapterError(
                f"affine transition disagrees in {partition} evidence at transition {index}"
            )

    training_sha = [_sha256(frame) for frame in training]
    heldout_sha = [_sha256(frame) for frame in heldout]
    if ground.get("training_evidence_digest") != _domain_digest(
        "vl64.orbit-training-evidence.v1", training_sha
    ):
        raise ExternalGroundAdapterError("training evidence digest does not match supplied frames")
    if ground.get("heldout_evidence_digest") != _domain_digest(
        "vl64.orbit-heldout-evidence.v1", heldout_sha
    ):
        raise ExternalGroundAdapterError("held-out evidence digest does not match supplied frames")

    observations: list[ObservationEnvelope] = []
    for split, samples in (("training", training), ("heldout", heldout)):
        for index, frame in enumerate(samples):
            observations.append(ObservationEnvelope(
                target_id=target_id,
                source_revision=source_revision,
                observer_id="vl64.span-interpreter",
                observer_version="vl64.compressive-orbit-ground.v1",
                source_digest=_sha256(frame),
                source_locator={"kind": "snapshot", "split": split, "index": index},
                value={"encoding": "base64", "data": base64.b64encode(frame).decode("ascii")},
                units="bytes",
            ))

    fit_digests = tuple(item.observation_digest for item in observations[:len(training)])
    validation_digests = tuple(item.observation_digest for item in observations[len(training):])
    model = ModelEnvelope(
        model_id=str(ground.get("ground_digest")),
        version="1",
        target_id=target_id,
        model_class="fixed-template-modular-affine-byte-orbit",
        domain={
            "modulus": modulus,
            "interpreter": dict(interpreter),
            "template_length": template_length,
            "state_type": "bounded-integer",
        },
        semantics={
            "transition": "x_next = (a*x + b) mod modulus",
            "a": a,
            "b": b,
            "initial_state": values[0],
            "template_b64": ground["template_b64"],
            "training_frames": len(training),
            "heldout_frames": len(heldout),
            "future_states_proven": False,
        },
        assumptions=(
            "the interpreted span is the only changing region in the supplied snapshots",
            "the declared affine transition applies only within the observed finite validation scope",
        ),
        fit_observation_digests=fit_digests,
        validation_observation_digests=validation_digests,
        ground_digest=supplied_digest,
        origin={
            "repository": source_repository,
            "path": source_path,
            "revision": source_revision,
            "descriptor_schema": ground["schema"],
        },
        status="fitted",
    )
    verification = VerificationRecord(
        subject_digest=model.model_digest,
        verifier_id="intelligent-emulation.vl64-affine-import",
        verifier_version="1",
        method="independent-fixed-template-affine-replay",
        outcome=VerificationOutcome.SUPPORTED,
        scope={
            "claim": "descriptor reconstructs supplied snapshots and affine law predicts supplied transitions",
            "training_frames": len(training),
            "heldout_frames": len(heldout),
            "future_states_proven": False,
        },
        evidence_digests=tuple(item.observation_digest for item in observations),
        assumptions=model.assumptions,
    )
    return GroundImportResult(
        source_schema="vl64.compressive-orbit-ground.v1",
        model=model,
        observations=tuple(observations),
        verification=verification,
    )
