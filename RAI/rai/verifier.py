"""Held-out exact match and certification records."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from rai.byte_codec import LANE, prompt_prefix
from rai.context_table import ContextTable
from rai.registry import Registry


def _row_parts(row: bytes) -> tuple[int, int, bytes, bytes]:
    return (
        int.from_bytes(row[0:2], "big"),
        int.from_bytes(row[2:4], "big"),
        row[4 : 4 + LANE],
        row[4 + LANE : 4 + LANE + LANE],
    )


@dataclass
class CertReport:
    op_id: str
    total: int
    exact_matches: int
    bits_per_byte: float

    @property
    def pass_rate(self) -> float:
        return self.exact_matches / max(1, self.total)

    def passed(self, *, min_rate: float = 0.99, table_based: bool = True) -> bool:
        if table_based:
            return self.pass_rate >= min_rate
        return self.pass_rate >= min_rate and self.bits_per_byte < 7.85


def certify(
    registry: Registry,
    model: ContextTable,
    val_rows: list[bytes],
    *,
    min_rate: float = 0.99,
    only_ops_in_validation: bool = False,
) -> dict[str, Any]:
    per_op: dict[str, dict[str, Any]] = {}
    for row in val_rows:
        idx, sidx, inp, expected = _row_parts(row)
        op = next(o for o in registry if o.index == idx)
        prefix = prompt_prefix(idx, sidx, inp)
        pred = model.greedy_extend(prefix, LANE)
        ok = len(pred) == LANE and pred == expected
        d = per_op.setdefault(op.op_id, {"total": 0, "matches": 0, "rows": []})
        d["total"] += 1
        d["matches"] += int(ok)
        if len(d["rows"]) < 3:
            d["rows"].append(
                {
                    "match": ok,
                    "sample_index": sidx,
                    "expected_head": expected[:4].hex(),
                    "pred_head": pred[:4].hex() if pred else "",
                }
            )

    reports = []
    all_ok = True
    any_with_rows = False
    for op in registry:
        d = per_op.get(op.op_id, {"total": 0, "matches": 0, "rows": []})
        r = CertReport(op_id=op.op_id, total=d["total"], exact_matches=d["matches"], bits_per_byte=0.0)
        if d["total"]:
            any_with_rows = True
            passed = r.passed(min_rate=min_rate, table_based=True)
        else:
            passed = True if only_ops_in_validation else False
        all_ok = all_ok and passed
        reports.append(
            {
                "op_id": op.op_id,
                "total": d["total"],
                "exact_match_rate": r.pass_rate,
                "passed": passed,
                "samples": d["rows"],
            }
        )

    aggregate = all_ok and bool(val_rows)
    if only_ops_in_validation:
        aggregate = aggregate and any_with_rows
    payload = {
        "schema": "rai.certification.v1",
        "aggregate_passed": aggregate,
        "per_op": reports,
        "min_rate": min_rate,
        "model": "context_table",
        "only_ops_in_validation": only_ops_in_validation,
    }
    payload["cert_digest"] = hashlib.blake2b(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8"),
        digest_size=16,
    ).hexdigest()
    return payload


def save_cert(path: Path, payload: dict[str, Any]) -> None:
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
