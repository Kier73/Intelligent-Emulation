from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from rai.byte_codec import ROW_BYTES, pack_training_row, parse_training_row
from rai.checkpoints import run_checkpoint_suite
from rai.context_table import ContextTable
from rai.cp7_translation import cp7_should_block_suite, run_cp7_internet_translation_gate
from rai.registry import default_registry
from rai.synthetic_factory import load_shard_rows, write_shard


def test_parse_training_row_roundtrip() -> None:
    inp = bytes(range(16))
    out = bytes(range(16, 32))
    row = pack_training_row(2, 42, inp, out)
    assert len(row) == ROW_BYTES
    oi, si, i2, o2 = parse_training_row(row)
    assert oi == 2 and si == 42 and i2 == inp and o2 == out


def test_cp7_gate_training_rows_corpus(tmp_path: Path) -> None:
    reg = default_registry()
    pre = tmp_path / "pre_shard.bin"
    write_shard(pre, reg, seed=7, samples_per_op=80, shard_id=0)
    data = pre.read_bytes()[: ROW_BYTES * 5]
    st = tmp_path / "state"
    cp7 = st / "cp7"
    (cp7 / "spans").mkdir(parents=True)
    span_id = "s0"
    (cp7 / "spans" / f"{span_id}.bin").write_bytes(data)
    manifest = {
        "schema": "rai.cp7.corpus_manifest.v1",
        "encoding": "rai_training_rows_v1",
        "spans": [{"span_id": span_id, "sha256_hex": hashlib.sha256(data).hexdigest(), "byte_len": len(data)}],
    }
    (cp7 / "corpus_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    rows = load_shard_rows(pre)
    table = ContextTable(context_width=20)
    table.train(rows)

    r = run_cp7_internet_translation_gate(st, registry=reg, context_table=table, experimental=True)
    assert r["status"] == "passed"
    assert r["passed"] is True
    assert r["spans"][0]["rows_verified"] == 5


def test_checkpoint_suite_cp7_experimental_passes(tmp_path: Path) -> None:
    reg = default_registry()
    pre = tmp_path / "pre_shard.bin"
    seed, n = 11, 100
    write_shard(pre, reg, seed=seed, samples_per_op=n, shard_id=0)
    data = pre.read_bytes()[: ROW_BYTES * 3]
    st = tmp_path / "rai_state"
    cp7 = st / "cp7"
    (cp7 / "spans").mkdir(parents=True)
    sid = "corpus1"
    (cp7 / "spans" / f"{sid}.bin").write_bytes(data)
    manifest = {
        "schema": "rai.cp7.corpus_manifest.v1",
        "encoding": "rai_training_rows_v1",
        "spans": [{"span_id": sid, "sha256_hex": hashlib.sha256(data).hexdigest(), "byte_len": len(data)}],
    }
    (cp7 / "corpus_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    suite = run_checkpoint_suite(st, samples_per_op=n, seed=seed, honest_datacenter=False, cp7_experimental=True)
    assert suite["status"] == "passed"
    assert suite["cp7_internet_translation"]["passed"] is True


def test_cp7_required_blocks_without_manifest(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("RAI_CP7_REQUIRED", "1")
    st = tmp_path / "st"
    suite = run_checkpoint_suite(st, samples_per_op=80, seed=2, cp7_experimental=True)
    assert suite["status"] == "blocked_at_cp7"
    assert suite["cp7_internet_translation"]["status"] == "not_ready"


def test_cp7_should_block_false_when_not_required() -> None:
    assert cp7_should_block_suite({"passed": False, "status": "failed"}) is False
