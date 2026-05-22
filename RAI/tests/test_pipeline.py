from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from rai.byte_codec import ROW_BYTES, pack_training_row, pad_lane, prompt_prefix
from rai.context_table import ContextTable
from rai.registry import default_registry
from rai.router import emulate
from rai.synthetic_factory import iter_verified_samples, load_shard_rows, write_shard
from rai.trainer import run_training


def test_row_size_and_pack_roundtrip() -> None:
    row = pack_training_row(1, 42, b"x" * 16, b"y" * 16)
    assert len(row) == ROW_BYTES


def test_context_table_replay_one_op() -> None:
    reg = default_registry()
    rows = []
    for _oid, s, inp, _out, row in iter_verified_samples(reg, seed=1, samples_per_op=50):
        rows.append(row)
    model = ContextTable(context_width=20)
    model.train(rows)
    for _oid, s, inp, out, row in iter_verified_samples(reg, seed=1, samples_per_op=50):
        op = reg.get(_oid)
        pred = model.greedy_extend(prompt_prefix(op.index, s, pad_lane(inp)), 16)
        assert pred == out


def test_router_fallback(tmp_path: Path) -> None:
    reg = default_registry()
    summary = run_training(tmp_path / "t1", registry=reg, samples_per_op=200, seed=7)
    assert summary["certification"]["aggregate_passed"]
    from rai.context_table import load_table

    model = load_table(Path(summary["model_path"]))
    r = emulate(reg, model, op_id="identity", sample_index=3, input_bytes=b"abc", trust_model=True)
    assert r.output == pad_lane(reg.get("identity").ref(pad_lane(b"abc")))


@pytest.mark.parametrize("op_id", ["identity", "xor_rail", "reverse_lane", "add_u8_lane"])
def test_synthetic_invariants(op_id: str) -> None:
    from rai.synthetic_factory import synthetic_input

    reg = default_registry()
    op = reg.get(op_id)
    for s in range(30):
        inp = pad_lane(synthetic_input(seed=99, op_index=op.index, sample_index=s))
        out = pad_lane(op.ref(inp))
        for check in op.invariant_checks:
            assert check(inp, out)


def test_write_shard_load(tmp_path: Path) -> None:
    reg = default_registry()
    p = tmp_path / "s.bin"
    write_shard(p, reg, seed=3, samples_per_op=20, shard_id=0)
    rows = load_shard_rows(p)
    assert len(rows) == 20 * len(reg.op_ids())
