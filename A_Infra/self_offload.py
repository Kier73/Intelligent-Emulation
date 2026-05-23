from __future__ import annotations

"""Recursive self-offload planning and execution for the Virtual Layer.

External offload already exists through `VLConnector`.  This module adds the
internal mirror: the node can route a task back into its own capability surface,
split scalable work, execute child calls, and preserve a proof-bearing trace.
"""

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence


SCHEMA = "intelligent_emulation.self_offload.v1"
DEFAULT_MAX_SHARD_ITEMS = 1024
MAX_RECURSION_DEPTH = 4


def utc_now() -> str:
    # Math: timestamps label trace rows but proof equality is carried by the
    # finite result digests.
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def jsonable(value: Any) -> Any:
    # Math: JSON projection maps arbitrary Python carriers into the finite
    # algebra used by offload plans, traces, and digests.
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
    # Math: canonical JSON is the byte normal form J(x) for stable self-offload
    # route and trace identities.
    return json.dumps(jsonable(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=repr)


def digest_payload(value: Any, *, size: int = 16) -> str:
    # Math: BLAKE2b(J(x)) compresses one finite offload state into a stable
    # coordinate for plan ids and trace ids.
    return hashlib.blake2b(canonical_json(value).encode("utf-8"), digest_size=size).hexdigest()


def i64_wrap(value: int) -> int:
    # Math: signed i64 arithmetic uses residues modulo 2^64, projected into the
    # balanced interval exposed to JSON.
    residue = int(value) & ((1 << 64) - 1)
    return residue - (1 << 64) if residue & (1 << 63) else residue


def _trace_path(state_root: str | Path) -> Path:
    # Math: every self-offload run appends one row to a single state-root trace
    # sequence so agents can inspect recursive work history.
    return Path(state_root).resolve() / "self_offload" / "offload_trace.jsonl"


def _read_trace_rows(path: Path) -> list[dict[str, Any]]:
    # Math: reading a JSONL trace folds newline rows T_0..T_n into an ordered
    # vector and skips malformed coordinates.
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


def append_trace_event(state_root: str | Path, *, plan: Mapping[str, Any], result: Mapping[str, Any]) -> dict[str, Any]:
    # Math: a trace event commits to the plan digest, result digest, and
    # previous event digest, forming a monotone digest chain of self-offloads.
    path = _trace_path(state_root)
    rows = _read_trace_rows(path)
    previous_digest = str(rows[-1].get("event_digest", "")) if rows else ""
    event_basis = {
        "schema": SCHEMA,
        "kind": "self_offload_trace_event",
        "created_at": utc_now(),
        "sequence": len(rows),
        "plan": jsonable(plan),
        "plan_digest": digest_payload(plan, size=16),
        "result": jsonable(result),
        "result_digest": digest_payload(result, size=16),
        "previous_event_digest": previous_digest,
    }
    event = dict(event_basis)
    event["event_digest"] = digest_payload(event_basis, size=24)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(canonical_json(event) + "\n")
    event["trace_path"] = str(path)
    return event


def read_self_offload_trace(state_root: str | Path, *, limit: int = 10) -> dict[str, Any]:
    # Math: trace read verifies each previous digest link and returns a finite
    # suffix for agent inspection.
    path = _trace_path(state_root)
    rows = _read_trace_rows(path)
    chain_valid = True
    previous = ""
    for row in rows:
        if str(row.get("previous_event_digest", "")) != previous:
            chain_valid = False
            break
        basis = {str(key): value for key, value in row.items() if str(key) not in {"event_digest", "trace_path"}}
        recomputed = digest_payload(basis, size=24)
        if str(row.get("event_digest", "")) != recomputed:
            chain_valid = False
            break
        previous = str(row.get("event_digest", ""))
    active_limit = max(0, int(limit))
    suffix = rows[-active_limit:] if active_limit else []
    result = {
        "schema": SCHEMA,
        "kind": "self_offload_trace_read",
        "status": "modeled",
        "trace_path": str(path),
        "event_count": len(rows),
        "chain_valid": chain_valid,
        "events": suffix,
    }
    result["trace_digest"] = digest_payload({"rows": rows, "chain_valid": chain_valid}, size=24)
    return result


def _task_from_payload(payload: Mapping[str, Any]) -> dict[str, Any]:
    # Math: self-offload accepts either a wrapped task object or direct
    # OffloadTask-style fields and normalizes them to one task coordinate.
    if isinstance(payload.get("task"), Mapping):
        raw = dict(payload["task"])
    else:
        raw = {
            "kind": payload.get("kind", "compute"),
            "operation": payload.get("operation", ""),
            "inputs": payload.get("inputs", payload.get("payload", {})),
            "options": payload.get("options", {}),
        }
    inputs = raw.get("inputs", {})
    options = raw.get("options", {})
    return {
        "kind": str(raw.get("kind", "compute")),
        "operation": str(raw.get("operation", "")),
        "inputs": dict(inputs) if isinstance(inputs, Mapping) else {},
        "options": dict(options) if isinstance(options, Mapping) else {},
    }


def _constraints_from_payload(payload: Mapping[str, Any], task: Mapping[str, Any]) -> dict[str, Any]:
    # Math: constraints combine explicit request constraints with task-local
    # options, with explicit constraints winning on key overlap.
    task_options = dict(task.get("options", {})) if isinstance(task.get("options"), Mapping) else {}
    raw = payload.get("constraints", {})
    constraints = dict(raw) if isinstance(raw, Mapping) else {}
    merged = {**task_options, **constraints}
    merged["max_shard_items"] = max(1, int(merged.get("max_shard_items", DEFAULT_MAX_SHARD_ITEMS)))
    merged["recursion_depth"] = max(0, int(merged.get("recursion_depth", payload.get("_self_offload_depth", 0))))
    merged["layer"] = str(merged.get("layer", "auto"))
    return merged


def _canonical_operation(kind: str, operation: str, inputs: Mapping[str, Any]) -> tuple[str, dict[str, Any]]:
    # Math: operation aliases collapse external task words into capability ids
    # and normalized payload coordinates.
    op = str(operation or "").lower().replace("-", "_").replace(".", "_")
    if str(kind) == "compute" and op in {"vector_add", "gpu_vector_add", "vector_add_i64", ""}:
        left = [int(item) for item in inputs.get("left", inputs.get("vector_a", []))]
        right = [int(item) for item in inputs.get("right", inputs.get("vector_b", []))]
        return "emulation.vector_add_i64", {"left": left, "right": right}
    if str(kind) == "compute" and op in {"matmul", "matrix_multiply", "gpu_matmul", "matmul_i64"}:
        return "emulation.matmul_i64", {
            "size": int(inputs.get("size", 2)),
            "left": [int(item) for item in inputs.get("left", inputs.get("matrix_a", []))],
            "right": [int(item) for item in inputs.get("right", inputs.get("matrix_b", []))],
        }
    if str(kind) == "compile":
        return "emulation.compile_source", {"source": str(inputs.get("source", ""))}
    if str(kind) == "ram" and op in {"sum", "sql_aggregation"}:
        return "os.sql_aggregation", {"row_count": int(inputs.get("row_count", 1000)), "column": str(inputs.get("column", "salary"))}
    if str(kind) == "ram" and op == "boot":
        return "os.boot_proof", {}
    if str(kind) == "fpga":
        return "fpga.benchmark", {
            "bit_scales": inputs.get("bit_scales", [int(inputs.get("bits", 8))]),
            "fpga_counts": inputs.get("fpga_counts", [1]),
            "meta_depths": inputs.get("meta_depths", [2]),
        }
    if str(kind) == "quine":
        if inputs.get("inputs"):
            return "quine.navigate_sequence", {"payload_name": operation, "params": inputs.get("params", {}), "inputs": inputs.get("inputs", [])}
        return "quine.navigate", {
            "payload_name": operation,
            "params": inputs.get("params", {}),
            "input_x": int(inputs.get("input_x", 0)),
            "seed_hex": str(inputs.get("seed_hex", "")),
            "chain": inputs.get("chain", []),
        }
    return str(operation), dict(inputs)


def _vector_shards(left: Sequence[int], right: Sequence[int], shard_size: int) -> list[dict[str, Any]]:
    # Math: a length-N vector add is partitioned into intervals
    # [s_i,e_i) of width <= shard_size; concatenating shard outputs recovers C.
    if len(left) != len(right):
        raise ValueError("left and right vectors must have the same length")
    active = max(1, int(shard_size))
    shards: list[dict[str, Any]] = []
    for start in range(0, len(left), active):
        end = min(len(left), start + active)
        shards.append({"start": start, "end": end, "left": [int(v) for v in left[start:end]], "right": [int(v) for v in right[start:end]]})
    return shards


def _exact_vector_add(left: Sequence[int], right: Sequence[int]) -> list[int]:
    # Math: exact C_i=A_i+B_i over signed i64 residues.
    if len(left) != len(right):
        raise ValueError("left and right vectors must have the same length")
    return [i64_wrap(int(a) + int(b)) for a, b in zip(left, right)]


def build_self_offload_plan(api: Any, payload: Mapping[str, Any]) -> dict[str, Any]:
    # Math: planning maps an objective/task/constraint tuple to one execution
    # mode over the node's own capability basis.
    task = _task_from_payload(payload)
    constraints = _constraints_from_payload(payload, task)
    if int(constraints["recursion_depth"]) >= MAX_RECURSION_DEPTH:
        raise ValueError("self-offload recursion depth exceeded")
    objective = str(payload.get("objective", f"{task['kind']} {task['operation']}"))
    nodes_raw = payload.get("nodes", [])
    graph_raw = payload.get("graph", {})
    graph_nodes = graph_raw.get("nodes", []) if isinstance(graph_raw, Mapping) else []
    has_nodes = isinstance(nodes_raw, Sequence) and not isinstance(nodes_raw, (str, bytes, bytearray)) and len(nodes_raw) > 0
    has_graph = isinstance(graph_nodes, Sequence) and not isinstance(graph_nodes, (str, bytes, bytearray)) and len(graph_nodes) > 0
    if has_nodes or has_graph:
        nodes = nodes_raw if has_nodes else graph_nodes
        plan = {
            "schema": SCHEMA,
            "kind": "self_offload_plan",
            "mode": "operation_graph",
            "objective": objective,
            "task": task,
            "constraints": constraints,
            "nodes": jsonable(nodes),
            "route": "operation_graph",
            "child_call_count": len(nodes) if isinstance(nodes, Sequence) else 0,
        }
    else:
        capability_id, capability_payload = _canonical_operation(task["kind"], task["operation"], task["inputs"])
        vector_payload = capability_id == "emulation.vector_add_i64"
        shard_count = 1
        mode = "direct_capability"
        route = capability_id
        if vector_payload:
            left = capability_payload["left"]
            right = capability_payload["right"]
            shard_count = len(_vector_shards(left, right, int(constraints["max_shard_items"])))
            if shard_count > 1:
                mode = "sharded_vector_add"
                route = "emulation.vector_add_i64"
        if constraints.get("layer") == "gpu_process" and capability_id in {"emulation.vector_add_i64", "emulation.matmul_i64"}:
            mode = "gpu_process"
            route = "gpu.process_run"
        plan = {
            "schema": SCHEMA,
            "kind": "self_offload_plan",
            "mode": mode,
            "objective": objective,
            "task": task,
            "constraints": constraints,
            "capability_id": capability_id,
            "capability_payload": capability_payload,
            "route": route,
            "child_call_count": shard_count,
        }
    plan["capability_count"] = len(api.capabilities()) if hasattr(api, "capabilities") else 0
    plan["plan_digest"] = digest_payload(plan, size=24)
    plan["plan_id"] = f"self_offload_{plan['plan_digest'][:24]}"
    return plan


def _execute_direct(api: Any, plan: Mapping[str, Any]) -> dict[str, Any]:
    # Math: direct execution is one self-call C(P) through AgentMachineAPI.
    capability_id = str(plan.get("capability_id", ""))
    payload = dict(plan.get("capability_payload", {})) if isinstance(plan.get("capability_payload"), Mapping) else {}
    child = api.call(capability_id, payload)
    output = child.get("result", {}).get("result", child.get("result")) if isinstance(child.get("result"), Mapping) else child.get("result")
    proven = bool(child.get("receipt", {}).get("proof", {}).get("proven"))
    return {
        "mode": "direct_capability",
        "status": "modeled" if proven else "failed",
        "output": output,
        "child_calls": [{"capability_id": capability_id, "payload": payload, "response": child}],
        "proven": proven,
    }


def _execute_sharded_vector(api: Any, plan: Mapping[str, Any]) -> dict[str, Any]:
    # Math: sharded vector execution computes C by concatenating child results
    # over disjoint intervals, then compares against one exact whole-vector C.
    payload = dict(plan.get("capability_payload", {})) if isinstance(plan.get("capability_payload"), Mapping) else {}
    constraints = dict(plan.get("constraints", {})) if isinstance(plan.get("constraints"), Mapping) else {}
    left = [int(v) for v in payload.get("left", [])]
    right = [int(v) for v in payload.get("right", [])]
    shards = _vector_shards(left, right, int(constraints.get("max_shard_items", DEFAULT_MAX_SHARD_ITEMS)))
    child_calls: list[dict[str, Any]] = []
    output: list[int] = []
    all_proven = True
    for shard in shards:
        shard_payload = {"left": shard["left"], "right": shard["right"]}
        child = api.call("emulation.vector_add_i64", shard_payload)
        values = child.get("result", {}).get("result", []) if isinstance(child.get("result"), Mapping) else []
        output.extend(int(item) for item in values)
        child_proven = bool(child.get("receipt", {}).get("proof", {}).get("proven"))
        all_proven = all_proven and child_proven
        child_calls.append({"capability_id": "emulation.vector_add_i64", "shard": {"start": shard["start"], "end": shard["end"]}, "payload": shard_payload, "response": child})
    exact = _exact_vector_add(left, right)
    proven = all_proven and exact == output
    return {
        "mode": "sharded_vector_add",
        "status": "modeled" if proven else "failed",
        "output": output,
        "exact_output": exact,
        "shard_count": len(shards),
        "child_calls": child_calls,
        "proven": proven,
    }


def _execute_gpu_process(api: Any, plan: Mapping[str, Any]) -> dict[str, Any]:
    # Math: GPU-process execution recursively allocates/reopens a process, then
    # runs the kernel through the node's own GPU process capability.
    payload = dict(plan.get("capability_payload", {})) if isinstance(plan.get("capability_payload"), Mapping) else {}
    constraints = dict(plan.get("constraints", {})) if isinstance(plan.get("constraints"), Mapping) else {}
    capability_id = str(plan.get("capability_id", ""))
    operation = "vector_add_i64" if capability_id == "emulation.vector_add_i64" else "matmul_i64"
    process_id = str(constraints.get("process_id", f"self_offload_{digest_payload(plan, size=8)}"))
    create = api.call(
        "gpu.process_create",
        {"description": {"purpose": "self-offload GPU process", "plan_id": plan.get("plan_id", "")}, "config": {"process_id": process_id}},
    )
    run = api.call("gpu.process_run", {"process_id": process_id, "operation": operation, "inputs": payload})
    read = api.call("gpu.process_read", {"process_id": process_id, "limit": 1})
    output = run.get("result", {}).get("output", {}).get("result", []) if isinstance(run.get("result"), Mapping) else []
    proven = all(
        bool(child.get("receipt", {}).get("proof", {}).get("proven"))
        for child in (create, run, read)
    )
    return {
        "mode": "gpu_process",
        "status": "modeled" if proven else "failed",
        "output": output,
        "process_id": process_id,
        "child_calls": [
            {"capability_id": "gpu.process_create", "response": create},
            {"capability_id": "gpu.process_run", "response": run},
            {"capability_id": "gpu.process_read", "response": read},
        ],
        "proven": proven,
    }


def _execute_graph(api: Any, plan: Mapping[str, Any], payload: Mapping[str, Any]) -> dict[str, Any]:
    # Math: graph execution submits a DAG to the existing operation-graph
    # executor, so self-offload can reuse dependency-aware task structure.
    from operation_graph import execute_operation_graph, graph_nodes_from_payload

    graph_payload = {"nodes": plan.get("nodes", []), "stop_on_failure": bool(payload.get("stop_on_failure", True))}
    nodes = graph_nodes_from_payload(graph_payload)
    graph = execute_operation_graph(api, nodes, stop_on_failure=bool(payload.get("stop_on_failure", True)))
    proven = bool(graph.get("aggregate_proof", {}).get("all_proven"))
    return {
        "mode": "operation_graph",
        "status": "modeled" if proven else "failed",
        "output": graph,
        "child_calls": graph.get("steps", []),
        "proven": proven,
    }


def execute_self_offload(api: Any, state_root: str | Path, payload: Mapping[str, Any]) -> dict[str, Any]:
    # Math: execution is plan P followed by a mode-specific self-call expansion,
    # yielding exact/navigated projections for the outer AgentMachineReceipt.
    plan = build_self_offload_plan(api, payload)
    mode = str(plan.get("mode", "direct_capability"))
    if mode == "operation_graph":
        execution = _execute_graph(api, plan, payload)
    elif mode == "sharded_vector_add":
        execution = _execute_sharded_vector(api, plan)
    elif mode == "gpu_process":
        execution = _execute_gpu_process(api, plan)
    else:
        execution = _execute_direct(api, plan)
    output = execution.get("output", None)
    child_receipts = [
        str(item.get("response", {}).get("receipt", {}).get("receipt_digest", ""))
        for item in execution.get("child_calls", [])
        if isinstance(item, Mapping)
    ]
    exact_projection = {
        "plan_id": plan["plan_id"],
        "mode": mode,
        "output": output,
        "output_digest": digest_payload(output, size=16),
    }
    navigated_projection = dict(exact_projection)
    result = {
        "schema": SCHEMA,
        "kind": "self_offload_execution",
        "status": execution.get("status", "failed"),
        "plan": plan,
        "execution": jsonable(execution),
        "child_receipt_digests": child_receipts,
        "exact_projection": exact_projection,
        "navigated_projection": navigated_projection,
        "proven": bool(execution.get("proven")),
    }
    trace = append_trace_event(state_root, plan=plan, result={k: v for k, v in result.items() if k != "trace_event"})
    result["trace_event"] = trace
    return result
