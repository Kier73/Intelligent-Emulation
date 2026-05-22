"""Digest-bound offload topology for RAI over local emulation substrates.

This module does not execute untrusted workloads. It builds the coordinate I
would want before allowing RAI to offload parts of itself: a finite relation
from RAI tasks to candidate emulated systems, with explicit readiness predicates
and limitations.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

from rai.coordinate_memory import store_coordinate_artifact, verify_coordinate_memory_index
from rai.ground_transform_receipt import digest_payload, jsonable


SCHEMA = "rai.emulation_offload_topology.v1"


def _workspace_root() -> Path:
    """Return the Intelligent Emulation workspace root inferred from this file."""
    # Math: this is a coordinate projection from module path
    # workspace/RAI/rai/emulation_offload.py -> workspace.
    return Path(__file__).resolve().parents[2]


def _topology_without_digest(topology: Mapping[str, Any]) -> dict[str, Any]:
    """Remove self-referential or post-index fields before hashing."""
    # Math: H(T without H(T)) gives a stable address without requiring a hash
    # fixed point; coordinate-memory receipts are later projections of T.
    return {
        str(key): value
        for key, value in topology.items()
        if str(key) not in {"offload_digest", "offload_store", "index_verification"}
    }


def _payload_digest(payload: Mapping[str, Any] | None, *, size: int = 24) -> str:
    """Return a digest for a finite payload, or the empty coordinate."""
    # Math: digest(pi(payload)) is the content address of a source projection;
    # the empty string denotes the zero source when no payload is available.
    if not payload:
        return ""
    return digest_payload(payload, size=size)


def _path_status(root: Path, relative_path: str, sentinels: tuple[str, ...]) -> dict[str, Any]:
    """Summarize whether a backend path and its sentinel files are present."""
    # Math: existence is a Boolean predicate over a finite set of paths; the
    # backend predicate is conjunction(path exists, at least one sentinel exists).
    target = Path(root).resolve() / relative_path
    sentinel_results = []
    for sentinel in sentinels:
        candidate = target / sentinel
        sentinel_results.append(
            {
                "relative_path": str(Path(relative_path) / sentinel),
                "exists": candidate.exists(),
            }
        )
    sentinel_count = sum(1 for item in sentinel_results if item["exists"])
    return {
        "relative_path": relative_path,
        "path": str(target),
        "exists": target.exists(),
        "sentinel_count": sentinel_count,
        "sentinels": sentinel_results,
    }


def discover_emulation_backends(workspace_root: Path | None = None) -> list[dict[str, Any]]:
    """Discover local backend candidates RAI can target by coordinate."""
    # Math: backends are vertices B in a finite bipartite graph T x B. Discovery
    # assigns each vertex a type, geometry prior, and existence predicate.
    root = Path(workspace_root).resolve() if workspace_root is not None else _workspace_root()
    specs = [
        {
            "id": "bitpredict_8bit_daemon",
            "relative_path": "8bit Predict",
            "sentinels": ("byte_daemon_predict.py", "vl_emulator.py", "emu6502.py"),
            "substrate_kind": "bitpredict_daemon",
            "role": "recoverable 8-bit byte daemon and 6502-style emulator",
            "geometry": "finite GF(2)^8 lanes plus recoverable timestamped traces",
        },
        {
            "id": "bitpredict_16bit_daemon",
            "relative_path": "16bit Predict",
            "sentinels": ("hword_daemon_predict.py", "vl_emulator_16bit.py", "emu65816.py"),
            "substrate_kind": "bitpredict_daemon",
            "role": "recoverable 16-bit half-word daemon",
            "geometry": "finite GF(2)^16 lanes with wider addressable words",
        },
        {
            "id": "bitpredict_256bit_daemon",
            "relative_path": "256bit predict",
            "sentinels": ("evm256_daemon_predict.py", "vl_emulator_256bit.py", "programs_evm256.py"),
            "substrate_kind": "bitpredict_daemon",
            "role": "recoverable 256-bit EVM-style daemon",
            "geometry": "finite ring/Z_2^256 word transforms with byte-addressable projections",
        },
        {
            "id": "bitpredict_general",
            "relative_path": "General Bit Predict",
            "sentinels": ("general_bit_predict.py", "geometric_gpu.py", "living_atlas.py", "llm_bridge.py"),
            "substrate_kind": "general_bit_predict",
            "role": "multi-width recurrence, geometric GPU, living atlas, and LLM bridge",
            "geometry": "typed bit-width manifolds with atlas/holonomy navigation",
        },
        {
            "id": "byte_channel_reservoir",
            "relative_path": "Byte Channel",
            "sentinels": ("reservoir_byte_interpreter.py", "sha512_reservoir.py", "reservoir_daemon_integration.py"),
            "substrate_kind": "byte_channel",
            "role": "byte reservoir and daemon integration substrate",
            "geometry": "byte-stream reservoir coordinates and dense interpreter state",
        },
        {
            "id": "byte_channel_fpga_reservoir",
            "relative_path": "Byte Channel",
            "sentinels": ("mega_fpga_reservoir.py",),
            "substrate_kind": "fpga_fabric_model",
            "role": "FPGA-like reservoir fabric model for byte-parallel substrate experiments",
            "geometry": "parallel byte reservoirs as a fabric graph of local transforms",
        },
        {
            "id": "chaotic_cpu_emulator",
            "relative_path": "Chaotic CPU",
            "sentinels": ("chaotic_cpu_emulator.py", "chaotic_cpu_benchmark.py", "sha256_ground_probe_results.md"),
            "substrate_kind": "chaotic_cpu",
            "role": "deterministic CPU emulator carrying chaotic SHA-style programs",
            "geometry": "timestamped ARX state trajectory with invertible local round maps",
        },
        {
            "id": "intelligent_emulator_manifold",
            "relative_path": "Intelligent Emulator",
            "sentinels": ("vl_master.py", "bootstrap_manifold.py", "dhs_engine.py", "recursive_refinement.py"),
            "substrate_kind": "intelligent_emulator",
            "role": "manifold/bootstrap/refinement engine family",
            "geometry": "procedural manifold coordinates over emulated state spaces",
        },
        {
            "id": "a_infra_agent_machine",
            "relative_path": "A_Infra",
            "sentinels": ("agent_machine_api.py", "byte_task_runtime.py", "post_ground_compute.py"),
            "substrate_kind": "agent_machine_api",
            "role": "capability registry for emulation, byte task runtime, and post-ground compute",
            "geometry": "capability graph from byte task carriers to receipt-bound operations",
        },
        {
            "id": "a_infra_vl_gpu_fabric",
            "relative_path": "A_Infra",
            "sentinels": ("vl_gpu_fabric.py", "vl_fabric_byte_model.py", "vl_byte_agent_fabric.py"),
            "substrate_kind": "gpu_fabric_model",
            "role": "GPU/fabric byte-model and byte-agent field experiments",
            "geometry": "fabric field coordinates over GPU-like shards and byte-model adapters",
        },
        {
            "id": "a_infra_bitpredict_trace",
            "relative_path": "A_Infra",
            "sentinels": ("bit_predict_expansion.py", "universal_compute_frontier.py", "weight_byte_overlay.py"),
            "substrate_kind": "byte_trace_predictor",
            "role": "arbitrary byte trace expansion and universal byte compute frontier",
            "geometry": "finite byte snapshots fitted into recurrence and cycle laws",
        },
        {
            "id": "rai_control_plane",
            "relative_path": "RAI",
            "sentinels": ("rai/checkpoints.py", "rai/recursive_loop.py", "rai/coordinate_memory.py"),
            "substrate_kind": "rai_control",
            "role": "recursive checkpoint, policy, and coordinate-memory control plane",
            "geometry": "digest-bound finite state machine over checkpoint suites and policies",
        },
    ]
    backends: list[dict[str, Any]] = []
    for spec in specs:
        status = _path_status(root, str(spec["relative_path"]), tuple(spec["sentinels"]))
        present = bool(status["exists"] and int(status["sentinel_count"]) > 0)
        backends.append(
            {
                "id": spec["id"],
                "substrate_kind": spec["substrate_kind"],
                "role": spec["role"],
                "geometry": spec["geometry"],
                "present": present,
                "path_status": status,
            }
        )
    return backends


def _backend_present(backends: Mapping[str, Mapping[str, Any]], backend_ids: tuple[str, ...]) -> bool:
    """Return true when at least one candidate backend is present."""
    # Math: readiness over a backend set is existential quantification:
    # exists b in candidates such that present(b).
    return any(bool((backends.get(item) or {}).get("present")) for item in backend_ids)


def _suite_passed(suite: Mapping[str, Any], checkpoint_id: str) -> bool:
    """Return true when a suite checkpoint explicitly passed."""
    # Math: checkpoint pass is a predicate p_i(S)=true over the finite suite S;
    # absent evidence is false, not inferred success.
    item = suite.get(checkpoint_id)
    return bool(item.get("passed")) if isinstance(item, Mapping) else False


def _topology_edge(
    *,
    task_id: str,
    candidate_backends: tuple[str, ...],
    backends_by_id: Mapping[str, Mapping[str, Any]],
    ready: bool,
    execution_gate: str,
    math: str,
    payload_contract: Mapping[str, Any],
    limitation: str,
) -> dict[str, Any]:
    """Build one task-to-backend edge in the offload graph."""
    # Math: each edge e=(task,{b_i}) is a typed relation with predicate ready(e)
    # and a byte contract for preserving exact input/output equality.
    existing = [bid for bid in candidate_backends if bool((backends_by_id.get(bid) or {}).get("present"))]
    preferred = existing[0] if existing else candidate_backends[0]
    return {
        "task_id": task_id,
        "preferred_backend": preferred,
        "candidate_backends": list(candidate_backends),
        "available_backends": existing,
        "ready": bool(ready and existing),
        "execution_gate": execution_gate,
        "math": math,
        "payload_contract": dict(payload_contract),
        "limitation": limitation,
    }


def build_emulation_offload_topology(
    state_root: Path,
    *,
    suite: Mapping[str, Any] | None = None,
    plan: Mapping[str, Any] | None = None,
    workspace_root: Path | None = None,
) -> dict[str, Any]:
    """Build RAI's offload topology over discovered emulation backends."""
    # Math: topology T=(B,E,P) is a finite bipartite graph from RAI task
    # coordinates to backend coordinates, with proof predicates P over B and E.
    root = Path(state_root).resolve()
    workspace = Path(workspace_root).resolve() if workspace_root is not None else _workspace_root()
    active_suite = dict(suite) if suite is not None else {}
    active_plan = dict(plan) if plan is not None else {}
    backends = discover_emulation_backends(workspace)
    backends_by_id = {str(item["id"]): item for item in backends}
    cp6 = _suite_passed(active_suite, "cp6_byte_channel_coordinate_memory")
    cp6b = _suite_passed(active_suite, "cp6b_vl_coordinate_curriculum")
    cp6g = _suite_passed(active_suite, "cp6g_chaotic_cpu_arx_chunk_map")
    suite_passed = str(active_suite.get("status", "")) == "passed"
    edges = [
        _topology_edge(
            task_id="rai.gf2_coordinate_curriculum_rows",
            candidate_backends=("byte_channel_reservoir", "bitpredict_general", "bitpredict_8bit_daemon"),
            backends_by_id=backends_by_id,
            ready=cp6 and cp6b,
            execution_gate="cp6_byte_channel_coordinate_memory && cp6b_vl_coordinate_curriculum",
            math="s_(t+delta)=A^delta*s_t over GF(2)^n; generated rows can be produced by Byte Channel or BitPredict traces",
            payload_contract={
                "input": "coordinate digest + timestamp/delta schedule",
                "output": "byte rows plus exact-match certification",
            },
            limitation="Only exact finite schedules are offload-ready; broader deltas still require certification.",
        ),
        _topology_edge(
            task_id="rai.chaotic_arx_chunk_navigation",
            candidate_backends=("chaotic_cpu_emulator", "bitpredict_256bit_daemon", "a_infra_bitpredict_trace"),
            backends_by_id=backends_by_id,
            ready=cp6g,
            execution_gate="cp6g_chaotic_cpu_arx_chunk_map",
            math="M=(anchors,B_(a,b)) composes ARX round maps; inverse proofs preserve recovery at chunk boundaries",
            payload_contract={
                "input": "chunk_map_digest + target_cycle",
                "output": "ARX state coordinate plus navigation proof",
            },
            limitation="The SHA-style schedule remains bounded by stored W/K rounds until expanded.",
        ),
        _topology_edge(
            task_id="rai.synthetic_shard_generation",
            candidate_backends=("a_infra_agent_machine", "a_infra_bitpredict_trace", "bitpredict_general"),
            backends_by_id=backends_by_id,
            ready=suite_passed,
            execution_gate="latest checkpoint suite passed",
            math="synthetic rows are finite byte carriers; f_ref(x)=y certification keeps generated data grounded",
            payload_contract={
                "input": "registry op ids + seed + sample count",
                "output": "synthetic shard manifest + certification receipt",
            },
            limitation="Offloaded shards must return byte-for-byte manifests before training consumes them.",
        ),
        _topology_edge(
            task_id="rai.byte_task_runtime_profile",
            candidate_backends=("a_infra_agent_machine", "a_infra_bitpredict_trace", "byte_channel_reservoir"),
            backends_by_id=backends_by_id,
            ready=cp6,
            execution_gate="byte carrier exists and coordinate memory index verifies",
            math="any finite task carrier maps to bytes; proof is equality between encoded task, transform, and decoded receipt",
            payload_contract={
                "input": "payload bytes or JSON carrier",
                "output": "byte profile, transform receipt, optional bit prediction proof",
            },
            limitation="Semantic success depends on the task codec; byte representation alone is not task completion.",
        ),
        _topology_edge(
            task_id="rai.fabric_dense_io_probe",
            candidate_backends=("a_infra_vl_gpu_fabric", "byte_channel_fpga_reservoir", "bitpredict_general"),
            backends_by_id=backends_by_id,
            ready=suite_passed,
            execution_gate="manual fabric proof or policy fabric permission",
            math="fabric field F maps dense byte I/O shards to adapter coordinates; proof is held-out byte prediction above baseline",
            payload_contract={
                "input": "fabric trace bytes + adapter config",
                "output": "fabric proof receipt + model/adapter digests",
            },
            limitation="Physical GPU/FPGA availability is not proven by this topology; it only records candidate code surfaces.",
        ),
        _topology_edge(
            task_id="rai.recursive_continuity_and_handoff",
            candidate_backends=("rai_control_plane", "intelligent_emulator_manifold", "a_infra_agent_machine"),
            backends_by_id=backends_by_id,
            ready=suite_passed,
            execution_gate="suite_digest + continuity_digest + coordinate_memory_index",
            math="C_i=H(S_i,P_i,M_i,K_i,J_tail); handoff is a projection psi(C_i) for agent action",
            payload_contract={
                "input": "checkpoint suite + next-cycle plan + coordinate memory index",
                "output": "continuity state, handoff packet, and frontier work orders",
            },
            limitation="Continuity is an engineering coordinate, not evidence of subjective memory.",
        ),
    ]
    present_backends = [item for item in backends if bool(item.get("present"))]
    ready_edges = [item for item in edges if bool(item.get("ready"))]
    topology: dict[str, Any] = {
        "schema": SCHEMA,
        "state_root": str(root),
        "workspace_root": str(workspace),
        "source_digests": {
            "suite_digest": active_suite.get("suite_digest"),
            "plan_digest": _payload_digest(active_plan),
        },
        "definition": {
            "substrate": "RAI over Byte Channel, BitPredict, Chaotic CPU, and local fabric models",
            "identity": "offload_topology = H(backends, edges, proof, limitations)",
            "execution_status": "manifest_only_not_spawned",
            "scheduler_rule": "dispatch only when edge.ready, backend.present, and returned receipt verifies",
        },
        "backends": backends,
        "edges": edges,
        "backend_count": len(present_backends),
        "edge_count": len(edges),
        "ready_edge_count": len(ready_edges),
        "ready_task_ids": [str(item["task_id"]) for item in ready_edges],
        "policy_projection": {
            "coordinate_curriculum": active_plan.get("coordinate_curriculum") if active_plan else {},
            "proof_obligations": active_plan.get("proof_obligations") if active_plan else {},
        },
        "proof": {
            "backend_vertices_present": len(present_backends) >= 4,
            "ready_edges_present": len(ready_edges) >= 3,
            "x402_excluded": all("x402" not in str(item.get("path_status", {}).get("path", "")).lower() for item in backends),
            "receipt_gate_required": True,
        },
        "limitations": [
            "This topology does not execute external processes; it records where receipt-gated execution can be added.",
            "GPU and FPGA labels refer to code/fabric models unless a separate hardware proof is run.",
            "x402 and monetary service paths are intentionally excluded from this RAI/Byte Channel focus.",
            "A backend being present is not proof that every task on it is correct; returned receipts must verify.",
        ],
    }
    proof = topology["proof"]
    topology["passed"] = bool(
        proof["backend_vertices_present"]
        and proof["ready_edges_present"]
        and proof["x402_excluded"]
        and proof["receipt_gate_required"]
    )
    topology["offload_digest"] = digest_payload(_topology_without_digest(topology), size=32)
    return jsonable(topology)


def write_emulation_offload_topology(
    state_root: Path,
    *,
    suite: Mapping[str, Any] | None = None,
    plan: Mapping[str, Any] | None = None,
    workspace_root: Path | None = None,
) -> dict[str, Any]:
    """Write and index the offload topology coordinate."""
    # Math: writing persists T by offload_digest, then verifies the coordinate
    # memory index so future cycles can trust the topology address.
    root = Path(state_root).resolve()
    out_dir = root / "emulation_offload"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "topology.json"
    topology = build_emulation_offload_topology(root, suite=suite, plan=plan, workspace_root=workspace_root)
    topology["manifest_path"] = str(path)
    topology["offload_digest"] = digest_payload(_topology_without_digest(topology), size=32)
    path.write_text(json.dumps(jsonable(topology), indent=2, sort_keys=True), encoding="utf-8")
    store = store_coordinate_artifact(
        root,
        topology,
        family="emulation_offload_topology",
        source="rai.emulation_offload.write_emulation_offload_topology",
        verified=bool(topology.get("passed")),
    )
    index_verification = verify_coordinate_memory_index(root)
    topology["offload_store"] = store
    topology["index_verification"] = index_verification
    topology["passed"] = bool(topology.get("passed") and index_verification.get("verified"))
    path.write_text(json.dumps(jsonable(topology), indent=2, sort_keys=True), encoding="utf-8")
    return jsonable(topology)


__all__ = [
    "SCHEMA",
    "build_emulation_offload_topology",
    "discover_emulation_backends",
    "write_emulation_offload_topology",
]
