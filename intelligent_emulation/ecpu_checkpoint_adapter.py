"""Importer for E-CPU's navigable computation checkpoint.

The adapter verifies the immutable checkpoint envelope and exposes its route,
retry, and DAG metadata. Native E-CPU restore remains responsible for current
receiver authorization, live route resolution, and transport rebinding.
"""
from __future__ import annotations

import hashlib
import hmac
import re
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Mapping

from .interchange import InterchangeError
from .kernel import canonical_bytes, digest


ECPU_CHECKPOINT_FORMAT = "mailcpu-navigable-computation-checkpoint-v1"
ECPU_CHECKPOINT_SCHEMA = "intelligent_emulation.ecpu-navigable-checkpoint.v1"
_HEX = re.compile(r"^[0-9a-f]{64}$")

_STATE_FIELDS_V1 = {
    "version", "session", "client_request_channel", "client_response_channel",
    "catalogue", "route_request", "route_result", "retry_event",
}
_STATE_FIELDS_V2 = _STATE_FIELDS_V1 | {"capture_mode"}
_STATE_FIELDS_V3 = _STATE_FIELDS_V2 | {"computation_dag"}


class ECPUCheckpointAdapterError(InterchangeError):
    """An E-CPU navigable computation checkpoint is invalid or unsupported."""


def _text(value: Any, label: str) -> str:
    if type(value) is not str or not value.strip():
        raise ECPUCheckpointAdapterError(f"{label} must be non-empty text")
    return value


def _validate_state(state: Mapping[str, Any], version: int) -> str:
    if version == 1:
        valid = set(state) == _STATE_FIELDS_V1
        capture_mode = "legacy-quiescent"
    elif version == 2:
        valid = set(state) == _STATE_FIELDS_V2 and state.get("capture_mode") == "inflight"
        capture_mode = "inflight"
    elif version == 3:
        raw_mode = state.get("capture_mode")
        valid = (
            set(state) == _STATE_FIELDS_V3
            and type(raw_mode) is str
            and raw_mode in {"inflight", "quiescent"}
        )
        capture_mode = raw_mode if type(raw_mode) is str else ""
    else:
        valid = False
        capture_mode = ""
    if not valid:
        raise ECPUCheckpointAdapterError("E-CPU checkpoint state version or fields are invalid")
    for field_name in (
        "session", "client_request_channel", "client_response_channel",
        "catalogue", "route_request", "route_result", "retry_event",
    ):
        if not isinstance(state.get(field_name), Mapping):
            raise ECPUCheckpointAdapterError(f"E-CPU checkpoint {field_name} must be an object")
    route = state["route_result"]
    if route.get("status") != "found" or route.get("authoritative") is not False:
        raise ECPUCheckpointAdapterError("checkpoint route must be FOUND and explicitly non-authoritative")
    retry = state["retry_event"]
    if not isinstance(retry.get("request"), Mapping):
        raise ECPUCheckpointAdapterError("checkpoint retry event is missing its request")
    _text(retry["request"].get("operation"), "retry_event.request.operation")
    if version == 3 and not isinstance(state.get("computation_dag"), Mapping):
        raise ECPUCheckpointAdapterError("version 3 checkpoint requires a computation DAG object")
    return capture_mode


def _freeze(value: Any, label: str) -> Any:
    if isinstance(value, Mapping):
        if any(type(key) is not str for key in value):
            raise ECPUCheckpointAdapterError(f"{label} keys must be strings")
        return MappingProxyType({key: _freeze(item, label) for key, item in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(item, label) for item in value)
    try:
        canonical_bytes(value)
    except Exception as exc:
        raise ECPUCheckpointAdapterError(f"{label} must contain canonical JSON values") from exc
    return value


def _thaw(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {key: _thaw(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_thaw(item) for item in value]
    return value


@dataclass(frozen=True, slots=True)
class ECPUNavigableCheckpointEnvelope:
    """Integrity-bound projection of a route-aware E-CPU checkpoint."""

    source_format: str
    source_digest: str
    state_version: int
    capture_mode: str
    state: Mapping[str, Any]
    origin: Mapping[str, Any]
    checkpoint_digest: str = ""
    schema: str = ECPU_CHECKPOINT_SCHEMA

    def __post_init__(self) -> None:
        if self.schema != ECPU_CHECKPOINT_SCHEMA:
            raise ECPUCheckpointAdapterError("unsupported normalized E-CPU checkpoint schema")
        if self.source_format != ECPU_CHECKPOINT_FORMAT:
            raise ECPUCheckpointAdapterError("unsupported E-CPU source checkpoint format")
        if type(self.source_digest) is not str or not _HEX.fullmatch(self.source_digest):
            raise ECPUCheckpointAdapterError("source_digest must be a lowercase SHA-256 digest")
        if type(self.state_version) is not int or self.state_version not in {1, 2, 3}:
            raise ECPUCheckpointAdapterError("unsupported E-CPU checkpoint state version")
        if type(self.capture_mode) is not str or self.capture_mode not in {"quiescent", "inflight", "legacy-quiescent"}:
            raise ECPUCheckpointAdapterError("invalid E-CPU capture mode")
        if not isinstance(self.state, Mapping) or not isinstance(self.origin, Mapping):
            raise ECPUCheckpointAdapterError("state and origin must be mappings")
        normalized_state = _thaw(self.state)
        expected_mode = _validate_state(normalized_state, self.state_version)
        if expected_mode != self.capture_mode:
            raise ECPUCheckpointAdapterError("capture mode does not match checkpoint state")
        expected_source_digest = hashlib.sha256(canonical_bytes(normalized_state)).hexdigest()
        if not hmac.compare_digest(expected_source_digest, self.source_digest):
            raise ECPUCheckpointAdapterError("source digest does not match E-CPU checkpoint state")
        for field_name in ("repository", "path", "revision"):
            _text(self.origin.get(field_name), f"origin.{field_name}")
        object.__setattr__(self, "state", _freeze(self.state, "state"))
        object.__setattr__(self, "origin", _freeze(self.origin, "origin"))
        expected = digest(self._body())
        if self.checkpoint_digest == "":
            object.__setattr__(self, "checkpoint_digest", expected)
        elif self.checkpoint_digest != expected:
            raise ECPUCheckpointAdapterError("normalized E-CPU checkpoint digest mismatch")

    def _body(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "source_format": self.source_format,
            "source_digest": self.source_digest,
            "state_version": self.state_version,
            "capture_mode": self.capture_mode,
            "state": _thaw(self.state),
            "origin": _thaw(self.origin),
        }

    def to_dict(self) -> dict[str, Any]:
        return {**self._body(), "checkpoint_digest": self.checkpoint_digest}

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "ECPUNavigableCheckpointEnvelope":
        fields = {
            "schema", "source_format", "source_digest", "state_version",
            "capture_mode", "state", "origin", "checkpoint_digest",
        }
        if not isinstance(value, Mapping) or set(value) != fields:
            raise ECPUCheckpointAdapterError("normalized E-CPU checkpoint fields mismatch")
        return cls(
            schema=value["schema"],
            source_format=value["source_format"],
            source_digest=value["source_digest"],
            state_version=value["state_version"],
            capture_mode=value["capture_mode"],
            state=value["state"],
            origin=value["origin"],
            checkpoint_digest=value["checkpoint_digest"],
        )

    @property
    def route_status(self) -> str:
        return self.state["route_result"]["status"]

    @property
    def route_authoritative(self) -> bool:
        return self.state["route_result"]["authoritative"]

    @property
    def retry_operation(self) -> str:
        return self.state["retry_event"]["request"]["operation"]

    @property
    def has_computation_dag(self) -> bool:
        return "computation_dag" in self.state

    @property
    def restore_status(self) -> str:
        return "integrity-verified-only"

    @property
    def current_receiver_authorization_required(self) -> bool:
        return True

    @property
    def live_route_resolution_required(self) -> bool:
        return True

    @property
    def empty_replacement_transports_required(self) -> bool:
        return True

    @property
    def retry_identity_revalidation_required(self) -> bool:
        return True

    @property
    def dag_frontier_revalidation_required(self) -> bool:
        return self.has_computation_dag


def import_ecpu_navigable_checkpoint(
    document: Mapping[str, Any],
    *,
    source_revision: str,
    source_repository: str = "Kier73/E-CPU",
    source_path: str = "mailcpu/navigable_computation_checkpoint.py",
) -> ECPUNavigableCheckpointEnvelope:
    """Verify E-CPU's canonical state digest and exact versioned checkpoint shape."""
    if not isinstance(document, Mapping) or set(document) != {"format", "digest", "state"}:
        raise ECPUCheckpointAdapterError("E-CPU checkpoint envelope fields mismatch")
    if document.get("format") != ECPU_CHECKPOINT_FORMAT:
        raise ECPUCheckpointAdapterError("unsupported E-CPU checkpoint format")
    state = document.get("state")
    if not isinstance(state, Mapping) or type(state.get("version")) is not int:
        raise ECPUCheckpointAdapterError("E-CPU checkpoint state schema is invalid")
    version = state["version"]
    capture_mode = _validate_state(state, version)

    source_digest = hashlib.sha256(canonical_bytes(dict(state))).hexdigest()
    supplied_digest = document.get("digest")
    if type(supplied_digest) is not str or not _HEX.fullmatch(supplied_digest):
        raise ECPUCheckpointAdapterError("E-CPU checkpoint digest is invalid")
    if not hmac.compare_digest(source_digest, supplied_digest):
        raise ECPUCheckpointAdapterError("E-CPU checkpoint state digest mismatch")

    _text(source_revision, "source_revision")
    _text(source_repository, "source_repository")
    _text(source_path, "source_path")
    return ECPUNavigableCheckpointEnvelope(
        source_format=ECPU_CHECKPOINT_FORMAT,
        source_digest=supplied_digest,
        state_version=version,
        capture_mode=capture_mode,
        state=dict(state),
        origin={
            "repository": source_repository,
            "path": source_path,
            "revision": source_revision,
        },
    )


__all__ = [
    "ECPUCheckpointAdapterError",
    "ECPUNavigableCheckpointEnvelope",
    "import_ecpu_navigable_checkpoint",
]
