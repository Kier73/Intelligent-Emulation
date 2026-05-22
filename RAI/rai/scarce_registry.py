"""Scarcity-compressed operation registry (MathByte Structure Docs / scarcity compression)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from rai.registry import Operation, Registry


@dataclass
class ScarceRegistry:
    """
    Budgeted registry: refuse redundant codon chains and oversized entries.

    Mirrors the design pattern in `MathByte Structure Docs/84_Scarcity_Compression.md`:
    carving O_k makes navigation tractable; an unconstrained registry is only a search problem.
    """

    budget_bits: int = 256
    _ops: dict[str, Operation] = field(default_factory=dict)
    _atoms: set[str] = field(default_factory=set)

    def register(self, op: Operation, *, codon_chain: tuple[str, ...] = ()) -> bool:
        est = int(op.index).bit_length() * 8 + sum(len(a) for a in codon_chain) * 8
        if est > self.budget_bits and codon_chain:
            return False
        if codon_chain and all(atom in self._atoms for atom in codon_chain):
            return False
        if op.op_id in self._ops:
            return False
        self._ops[op.op_id] = op
        self._atoms.update(codon_chain)
        return True

    def span(self) -> frozenset[str]:
        return frozenset(self._atoms)


def verify_registry_laws(registry: Registry) -> dict[str, Any]:
    """Checkpoint CP0: every op in *registry* is deterministic on synthetic lanes."""
    from rai.byte_codec import pad_lane
    from rai.synthetic_factory import synthetic_input

    failures: list[str] = []
    for op in registry:
        for s in (0, 1, 2, 99):
            inp = pad_lane(synthetic_input(seed=777, op_index=op.index, sample_index=s))
            a = pad_lane(op.ref(inp))
            b = pad_lane(op.ref(inp))
            if a != b:
                failures.append(f"{op.op_id}: non-deterministic at s={s}")
            for check in op.invariant_checks:
                if not check(inp, a):
                    failures.append(f"{op.op_id}: invariant at s={s}")
    return {
        "schema": "rai.checkpoint.cp0_registry.v1",
        "passed": not failures,
        "failures": failures,
        "op_count": len(registry.op_ids()),
    }


def verify_default_registry_laws() -> dict[str, Any]:
    """Checkpoint CP0 on the default registry only (backward compatible)."""
    from rai.registry import default_registry

    return verify_registry_laws(default_registry())
