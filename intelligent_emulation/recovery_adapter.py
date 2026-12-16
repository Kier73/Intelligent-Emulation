"""FileVisor recovery-envelope importer and normalized checkpoint projection.

This adapter verifies the nested FileVisor envelope digests and preserves its
recovery planes. It does not claim that the external journal, artifact store,
remote sources, backend, or current authority have been revalidated.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Mapping

from .interchange import InterchangeError
from .kernel import canonical_bytes, digest


FILEVISOR_RECOVERY_SCHEMA = "filevisor.recovery-envelope.v2"
FILEVISOR_SESSION_SCHEMA = "filevisor.session-checkpoint.v1"
FILEVISOR_JOURNAL_SCHEMA = "filevisor.journal-checkpoint.v1"
FILEVISOR_ARTIFACT_SCHEMA = "filevisor.artifact-ref.v1"
RECOVERY_CHECKPOINT_SCHEMA = "intelligent_emulation.recovery-checkpoint.v1"
_HEX = re.compile(r"^[0-9a-f]{64}$")


class RecoveryAdapterError(InterchangeError):
    """A FileVisor recovery envelope is malformed or fails integrity checks."""


def _filevisor_digest(domain: str, value: Any) -> str:
    return hashlib.sha256(domain.encode("ascii") + b"\\x00" + canonical_bytes(value)).hexdigest()


def _require_text(value: Any, label: str) -> str:
    if type(value) is not str or not value.strip():
        raise RecoveryAdapterError(f"{label} must be non-empty text")
    return value


def _require_digest(value: Any, label: str) -> str:
    if type(value) is not str or not _HEX.fullmatch(value):
        raise RecoveryAdapterError(f"{label} must be a lowercase SHA-256 digest")
    return value


def _freeze(value: Any, label: str) -> Any:
    if isinstance(value, Mapping):
        if any(type(key) is not str for key in value):
            raise RecoveryAdapterError(f"{label} keys must be strings")
        return MappingProxyType({key: _freeze(item, label) for key, item in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(item, label) for item in value)
    try:
        canonical_bytes(value)
    except Exception as exc:
        raise RecoveryAdapterError(f"{label} must contain canonical JSON values") from exc
    return value


def _thaw(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {key: _thaw(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_thaw(item) for item in value]
    return value


def _verify_artifact_ref(value: Any, label: str) -> dict[str, Any]:
    fields = {"schema", "sha256", "byte_count"}
    if not isinstance(value, Mapping) or set(value) != fields:
        raise RecoveryAdapterError(f"{label} artifact reference schema mismatch")
    if value["schema"] != FILEVISOR_ARTIFACT_SCHEMA:
        raise RecoveryAdapterError(f"{label} artifact reference version is unsupported")
    _require_digest(value["sha256"], f"{label}.sha256")
    if type(value["byte_count"]) is not int or value["byte_count"] < 0:
        raise RecoveryAdapterError(f"{label}.byte_count must be a non-negative integer")
    return dict(value)


def _verify_journal_checkpoint(value: Any) -> dict[str, Any]:
    fields = {
        "schema", "data_offset", "index_offset", "sequence",
        "last_time", "previous_receipt", "digest",
    }
    if not isinstance(value, Mapping) or set(value) != fields:
        raise RecoveryAdapterError("FileVisor journal checkpoint schema mismatch")
    if value["schema"] != FILEVISOR_JOURNAL_SCHEMA:
        raise RecoveryAdapterError("unsupported FileVisor journal checkpoint schema")
    for name in ("data_offset", "index_offset", "sequence", "last_time"):
        if type(value[name]) is not int or value[name] < 0:
            raise RecoveryAdapterError(f"journal checkpoint {name} must be a non-negative integer")
    _require_digest(value["previous_receipt"], "journal.previous_receipt")
    _require_digest(value["digest"], "journal.digest")
    body = {key: item for key, item in value.items() if key != "digest"}
    if hashlib.sha256(canonical_bytes(body)).hexdigest() != value["digest"]:
        raise RecoveryAdapterError("FileVisor journal checkpoint digest mismatch")
    return dict(value)


def _verify_source_pins(value: Any) -> tuple[dict[str, Any], ...]:
    fields = {"source_id", "revision_id", "strength", "etag", "last_modified", "size"}
    if not isinstance(value, list):
        raise RecoveryAdapterError("source_pins must be an array")
    pins = []
    seen = set()
    for index, raw in enumerate(value):
        if not isinstance(raw, Mapping) or set(raw) != fields:
            raise RecoveryAdapterError(f"source pin {index} schema mismatch")
        source_id = _require_digest(raw["source_id"], f"source_pins[{index}].source_id")
        _require_digest(raw["revision_id"], f"source_pins[{index}].revision_id")
        if source_id in seen:
            raise RecoveryAdapterError("duplicate source pin identity")
        seen.add(source_id)
        if raw["strength"] not in {"strong", "weak", "unknown"}:
            raise RecoveryAdapterError("source pin revision strength is invalid")
        if raw["size"] is not None and (type(raw["size"]) is not int or raw["size"] < 0):
            raise RecoveryAdapterError("source pin size is invalid")
        if raw["etag"] is not None and type(raw["etag"]) is not str:
            raise RecoveryAdapterError("source pin ETag is invalid")
        if raw["last_modified"] is not None and type(raw["last_modified"]) is not str:
            raise RecoveryAdapterError("source pin last-modified value is invalid")
        pins.append(dict(raw))
    if [item["source_id"] for item in pins] != sorted(item["source_id"] for item in pins):
        raise RecoveryAdapterError("source pins are not in canonical source-id order")
    return tuple(pins)


def _verify_operations(value: Any) -> tuple[dict[str, Any], ...]:
    fields = {"operation_id", "descriptor_digest", "descriptor", "status", "result"}
    if not isinstance(value, list):
        raise RecoveryAdapterError("operations must be an array")
    operations = []
    seen = set()
    for index, raw in enumerate(value):
        if not isinstance(raw, Mapping) or set(raw) != fields:
            raise RecoveryAdapterError(f"operation {index} projection schema mismatch")
        operation_id = _require_digest(raw["operation_id"], f"operations[{index}].operation_id")
        descriptor_digest = _require_digest(
            raw["descriptor_digest"], f"operations[{index}].descriptor_digest"
        )
        descriptor = raw["descriptor"]
        if not isinstance(descriptor, Mapping):
            raise RecoveryAdapterError(f"operation {index} descriptor must be an object")
        if _filevisor_digest("filevisor.operation-descriptor.v1", dict(descriptor)) != descriptor_digest:
            raise RecoveryAdapterError(f"operation {index} descriptor digest mismatch")
        if operation_id in seen:
            raise RecoveryAdapterError("duplicate operation identity")
        seen.add(operation_id)
        status = raw["status"]
        if status not in {"prepared", "committed", "published"}:
            raise RecoveryAdapterError(f"operation {index} has an unknown lifecycle status")
        result = raw["result"]
        if status == "prepared":
            if result is not None:
                raise RecoveryAdapterError("prepared operation cannot carry a committed result")
        else:
            _verify_artifact_ref(result, f"operation {index}.result")
        operations.append(dict(raw))
    if [item["operation_id"] for item in operations] != sorted(
        item["operation_id"] for item in operations
    ):
        raise RecoveryAdapterError("operation projection is not in canonical identity order")
    return tuple(operations)


def _verify_event_projection(value: Any, *, kind: str, label: str) -> tuple[dict[str, Any], ...]:
    if not isinstance(value, list):
        raise RecoveryAdapterError(f"{label} must be an array")
    events = []
    for index, event in enumerate(value):
        if not isinstance(event, Mapping) or event.get("kind") != kind:
            raise RecoveryAdapterError(f"{label}[{index}] has an unexpected event kind")
        if kind == "observation.recorded" and not isinstance(event.get("record"), Mapping):
            raise RecoveryAdapterError(f"{label}[{index}] is missing its observation record")
        if kind == "duckdb.observation.reused" and not isinstance(event.get("use"), Mapping):
            raise RecoveryAdapterError(f"{label}[{index}] is missing its reuse description")
        events.append(dict(event))
    return tuple(events)


@dataclass(frozen=True, slots=True)
class RecoveryCheckpointEnvelope:
    """Normalized, integrity-bound recovery projection; not a restore authorization."""

    source_schema: str
    source_envelope_digest: str
    session_id: str
    interpreter: str
    backend_fingerprint: str
    logical_time: int
    journal_checkpoint: Mapping[str, Any]
    snapshot_ref: Mapping[str, Any]
    source_pins: tuple[Mapping[str, Any], ...]
    cursors: Mapping[str, Any]
    operations: tuple[Mapping[str, Any], ...]
    observations: tuple[Mapping[str, Any], ...]
    observation_uses: tuple[Mapping[str, Any], ...]
    origin: Mapping[str, Any]
    checkpoint_digest: str = ""
    schema: str = RECOVERY_CHECKPOINT_SCHEMA

    def __post_init__(self) -> None:
        if self.schema != RECOVERY_CHECKPOINT_SCHEMA:
            raise RecoveryAdapterError(f"unsupported normalized recovery schema: {self.schema}")
        if self.source_schema != FILEVISOR_RECOVERY_SCHEMA:
            raise RecoveryAdapterError("unsupported source recovery schema")
        _require_digest(self.source_envelope_digest, "source_envelope_digest")
        _require_text(self.session_id, "session_id")
        _require_text(self.interpreter, "interpreter")
        _require_digest(self.backend_fingerprint, "backend_fingerprint")
        if type(self.logical_time) is not int or self.logical_time < 0:
            raise RecoveryAdapterError("logical_time must be a non-negative integer")
        journal = _verify_journal_checkpoint(_thaw(self.journal_checkpoint))
        snapshot = _verify_artifact_ref(_thaw(self.snapshot_ref), "snapshot")
        pins = _verify_source_pins([_thaw(item) for item in self.source_pins])
        operations = _verify_operations([_thaw(item) for item in self.operations])
        observations = _verify_event_projection(
            [_thaw(item) for item in self.observations],
            kind="observation.recorded", label="observations",
        )
        observation_uses = _verify_event_projection(
            [_thaw(item) for item in self.observation_uses],
            kind="duckdb.observation.reused", label="observation_uses",
        )
        if not isinstance(self.cursors, Mapping):
            raise RecoveryAdapterError("cursors must be a mapping")
        if not isinstance(self.origin, Mapping):
            raise RecoveryAdapterError("origin must be a mapping")
        for field_name in ("repository", "path", "revision"):
            _require_text(self.origin.get(field_name), f"origin.{field_name}")
        if self.origin.get("source_schema") != FILEVISOR_RECOVERY_SCHEMA:
            raise RecoveryAdapterError("origin source schema mismatch")
        object.__setattr__(self, "journal_checkpoint", _freeze(journal, "journal_checkpoint"))
        object.__setattr__(self, "snapshot_ref", _freeze(snapshot, "snapshot_ref"))
        object.__setattr__(self, "source_pins", tuple(_freeze(item, "source_pin") for item in pins))
        object.__setattr__(self, "cursors", _freeze(self.cursors, "cursors"))
        object.__setattr__(self, "operations", tuple(_freeze(item, "operation") for item in operations))
        object.__setattr__(self, "observations", tuple(_freeze(item, "observation") for item in observations))
        object.__setattr__(self, "observation_uses", tuple(_freeze(item, "observation_use") for item in observation_uses))
        object.__setattr__(self, "origin", _freeze(self.origin, "origin"))
        expected = digest(self._body())
        if self.checkpoint_digest == "":
            object.__setattr__(self, "checkpoint_digest", expected)
        elif self.checkpoint_digest != expected:
            raise RecoveryAdapterError("normalized recovery checkpoint digest mismatch")

    def _body(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "source_schema": self.source_schema,
            "source_envelope_digest": self.source_envelope_digest,
            "session_id": self.session_id,
            "interpreter": self.interpreter,
            "backend_fingerprint": self.backend_fingerprint,
            "logical_time": self.logical_time,
            "journal_checkpoint": _thaw(self.journal_checkpoint),
            "snapshot_ref": _thaw(self.snapshot_ref),
            "source_pins": [_thaw(item) for item in self.source_pins],
            "cursors": _thaw(self.cursors),
            "operations": [_thaw(item) for item in self.operations],
            "observations": [_thaw(item) for item in self.observations],
            "observation_uses": [_thaw(item) for item in self.observation_uses],
            "origin": _thaw(self.origin),
        }

    def to_dict(self) -> dict[str, Any]:
        return {**self._body(), "checkpoint_digest": self.checkpoint_digest}

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "RecoveryCheckpointEnvelope":
        fields = {
            "schema", "source_schema", "source_envelope_digest", "session_id",
            "interpreter", "backend_fingerprint", "logical_time",
            "journal_checkpoint", "snapshot_ref", "source_pins", "cursors",
            "operations", "observations", "observation_uses", "origin",
            "checkpoint_digest",
        }
        if not isinstance(value, Mapping) or set(value) != fields:
            raise RecoveryAdapterError("normalized recovery checkpoint schema mismatch")
        return cls(
            schema=value["schema"],
            source_schema=value["source_schema"],
            source_envelope_digest=value["source_envelope_digest"],
            session_id=value["session_id"],
            interpreter=value["interpreter"],
            backend_fingerprint=value["backend_fingerprint"],
            logical_time=value["logical_time"],
            journal_checkpoint=value["journal_checkpoint"],
            snapshot_ref=value["snapshot_ref"],
            source_pins=tuple(value["source_pins"]),
            cursors=value["cursors"],
            operations=tuple(value["operations"]),
            observations=tuple(value["observations"]),
            observation_uses=tuple(value["observation_uses"]),
            origin=value["origin"],
            checkpoint_digest=value["checkpoint_digest"],
        )

    @property
    def pending_publication_ids(self) -> tuple[str, ...]:
        return tuple(item["operation_id"] for item in self.operations if item["status"] == "committed")

    @property
    def prepared_operation_ids(self) -> tuple[str, ...]:
        return tuple(item["operation_id"] for item in self.operations if item["status"] == "prepared")

    @property
    def published_operation_ids(self) -> tuple[str, ...]:
        return tuple(item["operation_id"] for item in self.operations if item["status"] == "published")

    @property
    def restore_status(self) -> str:
        return "integrity-verified-only"

    @property
    def source_revalidation_required(self) -> bool:
        return True

    @property
    def journal_prefix_verification_required(self) -> bool:
        return True

    @property
    def artifact_availability_unverified(self) -> bool:
        return True

    @property
    def backend_rebind_required(self) -> bool:
        return True

    @property
    def authority_reauthorization_required(self) -> bool:
        return True


def import_filevisor_recovery_envelope(
    document: Mapping[str, Any],
    *,
    source_revision: str,
    source_repository: str = "Kier73/FileVisor",
    source_path: str = "src/filevisor/recovery.py",
) -> RecoveryCheckpointEnvelope:
    """Verify FileVisor v2 envelope/session/journal/operation digests and normalize it.

    This does not have access to FileVisor's journal files, artifact store, remote
    sources, backend factory, lineage authority, or current authorization state.
    Those checks remain mandatory before a caller resumes the runtime.
    """
    if not isinstance(document, Mapping):
        raise RecoveryAdapterError("FileVisor recovery envelope must be an object")
    fields = {"schema", "session", "operations", "observations", "observation_uses", "envelope_digest"}
    if set(document) != fields or document.get("schema") != FILEVISOR_RECOVERY_SCHEMA:
        raise RecoveryAdapterError("unsupported FileVisor recovery envelope schema")

    session = document["session"]
    session_fields = {
        "schema", "session_id", "interpreter", "backend_fingerprint", "journal",
        "snapshot", "source_pins", "cursors", "logical_time", "checkpoint_digest",
    }
    if not isinstance(session, Mapping) or set(session) != session_fields:
        raise RecoveryAdapterError("FileVisor session checkpoint schema mismatch")
    if session["schema"] != FILEVISOR_SESSION_SCHEMA:
        raise RecoveryAdapterError("unsupported FileVisor session checkpoint schema")

    journal = _verify_journal_checkpoint(session["journal"])
    snapshot = _verify_artifact_ref(session["snapshot"], "session.snapshot")
    pins = _verify_source_pins(session["source_pins"])
    _require_text(session["session_id"], "session_id")
    _require_text(session["interpreter"], "interpreter")
    _require_digest(session["backend_fingerprint"], "backend_fingerprint")
    if type(session["logical_time"]) is not int or session["logical_time"] < 0:
        raise RecoveryAdapterError("session logical_time must be a non-negative integer")
    if not isinstance(session["cursors"], Mapping):
        raise RecoveryAdapterError("session cursors must be an object")
    _require_digest(session["checkpoint_digest"], "session.checkpoint_digest")

    session_body = {
        "schema": session["schema"],
        "session_id": session["session_id"],
        "interpreter": session["interpreter"],
        "backend_fingerprint": session["backend_fingerprint"],
        "journal": journal,
        "snapshot": snapshot,
        "source_pins": list(pins),
        "cursors": dict(session["cursors"]),
        "logical_time": session["logical_time"],
    }
    if _filevisor_digest(FILEVISOR_SESSION_SCHEMA, session_body) != session["checkpoint_digest"]:
        raise RecoveryAdapterError("FileVisor session checkpoint digest mismatch")

    operations = _verify_operations(document["operations"])
    observations = _verify_event_projection(
        document["observations"], kind="observation.recorded", label="observations"
    )
    observation_uses = _verify_event_projection(
        document["observation_uses"], kind="duckdb.observation.reused", label="observation_uses"
    )
    outer_body = {
        "schema": document["schema"],
        "session": dict(session),
        "operations": [_thaw(_freeze(item, "operation")) for item in operations],
        "observations": [_thaw(_freeze(item, "observation")) for item in observations],
        "observation_uses": [_thaw(_freeze(item, "observation_use")) for item in observation_uses],
    }
    envelope_digest = _require_digest(document["envelope_digest"], "envelope_digest")
    if _filevisor_digest(FILEVISOR_RECOVERY_SCHEMA, outer_body) != envelope_digest:
        raise RecoveryAdapterError("FileVisor recovery envelope digest mismatch")

    _require_text(source_revision, "source_revision")
    _require_text(source_repository, "source_repository")
    _require_text(source_path, "source_path")
    return RecoveryCheckpointEnvelope(
        source_schema=FILEVISOR_RECOVERY_SCHEMA,
        source_envelope_digest=envelope_digest,
        session_id=session["session_id"],
        interpreter=session["interpreter"],
        backend_fingerprint=session["backend_fingerprint"],
        logical_time=session["logical_time"],
        journal_checkpoint=journal,
        snapshot_ref=snapshot,
        source_pins=pins,
        cursors=dict(session["cursors"]),
        operations=operations,
        observations=observations,
        observation_uses=observation_uses,
        origin={
            "repository": source_repository,
            "path": source_path,
            "revision": source_revision,
            "source_schema": FILEVISOR_RECOVERY_SCHEMA,
        },
    )


__all__ = [
    "RecoveryAdapterError",
    "RecoveryCheckpointEnvelope",
    "import_filevisor_recovery_envelope",
]
