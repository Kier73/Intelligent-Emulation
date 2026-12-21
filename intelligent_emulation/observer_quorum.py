"""Stage-39-inspired multi-observer quorum with VGI witnesses and E-CPU high-water gates.

This module validates observer receipts; it does not create TLS sessions or
authenticate certificates. Transport authentication remains the observer
daemon/FileVisor responsibility. No majority vote is used: every required
observer must be independent and admissible.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from .interchange import (
    InterchangeError,
    VerificationOutcome,
    VerificationRecord,
)
from .kernel import canonical_bytes
from .model import Evidence


_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_REQUIRED_ISAS = (
    "x86_64_shani",
    "aarch64_qemu",
    "riscv64_qemu",
    "wasm32_wasmtime",
)


class ObserverQuorumError(InterchangeError):
    """Malformed observer, precondition, morphism, or cross-ISA receipt."""


def _sha256(value: Any, label: str) -> str:
    if type(value) is not str or not _SHA256_RE.fullmatch(value):
        raise ObserverQuorumError(f"{label} must be lowercase SHA-256 hex")
    return value


def _text(value: Any, label: str) -> str:
    if type(value) is not str or not value.strip():
        raise ObserverQuorumError(f"{label} must be non-empty text")
    return value


def _u64(value: Any, label: str) -> int:
    if type(value) is not int or not 0 <= value <= 0xFFFFFFFFFFFFFFFF:
        raise ObserverQuorumError(f"{label} must be an unsigned 64-bit integer")
    return value


def _digest(value: Any) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


@dataclass(frozen=True, slots=True)
class PreconditionWitness:
    owner_observer_id: str
    subject_digest: str
    source_revision: str
    epoch: int
    status: str
    witness_digest: str

    @classmethod
    def create(
        cls,
        *,
        owner_observer_id: str,
        subject_digest: str,
        source_revision: str,
        epoch: int,
        status: str = "true",
    ) -> "PreconditionWitness":
        body = {
            "schema": "vgi.observer-precondition.v1",
            "owner_observer_id": owner_observer_id,
            "subject_digest": subject_digest,
            "source_revision": source_revision,
            "epoch": epoch,
            "status": status,
        }
        return cls(
            owner_observer_id=owner_observer_id,
            subject_digest=subject_digest,
            source_revision=source_revision,
            epoch=epoch,
            status=status,
            witness_digest=_digest(body),
        )

    def payload(self) -> dict[str, Any]:
        return {
            "schema": "vgi.observer-precondition.v1",
            "owner_observer_id": self.owner_observer_id,
            "subject_digest": self.subject_digest,
            "source_revision": self.source_revision,
            "epoch": self.epoch,
            "status": self.status,
        }


@dataclass(frozen=True, slots=True)
class ObserverReceipt:
    observer_id: str
    fault_domain: str
    modality: str
    tls_version: str
    certificate_sha256: str
    ed25519_public_key: str
    source_revision: str
    subject_digest: str
    observation_digest: str
    epoch: int
    precondition: PreconditionWitness
    observation_witness: VerificationRecord


@dataclass(frozen=True, slots=True)
class VGIMorphismWitness:
    source_observer_id: str
    target_observer_id: str
    subject_digest: str
    source_revision: str
    epoch: int
    source_observation_digest: str
    target_observation_digest: str
    witness_digest: str

    @classmethod
    def create(
        cls,
        *,
        source_observer_id: str,
        target_observer_id: str,
        subject_digest: str,
        source_revision: str,
        epoch: int,
        source_observation_digest: str,
        target_observation_digest: str,
    ) -> "VGIMorphismWitness":
        body = {
            "schema": "vgi.ground-morphism-witness.v1",
            "source_observer_id": source_observer_id,
            "target_observer_id": target_observer_id,
            "subject_digest": subject_digest,
            "source_revision": source_revision,
            "epoch": epoch,
            "source_observation_digest": source_observation_digest,
            "target_observation_digest": target_observation_digest,
        }
        return cls(
            source_observer_id=source_observer_id,
            target_observer_id=target_observer_id,
            subject_digest=subject_digest,
            source_revision=source_revision,
            epoch=epoch,
            source_observation_digest=source_observation_digest,
            target_observation_digest=target_observation_digest,
            witness_digest=_digest(body),
        )

    def payload(self) -> dict[str, Any]:
        return {
            "schema": "vgi.ground-morphism-witness.v1",
            "source_observer_id": self.source_observer_id,
            "target_observer_id": self.target_observer_id,
            "subject_digest": self.subject_digest,
            "source_revision": self.source_revision,
            "epoch": self.epoch,
            "source_observation_digest": self.source_observation_digest,
            "target_observation_digest": self.target_observation_digest,
        }


@dataclass(frozen=True, slots=True)
class InquiryPolicy:
    probe_id: str
    observation_cost_ns: int
    interpretation_cost: int
    frontier_gain: int
    admissible: bool


@dataclass(frozen=True, slots=True)
class InquirySelection:
    status: str
    probe_id: str
    observation_cost_ns: int
    interpretation_cost: int
    frontier_gain: int
    blocked_count: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "probe_id": self.probe_id,
            "observation_cost_ns": self.observation_cost_ns,
            "interpretation_cost": self.interpretation_cost,
            "frontier_gain": self.frontier_gain,
            "blocked_count": self.blocked_count,
        }


@dataclass(frozen=True, slots=True)
class QuorumPolicy:
    minimum_observers: int = 3
    require_tls13: bool = True
    require_distinct_fault_domains: bool = True
    require_distinct_modalities: bool = True
    majority_vote_forbidden: bool = True


@dataclass(frozen=True, slots=True)
class QuorumDecision:
    status: str
    reason: str
    subject_digest: str
    source_revision: str
    epoch: int
    distinct_observers: int
    h1_obstructions: int
    inquiry: InquirySelection
    witness_digest: str
    verification: VerificationRecord

    @property
    def admitted(self) -> bool:
        return self.status == "ADMITTED"

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "reason": self.reason,
            "subject_digest": self.subject_digest,
            "source_revision": self.source_revision,
            "epoch": self.epoch,
            "distinct_observers": self.distinct_observers,
            "h1_obstructions": self.h1_obstructions,
            "inquiry": self.inquiry.to_dict(),
            "witness_digest": self.witness_digest,
            "majority_vote_forbidden": True,
            "verifier_counted_as_observer": False,
        }


def _select_inquiry(policies: Sequence[InquiryPolicy]) -> InquirySelection:
    if not isinstance(policies, Sequence) or isinstance(policies, (str, bytes)):
        raise ObserverQuorumError("inquiry policies must be a sequence")
    blocked = 0
    candidates = []
    for policy in policies:
        if not isinstance(policy, InquiryPolicy):
            raise ObserverQuorumError("inquiry policies must contain InquiryPolicy values")
        _text(policy.probe_id, "inquiry probe_id")
        _u64(policy.observation_cost_ns, "inquiry observation_cost_ns")
        _u64(policy.interpretation_cost, "inquiry interpretation_cost")
        _u64(policy.frontier_gain, "inquiry frontier_gain")
        if type(policy.admissible) is not bool:
            raise ObserverQuorumError("inquiry admissible must be a strict boolean")
        if not policy.admissible or policy.frontier_gain == 0:
            blocked += 1
            continue
        candidates.append(policy)
    if not candidates:
        return InquirySelection("NO_COMPLETE_POLICY", "none", 0, 0, 0, blocked)
    chosen = min(
        candidates,
        key=lambda item: (
            item.observation_cost_ns,
            item.interpretation_cost,
            -item.frontier_gain,
            item.probe_id,
        ),
    )
    return InquirySelection(
        "SELECTED",
        chosen.probe_id,
        chosen.observation_cost_ns,
        chosen.interpretation_cost,
        chosen.frontier_gain,
        blocked,
    )


def evaluate_multi_observer_quorum(
    *,
    subject_digest: str,
    expected_source_revision: str,
    epoch: int,
    observers: Sequence[ObserverReceipt],
    morphisms: Sequence[VGIMorphismWitness],
    previous_high_water_epoch: int,
    current_high_water_epoch: int,
    obstruction_evidence: Evidence | None = None,
    obstruction_witnesses: Sequence[VerificationRecord] = (),
    inquiry_policies: Sequence[InquiryPolicy] = (),
    verifier_id: str = "intelligent-emulation.vgi-quorum-verifier",
    policy: QuorumPolicy = QuorumPolicy(),
) -> QuorumDecision:
    """Evaluate a unanimous independent-observer join without majority voting."""
    subject_digest = _sha256(subject_digest, "subject_digest")
    expected_source_revision = _text(expected_source_revision, "expected_source_revision")
    epoch = _u64(epoch, "epoch")
    previous_high_water_epoch = _u64(previous_high_water_epoch, "previous_high_water_epoch")
    current_high_water_epoch = _u64(current_high_water_epoch, "current_high_water_epoch")
    verifier_id = _text(verifier_id, "verifier_id")
    if (
        not isinstance(policy, QuorumPolicy)
        or type(policy.minimum_observers) is not int
        or policy.minimum_observers < 3
        or type(policy.require_tls13) is not bool
        or type(policy.require_distinct_fault_domains) is not bool
        or type(policy.require_distinct_modalities) is not bool
    ):
        raise ObserverQuorumError("quorum policy fields are invalid")
    if policy.majority_vote_forbidden is not True:
        raise ObserverQuorumError("majority voting cannot be enabled for this quorum")

    if not isinstance(observers, Sequence) or isinstance(observers, (str, bytes)):
        raise ObserverQuorumError("observers must be a sequence")
    if not isinstance(morphisms, Sequence) or isinstance(morphisms, (str, bytes)):
        raise ObserverQuorumError("morphisms must be a sequence")
    if len(observers) < policy.minimum_observers:
        return _decision(
            "REFUSED_INSUFFICIENT", "fewer than the required independent observers",
            subject_digest, expected_source_revision, epoch, len({o.observer_id for o in observers if isinstance(o, ObserverReceipt)}),
            0, InquirySelection("NOT_INVOKED", "none", 0, 0, 0, 0), (),
        )

    for observer in observers:
        if not isinstance(observer, ObserverReceipt):
            raise ObserverQuorumError("observers must contain ObserverReceipt values")
        _text(observer.observer_id, "observer_id")
        _text(observer.fault_domain, "fault_domain")
        _text(observer.modality, "modality")
        _sha256(observer.certificate_sha256, "certificate_sha256")
        if type(observer.ed25519_public_key) is not str or not re.fullmatch(r"[0-9a-f]{64}", observer.ed25519_public_key):
            raise ObserverQuorumError("ed25519_public_key must be 32-byte lowercase hex")
        _text(observer.source_revision, "observer.source_revision")
        _sha256(observer.subject_digest, "observer.subject_digest")
        _sha256(observer.observation_digest, "observer.observation_digest")
        _u64(observer.epoch, "observer.epoch")

    observer_ids = [item.observer_id for item in observers]
    fault_domains = [item.fault_domain for item in observers]
    modalities = [item.modality for item in observers]
    certificates = [item.certificate_sha256 for item in observers]
    public_keys = [item.ed25519_public_key for item in observers]
    distinct_observers = len(set(observer_ids))
    if (
        distinct_observers != len(observers)
        or len(set(certificates)) != len(observers)
        or len(set(public_keys)) != len(observers)
        or (policy.require_distinct_fault_domains and len(set(fault_domains)) != len(observers))
        or (policy.require_distinct_modalities and len(set(modalities)) != len(observers))
    ):
        return _decision(
            "REJECTED_CORRELATED_OBSERVERS", "observer identities or independence domains are correlated",
            subject_digest, expected_source_revision, epoch, distinct_observers, 0,
            InquirySelection("NOT_INVOKED", "none", 0, 0, 0, 0), (),
        )
    if verifier_id in set(observer_ids):
        return _decision(
            "REJECTED_CORRELATED_OBSERVERS", "the verifier cannot be counted as an observer",
            subject_digest, expected_source_revision, epoch, distinct_observers, 0,
            InquirySelection("NOT_INVOKED", "none", 0, 0, 0, 0), (),
        )
    if policy.require_tls13 and any(item.tls_version != "TLSv1.3" for item in observers):
        return _decision(
            "REFUSED_INSUFFICIENT", "observer transport is not pinned to TLSv1.3",
            subject_digest, expected_source_revision, epoch, distinct_observers, 0,
            InquirySelection("NOT_INVOKED", "none", 0, 0, 0, 0), (),
        )
    if current_high_water_epoch < previous_high_water_epoch or current_high_water_epoch < epoch:
        return _decision(
            "REJECTED_HIGH_WATER_REGRESSION", "E-CPU high-water epoch regressed or trails the join epoch",
            subject_digest, expected_source_revision, epoch, distinct_observers, 0,
            InquirySelection("NOT_INVOKED", "none", 0, 0, 0, 0), (),
        )

    for observer in observers:
        if observer.source_revision != expected_source_revision or observer.subject_digest != subject_digest or observer.epoch != epoch:
            return _decision(
                "REFUSED_STALE_PIN", "observer source revision, subject, or epoch is stale",
                subject_digest, expected_source_revision, epoch, distinct_observers, 0,
                InquirySelection("NOT_INVOKED", "none", 0, 0, 0, 0), (),
            )
        precondition = observer.precondition
        if (
            not isinstance(precondition, PreconditionWitness)
            or type(precondition.owner_observer_id) is not str
            or type(precondition.subject_digest) is not str
            or type(precondition.source_revision) is not str
            or type(precondition.epoch) is not int
            or type(precondition.status) is not str
            or type(precondition.witness_digest) is not str
            or precondition.owner_observer_id != observer.observer_id
            or precondition.subject_digest != subject_digest
            or precondition.source_revision != expected_source_revision
            or precondition.epoch != epoch
            or precondition.status != "true"
            or precondition.witness_digest != _digest(precondition.payload())
        ):
            return _decision(
                "REJECTED_PRECONDITION_BORROWING", "observer precondition is borrowed, stale, false, or unwitnessed",
                subject_digest, expected_source_revision, epoch, distinct_observers, 0,
                InquirySelection("NOT_INVOKED", "none", 0, 0, 0, 0), (),
            )
        witness = observer.observation_witness
        if (
            not isinstance(witness, VerificationRecord)
            or witness.subject_digest != observer.observation_digest
            or witness.outcome is not VerificationOutcome.SUPPORTED
            or witness.scope.get("observer_id") != observer.observer_id
            or witness.scope.get("source_subject_digest") != subject_digest
            or witness.scope.get("source_revision") != expected_source_revision
            or type(witness.scope.get("epoch")) is not int
            or witness.scope.get("epoch") != epoch
            or witness.scope.get("modality") != observer.modality
        ):
            return _decision(
                "REFUSED_INSUFFICIENT", "observer output lacks a subject-bound supporting witness",
                subject_digest, expected_source_revision, epoch, distinct_observers, 0,
                InquirySelection("NOT_INVOKED", "none", 0, 0, 0, 0), (),
            )

    if not isinstance(morphisms, Sequence) or len(morphisms) < len(observers) - 1:
        return _decision(
            "REJECTED_UNWITNESSED_MORPHISM", "VGI morphism witnesses do not span the observer set",
            subject_digest, expected_source_revision, epoch, distinct_observers, 0,
            InquirySelection("NOT_INVOKED", "none", 0, 0, 0, 0), (),
        )
    observer_map = {item.observer_id: item for item in observers}
    adjacency = {key: set() for key in observer_map}
    edge_keys: set[tuple[str, str]] = set()
    morphism_digests: list[str] = []
    for morphism in morphisms:
        if not isinstance(morphism, VGIMorphismWitness):
            raise ObserverQuorumError("morphisms must contain VGIMorphismWitness values")
        if (
            type(morphism.source_observer_id) is not str
            or type(morphism.target_observer_id) is not str
            or type(morphism.subject_digest) is not str
            or type(morphism.source_revision) is not str
            or type(morphism.epoch) is not int
            or type(morphism.source_observation_digest) is not str
            or type(morphism.target_observation_digest) is not str
            or type(morphism.witness_digest) is not str
        ):
            return _decision(
                "REJECTED_UNWITNESSED_MORPHISM", "VGI morphism fields have invalid types",
                subject_digest, expected_source_revision, epoch, distinct_observers, 0,
                InquirySelection("NOT_INVOKED", "none", 0, 0, 0, 0), (),
            )
        source = observer_map.get(morphism.source_observer_id)
        target = observer_map.get(morphism.target_observer_id)
        if (
            source is None or target is None or source is target
            or morphism.subject_digest != subject_digest
            or morphism.source_revision != expected_source_revision
            or morphism.epoch != epoch
            or morphism.source_observation_digest != source.observation_digest
            or morphism.target_observation_digest != target.observation_digest
            or morphism.witness_digest != _digest(morphism.payload())
        ):
            return _decision(
                "REJECTED_UNWITNESSED_MORPHISM", "VGI morphism is missing, tampered, stale, or endpoint-mismatched",
                subject_digest, expected_source_revision, epoch, distinct_observers, 0,
                InquirySelection("NOT_INVOKED", "none", 0, 0, 0, 0), (),
            )
        edge = (morphism.source_observer_id, morphism.target_observer_id)
        if edge in edge_keys or (edge[1], edge[0]) in edge_keys:
            return _decision(
                "REJECTED_UNWITNESSED_MORPHISM", "duplicate VGI morphism edge",
                subject_digest, expected_source_revision, epoch, distinct_observers, 0,
                InquirySelection("NOT_INVOKED", "none", 0, 0, 0, 0), (),
            )
        edge_keys.add(edge)
        adjacency[edge[0]].add(edge[1])
        morphism_digests.append(morphism.witness_digest)
    reached = set()
    pending = [observer_ids[0]]
    while pending:
        node = pending.pop()
        if node in reached:
            continue
        reached.add(node)
        pending.extend(adjacency[node] - reached)
    if len(reached) != len(observers):
        return _decision(
            "REJECTED_UNWITNESSED_MORPHISM", "VGI morphism graph is not connected",
            subject_digest, expected_source_revision, epoch, distinct_observers, 0,
            InquirySelection("NOT_INVOKED", "none", 0, 0, 0, 0), (),
        )

    obstruction = obstruction_evidence if obstruction_evidence is not None else Evidence.unknown()
    if not isinstance(obstruction, Evidence):
        raise ObserverQuorumError("obstruction_evidence must be an Evidence value")
    if not isinstance(obstruction_witnesses, Sequence) or isinstance(obstruction_witnesses, (str, bytes)):
        raise ObserverQuorumError("obstruction_witnesses must be a sequence")
    obstruction_witnesses = tuple(obstruction_witnesses)
    if any(
        not isinstance(item, VerificationRecord) or item.subject_digest != subject_digest
        for item in obstruction_witnesses
    ):
        raise ObserverQuorumError("obstruction witnesses must be VerificationRecords for the exact subject")
    evidence_digests = tuple(dict.fromkeys(
        [item.observation_witness.record_digest for item in observers]
        + [item.precondition.witness_digest for item in observers]
        + morphism_digests
        + [item.record_digest for item in obstruction_witnesses]
    ))

    witness_evidence = Evidence.unknown()
    for item in obstruction_witnesses:
        if item.outcome is VerificationOutcome.SUPPORTED:
            witness_evidence = witness_evidence.join(Evidence(supports=True))
        elif item.outcome is VerificationOutcome.REFUTED:
            witness_evidence = witness_evidence.join(Evidence(refutes=True))
        elif item.outcome is VerificationOutcome.CONFLICTED:
            witness_evidence = witness_evidence.join(Evidence.conflict())
    if obstruction.supports and obstruction.refutes:
        if not witness_evidence.supports or not witness_evidence.refutes or len({item.record_digest for item in obstruction_witnesses}) < 2:
            return _decision(
                "REFUSED_INSUFFICIENT", "sheaf conflict lacks distinct supporting and refuting witnesses",
                subject_digest, expected_source_revision, epoch, distinct_observers, 0,
                InquirySelection("NOT_INVOKED", "none", 0, 0, 0, 0), evidence_digests,
            )
        inquiry = _select_inquiry(inquiry_policies)
        return _decision(
            "CONFLICT_PRESERVED", "sheaf H1 obstruction preserved; conflict-driven inquiry selected or blocked",
            subject_digest, expected_source_revision, epoch, distinct_observers, 1,
            inquiry, evidence_digests,
        )
    if obstruction.refutes:
        if not witness_evidence.refutes:
            return _decision(
                "REFUSED_INSUFFICIENT", "refuting obstruction has no subject-bound refutation witness",
                subject_digest, expected_source_revision, epoch, distinct_observers, 0,
                InquirySelection("NOT_INVOKED", "none", 0, 0, 0, 0), evidence_digests,
            )
        return _decision(
            "REFUSED_INSUFFICIENT", "obstruction evidence refutes the proposed join",
            subject_digest, expected_source_revision, epoch, distinct_observers, 1,
            InquirySelection("NOT_INVOKED", "none", 0, 0, 0, 0), evidence_digests,
        )
    return _decision(
        "ADMITTED", "all independent observers, preconditions, revision pins and VGI morphisms verified",
        subject_digest, expected_source_revision, epoch, distinct_observers, 0,
        InquirySelection("NOT_INVOKED", "none", 0, 0, 0, 0), evidence_digests,
    )


def _decision(
    status: str,
    reason: str,
    subject_digest: str,
    source_revision: str,
    epoch: int,
    distinct_observers: int,
    h1_obstructions: int,
    inquiry: InquirySelection,
    evidence_digests: Sequence[str],
) -> QuorumDecision:
    body = {
        "schema": "intelligent_emulation.multi_observer_quorum.v1",
        "status": status,
        "reason": reason,
        "subject_digest": subject_digest,
        "source_revision": source_revision,
        "epoch": epoch,
        "distinct_observers": distinct_observers,
        "h1_obstructions": h1_obstructions,
        "inquiry": inquiry.to_dict(),
        "majority_vote_forbidden": True,
        "verifier_counted_as_observer": False,
        "evidence_digests": list(evidence_digests),
    }
    witness_digest = _digest(body)
    if status == "ADMITTED":
        outcome = VerificationOutcome.SUPPORTED
    elif status == "CONFLICT_PRESERVED":
        outcome = VerificationOutcome.CONFLICTED
    elif status == "REFUSED_INSUFFICIENT":
        outcome = VerificationOutcome.INDETERMINATE
    else:
        outcome = VerificationOutcome.REFUTED
    verification = VerificationRecord(
        subject_digest=subject_digest,
        verifier_id="intelligent-emulation.vgi-quorum-verifier",
        verifier_version="1.0.0",
        method="three-observer-vgi-morphism-and-ecpu-high-water-quorum",
        outcome=outcome,
        scope={
            "decision_status": status,
            "reason": reason,
            "decision_witness_sha256": witness_digest,
            "distinct_observers": distinct_observers,
            "h1_obstructions": h1_obstructions,
            "majority_vote_forbidden": True,
            "verifier_counted_as_observer": False,
            "inquiry": inquiry.to_dict(),
            "excludes": [
                "actual TLS handshake or certificate-chain validation",
                "host/process integrity",
                "native multi-ISA parity unless separately checked",
                "physical execution",
            ],
        },
        evidence_digests=tuple(dict.fromkeys((subject_digest, witness_digest, *evidence_digests))),
        assumptions=(
            "observer certificates and public keys are supplied by an authenticated transport layer",
            "VGI morphism witnesses are canonical payload-bound receipts",
            "E-CPU high-water values are read from an independently protected monotonic ledger",
        ),
    )
    return QuorumDecision(
        status=status,
        reason=reason,
        subject_digest=subject_digest,
        source_revision=source_revision,
        epoch=epoch,
        distinct_observers=distinct_observers,
        h1_obstructions=h1_obstructions,
        inquiry=inquiry,
        witness_digest=witness_digest,
        verification=verification,
    )


def verify_cross_isa_quorum(
    decision: QuorumDecision,
    isa_digests: Mapping[str, str],
    *,
    require_portable: bool = False,
    context_evidence_digests: Sequence[str] = (),
) -> VerificationRecord:
    """Verify cross-ISA parity and optionally bind the claim's context evidence.

    Context digests are references supplied by the caller. They are included
    in the resulting VerificationRecord so a higher-level transition bundle
    can validate evidence links; this verifier does not fetch or authenticate
    those context artifacts.
    """
    if not isinstance(decision, QuorumDecision):
        raise ObserverQuorumError("decision must be a QuorumDecision")
    if type(require_portable) is not bool:
        raise ObserverQuorumError("require_portable must be a strict boolean")
    if not isinstance(isa_digests, Mapping):
        raise ObserverQuorumError("isa_digests must be a mapping")
    required = list(_REQUIRED_ISAS)
    if require_portable:
        required.append("x86_64_portable")
    missing = [name for name in required if name not in isa_digests]
    if missing:
        raise ObserverQuorumError(f"missing ISA result digests: {', '.join(missing)}")
    supplied = {name: _sha256(isa_digests[name], f"isa_digests.{name}") for name in required}
    if not isinstance(context_evidence_digests, Sequence) or isinstance(context_evidence_digests, (str, bytes)):
        raise ObserverQuorumError("context_evidence_digests must be a sequence")
    context = tuple(
        _sha256(value, f"context_evidence_digests[{index}]")
        for index, value in enumerate(context_evidence_digests)
    )
    if len(context) != len(set(context)):
        raise ObserverQuorumError("context evidence digests must be unique")
    exact = all(value == decision.witness_digest for value in supplied.values())
    evidence = tuple(dict.fromkeys((decision.witness_digest, *supplied.values(), *context)))
    return VerificationRecord(
        subject_digest=decision.subject_digest,
        verifier_id="intelligent-emulation.cross-isa-quorum-verifier",
        verifier_version="1.0.0",
        method="bit-exact-cross-isa-decision-witness-comparison",
        outcome=VerificationOutcome.SUPPORTED if exact else VerificationOutcome.REFUTED,
        scope={
            "required_targets": required,
            "target_digests": supplied,
            "expected_decision_digest": decision.witness_digest,
            "bit_exact": exact,
            "context_evidence_digests": list(context),
            "context_evidence_authenticated_by_this_verifier": False,
            "excludes": ["binary compilation provenance", "native host integrity"],
        },
        evidence_digests=evidence,
        assumptions=(
            "each supplied digest is the output of the named native target for the same receipt",
            "this comparison checks result parity, not the compiler or execution environment",
            "caller-supplied context evidence digests are linked but not fetched or authenticated by this verifier",
        ),
    )


__all__ = [
    "ObserverQuorumError",
    "PreconditionWitness",
    "ObserverReceipt",
    "VGIMorphismWitness",
    "InquiryPolicy",
    "InquirySelection",
    "QuorumPolicy",
    "QuorumDecision",
    "evaluate_multi_observer_quorum",
    "verify_cross_isa_quorum",
]
