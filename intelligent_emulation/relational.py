"""Evidence-aware execution for finite relational Grounds.

Unlike the deterministic kernel adapter, this runtime preserves multiple
supported successors and refuses to select a branch when the transition
evidence is incomplete or contradictory. It is a finite relational realizer,
not a probabilistic sampler.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any

from .model import EvidenceStatus, FiniteSystemGround, ModelError


def _receipt_digest(payload: dict[str, Any]) -> str:
    encoded = json.dumps(
        payload, sort_keys=True, separators=(",", ":"),
        ensure_ascii=False, allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


@dataclass(frozen=True, slots=True)
class GroundRuntimeState:
    ground_digest: str
    state_id: str
    depth: int = 0
    previous_receipt_digest: str = ""

    def __post_init__(self) -> None:
        if type(self.ground_digest) is not str or len(self.ground_digest) != 64:
            raise ModelError("runtime state requires a Ground digest")
        if type(self.state_id) is not str or not self.state_id:
            raise ModelError("runtime state requires a state identifier")
        if type(self.depth) is not int or self.depth < 0:
            raise ModelError("runtime depth must be a non-negative integer")
        if type(self.previous_receipt_digest) is not str:
            raise ModelError("previous receipt digest must be text")


@dataclass(frozen=True, slots=True)
class GroundStepReceipt:
    schema: str
    ground_digest: str
    depth: int
    source_state: str
    action: str
    status: str
    supported_successors: tuple[str, ...]
    unresolved_targets: tuple[str, ...]
    conflict_targets: tuple[str, ...]
    previous_receipt_digest: str
    receipt_digest: str

    def payload(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "ground_digest": self.ground_digest,
            "depth": self.depth,
            "source_state": self.source_state,
            "action": self.action,
            "status": self.status,
            "supported_successors": list(self.supported_successors),
            "unresolved_targets": list(self.unresolved_targets),
            "conflict_targets": list(self.conflict_targets),
            "previous_receipt_digest": self.previous_receipt_digest,
        }

    def verify(self) -> bool:
        return self.receipt_digest == _receipt_digest(self.payload())


@dataclass(frozen=True, slots=True)
class GroundStepResult:
    receipt: GroundStepReceipt

    @property
    def status(self) -> str:
        return self.receipt.status

    @property
    def executable(self) -> bool:
        return self.status in {"deterministic", "nondeterministic"}

    @property
    def branches(self) -> tuple[GroundRuntimeState, ...]:
        """Return all supported branches only when the successor set is complete."""
        if not self.executable:
            return ()
        return tuple(
            GroundRuntimeState(
                ground_digest=self.receipt.ground_digest,
                state_id=target,
                depth=self.receipt.depth + 1,
                previous_receipt_digest=self.receipt.receipt_digest,
            )
            for target in self.receipt.supported_successors
        )


class FiniteGroundRuntime:
    """Evaluate a finite Ground without collapsing relational uncertainty."""

    def __init__(self, ground: FiniteSystemGround) -> None:
        if not isinstance(ground, FiniteSystemGround):
            raise TypeError("ground must be a FiniteSystemGround")
        self.ground = ground
        self.ground_digest = ground.ground_digest

    def initial(self, state_id: str | None = None) -> GroundRuntimeState:
        selected = state_id if state_id is not None else self.ground.states[0]
        if selected not in self.ground.states:
            raise ModelError(f"initial state {selected!r} is outside the Ground")
        return GroundRuntimeState(self.ground_digest, selected)

    def step(self, state: GroundRuntimeState, action: str) -> GroundStepResult:
        if not isinstance(state, GroundRuntimeState):
            raise TypeError("state must be a GroundRuntimeState")
        if state.ground_digest != self.ground_digest:
            raise ModelError("runtime state belongs to a different Ground revision")
        if state.state_id not in self.ground.states:
            raise ModelError("runtime state is outside the Ground")
        if action not in self.ground.actions:
            raise ModelError(f"unknown Ground action: {action!r}")

        supported: list[str] = []
        unresolved: list[str] = []
        conflicts: list[str] = []
        for target in self.ground.states:
            evidence = self.ground.edge_evidence(state.state_id, action, target)
            if evidence.status is EvidenceStatus.SUPPORT_ONLY:
                supported.append(target)
            elif evidence.status is EvidenceStatus.NEITHER:
                unresolved.append(target)
            elif evidence.status is EvidenceStatus.CONFLICT:
                conflicts.append(target)

        if conflicts:
            status = "conflicted"
        elif unresolved:
            status = "indeterminate"
        elif not supported:
            status = "disabled"
        elif len(supported) == 1:
            status = "deterministic"
        else:
            status = "nondeterministic"

        payload = {
            "schema": "intelligent_emulation.ground_step_receipt.v1",
            "ground_digest": self.ground_digest,
            "depth": state.depth,
            "source_state": state.state_id,
            "action": action,
            "status": status,
            "supported_successors": supported,
            "unresolved_targets": unresolved,
            "conflict_targets": conflicts,
            "previous_receipt_digest": state.previous_receipt_digest,
        }
        receipt = GroundStepReceipt(
            schema=payload["schema"],
            ground_digest=self.ground_digest,
            depth=state.depth,
            source_state=state.state_id,
            action=action,
            status=status,
            supported_successors=tuple(supported),
            unresolved_targets=tuple(unresolved),
            conflict_targets=tuple(conflicts),
            previous_receipt_digest=state.previous_receipt_digest,
            receipt_digest=_receipt_digest(payload),
        )
        return GroundStepResult(receipt)
