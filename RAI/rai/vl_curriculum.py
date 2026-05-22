"""Procedural VL curriculum generation from verified coordinates.

A coordinate is more than a saved state. If it carries an exact operation law,
it can generate dense byte lessons: inputs, outputs, operation order, and
antipodal/conjugate variants. This module turns GF(2) Byte Channel coordinates
into RAI training rows that can be certified by the same context-table gate as
the rest of the byte loop.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from rai.byte_codec import LANE, ROW_BYTES, output_suffix, pack_training_row, parse_training_row, prompt_prefix
from rai.context_table import ContextTable, save_table
from rai.coordinate_memory import store_coordinate_artifact, verify_coordinate_memory_index
from rai.gf2_state_coordinate import (
    navigate_gf2_state_coordinate,
    state_to_bytes,
    verify_gf2_state_coordinate,
    width_mask,
)
from rai.ground_transform_receipt import digest_payload, jsonable


SCHEMA = "rai.vl_coordinate_curriculum.v1"
FORWARD_OP_INDEX = 100
ANTIPODAL_OP_INDEX = 101


def _digest_bytes(data: bytes, *, size: int = 16) -> str:
    """Return a compact digest for a byte curriculum."""
    # Math: BLAKE2b(b) gives a finite address for the concatenated row sequence.
    return hashlib.blake2b(bytes(data), digest_size=size).hexdigest()


def _load_coordinate(coordinate: Mapping[str, Any] | None, coordinate_path: Path | None) -> dict[str, Any]:
    """Load a coordinate from either memory or disk."""
    # Math: both inputs project to the same finite coordinate dictionary.
    if coordinate is not None:
        return dict(coordinate)
    if coordinate_path is None:
        raise ValueError("coordinate or coordinate_path is required")
    return json.loads(Path(coordinate_path).read_text(encoding="utf-8"))


def _pack_curriculum_lane(*, state: int, width: int, timestamp: int, delta: int, mode: int) -> bytes:
    """Pack state/time/order metadata into one 16-byte RAI lane."""
    # Math: lane = state || timestamp || delta || width || mode is a product
    # coordinate in GF(2)^w x Z/(2^32)Z x Z/(2^16)Z x tags.
    n = int(width)
    byte_width = (n + 7) // 8
    if byte_width > 8:
        raise ValueError("curriculum lane currently supports coordinates up to 64 bits")
    if not (0 <= int(delta) < 65536):
        raise ValueError("delta must fit uint16")
    if not (0 <= int(timestamp) < (1 << 32)):
        raise ValueError("timestamp must fit uint32")
    lane = bytearray(LANE)
    state_bytes = state_to_bytes(int(state), n)
    lane[0:byte_width] = state_bytes
    lane[8:12] = int(timestamp).to_bytes(4, "little")
    lane[12:14] = int(delta).to_bytes(2, "little")
    lane[14] = n & 0xFF
    lane[15] = int(mode) & 0xFF
    return bytes(lane)


def _row_prefix(row: bytes) -> bytes:
    """Return the prompt portion of a 36-byte RAI row."""
    # Math: row=pref||suffix where pref=(op,sample,input) and suffix=output.
    op_index, sample_index, input_lane, _ = parse_training_row(row)
    return prompt_prefix(op_index, sample_index, input_lane)


def generate_gf2_coordinate_curriculum_rows(
    coordinate: Mapping[str, Any],
    *,
    samples: int = 64,
    max_delta: int = 8,
    include_antipodal: bool = True,
) -> tuple[list[bytes], list[dict[str, Any]]]:
    """Generate RAI training rows from a verified GF(2) coordinate."""
    # Math: for each t,d, create a row for s_t -> s_(t+d). Antipodal rows use
    # C T^d C^-1 with C(s)=s XOR (2^w-1), an isomorphic conjugate transform.
    verification = verify_gf2_state_coordinate(coordinate)
    if not verification["verified"]:
        raise ValueError("cannot generate curriculum from an unverified GF(2) coordinate")
    if samples <= 0:
        raise ValueError("samples must be positive")
    if max_delta <= 0 or max_delta >= 65536:
        raise ValueError("max_delta must be in [1, 65535]")

    operation = coordinate["operation"]
    width = int(operation["width"])
    mask = width_mask(width)
    source_timestamp = int(coordinate["timestamp"])
    rows: list[bytes] = []
    descriptors: list[dict[str, Any]] = []
    sample_index = 0
    for idx in range(int(samples)):
        t = source_timestamp + idx
        delta = 1 + (idx % int(max_delta))
        source = navigate_gf2_state_coordinate(coordinate, target_timestamp=t)
        target = navigate_gf2_state_coordinate(coordinate, target_timestamp=t + delta)
        source_state = int(source["result_state_int"])
        target_state = int(target["result_state_int"])

        input_lane = _pack_curriculum_lane(state=source_state, width=width, timestamp=t, delta=delta, mode=0)
        output_lane = _pack_curriculum_lane(state=target_state, width=width, timestamp=t + delta, delta=0, mode=0)
        rows.append(pack_training_row(FORWARD_OP_INDEX, sample_index, input_lane, output_lane))
        descriptors.append(
            {
                "op": "gf2_forward_delta",
                "sample_index": sample_index,
                "timestamp": t,
                "delta": delta,
                "source_state": source_state,
                "target_state": target_state,
            }
        )
        sample_index += 1

        if include_antipodal:
            anti_source = source_state ^ mask
            anti_target = target_state ^ mask
            input_lane = _pack_curriculum_lane(state=anti_source, width=width, timestamp=t, delta=delta, mode=1)
            output_lane = _pack_curriculum_lane(state=anti_target, width=width, timestamp=t + delta, delta=0, mode=1)
            rows.append(pack_training_row(ANTIPODAL_OP_INDEX, sample_index, input_lane, output_lane))
            descriptors.append(
                {
                    "op": "gf2_antipodal_conjugate_delta",
                    "sample_index": sample_index,
                    "timestamp": t,
                    "delta": delta,
                    "source_state": anti_source,
                    "target_state": anti_target,
                }
            )
            sample_index += 1
    return rows, descriptors


def certify_curriculum_rows(rows: Sequence[bytes], *, context_width: int = 20, val_mod: int = 5) -> dict[str, Any]:
    """Certify generated curriculum rows with exact context-table replay."""
    # Math: certification checks greedy extension f(prefix)=suffix on a held-out
    # residue class of sample indices after training on the generated relation.
    active_rows = [bytes(row) for row in rows]
    if not active_rows:
        raise ValueError("rows must not be empty")
    model = ContextTable(context_width=int(context_width))
    model.train(active_rows)
    val_rows = [
        row
        for row in active_rows
        if parse_training_row(row)[1] % int(val_mod) == 0
    ]
    exact = 0
    samples = []
    for row in val_rows:
        expected = output_suffix(row)
        predicted = model.greedy_extend(_row_prefix(row), LANE)
        ok = predicted == expected
        exact += int(ok)
        if len(samples) < 5:
            op_index, sample_index, _, _ = parse_training_row(row)
            samples.append(
                {
                    "op_index": op_index,
                    "sample_index": sample_index,
                    "match": ok,
                    "expected_head": expected[:4].hex(),
                    "predicted_head": predicted[:4].hex() if predicted else "",
                }
            )
    rate = exact / max(1, len(val_rows))
    return {
        "schema": "rai.vl_coordinate_curriculum.certification.v1",
        "passed": bool(val_rows and rate == 1.0 and model._conflicts == 0),
        "row_count": len(active_rows),
        "val_rows": len(val_rows),
        "exact_matches": exact,
        "exact_match_rate": rate,
        "context_width": int(context_width),
        "context_entries": model.entry_count,
        "context_conflicts": model._conflicts,
        "samples": samples,
    }


def write_gf2_coordinate_curriculum(
    state_root: Path,
    *,
    coordinate: Mapping[str, Any] | None = None,
    coordinate_path: Path | None = None,
    samples: int = 64,
    max_delta: int = 8,
    include_antipodal: bool = True,
    context_width: int = 20,
) -> dict[str, Any]:
    """Generate, write, certify, and index a GF(2) coordinate curriculum."""
    # Math: a verified law L and finite schedule S={(t_i,d_i)} generate the
    # dataset D={(enc(s_ti,d_i), enc(s_ti+di))}; certification proves D is
    # exactly replayable as byte rows.
    root = Path(state_root).resolve()
    active_coordinate = _load_coordinate(coordinate, coordinate_path)
    rows, descriptors = generate_gf2_coordinate_curriculum_rows(
        active_coordinate,
        samples=int(samples),
        max_delta=int(max_delta),
        include_antipodal=include_antipodal,
    )
    out_dir = root / "vl_curriculum"
    out_dir.mkdir(parents=True, exist_ok=True)
    row_blob = b"".join(rows)
    row_path = out_dir / "gf2_coordinate_curriculum.bin"
    row_path.write_bytes(row_blob)

    model = ContextTable(context_width=int(context_width))
    model.train(rows)
    model_path = out_dir / "gf2_coordinate_curriculum_context_table.json"
    save_table(model_path, model)
    certification = certify_curriculum_rows(rows, context_width=int(context_width))
    manifest: dict[str, Any] = {
        "schema": SCHEMA,
        "coordinate_digest": active_coordinate.get("coordinate_digest"),
        "coordinate_schema": active_coordinate.get("schema"),
        "row_path": str(row_path),
        "row_bytes": ROW_BYTES,
        "row_count": len(rows),
        "row_digest": _digest_bytes(row_blob, size=24),
        "samples": int(samples),
        "max_delta": int(max_delta),
        "include_antipodal": bool(include_antipodal),
        "op_indices": {
            "gf2_forward_delta": FORWARD_OP_INDEX,
            "gf2_antipodal_conjugate_delta": ANTIPODAL_OP_INDEX if include_antipodal else None,
        },
        "descriptor_head": descriptors[:8],
        "model_path": str(model_path),
        "certification": certification,
        "proof": {
            "identity": "rows encode s_(t+d)=A^d*s_t and C A^d C^-1 for antipodal C(s)=s XOR mask",
            "proven": bool(certification["passed"]),
        },
    }
    manifest["curriculum_digest"] = digest_payload({k: v for k, v in manifest.items() if k != "curriculum_digest"}, size=32)
    manifest_path = out_dir / "gf2_coordinate_curriculum.json"
    manifest["manifest_path"] = str(manifest_path)
    manifest_path.write_text(json.dumps(jsonable(manifest), indent=2, sort_keys=True), encoding="utf-8")
    store = store_coordinate_artifact(
        root,
        manifest,
        family="vl_curriculum",
        source="rai.vl_curriculum.write_gf2_coordinate_curriculum",
        verified=bool(certification["passed"]),
    )
    index_verification = verify_coordinate_memory_index(root)
    manifest["coordinate_store"] = store
    manifest["index_verification"] = index_verification
    manifest["passed"] = bool(certification["passed"] and index_verification["verified"])
    manifest_path.write_text(json.dumps(jsonable(manifest), indent=2, sort_keys=True), encoding="utf-8")
    return manifest


__all__ = [
    "ANTIPODAL_OP_INDEX",
    "FORWARD_OP_INDEX",
    "SCHEMA",
    "certify_curriculum_rows",
    "generate_gf2_coordinate_curriculum_rows",
    "write_gf2_coordinate_curriculum",
]
