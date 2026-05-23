from __future__ import annotations

"""Persistent GPU-process emulation for the agent-facing Virtual Layer API.

The public API already exposes stateless GPU kernels.  This module adds the
next layer: a durable GPU process coordinate that can run kernels, keep an
event chain, and commit its state into the MathByte model journal.
"""

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence


SCHEMA = "intelligent_emulation.gpu_process.v1"
I64_BYTES = 8
DEFAULT_VRAM_SIZE = 0x100000
DEFAULT_RAM_SIZE = 0x20000
SUPPORTED_OPERATIONS = ("vector_add_i64", "matmul_i64")


def utc_now() -> str:
    # Math: event time is metadata; digest proofs compare functional state and
    # explicitly include time only for unique event-chain coordinates.
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def jsonable(value: Any) -> Any:
    # Math: jsonable projects Python containers into a finite JSON basis before
    # hashing or persistence, so equal states have equal byte representations.
    if isinstance(value, Mapping):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(item) for item in value]
    if isinstance(value, set):
        return [jsonable(item) for item in sorted(value, key=repr)]
    if isinstance(value, bytes):
        return value.hex()
    if isinstance(value, Path):
        return str(value)
    return value


def canonical_json(value: Any) -> str:
    # Math: canonical JSON J(x) is the total ordering used for process ids,
    # event digests, and proof digests.
    return json.dumps(jsonable(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=repr)


def digest_payload(value: Any, *, size: int = 16) -> str:
    # Math: digest(x)=BLAKE2b(J(x)) compresses a finite process projection into
    # a stable coordinate while preserving equality checks.
    return hashlib.blake2b(canonical_json(value).encode("utf-8"), digest_size=size).hexdigest()


def i64_wrap(value: int) -> int:
    # Math: signed i64 arithmetic is Z/(2^64 Z) projected to the balanced JSON
    # interval [-2^63, 2^63-1].
    residue = int(value) & ((1 << 64) - 1)
    return residue - (1 << 64) if residue & (1 << 63) else residue


def _process_root(state_root: str | Path) -> Path:
    # Math: all GPU process coordinates are stored under one finite namespace
    # rooted at the API state coordinate.
    return Path(state_root).resolve() / "gpu_processes"


def _safe_identifier(value: str, *, fallback_basis: Mapping[str, Any]) -> str:
    # Math: user supplied ids are projected to a filesystem-safe alphabet; an
    # empty projection falls back to a digest coordinate.
    text = str(value or "").strip()
    if text:
        safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", text).strip("._-")
        if safe:
            return safe[:96]
    return f"gpu_proc_{digest_payload(fallback_basis, size=12)}"


def _process_dir(state_root: str | Path, process_id: str) -> Path:
    # Math: a process directory is the addressable storage cell for one GPU
    # process id inside the process namespace.
    return _process_root(state_root) / _safe_identifier(process_id, fallback_basis={"process_id": process_id})


def _process_file(state_root: str | Path, process_id: str) -> Path:
    # Math: process metadata is a single JSON projection separate from the
    # monotone event journal.
    return _process_dir(state_root, process_id) / "process.json"


def _events_file(state_root: str | Path, process_id: str) -> Path:
    # Math: process events are an append-only sequence E_0..E_n with digest
    # links between adjacent rows.
    return _process_dir(state_root, process_id) / "events.jsonl"


def _read_json(path: Path) -> dict[str, Any]:
    # Math: reading one JSON cell reopens its finite state vector.
    return dict(json.loads(path.read_text(encoding="utf-8")))


def _write_json(path: Path, payload: Mapping[str, Any]) -> None:
    # Math: writing uses canonical JSON so stored process coordinates are
    # stable under key ordering.
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(canonical_json(payload) + "\n", encoding="utf-8")


def _read_events(path: Path) -> list[dict[str, Any]]:
    # Math: a journal read folds newline-delimited finite JSON rows into an
    # ordered event vector, ignoring malformed non-coordinates.
    rows: list[dict[str, Any]] = []
    if not path.exists():
        return rows
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            raw = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(raw, Mapping):
            rows.append(dict(raw))
    return rows


def _event_digest_basis(event: Mapping[str, Any]) -> dict[str, Any]:
    # Math: an event digest commits to every event coordinate except the digest
    # field itself.
    return {str(key): value for key, value in event.items() if str(key) != "event_digest"}


def verify_event_chain(events: Sequence[Mapping[str, Any]]) -> bool:
    # Math: the chain is valid when each previous digest equals the digest of
    # the preceding event and every row recomputes to its stored digest.
    previous = ""
    for event in events:
        if str(event.get("previous_event_digest", "")) != previous:
            return False
        recomputed = digest_payload(_event_digest_basis(event), size=24)
        if str(event.get("event_digest", "")) != recomputed:
            return False
        previous = recomputed
    return True


def _normalize_description(description: Any) -> dict[str, Any]:
    # Math: arbitrary agent intent is projected into an object coordinate so it
    # can address a process deterministically.
    if isinstance(description, Mapping):
        return dict(description)
    return {"objective": str(description)}


def _normalize_config(config: Mapping[str, Any] | None) -> dict[str, Any]:
    # Math: process config is a bounded machine vector; sizes are clamped to
    # positive byte counts and unsupported ABI choices are not introduced.
    raw = dict(config or {})
    return {
        "process_id": str(raw.get("process_id", "")),
        "vm_session_id": str(raw.get("vm_session_id", "")),
        "ram_size": max(0x1000, int(raw.get("ram_size", DEFAULT_RAM_SIZE))),
        "vram_size": max(0x4000, int(raw.get("vram_size", DEFAULT_VRAM_SIZE))),
        "abi": "little_endian_signed_i64",
        "supported_operations": list(SUPPORTED_OPERATIONS),
    }


def create_gpu_process(state_root: str | Path, *, description: Any = "", config: Mapping[str, Any] | None = None) -> dict[str, Any]:
    # Math: process creation maps (description, config) -> process_id and
    # creates one durable coordinate if it does not already exist.
    desc = _normalize_description(description)
    cfg = _normalize_config(config)
    basis = {"description": desc, "config": {k: v for k, v in cfg.items() if k not in {"process_id", "vm_session_id"}}}
    process_id = _safe_identifier(cfg.get("process_id", ""), fallback_basis=basis)
    path = _process_file(state_root, process_id)
    if path.exists():
        process = _read_json(path)
        return {"schema": SCHEMA, "status": "modeled", "created": False, "process": process}
    vm_session_id = _safe_identifier(cfg.get("vm_session_id", ""), fallback_basis={"vm": process_id})
    if not str(vm_session_id).startswith("gpu_vm_"):
        vm_session_id = f"gpu_vm_{vm_session_id}"
    process_basis = {
        "schema": SCHEMA,
        "kind": "gpu_process",
        "process_id": process_id,
        "vm_session_id": vm_session_id,
        "description": desc,
        "config": {key: value for key, value in cfg.items() if key not in {"process_id", "vm_session_id"}},
        "event_count": 0,
        "last_event_digest": "",
        "last_output_digest": "",
    }
    process = dict(process_basis)
    process["created_at"] = utc_now()
    process["process_digest"] = digest_payload(process_basis, size=24)
    _write_json(path, process)
    return {"schema": SCHEMA, "status": "modeled", "created": True, "process": process}


def load_gpu_process(state_root: str | Path, process_id: str) -> dict[str, Any]:
    # Math: process loading selects one persisted process coordinate by id.
    path = _process_file(state_root, process_id)
    if not path.exists():
        raise KeyError(f"unknown GPU process: {process_id}")
    return _read_json(path)


def read_gpu_process(state_root: str | Path, *, process_id: str, limit: int = 10) -> dict[str, Any]:
    # Math: process read returns metadata plus a finite suffix of the event
    # chain and verifies the whole chain continuity.
    process = load_gpu_process(state_root, process_id)
    events = _read_events(_events_file(state_root, process_id))
    active_limit = max(0, int(limit))
    suffix = events[-active_limit:] if active_limit else []
    chain_valid = verify_event_chain(events)
    result = {
        "schema": SCHEMA,
        "kind": "gpu_process_read",
        "status": "modeled",
        "process": process,
        "event_count": len(events),
        "chain_valid": chain_valid,
        "events": suffix,
    }
    result["read_digest"] = digest_payload({"process": process, "events": events, "chain_valid": chain_valid}, size=24)
    return result


def _append_gpu_event(
    state_root: str | Path,
    *,
    process: Mapping[str, Any],
    operation: str,
    inputs: Mapping[str, Any],
    exact_projection: Mapping[str, Any],
    navigated_projection: Mapping[str, Any],
    result: Mapping[str, Any],
    vm_evidence: Mapping[str, Any],
    proven: bool,
) -> dict[str, Any]:
    # Math: appending E_n extends the process chain with previous digest d_{n-1}
    # and commits input/output/proof coordinates in one row.
    process_id = str(process["process_id"])
    events_path = _events_file(state_root, process_id)
    events = _read_events(events_path)
    previous_digest = str(events[-1].get("event_digest", "")) if events else ""
    event_basis = {
        "schema": SCHEMA,
        "kind": "gpu_process_event",
        "process_id": process_id,
        "vm_session_id": process.get("vm_session_id", ""),
        "sequence": len(events),
        "created_at": utc_now(),
        "operation": str(operation),
        "inputs": jsonable(inputs),
        "inputs_digest": digest_payload(inputs, size=16),
        "exact_projection": jsonable(exact_projection),
        "navigated_projection": jsonable(navigated_projection),
        "result": jsonable(result),
        "result_digest": digest_payload(result, size=16),
        "vm_evidence": jsonable(vm_evidence),
        "vm_evidence_digest": digest_payload(vm_evidence, size=16),
        "proven": bool(proven),
        "previous_event_digest": previous_digest,
    }
    event = dict(event_basis)
    event["event_digest"] = digest_payload(event_basis, size=24)
    events_path.parent.mkdir(parents=True, exist_ok=True)
    with events_path.open("a", encoding="utf-8") as handle:
        handle.write(canonical_json(event) + "\n")
    updated = dict(process)
    updated["event_count"] = len(events) + 1
    updated["last_event_digest"] = event["event_digest"]
    updated["last_output_digest"] = event["result_digest"]
    _write_json(_process_file(state_root, process_id), updated)
    return event


def _canonical_operation(operation: str) -> str:
    # Math: operation aliases collapse into a closed kernel basis so agents can
    # route with flexible names while execution remains exact.
    key = str(operation or "").strip().lower().replace("-", "_").replace(".", "_")
    aliases = {
        "vector_add": "vector_add_i64",
        "gpu_vector_add": "vector_add_i64",
        "emulation_vector_add_i64": "vector_add_i64",
        "matmul": "matmul_i64",
        "matrix_multiply": "matmul_i64",
        "gpu_matmul": "matmul_i64",
        "emulation_matmul_i64": "matmul_i64",
    }
    canonical = aliases.get(key, key)
    if canonical not in SUPPORTED_OPERATIONS:
        raise ValueError(f"unsupported GPU process operation: {operation}")
    return canonical


def _align_up(value: int, quantum: int = 0x1000) -> int:
    # Math: align_up(v,q)=ceil(v/q)q partitions VRAM into non-overlapping
    # page-like intervals for A, B, and C buffers.
    q = max(1, int(quantum))
    return ((int(value) + q - 1) // q) * q


def _vector_layout(length: int) -> dict[str, int]:
    # Math: vector layout maps three length-N i64 arrays to disjoint VRAM
    # intervals: A, B, and output C.
    nbytes = max(0, int(length)) * I64_BYTES
    a_addr = 0x1000
    b_addr = _align_up(a_addr + nbytes)
    c_addr = _align_up(b_addr + nbytes)
    return {"a_addr": a_addr, "b_addr": b_addr, "c_addr": c_addr, "output_count": int(length), "required_vram": c_addr + nbytes}


def _matmul_layout(size: int) -> dict[str, int]:
    # Math: square matrix layout stores A, B, and C as three row-major N^2 i64
    # arrays in disjoint VRAM intervals.
    count = int(size) * int(size)
    layout = _vector_layout(count)
    layout["output_count"] = count
    return layout


def exact_vector_add_i64(left: Sequence[int], right: Sequence[int]) -> list[int]:
    # Math: C_i = A_i + B_i in the signed i64 residue ring for every element i.
    if len(left) != len(right):
        raise ValueError("left and right vectors must have the same length")
    return [i64_wrap(int(a) + int(b)) for a, b in zip(left, right)]


def exact_matmul_i64(left: Sequence[int], right: Sequence[int], *, size: int) -> list[int]:
    # Math: C_{r,c}=sum_k A_{r,k}B_{k,c} with every output projected through
    # signed i64 wrapping.
    n = int(size)
    if n <= 0 or len(left) != n * n or len(right) != n * n:
        raise ValueError("matmul_i64 requires len(left)=len(right)=size*size and size > 0")
    result: list[int] = []
    for row in range(n):
        for col in range(n):
            acc = 0
            for k in range(n):
                acc += int(left[row * n + k]) * int(right[k * n + col])
            result.append(i64_wrap(acc))
    return result


def prepare_kernel_inputs(operation: str, inputs: Mapping[str, Any]) -> dict[str, Any]:
    # Math: preparation maps agent JSON into one kernel, two input vectors, a
    # VRAM layout, and an exact output projection.
    active_inputs = dict(inputs)
    kernel = _canonical_operation(operation)
    if kernel == "vector_add_i64":
        left = [int(item) for item in active_inputs.get("left", active_inputs.get("vector_a", []))]
        right = [int(item) for item in active_inputs.get("right", active_inputs.get("vector_b", []))]
        exact = exact_vector_add_i64(left, right)
        layout = _vector_layout(len(left))
        return {"kernel": kernel, "left": left, "right": right, "layout": layout, "exact_result": exact, "size": 0}
    size = int(active_inputs.get("size", 0))
    left = [int(item) for item in active_inputs.get("left", active_inputs.get("matrix_a", []))]
    right = [int(item) for item in active_inputs.get("right", active_inputs.get("matrix_b", []))]
    exact = exact_matmul_i64(left, right, size=size)
    layout = _matmul_layout(size)
    return {"kernel": kernel, "left": left, "right": right, "layout": layout, "exact_result": exact, "size": size}


def _runtime_status_ok(packet: Mapping[str, Any]) -> bool:
    # Math: runtime packets are treated as modeled transitions only when their
    # status coordinate is exactly "modeled".
    return str(packet.get("status", "")) == "modeled"


def _ensure_vm_session(runtime: Any, process: Mapping[str, Any]) -> dict[str, Any]:
    # Math: a GPU process reopens its VM session if present, or creates the
    # missing in-memory session from persisted process config.
    session_id = str(process.get("vm_session_id", ""))
    inspect = runtime.dispatch({"command": "vm_inspect", "session_id": session_id})
    if _runtime_status_ok(inspect):
        return inspect
    config = dict(process.get("config", {})) if isinstance(process.get("config"), Mapping) else {}
    return runtime.dispatch(
        {
            "command": "vm_create",
            "session_id": session_id,
            "ram_size": int(config.get("ram_size", DEFAULT_RAM_SIZE)),
            "vram_size": int(config.get("vram_size", DEFAULT_VRAM_SIZE)),
        }
    )


def run_gpu_process_kernel(
    state_root: str | Path,
    runtime: Any,
    *,
    process_id: str,
    operation: str,
    inputs: Mapping[str, Any],
) -> dict[str, Any]:
    # Math: process execution writes inputs into VRAM, applies the selected VM
    # GPU kernel, reads C, and records exact-vs-navigated equality in the event
    # chain.
    process = load_gpu_process(state_root, process_id)
    prepared = prepare_kernel_inputs(operation, inputs)
    layout = dict(prepared["layout"])
    config = dict(process.get("config", {})) if isinstance(process.get("config"), Mapping) else {}
    if int(layout["required_vram"]) > int(config.get("vram_size", DEFAULT_VRAM_SIZE)):
        raise ValueError(f"GPU process VRAM too small: requires {layout['required_vram']} bytes")
    session = _ensure_vm_session(runtime, process)
    if not _runtime_status_ok(session):
        raise RuntimeError(f"could not create VM session for GPU process: {session}")
    session_id = str(process.get("vm_session_id", ""))
    write_a = runtime.dispatch(
        {"command": "vm_write_i64_array", "session_id": session_id, "segment": "vram", "address": layout["a_addr"], "values": prepared["left"]}
    )
    write_b = runtime.dispatch(
        {"command": "vm_write_i64_array", "session_id": session_id, "segment": "vram", "address": layout["b_addr"], "values": prepared["right"]}
    )
    launch_packet = {
        "command": "vm_launch_kernel",
        "session_id": session_id,
        "kernel": prepared["kernel"],
        "a_addr": layout["a_addr"],
        "b_addr": layout["b_addr"],
        "c_addr": layout["c_addr"],
        "prove": True,
    }
    if prepared["kernel"] == "vector_add_i64":
        launch_packet["length"] = len(prepared["left"])
    else:
        launch_packet["size"] = int(prepared["size"])
    launch = runtime.dispatch(launch_packet)
    read = runtime.dispatch(
        {
            "command": "vm_read_i64_array",
            "session_id": session_id,
            "segment": "vram",
            "address": layout["c_addr"],
            "count": layout["output_count"],
        }
    )
    snapshot = runtime.dispatch({"command": "vm_snapshot", "session_id": session_id, "label": f"gpu_process_{prepared['kernel']}"})
    exact_result = [int(item) for item in prepared["exact_result"]]
    navigated_result = [int(item) for item in read.get("values", [])] if isinstance(read.get("values"), list) else []
    exact_projection = {"kernel": prepared["kernel"], "result": exact_result, "result_digest": digest_payload(exact_result, size=12)}
    navigated_projection = {"kernel": prepared["kernel"], "result": navigated_result, "result_digest": digest_payload(navigated_result, size=12)}
    launch_proof = launch.get("proof", {}) if isinstance(launch.get("proof"), Mapping) else {}
    proven = (
        _runtime_status_ok(write_a)
        and _runtime_status_ok(write_b)
        and _runtime_status_ok(launch)
        and _runtime_status_ok(read)
        and exact_projection == navigated_projection
        and bool(launch_proof.get("proven", False))
    )
    output = {
        "kernel": prepared["kernel"],
        "result": navigated_result,
        "result_digest": digest_payload(navigated_result, size=16),
        "output_count": len(navigated_result),
    }
    vm_evidence = {
        "session_id": session_id,
        "layout": layout,
        "writes": {"a": write_a, "b": write_b},
        "launch": launch,
        "read": read,
        "snapshot": snapshot,
    }
    event = _append_gpu_event(
        state_root,
        process=process,
        operation=prepared["kernel"],
        inputs={"left": prepared["left"], "right": prepared["right"], "size": prepared["size"]},
        exact_projection=exact_projection,
        navigated_projection=navigated_projection,
        result=output,
        vm_evidence=vm_evidence,
        proven=proven,
    )
    process_read = read_gpu_process(state_root, process_id=process_id, limit=1)
    return {
        "schema": SCHEMA,
        "status": "modeled" if proven else "failed",
        "kind": "gpu_process_run",
        "process_id": process_id,
        "operation": prepared["kernel"],
        "proven": proven,
        "output": output,
        "exact_projection": exact_projection,
        "navigated_projection": navigated_projection,
        "event": event,
        "process": process_read["process"],
        "chain_valid": process_read["chain_valid"],
        "vm_evidence": vm_evidence,
    }


def commit_gpu_process_to_mathbyte_state(
    state_root: str | Path,
    *,
    process_id: str,
    model: Mapping[str, Any],
    label: str = "",
) -> dict[str, Any]:
    # Math: committing projects the GPU process event chain into one MathByte
    # state vector, then appends that vector to the model state digest chain.
    from mathbyte_500b_model import commit_model_state

    read = read_gpu_process(state_root, process_id=process_id, limit=1)
    process = dict(read["process"])
    last_event = dict(read["events"][-1]) if read["events"] else {}
    state = {
        "kind": "gpu_process_state_handoff",
        "process_id": process_id,
        "process_digest": process.get("process_digest", ""),
        "vm_session_id": process.get("vm_session_id", ""),
        "event_count": read["event_count"],
        "chain_valid": read["chain_valid"],
        "last_event_digest": process.get("last_event_digest", ""),
        "last_output_digest": process.get("last_output_digest", ""),
        "last_event": last_event,
        "read_digest": read.get("read_digest", ""),
    }
    commit = commit_model_state(state_root, model=model, state=state, label=label or f"gpu_process:{process_id}")
    return {
        "schema": SCHEMA,
        "status": "modeled",
        "kind": "gpu_process_mathbyte_state_commit",
        "process": process,
        "process_state": state,
        "mathbyte_commit": commit,
    }
