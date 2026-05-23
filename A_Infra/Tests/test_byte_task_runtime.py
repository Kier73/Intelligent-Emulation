from __future__ import annotations

import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
A_INFRA = ROOT / "A_Infra"
sys.path.insert(0, str(A_INFRA))

from agent_machine_api import AgentMachineAPI
from bit_predict_expansion import predict_byte_trace
from byte_task_runtime import apply_byte_task, benchmark_byte_task_suite, run_os_app_suite
from universal_compute_frontier import frontier_report
from virtual_layer_service import ServiceSettings, service_manifest


def test_byte_trace_predicts_affine_future_bytes() -> None:
    # Math: each byte lane follows b_t = a + d*t mod 256, so recurrence
    # prediction at t=10 must equal the closed-form byte target.
    snapshots = [
        bytes([0, 1, 42]).hex(),
        bytes([3, 6, 42]).hex(),
        bytes([6, 11, 42]).hex(),
        bytes([9, 16, 42]).hex(),
        bytes([12, 21, 42]).hex(),
    ]
    expected = bytes([30, 51, 42]).hex()

    result = predict_byte_trace({"trace_snapshots": snapshots, "target_cycle": 10, "expected_snapshot": expected})

    assert result["proof"]["proven"] is True
    assert result["proof"]["exact_match"] is True
    assert result["model"]["model_counts"]["recurrence"] >= 2
    assert result["predicted_snapshot_hex"] == expected


def test_byte_trace_predicts_finite_cycle_future_bytes() -> None:
    # Math: the snapshot state repeats with period 3, so t maps to t mod 3.
    pattern = [b"\x01\x09", b"\x07\x02", b"\x03\x0B"]
    snapshots = [pattern[i % 3].hex() for i in range(12)]
    target = 1001
    expected = pattern[target % 3].hex()

    result = predict_byte_trace({"trace_snapshots": snapshots, "target_cycle": target, "expected_snapshot": expected})

    assert result["proof"]["proven"] is True
    assert result["proof"]["exact_match"] is True
    assert result["predicted_snapshot_hex"] == expected


def test_byte_task_runtime_profiles_any_json_byte_canvas() -> None:
    # Math: any finite JSON object has a canonical byte representation even
    # when no speedup law is claimed for the black-box task.
    result = apply_byte_task({"object": {"kind": "arbitrary", "values": [1, 2, 3]}, "operation": "unknown_black_box"})

    assert result["proof"]["byte_representable"] is True
    assert result["proof"]["proven"] is True
    assert result["frontier"]["operation_assessment"]["recommended_route"] == "representation_only"
    assert result["byte_profile"]["byte_length"] > 0


def test_os_app_suite_runs_apps_inside_virtual_layer() -> None:
    # Math: OS/app proof composes cached boot, context switching, SQL closed
    # form, web syscall replay, and VM migration predicates.
    result = run_os_app_suite({"profile": "smoke"})

    assert result["proof"]["proven"] is True
    assert result["proof"]["boot_cached"] is True
    assert result["proof"]["sql_match"] is True
    assert result["proof"]["web_cached_syscalls"] > 0
    assert result["proof"]["migration_compression_ratio"] > 0.99


def test_byte_task_benchmark_passes_smoke_suite() -> None:
    # Math: the benchmark parent proof is the conjunction of all event proofs.
    result = benchmark_byte_task_suite({"profile": "smoke"})

    assert result["proof"]["proven"] is True
    assert result["passed_count"] == result["proof"]["workload_count"]
    assert result["failed_count"] == 0
    assert result["evidence_digest"]


def test_frontier_routes_recurrence_and_cycle_to_byte_predictor() -> None:
    # Math: finite-cycle and recurrence classes are now executable through the
    # generalized byte-trace predictor surface.
    cycle = frontier_report({"operation": "finite_state_machine", "finite_state_count": 3, "transition_known": True, "target_timestamp": 100})
    recurrence = frontier_report({"operation": "linear_recurrence"})

    assert cycle["operation_assessment"]["proof_status"] == "executable"
    assert cycle["operation_assessment"]["recommended_route"] == "bitpredict.byte_trace_expand"
    assert recurrence["operation_assessment"]["proof_status"] == "executable"
    assert recurrence["operation_assessment"]["recommended_route"] == "bitpredict.byte_trace_expand"


def test_agent_api_and_manifest_expose_byte_task_routes(tmp_path: Path) -> None:
    # Math: discovery, calls, and service routes must expose the same byte-task
    # capability coordinates.
    api = AgentMachineAPI(root=A_INFRA, state_root=tmp_path / "agent_state")
    ids = {item["capability_id"] for item in api.discover()["capabilities"]}
    prediction = api.call(
        "bitpredict.byte_trace_expand",
        {
            "trace_snapshots": [bytes([1]).hex(), bytes([3]).hex(), bytes([5]).hex(), bytes([7]).hex()],
            "target_cycle": 8,
            "expected_snapshot": bytes([17]).hex(),
        },
    )
    runtime = api.call("compute.byte_task_runtime", {"text": "hello byte world"})
    benchmark = api.call("benchmark.byte_task_runtime", {"profile": "smoke"})
    manifest = service_manifest(ServiceSettings(root=A_INFRA, state_root=tmp_path / "service_state"))

    assert "bitpredict.byte_trace_expand" in ids
    assert "compute.byte_task_runtime" in ids
    assert "benchmark.byte_task_runtime" in ids
    assert prediction["receipt"]["proof"]["proven"] is True
    assert runtime["receipt"]["proof"]["proven"] is True
    assert benchmark["receipt"]["proof"]["proven"] is True
    assert manifest["routes"]["bitpredict_byte_trace_expand"] == "/v1/call/bitpredict.byte_trace_expand"
    assert manifest["routes"]["byte_task_runtime"] == "/v1/call/compute.byte_task_runtime"
    assert manifest["routes"]["byte_task_benchmark"] == "/v1/call/benchmark.byte_task_runtime"
