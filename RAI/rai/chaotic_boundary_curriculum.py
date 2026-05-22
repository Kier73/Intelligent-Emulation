"""Boundary curriculum for deterministic CPUs running chaotic programs.

This module does not turn chaos into fake prediction. It does the narrower and
more useful thing: it turns observed fallback lanes into byte lessons that name
where the current law basis failed. RAI can then accumulate boundary evidence as
earned structure for future law discovery.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Mapping, Sequence

from rai.byte_codec import LANE, ROW_BYTES, output_suffix, pack_training_row, parse_training_row, prompt_prefix
from rai.chaotic_cpu_coordinate import (
    build_chaotic_cpu_coordinate,
    unpack_snapshot_words,
    verify_chaotic_cpu_coordinate,
)
from rai.context_table import ContextTable, save_table
from rai.coordinate_memory import store_coordinate_artifact, verify_coordinate_memory_index
from rai.ground_transform_receipt import digest_payload, jsonable


SCHEMA = "rai.chaotic_cpu_boundary_curriculum.v1"
BOUNDARY_OP_INDEX = 120


def _workspace_root() -> Path:
    """Return the Intelligent Emulation workspace root."""
    # Math: RAI/rai/module.py sits two parents below the shared workspace root.
    return Path(__file__).resolve().parents[2]


def _digest_bytes(data: bytes, *, size: int = 16) -> str:
    """Return a compact digest for boundary curriculum rows."""
    # Math: BLAKE2b maps the concatenated row byte string to a finite address.
    return hashlib.blake2b(bytes(data), digest_size=size).hexdigest()


def _row_prefix(row: bytes) -> bytes:
    """Return the prompt prefix of a 36-byte curriculum row."""
    # Math: row = op_index || sample_index || input_lane || output_lane.
    op_index, sample_index, input_lane, _ = parse_training_row(row)
    return prompt_prefix(op_index, sample_index, input_lane)


def _q16(value: float) -> int:
    """Quantize a unit interval metric to uint16."""
    # Math: q=floor(clamp(x,0,1)*(2^16-1)) embeds a real score in Z/(2^16)Z.
    return max(0, min(65535, int(round(float(value) * 65535.0))))


def _q8(value: float) -> int:
    """Quantize a unit interval metric to uint8."""
    # Math: q=floor(clamp(x,0,1)*(2^8-1)) embeds a score in one byte.
    return max(0, min(255, int(round(float(value) * 255.0))))


def _pack_input_lane(
    *,
    lane_index: int,
    width: int,
    cycle: int,
    current_value: int,
    local_groundable_ratio: float,
    transition_entropy: float,
) -> bytes:
    """Pack one chaotic-boundary source coordinate into a RAI lane."""
    # Math: input = L x W x T x x_t x rho_J x H_delta, a finite product of
    # byte-addressed coordinates describing one observed fallback state.
    if int(width) > 32:
        raise ValueError("boundary curriculum currently packs up to 32-bit CPU lanes")
    lane = bytearray(LANE)
    lane[0] = int(lane_index) & 0xFF
    lane[1] = int(width) & 0xFF
    lane[2] = 1  # fallback-boundary class
    lane[3] = _q8(transition_entropy)
    lane[4:8] = int(cycle).to_bytes(4, "little")
    lane[8:12] = (int(current_value) & 0xFFFFFFFF).to_bytes(4, "little")
    lane[12:14] = _q16(local_groundable_ratio).to_bytes(2, "little")
    lane[14:16] = (1).to_bytes(2, "little")
    return bytes(lane)


def _pack_output_lane(
    *,
    lane_index: int,
    width: int,
    next_cycle: int,
    next_value: int,
    transition_popcount: int,
    local_groundable_ratio: float,
) -> bytes:
    """Pack one observed chaotic-boundary target into a RAI lane."""
    # Math: output = L x boundary_flag x proof_flag x W x T+1 x x_(t+1)
    # x popcount(delta) x rho_J, preserving that proof_flag=0 for fallback.
    lane = bytearray(LANE)
    lane[0] = int(lane_index) & 0xFF
    lane[1] = 1  # fallback-boundary class
    lane[2] = 0  # not forward-proven under the current law basis
    lane[3] = int(width) & 0xFF
    lane[4:8] = int(next_cycle).to_bytes(4, "little")
    lane[8:12] = (int(next_value) & 0xFFFFFFFF).to_bytes(4, "little")
    lane[12:14] = int(transition_popcount).to_bytes(2, "little")
    lane[14:16] = _q16(local_groundable_ratio).to_bytes(2, "little")
    return bytes(lane)


def sha256_round_trace(rounds: int = 10) -> tuple[list[bytes], list[tuple[str, int]]]:
    """Generate the Chaotic CPU SHA-256-style round trace used for boundary lessons."""
    # Math: this trace is deterministic execution of SHA-style Boolean and
    # modular maps over prod_i Z/(2^32)Z; chaos appears as fallback lane laws.
    chaotic_root = _workspace_root() / "Chaotic CPU"
    if str(chaotic_root) not in sys.path:
        sys.path.insert(0, str(chaotic_root))
    from chaotic_cpu_emulator import ChaoticCPUSubstrate, ChaoticProgram

    layout = [
        ("PC", 32),
        ("A", 32),
        ("B", 32),
        ("C", 32),
        ("D", 32),
        ("E", 32),
        ("F", 32),
        ("G", 32),
        ("H", 32),
    ]
    cpu = ChaoticCPUSubstrate(reg_widths={name: 32 for name, _ in layout[1:]})
    initial = {
        "A": 0x6A09E667,
        "B": 0xBB67AE85,
        "C": 0x3C6EF372,
        "D": 0xA54FF53A,
        "E": 0x510E527F,
        "F": 0x9B05688C,
        "G": 0x1F83D9AB,
        "H": 0x5BE0CD19,
    }
    for name, value in initial.items():
        cpu.registers[name].set(value)
    program = ChaoticProgram()
    snapshots = [cpu.snapshot()]
    for idx in range(int(rounds)):
        program.step(cpu, round_idx=idx, W_val=(0x61626380 if idx == 0 else 0))
        snapshots.append(cpu.snapshot())
    return snapshots, layout


def generate_chaotic_boundary_rows(
    coordinate: Mapping[str, Any],
    snapshots: Sequence[bytes | bytearray | str],
) -> tuple[list[bytes], list[dict[str, Any]]]:
    """Generate byte rows for observed fallback-lane transitions."""
    # Math: for fallback lanes F and observed cycles t, rows encode
    # (lane,t,x_t,rho,H)->(lane,t+1,x_(t+1),proof=0), a finite boundary relation.
    verification = verify_chaotic_cpu_coordinate(coordinate)
    if not verification["verified"]:
        raise ValueError("cannot generate boundary curriculum from an unverified Chaotic CPU coordinate")
    layout = coordinate.get("register_layout", ())
    words = unpack_snapshot_words(snapshots, layout)
    metrics = coordinate.get("chaotic_metrics", {})
    lane_metrics = {
        int(item.get("lane_index", -1)): item
        for item in metrics.get("lane_metrics", [])
        if isinstance(item, Mapping)
    }
    fallback_lanes = [
        int(item.get("lane_index", -1))
        for item in metrics.get("lane_metrics", [])
        if isinstance(item, Mapping) and not bool(item.get("proven", False))
    ]
    rows: list[bytes] = []
    descriptors: list[dict[str, Any]] = []
    sample_index = 0
    for cycle in range(len(words) - 1):
        for lane_index in fallback_lanes:
            lane_metric = lane_metrics[lane_index]
            width = int(lane_metric.get("width", 32))
            modulus = 1 << width
            current_value = int(words[cycle][lane_index]) % modulus
            next_value = int(words[cycle + 1][lane_index]) % modulus
            transition = (next_value - current_value) % modulus
            local_ratio = float(lane_metric.get("local_groundable_window_ratio", 0.0))
            entropy = float(lane_metric.get("mean_transition_entropy", 0.0))
            input_lane = _pack_input_lane(
                lane_index=lane_index,
                width=width,
                cycle=cycle,
                current_value=current_value,
                local_groundable_ratio=local_ratio,
                transition_entropy=entropy,
            )
            output_lane = _pack_output_lane(
                lane_index=lane_index,
                width=width,
                next_cycle=cycle + 1,
                next_value=next_value,
                transition_popcount=int(transition).bit_count(),
                local_groundable_ratio=local_ratio,
            )
            rows.append(pack_training_row(BOUNDARY_OP_INDEX, sample_index, input_lane, output_lane))
            descriptors.append(
                {
                    "sample_index": sample_index,
                    "lane_index": lane_index,
                    "register": lane_metric.get("register"),
                    "cycle": cycle,
                    "next_cycle": cycle + 1,
                    "current_value": current_value,
                    "next_value": next_value,
                    "transition_popcount": int(transition).bit_count(),
                    "local_groundable_window_ratio": local_ratio,
                    "mean_transition_entropy": entropy,
                    "proven_forward": False,
                }
            )
            sample_index += 1
    if not rows:
        raise ValueError("Chaotic CPU coordinate has no fallback lanes to teach")
    return rows, descriptors


def certify_boundary_rows(rows: Sequence[bytes], *, context_width: int = 20, val_mod: int = 5) -> dict[str, Any]:
    """Certify boundary rows by exact context-table replay."""
    # Math: certification checks f(prefix)=suffix on a held-out congruence
    # class while conflict count proves the finite relation is single-valued.
    active_rows = [bytes(row) for row in rows]
    if not active_rows:
        raise ValueError("rows must not be empty")
    model = ContextTable(context_width=int(context_width))
    model.train(active_rows)
    val_rows = [row for row in active_rows if parse_training_row(row)[1] % int(val_mod) == 0]
    exact = 0
    samples = []
    for row in val_rows:
        expected = output_suffix(row)
        predicted = model.greedy_extend(_row_prefix(row), LANE)
        ok = predicted == expected
        exact += int(ok)
        if len(samples) < 5:
            op_index, sample_index, input_lane, _ = parse_training_row(row)
            samples.append(
                {
                    "op_index": op_index,
                    "sample_index": sample_index,
                    "lane_index": input_lane[0],
                    "match": ok,
                    "expected_head": expected[:4].hex(),
                    "predicted_head": predicted[:4].hex() if predicted else "",
                }
            )
    rate = exact / max(1, len(val_rows))
    return {
        "schema": "rai.chaotic_cpu_boundary_curriculum.certification.v1",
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


def write_chaotic_cpu_boundary_curriculum(
    state_root: Path,
    *,
    rounds: int = 10,
    timestamp: int = 4,
    context_width: int = 20,
) -> dict[str, Any]:
    """Generate, write, certify, and index Chaotic CPU boundary curriculum."""
    # Math: the finite observed trace T supplies boundary relation
    # B={(lane,t,x_t)->(lane,t+1,x_(t+1),proof=0)} for non-law-bearing lanes.
    root = Path(state_root).resolve()
    snapshots, layout = sha256_round_trace(rounds=rounds)
    coordinate = build_chaotic_cpu_coordinate(
        substrate_id="byte_channel.chaotic_cpu.sha256_round_boundary",
        snapshots=snapshots,
        register_layout=layout,
        timestamp=int(timestamp),
        program_id="sha256_round_boundary_curriculum",
        metadata={"rounds": int(rounds), "curriculum": "fallback_boundary"},
    )
    coordinate_verification = verify_chaotic_cpu_coordinate(coordinate)
    coordinate_store = store_coordinate_artifact(
        root,
        coordinate,
        family="chaotic_cpu",
        source="Chaotic CPU/chaotic_cpu_emulator.py",
        verified=bool(coordinate_verification["verified"]),
    )
    rows, descriptors = generate_chaotic_boundary_rows(coordinate, snapshots)
    row_blob = b"".join(rows)
    out_dir = root / "vl_curriculum"
    out_dir.mkdir(parents=True, exist_ok=True)
    row_path = out_dir / "chaotic_cpu_boundary_curriculum.bin"
    row_path.write_bytes(row_blob)
    model = ContextTable(context_width=int(context_width))
    model.train(rows)
    model_path = out_dir / "chaotic_cpu_boundary_context_table.json"
    save_table(model_path, model)
    certification = certify_boundary_rows(rows, context_width=int(context_width))
    fallback_lane_count = int(coordinate.get("chaos_boundary", {}).get("fallback_lane_count", 0))
    manifest: dict[str, Any] = {
        "schema": SCHEMA,
        "coordinate_digest": coordinate.get("coordinate_digest"),
        "coordinate_schema": coordinate.get("schema"),
        "row_path": str(row_path),
        "row_bytes": ROW_BYTES,
        "row_count": len(rows),
        "row_digest": _digest_bytes(row_blob, size=24),
        "rounds": int(rounds),
        "timestamp": int(timestamp),
        "fallback_lane_count": fallback_lane_count,
        "proof": {
            "identity": "rows encode observed fallback relation x_t -> x_(t+1); proof_forward remains false",
            "coordinate_verified": bool(coordinate_verification["verified"]),
            "coordinate_forward_proven": bool(coordinate.get("proof", {}).get("proven_forward")),
            "proven": bool(certification["passed"] and not coordinate.get("proof", {}).get("proven_forward", True)),
        },
        "op_indices": {"chaotic_fallback_boundary": BOUNDARY_OP_INDEX},
        "descriptor_head": descriptors[:8],
        "model_path": str(model_path),
        "certification": certification,
        "coordinate_store": coordinate_store,
    }
    manifest["curriculum_digest"] = digest_payload({k: v for k, v in manifest.items() if k != "curriculum_digest"}, size=32)
    manifest_path = out_dir / "chaotic_cpu_boundary_curriculum.json"
    manifest["manifest_path"] = str(manifest_path)
    manifest_path.write_text(json.dumps(jsonable(manifest), indent=2, sort_keys=True), encoding="utf-8")
    curriculum_store = store_coordinate_artifact(
        root,
        manifest,
        family="chaotic_cpu_boundary_curriculum",
        source="rai.chaotic_boundary_curriculum.write_chaotic_cpu_boundary_curriculum",
        verified=bool(certification["passed"]),
    )
    index_verification = verify_coordinate_memory_index(root)
    manifest["curriculum_store"] = curriculum_store
    manifest["index_verification"] = index_verification
    manifest["passed"] = bool(
        coordinate_verification["verified"]
        and certification["passed"]
        and index_verification["verified"]
        and fallback_lane_count > 0
        and not coordinate.get("proof", {}).get("proven_forward", True)
    )
    manifest_path.write_text(json.dumps(jsonable(manifest), indent=2, sort_keys=True), encoding="utf-8")
    return manifest


__all__ = [
    "BOUNDARY_OP_INDEX",
    "SCHEMA",
    "certify_boundary_rows",
    "generate_chaotic_boundary_rows",
    "sha256_round_trace",
    "write_chaotic_cpu_boundary_curriculum",
]
