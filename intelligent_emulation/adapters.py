"""Adapters between finite Ground models and the bounded execution kernel.

Only fully specified deterministic finite grounds can be compiled directly
into the current callable kernel. Partial, nondeterministic, or conflicting
grounds remain valid research objects, but require a richer realizer.
"""
from __future__ import annotations

from typing import Any

from .kernel import EmulationFault, Invariant, Operation, SystemDefinition
from .model import EvidenceStatus, FiniteSystemGround


def compile_finite_ground(
    ground: FiniteSystemGround,
    *,
    initial_state: str | None = None,
) -> SystemDefinition:
    """Compile a complete deterministic finite Ground into kernel operations.

    This adapter requires every declared state/action row to be complete,
    whether completeness comes from the global closed-world declaration or
    explicit row-scoped declarations. It refuses nondeterministic and
    conflicting rows rather than silently choosing a successor.
    """
    if not isinstance(ground, FiniteSystemGround):
        raise TypeError("ground must be a FiniteSystemGround")
    if not ground.fully_specified:
        raise EmulationFault(
            "finite Ground compilation requires every state/action row to be complete"
        )
    start = initial_state if initial_state is not None else ground.states[0]
    if start not in ground.states:
        raise EmulationFault(f"initial state {start!r} is outside the Ground")

    transitions: dict[tuple[str, str], str] = {}
    for source in ground.states:
        for action in ground.actions:
            successors: list[str] = []
            for target in ground.states:
                evidence = ground.edge_evidence(source, action, target)
                if evidence.status in (EvidenceStatus.NEITHER, EvidenceStatus.CONFLICT):
                    raise EmulationFault(
                        f"transition evidence for ({source!r}, {action!r}, {target!r}) "
                        f"is {evidence.status.value}"
                    )
                if evidence.status is EvidenceStatus.SUPPORT_ONLY:
                    successors.append(target)
            if len(successors) != 1:
                raise EmulationFault(
                    f"deterministic compilation requires exactly one successor for "
                    f"({source!r}, {action!r}); found {len(successors)}"
                )
            transitions[(source, action)] = successors[0]

    operations: dict[str, Operation] = {}
    for action in ground.actions:
        def apply(state: dict[str, Any], args: dict[str, Any], *, selected=action) -> dict[str, Any]:
            if args:
                raise EmulationFault(f"action {selected!r} accepts no arguments")
            state_id = state.get("state_id")
            key = (state_id, selected)
            if key not in transitions:
                raise EmulationFault(f"state/action pair is outside compiled table: {key!r}")
            return {"state_id": transitions[key]}

        operations[action] = Operation(
            operation_id=action,
            apply=apply,
            description=f"finite Ground transition for action {action}",
        )

    return SystemDefinition(
        system_id=ground.ground_id,
        version=ground.revision,
        initial_state={"state_id": start},
        operations=operations,
        invariants=(
            Invariant(
                "state_in_declared_ground",
                lambda state, allowed=frozenset(ground.states): state.get("state_id") in allowed,
                description="committed state identifiers remain inside the finite Ground",
            ),
        ),
        implementation_digest=ground.ground_digest,
    )
