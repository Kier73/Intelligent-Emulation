"""Route emulation: try context table, fall back to reference."""

from __future__ import annotations

from dataclasses import dataclass

from rai.byte_codec import LANE, pad_lane, prompt_prefix
from rai.context_table import ContextTable
from rai.registry import Registry


@dataclass
class RouteResult:
    op_id: str
    used_model: bool
    output: bytes
    exact_if_checked: bool | None


def emulate(
    registry: Registry,
    model: ContextTable | None,
    *,
    op_id: str,
    sample_index: int,
    input_bytes: bytes,
    trust_model: bool = True,
) -> RouteResult:
    op = registry.get(op_id)
    inp = pad_lane(input_bytes)
    ref_out = pad_lane(op.ref(inp))
    if model is None or not trust_model:
        return RouteResult(op_id=op_id, used_model=False, output=ref_out, exact_if_checked=True)
    prefix = prompt_prefix(op.index, int(sample_index) & 0xFFFF, inp)
    pred = model.greedy_extend(prefix, LANE)
    if len(pred) == LANE and pred == ref_out:
        return RouteResult(op_id=op_id, used_model=True, output=pred, exact_if_checked=True)
    return RouteResult(op_id=op_id, used_model=False, output=ref_out, exact_if_checked=True)
