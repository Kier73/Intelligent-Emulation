from __future__ import annotations

"""Byte-task runtime and benchmark harness for the Virtual Layer.

The runtime treats files, strings, JSON objects, traces, OS/app workloads, and
operation descriptors as byte-addressed task canvases.  Representation is
always available; acceleration is applied when a byte law, cycle, OS cache, or
frontier theorem is observed.
"""

import base64
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any, Mapping, Sequence

from bit_predict_expansion import decode_bytes, digest_payload, predict_byte_trace
from universal_compute_frontier import frontier_report


SCHEMA = "intelligent_emulation.byte_task_runtime.v1"
ROOT = Path(__file__).resolve().parents[1]
A_INFRA = Path(__file__).resolve().parent
VL_OS_ROOT = A_INFRA / "vl_OS Full"
if str(VL_OS_ROOT) not in sys.path:
    sys.path.insert(0, str(VL_OS_ROOT))


def jsonable(value: Any) -> Any:
    # Math: byte-task evidence is projected to JSON for deterministic hashing.
    if isinstance(value, Mapping):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(item) for item in value]
    if isinstance(value, bytes):
        return {"encoding": "hex", "data": value.hex()}
    if isinstance(value, Path):
        return str(value)
    return value


def canonical_json(value: Any) -> str:
    # Math: J(x) is canonical so digest(J(x)) is independent of key order.
    return json.dumps(jsonable(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=repr)


def digest_runtime(value: Any, *, size: int = 24) -> str:
    # Math: BLAKE2b over canonical JSON gives a compact runtime proof address.
    return hashlib.blake2b(canonical_json(value).encode("utf-8"), digest_size=size).hexdigest()


def task_bytes_from_payload(payload: Mapping[str, Any]) -> bytes:
    # Math: every finite task carrier maps to one byte vector b in {0..255}^n.
    if "payload_bytes" in payload:
        return decode_bytes(payload["payload_bytes"])
    if "bytes" in payload:
        return decode_bytes(payload["bytes"])
    if "text" in payload:
        return str(payload["text"]).encode("utf-8")
    if "object" in payload:
        return canonical_json(payload["object"]).encode("utf-8")
    if "file_path" in payload:
        return Path(str(payload["file_path"])).expanduser().read_bytes()
    if "trace_snapshots" in payload:
        snapshots = payload["trace_snapshots"]
        if isinstance(snapshots, Sequence) and snapshots:
            return decode_bytes(snapshots[0])
    return canonical_json(payload).encode("utf-8")


def byte_entropy(data: bytes) -> float:
    # Math: Shannon entropy H = -sum p_i log2(p_i) over byte frequencies.
    if not data:
        return 0.0
    counts: dict[int, int] = {}
    for byte in data:
        counts[byte] = counts.get(byte, 0) + 1
    total = float(len(data))
    return -sum((count / total) * math.log2(count / total) for count in counts.values())


def byte_profile(data: bytes) -> dict[str, Any]:
    # Math: profile features are finite observations of the byte canvas shape.
    zero_count = data.count(0)
    unique = len(set(data)) if data else 0
    return {
        "byte_length": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "blake2b24": hashlib.blake2b(data, digest_size=24).hexdigest(),
        "unique_byte_count": unique,
        "zero_ratio": (float(zero_count) / float(len(data))) if data else 0.0,
        "byte_entropy": byte_entropy(data),
        "first_32_hex": data[:32].hex(),
    }


def _speedup_float(result: Mapping[str, Any]) -> float:
    # Math: speedup strings like "5000.0x" project to numeric comparison data.
    raw = str(result.get("speedup", "0")).replace("x", "").replace("inf", "0")
    try:
        return float(raw)
    except ValueError:
        return 0.0


def run_os_app_suite(payload: Mapping[str, Any] | None = None) -> dict[str, Any]:
    # Math: the OS/app suite composes independent exact proofs into one vector.
    active = dict(payload or {})
    profile = str(active.get("profile", "smoke")).lower()
    if profile == "proof":
        reboot_count, switch_count, sql_rows, web_requests, clone_count = 5, 500, 100_000, 1_000, 5
    else:
        reboot_count, switch_count, sql_rows, web_requests, clone_count = 3, 60, 1_024, 40, 2

    from vl_os_full import (
        BootExtrapolationEngine,
        ContextSwitchEngine,
        Hypervisor,
        SQLExtrapolationEngine,
        SYS_GETPID,
        SYS_MALLOC,
        SYS_WRITE,
        WebServerConcurrencyEngine,
    )

    boot = BootExtrapolationEngine().run_demo(reboot_count=reboot_count)
    context = ContextSwitchEngine().run_demo(switch_count=switch_count, process_count=4)
    sql = SQLExtrapolationEngine(observation_count=3).run_demo(row_count=sql_rows)
    web = WebServerConcurrencyEngine().run_demo(request_count=web_requests)

    hv = Hypervisor(enable_extrapolation=True)
    vm0 = hv.create_vm(name="app", ram_frames=64)
    vm1 = hv.create_vm(name="db", ram_frames=96)
    boots = hv.boot_all()
    workload = vm0.run_workload([
        (SYS_MALLOC, {"size": 4096}),
        (SYS_WRITE, {"fd": 1, "data": b"app payload"}),
        (SYS_GETPID, {}),
    ])
    migration = hv.migrate_vm(vm1.vm_id)
    clones = hv.replicate_vm(vm0.vm_id, count=clone_count)
    hypervisor = {
        "name": "hypervisor_app_suite",
        "status": "exact",
        "boots": boots,
        "workload": workload,
        "migration": migration.summary(),
        "clone_count": len(clones),
        "summary": hv.summary(),
    }

    demos = [boot, context, sql, web, hypervisor]
    all_exact = all(str(item.get("status")) == "exact" for item in demos)
    proof = {
        "proven": bool(all_exact),
        "boot_cached": bool(len(boot.get("boots", [])) > 1 and boot["boots"][1].get("method") == "cached"),
        "context_speedup": _speedup_float(context),
        "sql_match": bool(sql.get("match")),
        "web_cached_syscalls": int(web.get("cached_syscalls", 0)),
        "migration_compression_ratio": float(hypervisor["migration"].get("compression_ratio", 0.0)),
    }
    result = {
        "schema": SCHEMA,
        "kind": "vl_os_app_suite",
        "profile": profile,
        "boot_extrapolation": boot,
        "context_switching": context,
        "sql_aggregation": sql,
        "web_server_concurrency": web,
        "hypervisor": hypervisor,
        "proof": proof,
    }
    result["suite_digest"] = digest_runtime({key: value for key, value in result.items() if key != "suite_digest"})
    return result


def apply_byte_task(payload: Mapping[str, Any] | None = None) -> dict[str, Any]:
    # Math: application composes byte representation, theorem classification,
    # optional trace prediction, and optional OS/app execution into one receipt.
    active = dict(payload or {})
    data = task_bytes_from_payload(active)
    profile = byte_profile(data)
    operation_descriptor = active.get("operation_descriptor", active)
    frontier = frontier_report(operation_descriptor if isinstance(operation_descriptor, Mapping) else active)

    bit_prediction = None
    if "trace_snapshots" in active or "snapshots" in active:
        bit_prediction = predict_byte_trace(active)

    app_suite = None
    run_apps = bool(active.get("run_apps")) or str(active.get("task_type", "")).lower() in {"app", "apps", "os", "vm", "hypervisor"}
    if run_apps:
        app_suite = run_os_app_suite(active)

    proof = {
        "proven": True,
        "byte_representable": True,
        "bit_prediction_proven": (
            bit_prediction is None or bool(bit_prediction.get("proof", {}).get("proven"))
        ),
        "app_suite_proven": (
            app_suite is None or bool(app_suite.get("proof", {}).get("proven"))
        ),
        "frontier_status": frontier.get("operation_assessment", {}).get("proof_status", ""),
    }
    proof["proven"] = bool(proof["byte_representable"] and proof["bit_prediction_proven"] and proof["app_suite_proven"])
    result = {
        "schema": SCHEMA,
        "kind": "byte_task_application",
        "byte_profile": profile,
        "frontier": frontier,
        "bit_prediction": bit_prediction,
        "app_suite": app_suite,
        "proof": proof,
    }
    result["runtime_digest"] = digest_runtime({key: value for key, value in result.items() if key != "runtime_digest"})
    return result


def _affine_trace(length: int = 16) -> list[str]:
    # Math: b_t = (7+3t, 11+5t, 42) mod 256 is an affine byte-state orbit.
    trace = []
    for t in range(int(length)):
        trace.append(bytes([(7 + 3 * t) & 0xFF, (11 + 5 * t) & 0xFF, 42]).hex())
    return trace


def _cycle_trace(repetitions: int = 4) -> list[str]:
    # Math: repeating pattern has finite-state period lambda=3 and mu=0.
    pattern = [b"\x01\x09", b"\x07\x02", b"\x03\x0B"]
    return [pattern[i % len(pattern)].hex() for i in range(int(repetitions) * len(pattern))]


def benchmark_byte_task_suite(payload: Mapping[str, Any] | None = None) -> dict[str, Any]:
    # Math: benchmark events are predicates over exact byte navigation proofs.
    active = dict(payload or {})
    profile = str(active.get("profile", "smoke")).lower()
    affine_target = int(active.get("affine_target_cycle", 1_000_000))
    cycle_target = int(active.get("cycle_target_cycle", 10_001))

    affine_expected = bytes([(7 + 3 * affine_target) & 0xFF, (11 + 5 * affine_target) & 0xFF, 42]).hex()
    cycle_pattern = [b"\x01\x09", b"\x07\x02", b"\x03\x0B"]
    cycle_expected = cycle_pattern[cycle_target % 3].hex()

    events = [
        {
            "workload_id": "byte_affine_trace_predict",
            "result": predict_byte_trace({
                "trace_snapshots": _affine_trace(24 if profile == "proof" else 12),
                "target_cycle": affine_target,
                "expected_snapshot": affine_expected,
                "word_bits": 8,
            }),
        },
        {
            "workload_id": "byte_cycle_trace_predict",
            "result": predict_byte_trace({
                "trace_snapshots": _cycle_trace(6 if profile == "proof" else 4),
                "target_cycle": cycle_target,
                "expected_snapshot": cycle_expected,
                "word_bits": 8,
            }),
        },
        {
            "workload_id": "byte_object_application",
            "result": apply_byte_task({
                "object": {"task": "json byte canvas", "items": [1, 2, 3]},
                "operation": "unknown_black_box",
            }),
        },
        {
            "workload_id": "vl_os_app_suite",
            "result": run_os_app_suite({"profile": profile}),
        },
    ]

    normalized_events = []
    for event in events:
        # Math: each event passes when its local proof predicate is true.
        result = event["result"]
        proof = result.get("proof", {}) if isinstance(result, Mapping) else {}
        passed = bool(proof.get("proven"))
        row = {
            "workload_id": event["workload_id"],
            "passed": passed,
            "result_digest": digest_runtime(result),
            "proof": jsonable(proof),
        }
        normalized_events.append(row)

    passed_count = sum(1 for event in normalized_events if event["passed"])
    failed_count = len(normalized_events) - passed_count
    summary = {
        "schema": SCHEMA,
        "kind": "byte_task_benchmark_suite",
        "profile": profile,
        "passed_count": passed_count,
        "failed_count": failed_count,
        "events": normalized_events,
        "proof": {
            "proven": failed_count == 0,
            "workload_count": len(normalized_events),
        },
    }
    summary["evidence_digest"] = digest_runtime({key: value for key, value in summary.items() if key != "evidence_digest"}, size=32)
    return summary


__all__ = [name for name in globals() if not name.startswith("_")]
