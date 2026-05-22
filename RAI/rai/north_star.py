"""North-star assessment: fabric advisory + RAI certify + multi-lane consensus."""

from __future__ import annotations

import json
from pathlib import Path
from statistics import mean
from typing import Any

from rai.bit_substrate import predict_substrate_status
from rai.byte_codec import prompt_prefix, row_sample_index
from rai.context_table import ContextTable
from rai.multi_lane_predictor import MultiLaneRouter, NgramLane, TableLane, lane_consensus_report
from rai.ngram_model import ByteNGram
from rai.registry import default_registry
from rai.synthetic_factory import load_shard_rows
from rai.trainer import run_training
from rai.vl_fabric_runtime import try_build_gpu_fabric_field


def _si_index(*, cert_passed: bool, cert_rate: float, table_entries: int, fabric_ok: bool) -> float:
    # Math: strictly auditable scalar — not a claim of SI, only a monotonic
    # dashboard coordinate built from receipts.
    base = 1.0 if cert_passed else 0.0
    fabric = 0.25 if fabric_ok else 0.0
    scale = min(1.0, cert_rate)
    density = min(1.0, (table_entries / 500_000.0) ** 0.25) if table_entries else 0.0
    raw = base * (0.45 + 0.35 * scale + 0.15 * density + fabric)
    return round(min(1.0, raw), 6)


def run_north_star(
    out_dir: Path,
    *,
    samples_per_op: int = 600,
    seed: int = 42,
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    fabric = try_build_gpu_fabric_field()
    reg = default_registry()
    train_summary = run_training(
        out_dir / "rai_train",
        registry=reg,
        samples_per_op=samples_per_op,
        seed=seed,
        min_cert_rate=0.99,
    )
    cert = train_summary["certification"]
    rates = [float(row["exact_match_rate"]) for row in cert.get("per_op", []) if row.get("total")]
    cert_rate = float(mean(rates)) if rates else 0.0

    rows = load_shard_rows(out_dir / "rai_train" / "shard_0.bin")[:200]
    table = ContextTable(context_width=20)
    table.train(load_shard_rows(out_dir / "rai_train" / "shard_0.bin") + load_shard_rows(out_dir / "rai_train" / "shard_1.bin"))
    ngram = ByteNGram(context_width=20, alpha=0.02)
    ngram.train(
        load_shard_rows(out_dir / "rai_train" / "shard_0.bin") + load_shard_rows(out_dir / "rai_train" / "shard_1.bin")
    )
    router = MultiLaneRouter()
    router.add(TableLane(table))
    router.add(NgramLane(ngram))
    pairs: list[tuple[bytes, bytes]] = []
    for row in rows:
        idx = int.from_bytes(row[0:2], "big")
        sidx = row_sample_index(row)
        inp = row[4 : 4 + 16]
        exp = row[4 + 16 : 4 + 32]
        pairs.append((prompt_prefix(idx, sidx, inp), exp))
    consensus = lane_consensus_report(router, pairs)

    fabric_ok = fabric.get("status") == "ok"
    si = _si_index(
        cert_passed=bool(cert.get("aggregate_passed")),
        cert_rate=float(cert_rate),
        table_entries=table.entry_count,
        fabric_ok=fabric_ok,
    )
    report = {
        "schema": "rai.north_star_report.v1",
        "vl_gpu_fabric": fabric,
        "rai_training": {
            "certification": cert,
            "train_rows": train_summary.get("train_rows"),
            "val_rows": train_summary.get("val_rows"),
            "context_entries": train_summary.get("context_entries"),
        },
        "multi_lane_consensus_sample": consensus,
        "predict_substrate_dirs_present": predict_substrate_status(),
        "si_shaped_index": si,
        "note": (
            "si_shaped_index is in [0,1], a dashboard coordinate from receipts, "
            "not a proof of superintelligence."
        ),
    }
    path = out_dir / "north_star_report.json"
    path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    report["report_path"] = str(path)
    return report
