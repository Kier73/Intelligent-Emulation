"""Versioned operation registry with reference binding."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from rai.byte_codec import LANE

RefFn = Callable[[bytes], bytes]


@dataclass(frozen=True)
class Operation:
    op_id: str
    index: int
    ref: RefFn
    description: str = ""
    invariant_checks: tuple[Callable[[bytes, bytes], bool], ...] = field(default_factory=tuple)


class Registry:
    """Ordered registry; indices are stable for framing."""

    def __init__(self) -> None:
        self._ops: dict[str, Operation] = {}
        self._order: list[str] = []

    def register(self, op: Operation) -> None:
        if op.op_id in self._ops:
            raise ValueError(f"duplicate op_id: {op.op_id}")
        if op.index != len(self._order):
            raise ValueError(f"op.index must be next index {len(self._order)}, got {op.index}")
        self._ops[op.op_id] = op
        self._order.append(op.op_id)

    def get(self, op_id: str) -> Operation:
        return self._ops[op_id]

    def index_of(self, op_id: str) -> int:
        return self._ops[op_id].index

    def __iter__(self):
        return (self._ops[k] for k in self._order)

    def op_ids(self) -> tuple[str, ...]:
        return tuple(self._order)

    def schema_version(self) -> str:
        return "rai.registry.v1"


def default_registry() -> Registry:
    from rai import reference_ops as ro

    reg = Registry()
    reg.register(
        Operation(
            op_id="identity",
            index=0,
            ref=ro.ref_identity,
            description="output[i] = input[i]",
            invariant_checks=(ro.inv_same_length,),
        )
    )
    reg.register(
        Operation(
            op_id="xor_rail",
            index=1,
            ref=ro.ref_xor_rail,
            description="xor with repeating 0xA7 pattern",
            invariant_checks=(ro.inv_same_length,),
        )
    )
    reg.register(
        Operation(
            op_id="reverse_lane",
            index=2,
            ref=ro.ref_reverse_lane,
            description="reverse bytes within lane",
            invariant_checks=(ro.inv_same_length,),
        )
    )
    reg.register(
        Operation(
            op_id="add_u8_lane",
            index=3,
            ref=ro.ref_add_u8_lane,
            description="pairwise (a+b) mod 256",
            invariant_checks=(ro.inv_same_length,),
        )
    )
    return reg
