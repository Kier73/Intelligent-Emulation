"""Translate external_bytes receipts into training rows + certification (declared codecs)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Callable

from rai.byte_codec import LANE, ROW_BYTES, pack_training_row, pad_lane
from rai.context_table import ContextTable
from rai.registry import Registry
from rai.registry_state import load_registry_for_evolution
from rai.trainer import split_train_val
from rai.verifier import certify


def _digest(data: bytes) -> str:
    return hashlib.blake2b(data, digest_size=16).hexdigest()


def find_receipt_pair(state_root: Path, receipt_prefix: str) -> tuple[Path, Path] | None:
    root = Path(state_root).resolve() / "external_bytes"
    if not root.is_dir():
        return None
    prefix = receipt_prefix.lower().strip()
    for rp in sorted(root.glob("*.receipt.json")):
        stem = rp.name.removesuffix(".receipt.json")
        if not stem or (not stem.startswith(prefix) and prefix not in stem):
            continue
        bp = root / f"{stem}.bin"
        if bp.is_file():
            return bp, rp
    return None


def rows_identity_lanes(body: bytes, registry: Registry) -> list[bytes]:
    op = registry.get("identity")
    rows: list[bytes] = []
    lane_idx = 0
    for i in range(0, len(body), LANE):
        chunk = pad_lane(body[i : i + LANE])
        sidx = lane_idx & 0xFFFF
        out = pad_lane(op.ref(chunk))
        rows.append(pack_training_row(op.index, sidx, chunk, out))
        lane_idx += 1
    return rows


def rows_ref_op_lanes(body: bytes, registry: Registry, *, op_id: str) -> list[bytes]:
    op = registry.get(op_id)
    rows: list[bytes] = []
    lane_idx = 0
    for i in range(0, len(body), LANE):
        chunk = pad_lane(body[i : i + LANE])
        sidx = lane_idx & 0xFFFF
        out = pad_lane(op.ref(chunk))
        rows.append(pack_training_row(op.index, sidx, chunk, out))
        lane_idx += 1
    return rows


CODECS: dict[str, Callable[..., list[bytes]]] = {}


def _register_codecs() -> None:
    if CODECS:
        return
    CODECS["identity_lanes_v1"] = lambda body, reg: rows_identity_lanes(body, reg)
    CODECS["xor_rail_lanes_v1"] = lambda body, reg: rows_ref_op_lanes(body, reg, op_id="xor_rail")
    CODECS["reverse_lane_lanes_v1"] = lambda body, reg: rows_ref_op_lanes(body, reg, op_id="reverse_lane")
    CODECS["add_u8_lane_lanes_v1"] = lambda body, reg: rows_ref_op_lanes(body, reg, op_id="add_u8_lane")


_register_codecs()


def distill_external_receipt(
    state_root: Path,
    *,
    receipt_prefix: str,
    codec: str,
    op_id: str | None = None,
    min_cert_rate: float = 0.99,
) -> dict[str, Any]:
    """
    Read ``external_bytes`` receipt + body; emit 36-byte rows; certify with context table.

    Codecs: ``identity_lanes_v1``, ``xor_rail_lanes_v1``, ``reverse_lane_lanes_v1``,
    ``add_u8_lane_lanes_v1``, or ``ref_op_lanes_v1`` (requires ``op_id``).
    """
    _register_codecs()
    pair = find_receipt_pair(state_root, receipt_prefix)
    if pair is None:
        return {"schema": "rai.distill.v1", "status": "error", "reason": "receipt_not_found"}
    bin_path, rec_path = pair
    body = bin_path.read_bytes()
    rec = json.loads(rec_path.read_text(encoding="utf-8"))
    registry = load_registry_for_evolution(state_root)

    if codec == "ref_op_lanes_v1":
        if not op_id:
            return {"schema": "rai.distill.v1", "status": "error", "reason": "ref_op_lanes_v1_requires_op_id"}
        rows = rows_ref_op_lanes(body, registry, op_id=op_id)
    else:
        fn = CODECS.get(codec)
        if fn is None:
            return {"schema": "rai.distill.v1", "status": "error", "reason": f"unknown_codec:{codec}"}
        rows = fn(body, registry)

    if not rows:
        return {"schema": "rai.distill.v1", "status": "error", "reason": "no_rows", "codec": codec}

    train_rows, val_rows = split_train_val(rows)
    if not val_rows:
        val_rows = list(rows)

    model = ContextTable(context_width=20)
    model.train(rows)
    cert = certify(registry, model, val_rows, min_rate=min_cert_rate, only_ops_in_validation=True)

    out_dir = Path(state_root).resolve() / "distilled" / f"{bin_path.stem}_{codec}"
    out_dir.mkdir(parents=True, exist_ok=True)
    blob = b"".join(rows)
    (out_dir / "rows.bin").write_bytes(blob)
    manifest = {
        "schema": "rai.distill_manifest.v1",
        "codec": codec,
        "op_id": op_id,
        "source_bin": str(bin_path),
        "source_receipt": str(rec_path),
        "row_count": len(rows),
        "row_bytes": ROW_BYTES,
        "row_digest": _digest(blob),
        "receipt_sha256": rec.get("sha256_hex"),
        "certification": cert,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    (out_dir / "certification.json").write_text(json.dumps(cert, indent=2), encoding="utf-8")

    return {
        "schema": "rai.distill.v1",
        "status": "ok",
        "codec": codec,
        "out_dir": str(out_dir),
        "row_count": len(rows),
        "aggregate_passed": bool(cert.get("aggregate_passed")),
    }
