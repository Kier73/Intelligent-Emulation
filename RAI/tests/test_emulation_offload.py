from __future__ import annotations

from pathlib import Path

from rai.checkpoints import run_checkpoint_suite
from rai.coordinate_memory import load_coordinate_index, verify_coordinate_memory_index
from rai.emulation_offload import (
    SCHEMA,
    discover_emulation_backends,
    write_emulation_offload_topology,
)
from rai.emulation_offload_runtime import BACKEND_EXECUTION_SCHEMA, PROCESS_ISOLATION, SCHEMA as RUNTIME_SCHEMA


def test_discover_emulation_backends_names_core_substrates() -> None:
    # Math: discovery builds the backend vertex set B for the offload relation
    # E subset Tasks x B, so the core Byte Channel/RAI/Chaotic CPU vertices exist.
    backends = discover_emulation_backends()
    ids = {item["id"] for item in backends}

    assert "byte_channel_reservoir" in ids
    assert "chaotic_cpu_emulator" in ids
    assert "bitpredict_general" in ids
    assert "rai_control_plane" in ids
    assert any(item["id"] == "byte_channel_fpga_reservoir" and item["present"] for item in backends)


def test_write_emulation_offload_topology_indexes_ready_edges(tmp_path: Path) -> None:
    # Math: a topology T with ready edges must be content-addressed by
    # offload_digest and indexed in coordinate memory for later policy cycles.
    suite = {
        "schema": "rai.checkpoint_suite.v1",
        "status": "passed",
        "suite_digest": "test-suite",
        "cp6_byte_channel_coordinate_memory": {"passed": True},
        "cp6b_vl_coordinate_curriculum": {"passed": True},
        "cp6g_chaotic_cpu_arx_chunk_map": {"passed": True},
    }
    topology = write_emulation_offload_topology(tmp_path, suite=suite, plan={"schema": "rai.next_cycle_plan.v1"})

    assert topology["schema"] == SCHEMA
    assert topology["passed"] is True
    assert topology["backend_count"] >= 4
    assert topology["ready_edge_count"] >= 3
    assert "rai.chaotic_arx_chunk_navigation" in topology["ready_task_ids"]
    assert (tmp_path / "emulation_offload" / "topology.json").exists()

    index = load_coordinate_index(tmp_path)
    assert index["counts_by_schema"][SCHEMA] == 1
    assert verify_coordinate_memory_index(tmp_path)["verified"] is True


def test_checkpoint_writes_verified_offload_runtime_receipts(tmp_path: Path) -> None:
    # Math: runtime R is a finite receipt set over ready topology edges; every
    # consumed output must satisfy its edge predicate P(input,output).
    suite = run_checkpoint_suite(tmp_path / "rt", samples_per_op=80, seed=32, honest_datacenter=False)
    runtime = suite["cp6i_emulation_offload_runtime"]

    assert runtime["schema"] == RUNTIME_SCHEMA
    assert runtime["passed"] is True
    assert runtime["execution_model"] == "process_isolated_backend_module_calls"
    assert runtime["implemented_edge_count"] == runtime["ready_edge_count"]
    assert runtime["verified_receipt_count"] >= 3
    assert runtime["backend_execution_count"] >= 3
    assert runtime["verified_backend_execution_count"] == runtime["backend_execution_count"]
    assert runtime["process_isolated_backend_execution_count"] == runtime["backend_execution_count"]
    assert (
        runtime["verified_process_isolated_backend_execution_count"]
        == runtime["process_isolated_backend_execution_count"]
    )
    assert runtime["proof"]["all_attempted_receipts_verified"] is True
    assert runtime["proof"]["all_backend_executions_verified"] is True
    assert runtime["proof"]["all_backend_executions_process_isolated"] is True
    assert runtime["proof"]["all_process_isolated_backend_executions_verified"] is True
    assert runtime["proof"]["unimplemented_ready_edges"] == 0
    assert {receipt["task_id"] for receipt in runtime["receipts"]} >= {
        "rai.gf2_coordinate_curriculum_rows",
        "rai.chaotic_arx_chunk_navigation",
        "rai.byte_task_runtime_profile",
    }
    for receipt in runtime["receipts"]:
        backend_execution = receipt["output"]["backend_execution"]
        assert backend_execution["schema"] == BACKEND_EXECUTION_SCHEMA
        assert backend_execution["execution_isolation"] == PROCESS_ISOLATION
        assert backend_execution["child_execution_isolation"] == "in_process"
        assert backend_execution["process_boundary"]["transport"] == PROCESS_ISOLATION
        assert backend_execution["process_boundary"]["returncode"] == 0
        assert backend_execution["verified"] is True
        assert backend_execution["backend_execution_digest"]

    index = load_coordinate_index(tmp_path / "rt")
    assert index["counts_by_schema"][RUNTIME_SCHEMA] == 1
    assert verify_coordinate_memory_index(tmp_path / "rt")["verified"] is True
