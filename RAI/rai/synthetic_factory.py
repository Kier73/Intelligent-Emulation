"""Deterministic synthetic shard generation."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Iterator

from rai.byte_codec import LANE, ROW_BYTES, pack_training_row, pad_lane
from rai.registry import Registry


def _digest(data: bytes) -> str:
    return hashlib.blake2b(data, digest_size=16).hexdigest()


def synthetic_input(*, seed: int, op_index: int, sample_index: int, family: str = "default") -> bytes:
    """Deterministic pseudo-random 16-byte input from integers.

    ``family`` selects independent coordinate streams (e.g. out-of-factory stress)
    while remaining deterministic and byte-addressable.
    """
    if family == "oof_b":
        basis = f"{seed}|VL_OOF_B|{op_index}|{sample_index}".encode("utf-8")
    else:
        basis = f"{seed}:{op_index}:{sample_index}".encode("utf-8")
    out = bytearray(LANE)
    h = hashlib.sha256(basis).digest()
    for i in range(LANE):
        out[i] = h[i % len(h)] ^ h[(i + 7) % len(h)]
    return bytes(out)


def iter_verified_samples(
    registry: Registry,
    *,
    seed: int,
    samples_per_op: int,
    ops_filter: tuple[str, ...] | None = None,
    synthetic_family: str = "default",
) -> Iterator[tuple[str, int, bytes, bytes, bytes]]:
    allowed = set(ops_filter) if ops_filter else None
    for op in registry:
        if allowed is not None and op.op_id not in allowed:
            continue
        for s in range(samples_per_op):
            inp = synthetic_input(
                seed=seed, op_index=op.index, sample_index=s, family=synthetic_family
            )
            out = pad_lane(op.ref(inp))
            for check in op.invariant_checks:
                if not check(inp, out):
                    raise RuntimeError(f"invariant failed {op.op_id} sample {s}")
            row = pack_training_row(op.index, s, pad_lane(inp), out)
            yield op.op_id, s, inp, out, row


def write_shard(
    path: Path,
    registry: Registry,
    *,
    seed: int,
    samples_per_op: int,
    shard_id: int,
    ops_filter: tuple[str, ...] | None = None,
    synthetic_family: str = "default",
) -> dict[str, Any]:
    path.parent.mkdir(parents=True, exist_ok=True)
    rows: list[bytes] = []
    for _op_id, _s, _inp, _out, row in iter_verified_samples(
        registry,
        seed=seed + shard_id,
        samples_per_op=samples_per_op,
        ops_filter=ops_filter,
        synthetic_family=synthetic_family,
    ):
        rows.append(row)
    blob = b"".join(rows)
    path.write_bytes(blob)
    manifest = {
        "schema": "rai.synthetic_shard.v1",
        "shard_id": shard_id,
        "path": str(path),
        "byte_length": len(blob),
        "row_count": len(rows),
        "row_digest": _digest(blob),
        "row_bytes": ROW_BYTES,
        "seed_basis": seed,
        "samples_per_op": samples_per_op,
        "ops": list(registry.op_ids()) if not ops_filter else list(ops_filter),
        "synthetic_family": synthetic_family,
    }
    (path.with_suffix(".json")).write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def load_shard_rows(path: Path) -> list[bytes]:
    data = path.read_bytes()
    if len(data) % ROW_BYTES != 0:
        raise ValueError("corrupt shard length")
    return [data[i : i + ROW_BYTES] for i in range(0, len(data), ROW_BYTES)]
