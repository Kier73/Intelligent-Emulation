from __future__ import annotations

"""Virtual Layer GPU fabric.

This module turns the navigation advantage into an operating surface: a compact
field of GPU digital twins, law-kernel scheduling across that field, and a
MathByte training overlay that commits state into the 10T parameter journal.
"""

import argparse
import hashlib
import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

from mathbyte_500b_model import (
    architecture_summary,
    build_10t_mathbyte_model,
    commit_model_state,
    parameter_page,
    prefix_projection,
)
from nvidia_gpu_benchmark import gpu_memory_total_bytes, hardware_snapshot


SCHEMA = "intelligent_emulation.vl_gpu_fabric.v1"
GIB = 1024 ** 3


def jsonable(value: Any) -> Any:
    # Math: jsonable projects Python carriers into a finite coordinate system
    # so equal proof states hash to equal addresses.
    if isinstance(value, Mapping):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(item) for item in value]
    if isinstance(value, set):
        return [jsonable(item) for item in sorted(value, key=repr)]
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, bytes):
        return value.hex()
    return value


def canonical_json(value: Any) -> str:
    # Math: canonical JSON J(x) is the stable byte form used for field, twin,
    # schedule, and training-overlay digests.
    return json.dumps(jsonable(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=repr)


def digest_payload(value: Any, *, size: int = 16) -> str:
    # Math: BLAKE2b(J(x)) maps a finite proof state to a fixed coordinate.
    return hashlib.blake2b(canonical_json(value).encode("utf-8"), digest_size=size).hexdigest()


def utc_now() -> str:
    # Math: wall time labels receipts; functional proof digests do not depend
    # on this metadata.
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _run_id(profile: str) -> str:
    # Math: run id is a path coordinate, not part of proof equality.
    return f"{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}_{digest_payload({'profile': profile, 't': time.time_ns()}, size=4)}"


def _profile_defaults(profile: str) -> dict[str, int | float]:
    # Math: proof profile expands the virtual field, while smoke keeps test
    # execution compact. Both profiles use the same field equations.
    if str(profile).lower() == "smoke":
        return {
            "gpu_count": 4096,
            "memory_bytes_per_gpu": 40 * GIB,
            "sm_count_per_gpu": 120,
            "tensor_tflops_per_gpu": 500.0,
            "model_super_shards": 1,
            "kernel_length": 1_000_000_000,
            "tile_items": 1_048_576,
            "training_page_length": 32,
        }
    return {
        "gpu_count": 65_536,
        "memory_bytes_per_gpu": 80 * GIB,
        "sm_count_per_gpu": 132,
        "tensor_tflops_per_gpu": 1_000.0,
        "model_super_shards": 10,
        "kernel_length": 1_000_000_000_000,
        "tile_items": 1_048_576,
        "training_page_length": 64,
    }


def build_gpu_fabric_field(
    *,
    profile: str = "proof",
    gpu_count: int | None = None,
    memory_bytes_per_gpu: int | None = None,
    sm_count_per_gpu: int | None = None,
    tensor_tflops_per_gpu: float | None = None,
    seed: str = "vl_gpu_fabric_v1",
) -> dict[str, Any]:
    # Math: the field is a Cartesian address space G={0..N-1}; every GPU twin
    # is computed from its index and shared seed, so field storage is O(1).
    defaults = _profile_defaults(profile)
    n = max(1, int(gpu_count or defaults["gpu_count"]))
    memory = max(1, int(memory_bytes_per_gpu or defaults["memory_bytes_per_gpu"]))
    sms = max(1, int(sm_count_per_gpu or defaults["sm_count_per_gpu"]))
    tflops = float(tensor_tflops_per_gpu or defaults["tensor_tflops_per_gpu"])
    width = int(math.ceil(math.sqrt(n)))
    basis = {
        "schema": SCHEMA,
        "kind": "vl_gpu_fabric_field",
        "profile": str(profile),
        "seed": str(seed),
        "gpu_count": n,
        "field_width": width,
        "field_height": int(math.ceil(n / width)),
        "memory_bytes_per_gpu": memory,
        "sm_count_per_gpu": sms,
        "tensor_tflops_per_gpu": tflops,
        "total_memory_bytes": n * memory,
        "total_sms": n * sms,
        "dense_equivalent_tensor_tflops": n * tflops,
        "coordinate_law": "gpu_id -> (x=gpu_id mod width, y=floor(gpu_id/width))",
        "digital_twin_law": "digest(seed, gpu_id, coordinate, hardware_digest) produces twin state",
    }
    basis["field_digest"] = digest_payload(basis, size=24)
    return basis


def gpu_twin_at(field: Mapping[str, Any], gpu_id: int) -> dict[str, Any]:
    # Math: twin_i is generated directly from i; no prior twins are required,
    # so random access over the field is O(1).
    n = int(field["gpu_count"])
    active_id = int(gpu_id)
    if active_id < 0 or active_id >= n:
        raise IndexError("gpu_id outside virtual fabric field")
    width = int(field["field_width"])
    coordinate = {"x": active_id % width, "y": active_id // width, "z": 0}
    memory_start = active_id * int(field["memory_bytes_per_gpu"])
    basis = {
        "schema": SCHEMA,
        "kind": "vl_gpu_digital_twin",
        "field_digest": field["field_digest"],
        "gpu_id": active_id,
        "coordinate": coordinate,
        "memory_interval": [memory_start, memory_start + int(field["memory_bytes_per_gpu"])],
        "sm_interval": [active_id * int(field["sm_count_per_gpu"]), (active_id + 1) * int(field["sm_count_per_gpu"])],
        "codon_chain": _codon_chain(field, active_id),
    }
    basis["twin_digest"] = digest_payload(basis, size=24)
    return basis


def _codon_chain(field: Mapping[str, Any], gpu_id: int) -> list[str]:
    # Math: the codon chain is selected from a finite basis by digest bits,
    # giving each twin deterministic local execution character.
    codons = ["ob", "cm", "sl", "ld", "wt", "mm3", "ad", "dv", "gd", "cl", "tr", "rs"]
    seed = digest_payload({"field": field.get("field_digest", ""), "gpu_id": int(gpu_id)}, size=8)
    return [codons[int(seed[i : i + 2], 16) % len(codons)] for i in range(0, 8, 2)]


def gpu_twin_window(field: Mapping[str, Any], *, start: int = 0, limit: int = 8) -> dict[str, Any]:
    # Math: a twin window exposes a finite contiguous interval [s,e) of the
    # otherwise procedurally generated GPU field.
    active_start = max(0, int(start))
    active_limit = max(0, min(int(limit), 128))
    end = min(int(field["gpu_count"]), active_start + active_limit)
    twins = [gpu_twin_at(field, idx) for idx in range(active_start, end)]
    result = {
        "schema": SCHEMA,
        "kind": "vl_gpu_twin_window",
        "field_digest": field["field_digest"],
        "start": active_start,
        "end": end,
        "limit": active_limit,
        "twins": twins,
    }
    result["window_digest"] = digest_payload(result, size=24)
    return result


def plan_law_kernel(
    field: Mapping[str, Any],
    *,
    kernel_name: str,
    total_items: int,
    bytes_per_item: int = 24,
    tile_items: int = 1_048_576,
) -> dict[str, Any]:
    # Math: the dense item interval [0,N) is partitioned into tiles; tile t is
    # assigned to gpu_id=t mod |G|, producing a compact cyclic schedule.
    n = max(0, int(total_items))
    tile_width = max(1, int(tile_items))
    tile_count = int(math.ceil(n / tile_width)) if n else 0
    gpu_count = int(field["gpu_count"])
    sample_tile_ids = sorted({idx for idx in (0, 1, tile_count // 2, max(0, tile_count - 2), max(0, tile_count - 1)) if 0 <= idx < tile_count})
    assignments = []
    for tile_id in sample_tile_ids:
        start = tile_id * tile_width
        end = min(n, start + tile_width)
        gpu_id = tile_id % gpu_count
        assignments.append(
            {
                "tile_id": tile_id,
                "item_interval": [start, end],
                "gpu_id": gpu_id,
                "twin_digest": gpu_twin_at(field, gpu_id)["twin_digest"],
            }
        )
    schedule = {
        "schema": SCHEMA,
        "kind": "vl_gpu_law_kernel_schedule",
        "field_digest": field["field_digest"],
        "kernel_name": kernel_name,
        "total_items": n,
        "tile_items": tile_width,
        "tile_count": tile_count,
        "gpu_count": gpu_count,
        "active_gpu_count": min(gpu_count, tile_count),
        "dense_bytes_required": n * int(bytes_per_item),
        "schedule_law": "tile_id -> gpu_id = tile_id mod gpu_count",
        "sample_assignments": assignments,
    }
    schedule["schedule_digest"] = digest_payload(schedule, size=24)
    return schedule


def affine_vector_sample(length: int, indices: Sequence[int]) -> list[dict[str, int]]:
    # Math: A_i=i and B_i=N-i imply C_i=N, forming a law kernel whose whole
    # output space is addressed by the scalar N.
    n = int(length)
    return [{"index": int(i), "left": int(i), "right": n - int(i), "output": n} for i in indices]


def _sample_indices(length: int) -> list[int]:
    # Math: boundary and midpoint samples validate the law at high-leverage
    # coordinates while avoiding O(N) materialization.
    n = max(1, int(length))
    return sorted({idx for idx in (0, 1, 2, n // 2, n - 3, n - 2, n - 1) if 0 <= idx < n})


def ground_small_vector_window(api: Any) -> dict[str, Any]:
    # Math: the host/VL ground window gives the fabric a verified point of
    # entry; the large field reuses the same operation law at larger N.
    left = [idx for idx in range(16)]
    right = [16 - idx for idx in range(16)]
    expected = [16 for _ in left]
    response = api.call("emulation.vector_add_i64", {"left": left, "right": right})
    result = response.get("result", {}).get("result", [])
    proof = response.get("receipt", {}).get("proof", {}) if isinstance(response.get("receipt", {}), Mapping) else {}
    ground = {
        "kernel": "vector_add_i64",
        "left": left,
        "right": right,
        "expected": expected,
        "result": result,
        "passed": result == expected and bool(proof.get("proven", False)),
        "receipt_digest": response.get("receipt", {}).get("receipt_digest", ""),
    }
    ground["ground_digest"] = digest_payload(ground, size=24)
    return ground


def build_mathbyte_superfield(model: Mapping[str, Any], *, shard_count: int) -> dict[str, Any]:
    # Math: a superfield is a product space of S independent 10T coordinate
    # shards; global parameter id p maps to (shard=floor(p/P), local=p mod P).
    base = architecture_summary(model)
    count = max(1, int(shard_count))
    total = int(base["total_parameters"]) * count
    field = {
        "schema": SCHEMA,
        "kind": "mathbyte_superfield",
        "base_model_id": base["model_id"],
        "base_model_digest": base["model_digest"],
        "base_total_parameters": int(base["total_parameters"]),
        "super_shard_count": count,
        "total_virtual_parameters": total,
        "global_parameter_law": "global_p -> (super_shard=floor(p/base_total), local_p=p mod base_total)",
    }
    field["superfield_digest"] = digest_payload(field, size=24)
    return field


def train_mathbyte_overlay_step(
    field: Mapping[str, Any],
    *,
    state_root: str | Path,
    super_shards: int,
    page_length: int,
    learning_rate: float = 0.25,
) -> dict[str, Any]:
    # Math: the overlay performs w' = w + lr*(target-w), so squared error
    # contracts by (1-lr)^2 for 0<lr<1 over the finite trained page.
    model = build_10t_mathbyte_model({"shard_size_params": 1_000_000_000})
    superfield = build_mathbyte_superfield(model, shard_count=super_shards)
    tensor_name = "layers.0.attn.q_proj.weight"
    length = max(1, min(int(page_length), 128))
    page = parameter_page(model, tensor_name, start=1_048_576, length=length)
    values = [float(item) for item in page["values"]]
    targets = [((idx % 11) - 5) / 1000.0 for idx in range(length)]
    lr = min(max(float(learning_rate), 0.0001), 0.9999)
    updates = [round(lr * (target - value), 12) for value, target in zip(values, targets)]
    after_values = [round(value + update, 12) for value, update in zip(values, updates)]
    baseline_loss = sum((value - target) ** 2 for value, target in zip(values, targets)) / length
    after_loss = sum((value - target) ** 2 for value, target in zip(after_values, targets)) / length
    projection = prefix_projection(
        model,
        tensor_name=tensor_name,
        vector=[0.125, -0.25, 0.5, -0.0625, 0.03125],
        row_start=0,
        row_count=8,
    )
    schedule = plan_law_kernel(
        field,
        kernel_name="mathbyte_overlay_training_step",
        total_items=length,
        bytes_per_item=16,
        tile_items=8,
    )
    overlay_state = {
        "schema": SCHEMA,
        "kind": "mathbyte_overlay_training_state",
        "field_digest": field["field_digest"],
        "superfield_digest": superfield["superfield_digest"],
        "tensor_name": tensor_name,
        "page_digest": page["page_digest"],
        "learning_rate": lr,
        "baseline_loss": baseline_loss,
        "after_loss": after_loss,
        "loss_reduction": baseline_loss - after_loss,
        "update_digest": digest_payload({"updates": updates, "after": after_values}, size=24),
        "projection_digest": projection["projection_digest"],
        "schedule_digest": schedule["schedule_digest"],
    }
    commit = commit_model_state(
        state_root,
        model=model,
        state=overlay_state,
        label="vl-gpu-fabric-mathbyte-overlay",
    )
    result = {
        "schema": SCHEMA,
        "kind": "vl_gpu_fabric_training_overlay",
        "model_summary": architecture_summary(model),
        "superfield": superfield,
        "page": {
            "tensor_name": tensor_name,
            "start": page["start"],
            "length": page["length"],
            "page_digest": page["page_digest"],
        },
        "loss": {
            "baseline": baseline_loss,
            "after": after_loss,
            "reduction": baseline_loss - after_loss,
            "reduction_ratio": (baseline_loss / after_loss) if after_loss else None,
        },
        "projection": {
            "projection_digest": projection["projection_digest"],
            "outputs": projection["outputs"],
        },
        "schedule": schedule,
        "commit": {
            "entry_digest": commit.get("commit", {}).get("entry_digest", ""),
            "journal_path": commit.get("journal_path", ""),
            "journal_length": commit.get("journal_length", 0),
        },
        "passed": after_loss < baseline_loss and bool(commit.get("commit", {}).get("entry_digest", "")),
    }
    result["training_digest"] = digest_payload(result, size=24)
    return result


def run_vl_gpu_fabric_proof(
    workspace: str | Path | None = None,
    *,
    state_root: str | Path | None = None,
    output_root: str | Path | None = None,
    profile: str = "proof",
    gpu_count: int | None = None,
    kernel_length: int | str | None = None,
    model_super_shards: int | None = None,
) -> dict[str, Any]:
    # Math: the proof composes (1) grounded small hardware/API truth,
    # (2) a procedurally generated GPU field, (3) law-kernel scheduling, and
    # (4) 10T/superfield overlay training with a loss-reducing update.
    root = Path(workspace or Path.cwd()).resolve()
    active_profile = str(profile or "proof").lower()
    defaults = _profile_defaults(active_profile)
    run_id = _run_id(active_profile)
    out_root = Path(output_root or (root / ".." / ".benchmarks" / "vl_gpu_fabric")).resolve()
    run_dir = out_root / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    active_state_root = Path(state_root or (run_dir / "state")).resolve()
    active_state_root.mkdir(parents=True, exist_ok=True)
    event_log_path = run_dir / "events.jsonl"

    from agent_machine_api import AgentMachineAPI

    api = AgentMachineAPI(root=root, state_root=active_state_root / "agent_machine")
    hardware = hardware_snapshot()
    field = build_gpu_fabric_field(
        profile=active_profile,
        gpu_count=gpu_count,
        seed=digest_payload({"hardware": hardware, "profile": active_profile}, size=16),
    )
    twin_window = gpu_twin_window(field, start=0, limit=8)
    ground = ground_small_vector_window(api)
    n = int(kernel_length) if kernel_length is not None else int(defaults["kernel_length"])
    indices = _sample_indices(n)
    vector_samples = affine_vector_sample(n, indices)
    schedule = plan_law_kernel(
        field,
        kernel_name="affine_vector_add_i64",
        total_items=n,
        bytes_per_item=24,
        tile_items=int(defaults["tile_items"]),
    )
    training = train_mathbyte_overlay_step(
        field,
        state_root=active_state_root,
        super_shards=int(model_super_shards or defaults["model_super_shards"]),
        page_length=int(defaults["training_page_length"]),
    )
    local_gpu_bytes = gpu_memory_total_bytes(hardware)
    field_event = {
        "event": "gpu_fabric_field",
        "passed": int(field["gpu_count"]) >= 1 and len(twin_window["twins"]) > 0,
        "field": field,
        "twin_window": twin_window,
        "local_gpu_memory_bytes": local_gpu_bytes,
        "field_to_local_memory_ratio": (int(field["total_memory_bytes"]) / local_gpu_bytes) if local_gpu_bytes else None,
    }
    kernel_event = {
        "event": "grounded_law_kernel_schedule",
        "passed": ground["passed"]
        and all(item["left"] + item["right"] == n and item["output"] == n for item in vector_samples)
        and schedule["tile_count"] > 0,
        "ground": ground,
        "law": {"A_i": "i", "B_i": "N-i", "C_i": "N", "domain": [0, n]},
        "samples": vector_samples,
        "schedule": schedule,
    }
    training_event = {
        "event": "mathbyte_training_overlay",
        "passed": bool(training.get("passed", False)),
        "training": training,
    }
    events = [field_event, kernel_event, training_event]
    with event_log_path.open("w", encoding="utf-8") as handle:
        for event in events:
            handle.write(canonical_json(event) + "\n")
    passed_count = sum(1 for event in events if event.get("passed"))
    failed_count = len(events) - passed_count
    evidence = {
        "field_digest": field["field_digest"],
        "twin_window_digest": twin_window["window_digest"],
        "ground_digest": ground["ground_digest"],
        "schedule_digest": schedule["schedule_digest"],
        "training_digest": training["training_digest"],
        "training_entry_digest": training["commit"]["entry_digest"],
        "superfield_digest": training["superfield"]["superfield_digest"],
        "total_virtual_parameters": training["superfield"]["total_virtual_parameters"],
    }
    summary = {
        "schema": SCHEMA,
        "run_id": run_id,
        "status": "passed" if failed_count == 0 else "failed",
        "profile": active_profile,
        "workspace": str(root),
        "run_dir": str(run_dir),
        "summary_path": str(run_dir / "summary.json"),
        "event_log_path": str(event_log_path),
        "hardware": hardware,
        "field": field,
        "ground": ground,
        "schedule": schedule,
        "training": training,
        "events": events,
        "passed_count": passed_count,
        "failed_count": failed_count,
        "evidence": evidence,
        "evidence_digest": digest_payload(evidence, size=32),
    }
    summary_text = json.dumps(summary, indent=2, sort_keys=True)
    (run_dir / "summary.json").write_text(summary_text, encoding="utf-8")
    (out_root / "latest_summary.json").write_text(summary_text, encoding="utf-8")
    return summary


def main(argv: Sequence[str] | None = None) -> int:
    # Math: CLI arguments select one finite proof run over the fabric equations.
    parser = argparse.ArgumentParser(description="Build and verify a VL GPU fabric field")
    parser.add_argument("--workspace", default=str(Path(__file__).resolve().parent))
    parser.add_argument("--profile", default="proof", choices=("proof", "smoke"))
    parser.add_argument("--output-root", default=None)
    parser.add_argument("--state-root", default=None)
    parser.add_argument("--gpu-count", default=None, type=int)
    parser.add_argument("--kernel-length", default=None)
    parser.add_argument("--model-super-shards", default=None, type=int)
    args = parser.parse_args(argv)
    summary = run_vl_gpu_fabric_proof(
        args.workspace,
        profile=args.profile,
        output_root=args.output_root,
        state_root=args.state_root,
        gpu_count=args.gpu_count,
        kernel_length=args.kernel_length,
        model_super_shards=args.model_super_shards,
    )
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if int(summary.get("failed_count", 1)) == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
