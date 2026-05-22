"""Navigation confidence: the bottleneck named explicitly in VL theory (coherent traversal)."""

from __future__ import annotations

from typing import Any

from rai.byte_codec import LANE, prompt_prefix, row_sample_index
from rai.context_table import ContextTable


def navigation_confidence(
    *,
    cert_aggregate_passed: bool,
    per_op_rates: list[float],
    table: ContextTable,
    val_rows: list[bytes],
) -> dict[str, Any]:
    """Finite metrics; higher is 'more navigable' only under the stated assumptions."""
    rates = [float(x) for x in per_op_rates if x is not None]
    mean_rate = sum(rates) / max(1, len(rates))
    hits = 0
    for row in val_rows:
        idx = int.from_bytes(row[0:2], "big")
        sidx = row_sample_index(row)
        inp = row[4 : 4 + LANE]
        exp = row[4 + LANE : 4 + LANE + LANE]
        pred = table.greedy_extend(prompt_prefix(idx, sidx, inp), LANE)
        if len(pred) == LANE and pred == exp:
            hits += 1
    row_rate = hits / max(1, len(val_rows))
    return {
        "schema": "rai.navigation_confidence.v1",
        "cert_aggregate_passed": bool(cert_aggregate_passed),
        "mean_per_op_exact_rate": round(mean_rate, 6),
        "val_row_exact_rate_under_table": round(row_rate, 6),
        "table_entries": table.entry_count,
        "interpretation": (
            "Confidence is operational: certification plus held-out replay under the "
            "trained context table. Unseen internet-scale traffic requires new grounds "
            "and new scarcity budgets (see MathByte scarcity compression)."
        ),
    }
