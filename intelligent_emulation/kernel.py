"""A small deterministic execution kernel for explicit emulation contracts.

The kernel deliberately separates a system's *description* from its trusted
operation handlers. It provides bounded transitions, invariant gates, and
replayable receipts. It is not a sandbox for untrusted Python code.
"""
from __future__ import annotations

import copy
import hashlib
import json
from dataclasses import dataclass
from functools import cached_property
from types import MappingProxyType
from typing import Any, Callable, Mapping, Sequence


JsonMap = Mapping[str, Any]
StateHandler = Callable[[dict[str, Any], dict[str, Any]], Mapping[str, Any]]
StatePredicate = Callable[[Mapping[str, Any]], bool]


def canonical_bytes(value: Any) -> bytes:
    """Canonical JSON bytes; rejects NaN/Infinity rather than hashing ambiguity."""
    try:
        return json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise EmulationFault(f"value is not canonical-JSON representable: {exc}") from exc


def digest(value: Any) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def _freeze(value: Any) -> Any:
    """Recursively freeze contract data so cached contract digests stay valid."""
    if isinstance(value, Mapping):
        return MappingProxyType({key: _freeze(item) for key, item in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(item) for item in value)
    return copy.deepcopy(value)


def _thaw(value: Any) -> Any:
    """Return ordinary JSON-shaped containers from frozen contract data."""
    if isinstance(value, Mapping):
        return {key: _thaw(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_thaw(item) for item in value]
    return copy.deepcopy(value)


class EmulationFault(ValueError):
    """An invalid system contract, operation, or execution request."""


@dataclass(frozen=True)
class Invariant:
    invariant_id: str
    predicate: StatePredicate
    description: str = ""


@dataclass(frozen=True)
class Operation:
    operation_id: str
    apply: StateHandler
    description: str = ""


@dataclass(frozen=True)
class SystemDefinition:
    system_id: str
    version: str
    initial_state: Mapping[str, Any]
    operations: Mapping[str, Operation]
    invariants: Sequence[Invariant] = ()
    implementation_digest: str = ""

    def __post_init__(self) -> None:
        if not self.system_id.strip() or not self.version.strip():
            raise EmulationFault("system_id and version must be non-empty")
        if not isinstance(self.initial_state, Mapping):
            raise EmulationFault("initial_state must be a mapping")
        for key, operation in self.operations.items():
            if key != operation.operation_id:
                raise EmulationFault(f"operation key mismatch: {key!r}")
        invariant_ids = [item.invariant_id for item in self.invariants]
        if len(invariant_ids) != len(set(invariant_ids)):
            raise EmulationFault("invariant identifiers must be unique")
        object.__setattr__(self, "initial_state", _freeze(self.initial_state))
        object.__setattr__(self, "operations", MappingProxyType(dict(self.operations)))
        object.__setattr__(self, "invariants", tuple(self.invariants))

    @cached_property
    def contract_digest(self) -> str:
        """Cached digest of immutable contract data, excluding opaque callables."""
        return digest({
            "system_id": self.system_id,
            "version": self.version,
            "initial_state": _thaw(self.initial_state),
            "operations": sorted(self.operations),
            "invariants": [
                {"id": item.invariant_id, "description": item.description}
                for item in self.invariants
            ],
            "implementation_digest": self.implementation_digest,
        })


@dataclass(frozen=True)
class EmulatedState:
    revision: int
    data: Mapping[str, Any]

    @classmethod
    def initial(cls, system: SystemDefinition) -> "EmulatedState":
        return cls(revision=0, data=_thaw(system.initial_state))

    @property
    def state_digest(self) -> str:
        return digest({"revision": self.revision, "data": dict(self.data)})


@dataclass(frozen=True)
class ExecutionReceipt:
    schema: str
    system_id: str
    contract_digest: str
    operation_id: str
    inputs_digest: str
    revision_before: int
    revision_after: int
    before_digest: str
    candidate_digest: str
    after_digest: str
    invariant_results: tuple[tuple[str, bool], ...]
    committed: bool
    previous_receipt_digest: str
    receipt_digest: str


@dataclass(frozen=True)
class StepResult:
    state: EmulatedState
    receipt: ExecutionReceipt


def _receipt_payload(**fields: Any) -> dict[str, Any]:
    return fields


def execute_step(
    system: SystemDefinition,
    state: EmulatedState,
    operation_id: str,
    inputs: JsonMap | None = None,
    *,
    previous_receipt_digest: str = "",
) -> StepResult:
    """Execute one operation atomically; failed invariants do not commit state."""
    operation = system.operations.get(operation_id)
    if operation is None:
        raise EmulationFault(f"unknown operation: {operation_id}")

    before = copy.deepcopy(dict(state.data))
    arguments = copy.deepcopy(dict(inputs or {}))
    if state.revision < 0:
        raise EmulationFault("state revision cannot be negative")

    try:
        candidate_value = operation.apply(before, arguments)
    except Exception as exc:
        raise EmulationFault(f"operation {operation_id!r} failed: {type(exc).__name__}: {exc}") from exc

    if not isinstance(candidate_value, Mapping):
        raise EmulationFault("operation handler must return a mapping")
    candidate = copy.deepcopy(dict(candidate_value))
    candidate_digest = digest(candidate)

    checks: list[tuple[str, bool]] = []
    for invariant in system.invariants:
        try:
            passed = bool(invariant.predicate(candidate))
        except Exception as exc:
            raise EmulationFault(
                f"invariant {invariant.invariant_id!r} raised {type(exc).__name__}"
            ) from exc
        checks.append((invariant.invariant_id, passed))

    committed = all(passed for _, passed in checks)
    next_state = (
        EmulatedState(revision=state.revision + 1, data=candidate)
        if committed else state
    )
    payload = _receipt_payload(
        schema="intelligent_emulation.execution_receipt.v1",
        system_id=system.system_id,
        contract_digest=system.contract_digest,
        operation_id=operation_id,
        inputs_digest=digest(arguments),
        revision_before=state.revision,
        revision_after=next_state.revision,
        before_digest=state.state_digest,
        candidate_digest=candidate_digest,
        after_digest=next_state.state_digest,
        invariant_results=tuple(checks),
        committed=committed,
        previous_receipt_digest=previous_receipt_digest,
    )
    receipt = ExecutionReceipt(
        **payload,
        receipt_digest=digest(payload),
    )
    return StepResult(state=next_state, receipt=receipt)


def run_program(
    system: SystemDefinition,
    program: Sequence[tuple[str, JsonMap]],
    *,
    initial_state: EmulatedState | None = None,
    max_steps: int = 256,
) -> tuple[EmulatedState, tuple[ExecutionReceipt, ...]]:
    """Run a finite program with a hard step bound and chained receipts."""
    if max_steps < 0:
        raise EmulationFault("max_steps cannot be negative")
    if len(program) > max_steps:
        raise EmulationFault(f"program exceeds max_steps ({len(program)} > {max_steps})")

    state = initial_state or EmulatedState.initial(system)
    receipts: list[ExecutionReceipt] = []
    previous = ""
    for operation_id, inputs in program:
        result = execute_step(
            system, state, operation_id, inputs,
            previous_receipt_digest=previous,
        )
        receipts.append(result.receipt)
        if not result.receipt.committed:
            break
        state = result.state
        previous = result.receipt.receipt_digest
    return state, tuple(receipts)
