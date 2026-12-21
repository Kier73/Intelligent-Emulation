"""Readiness gate joining FileVisor and E-CPU recovery checkpoints.

The gate never restores a process, replays an operation, publishes a result,
resolves a route, or grants authority. It makes the native recovery
preconditions explicit and evaluates caller-supplied live checks.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from .ecpu_checkpoint_adapter import ECPUNavigableCheckpointEnvelope
from .interchange import InterchangeError
from .kernel import digest
from .recovery_adapter import RecoveryCheckpointEnvelope


SCHEMA = "intelligent_emulation.recovery-continuity-gate.v1"


class RecoveryContinuityError(InterchangeError):
    """Invalid recovery checkpoint pairing or live precondition report."""


@dataclass(frozen=True, slots=True)
class RecoveryContinuityAssessment:
    gate_digest: str
    status: str
    passed_checks: tuple[str, ...]
    failed_checks: tuple[str, ...]
    missing_checks: tuple[str, ...]
    native_restore_may_be_attempted: bool
    authority_granted: bool
    restore_performed: bool
    pending_publication_ids: tuple[str, ...]
    retry_operation: str
    replay_policy: str
    schema: str = "intelligent_emulation.recovery-continuity-assessment.v1"

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "gate_digest": self.gate_digest,
            "status": self.status,
            "passed_checks": list(self.passed_checks),
            "failed_checks": list(self.failed_checks),
            "missing_checks": list(self.missing_checks),
            "native_restore_may_be_attempted": self.native_restore_may_be_attempted,
            "authority_granted": self.authority_granted,
            "restore_performed": self.restore_performed,
            "pending_publication_ids": list(self.pending_publication_ids),
            "retry_operation": self.retry_operation,
            "replay_policy": self.replay_policy,
        }


@dataclass(frozen=True, slots=True)
class RecoveryContinuityGate:
    """A digest-bound plan of required live checks for a paired recovery cut."""

    filevisor_checkpoint_digest: str
    ecpu_checkpoint_digest: str
    pending_publication_ids: tuple[str, ...]
    retry_operation: str
    source_revision_refs: Mapping[str, Any]
    required_checks: tuple[str, ...]
    schema: str = SCHEMA

    @classmethod
    def from_checkpoints(
        cls,
        filevisor: RecoveryCheckpointEnvelope,
        ecpu: ECPUNavigableCheckpointEnvelope,
    ) -> "RecoveryContinuityGate":
        if not isinstance(filevisor, RecoveryCheckpointEnvelope):
            raise RecoveryContinuityError("filevisor must be a verified RecoveryCheckpointEnvelope")
        if not isinstance(ecpu, ECPUNavigableCheckpointEnvelope):
            raise RecoveryContinuityError("ecpu must be a verified ECPUNavigableCheckpointEnvelope")
        if filevisor.restore_status != "integrity-verified-only":
            raise RecoveryContinuityError("FileVisor checkpoint is not integrity-verified-only")
        if ecpu.restore_status != "integrity-verified-only":
            raise RecoveryContinuityError("E-CPU checkpoint is not integrity-verified-only")

        checks = [
            "filevisor.source_revision_revalidation",
            "filevisor.journal_prefix_verification",
            "filevisor.artifact_availability_verification",
            "filevisor.backend_rebinding",
            "filevisor.authority_reauthorization",
            "ecpu.current_receiver_authorization",
            "ecpu.live_route_resolution",
            "ecpu.empty_replacement_transports",
            "ecpu.retry_identity_revalidation",
        ]
        if ecpu.has_computation_dag:
            checks.append("ecpu.computation_dag_frontier_revalidation")

        refs = {
            "filevisor": {
                "repository": filevisor.origin["repository"],
                "path": filevisor.origin["path"],
                "revision": filevisor.origin["revision"],
                "source_pins": [
                    {
                        "source_id": item["source_id"],
                        "revision_id": item["revision_id"],
                        "strength": item["strength"],
                    }
                    for item in filevisor.source_pins
                ],
            },
            "ecpu": {
                "repository": ecpu.origin["repository"],
                "path": ecpu.origin["path"],
                "revision": ecpu.origin["revision"],
                "capture_mode": ecpu.capture_mode,
                "state_version": ecpu.state_version,
            },
        }
        return cls(
            filevisor_checkpoint_digest=filevisor.checkpoint_digest,
            ecpu_checkpoint_digest=ecpu.checkpoint_digest,
            pending_publication_ids=filevisor.pending_publication_ids,
            retry_operation=ecpu.retry_operation,
            source_revision_refs=refs,
            required_checks=tuple(checks),
        )

    def __post_init__(self) -> None:
        if self.schema != SCHEMA:
            raise RecoveryContinuityError("unsupported recovery continuity schema")
        for value, label in (
            (self.filevisor_checkpoint_digest, "filevisor_checkpoint_digest"),
            (self.ecpu_checkpoint_digest, "ecpu_checkpoint_digest"),
        ):
            if type(value) is not str or len(value) != 64:
                raise RecoveryContinuityError(f"{label} must be a SHA-256 digest")
            try:
                bytes.fromhex(value)
            except ValueError as exc:
                raise RecoveryContinuityError(f"{label} must be hexadecimal") from exc
            if value.lower() != value:
                raise RecoveryContinuityError(f"{label} must be lowercase hexadecimal")
        if any(type(item) is not str or not item for item in self.pending_publication_ids):
            raise RecoveryContinuityError("pending publication IDs must be non-empty strings")
        if len(self.pending_publication_ids) != len(set(self.pending_publication_ids)):
            raise RecoveryContinuityError("pending publication IDs must be unique")
        if type(self.retry_operation) is not str or not self.retry_operation:
            raise RecoveryContinuityError("retry_operation must be non-empty text")
        if not isinstance(self.source_revision_refs, Mapping):
            raise RecoveryContinuityError("source_revision_refs must be a mapping")
        checks = tuple(self.required_checks)
        if not checks or any(type(item) is not str or not item for item in checks):
            raise RecoveryContinuityError("required_checks must contain non-empty names")
        if len(checks) != len(set(checks)):
            raise RecoveryContinuityError("required_checks must be unique")
        object.__setattr__(self, "pending_publication_ids", tuple(self.pending_publication_ids))
        object.__setattr__(self, "required_checks", checks)

    def _body(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "filevisor_checkpoint_digest": self.filevisor_checkpoint_digest,
            "ecpu_checkpoint_digest": self.ecpu_checkpoint_digest,
            "pending_publication_ids": list(self.pending_publication_ids),
            "retry_operation": self.retry_operation,
            "source_revision_refs": dict(self.source_revision_refs),
            "required_checks": list(self.required_checks),
            "replay_policy": "publish-committed-results-without-reexecuting-effects",
            "authority_policy": "native-runtime-must-reauthorize",
        }

    @property
    def gate_digest(self) -> str:
        return digest(self._body())

    def to_dict(self) -> dict[str, Any]:
        return {**self._body(), "gate_digest": self.gate_digest}

    def evaluate(self, results: Mapping[str, bool]) -> RecoveryContinuityAssessment:
        """Evaluate live checks; this does not invoke either native restore path."""
        if not isinstance(results, Mapping):
            raise RecoveryContinuityError("live check results must be a mapping")
        unknown = set(results) - set(self.required_checks)
        if unknown:
            raise RecoveryContinuityError(
                "unknown live checks: " + ", ".join(sorted(unknown))
            )
        if any(type(value) is not bool for value in results.values()):
            raise RecoveryContinuityError("live check results must be exact booleans")

        passed = tuple(sorted(key for key, value in results.items() if value is True))
        failed = tuple(sorted(key for key, value in results.items() if value is False))
        missing = tuple(sorted(set(self.required_checks) - set(results)))
        if failed:
            status = "blocked"
        elif missing:
            status = "incomplete"
        else:
            status = "ready-for-native-restore"

        return RecoveryContinuityAssessment(
            gate_digest=self.gate_digest,
            status=status,
            passed_checks=passed,
            failed_checks=failed,
            missing_checks=missing,
            native_restore_may_be_attempted=(status == "ready-for-native-restore"),
            authority_granted=False,
            restore_performed=False,
            pending_publication_ids=self.pending_publication_ids,
            retry_operation=self.retry_operation,
            replay_policy="publish-committed-results-without-reexecuting-effects",
        )


__all__ = [
    "RecoveryContinuityError",
    "RecoveryContinuityAssessment",
    "RecoveryContinuityGate",
]
