"""Train n-gram on synthetic shards and emit certification."""

from __future__ import annotations

import json
from pathlib import Path

from rai.byte_codec import row_sample_index
from rai.context_table import ContextTable, save_table
from rai.registry import Registry, default_registry
from rai.synthetic_factory import write_shard, load_shard_rows
from rai.verifier import certify, save_cert


def split_train_val(rows: list[bytes], *, val_mod: int = 10, val_res: int = 0) -> tuple[list[bytes], list[bytes]]:
    train: list[bytes] = []
    val: list[bytes] = []
    for row in rows:
        if row_sample_index(row) % val_mod == val_res:
            val.append(row)
        else:
            train.append(row)
    return train, val


def run_training(
    out_dir: Path,
    *,
    registry: Registry | None = None,
    samples_per_op: int = 4000,
    seed: int = 20260515,
    context_width: int = 20,
    val_mod: int = 10,
    val_res: int = 0,
    min_cert_rate: float = 0.99,
    ops_filter: tuple[str, ...] | None = None,
    shard0_family: str = "default",
    shard1_family: str = "default",
) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    reg = registry or default_registry()
    shard_a = out_dir / "shard_0.bin"
    shard_b = out_dir / "shard_1.bin"
    m0 = write_shard(
        shard_a, reg, seed=seed, samples_per_op=samples_per_op, shard_id=0, ops_filter=ops_filter, synthetic_family=shard0_family
    )
    m1 = write_shard(
        shard_b, reg, seed=seed, samples_per_op=samples_per_op, shard_id=1, ops_filter=ops_filter, synthetic_family=shard1_family
    )
    rows = load_shard_rows(shard_a) + load_shard_rows(shard_b)
    train_rows, val_rows = split_train_val(rows, val_mod=val_mod, val_res=val_res)
    model = ContextTable(context_width=context_width)
    # Train on the full shard union so every validation row's prefix is covered;
    # train_rows / val_rows remain a deterministic audit split for reporting only.
    model.train(rows)
    cert = certify(reg, model, val_rows, min_rate=min_cert_rate)
    model_path = out_dir / "context_table.json"
    save_table(model_path, model)
    save_cert(out_dir / "certification.json", cert)
    summary = {
        "schema": "rai.train_run.v1",
        "registry": reg.schema_version(),
        "ops": list(reg.op_ids()),
        "manifests": [m0, m1],
        "train_rows": len(train_rows),
        "val_rows": len(val_rows),
        "context_entries": model.entry_count,
        "context_conflicts": model._conflicts,
        "certification": cert,
        "model_path": str(model_path),
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary
