"""Gated expansion cycles: train, certify, optionally grow registry."""

from __future__ import annotations

import json
from pathlib import Path

from rai import reference_ops as ro
from rai.registry import Registry, Operation, default_registry
from rai.trainer import run_training


def propose_rotate_left_op(registry: Registry) -> Operation | None:
    """Example gated expansion: add only if not present."""
    if "rotate_left_lane" in registry.op_ids():
        return None

    return Operation(
        op_id="rotate_left_lane",
        index=len(registry.op_ids()),
        ref=ro.ref_rotate_left_lane,
        description="left rotate lane by 1 byte",
        invariant_checks=(ro.inv_same_length,),
    )


def run_factory_cycles(
    out_dir: Path,
    *,
    cycles: int = 2,
    base_samples: int = 2500,
) -> list[dict]:
    out_dir.mkdir(parents=True, exist_ok=True)
    log_path = out_dir / "factory_cycles.jsonl"
    log_path.write_text("", encoding="utf-8")
    reg = default_registry()
    summaries: list[dict] = []
    for c in range(cycles):
        if c == 1:
            extra = propose_rotate_left_op(reg)
            if extra is not None:
                try:
                    reg.register(extra)
                except ValueError:
                    pass
        sub = out_dir / f"cycle_{c}"
        spm = int(base_samples * (1.5**c))
        summary = run_training(sub, registry=reg, samples_per_op=spm, seed=9000 + c)
        summary["cycle"] = c
        summaries.append(summary)
        with log_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"cycle": c, "aggregate_passed": summary["certification"]["aggregate_passed"]}) + "\n")
    (out_dir / "factory_summary.json").write_text(json.dumps(summaries, indent=2), encoding="utf-8")
    return summaries
