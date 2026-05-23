from __future__ import annotations

import json
from pathlib import Path
import sys
import struct

from c_agi.agent_surface import AGENT_SURFACE_MANIFEST, AgentSurfaceEngine
from c_agi.cli import main as cli_main
from c_agi.operator import AutonomousOperator
from c_agi.codonic_quine import CodonicQuineEngine
from c_agi.dataset_acquisition import DATASET_ACQUISITION_MANIFEST, AcquiredDatasetFile, DatasetAcquisitionEngine
from c_agi.dataset_shape_compression import DATASET_SHAPE_COMPRESSION_MANIFEST, DatasetShapeCompressionEngine
from c_agi.external_research import ExternalResearchStructurer
from c_agi.metadata_channel import METADATA_CHANNEL_MANIFEST, MetadataChannelPersister
from c_agi.model_acquisition import MODEL_ACQUISITION_MANIFEST, AcquiredModelFile, ModelAcquisitionEngine
from c_agi.model_vl_compression import MODEL_VL_COMPRESSION_MANIFEST, ModelVLCompressionEngine
from c_agi.self_model import SelfModelEngine
from c_agi.shape import compression_ratio, shape_signature, signature_metrics
from c_agi.tools import ToolResult
from c_agi.types import ActionRecord, ObservationRecord, TaskNode, canonical_json, observation_fingerprint
from c_agi.frontier import filter_new_tasks, task_fingerprint
from c_agi.frontier_seed import seed_idle_frontier
from c_agi.operation_planner import CAPABILITY_MANIFEST_PATH, OPERATION_PLANNING_SECTION
from c_agi.passive_memory import PASSIVE_REHYDRATION_MANIFEST, PassiveMemoryRehydrator
from c_agi.pretrained_model_ingestion import PRETRAINED_MODEL_INGESTION_MANIFEST, PretrainedModelIngestionEngine
from c_agi.present_attention_index import PresentAttentionIndex


ATOM_SAMPLE = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <id>http://arxiv.org/abs/cs/9402102v1</id>
    <title>Substructure Discovery Using Minimum Description Length and Background Knowledge</title>
    <summary>The system discovers repetitive substructures that compress structural data and represent concepts using compression and the minimum description length principle.</summary>
    <published>1994-02-01T00:00:00Z</published>
    <updated>1994-02-01T00:00:00Z</updated>
    <category term="cs.AI"/>
    <link href="https://arxiv.org/abs/cs/9402102v1"/>
    <author><name>D. J. Cook</name></author>
  </entry>
</feed>
"""


def _write_tiny_safetensors(path: Path) -> None:
    # Math: a safetensors file is 8-byte little-endian header length, JSON
    # tensor metadata, then contiguous tensor data bytes.
    tensors = {
        "__metadata__": {"format": "pt"},
        "model.embed_tokens.weight": {"dtype": "F16", "shape": [8, 4], "data_offsets": [0, 64]},
        "model.layers.0.self_attn.q_proj.weight": {"dtype": "F16", "shape": [4, 4], "data_offsets": [64, 96]},
        "model.layers.0.self_attn.k_proj.weight": {"dtype": "F16", "shape": [4, 4], "data_offsets": [96, 128]},
        "model.layers.0.mlp.up_proj.weight": {"dtype": "F16", "shape": [8, 4], "data_offsets": [128, 192]},
        "model.layers.0.input_layernorm.weight": {"dtype": "F16", "shape": [4], "data_offsets": [192, 200]},
        "lm_head.weight": {"dtype": "F16", "shape": [8, 4], "data_offsets": [200, 264]},
    }
    header = json.dumps(tensors, separators=(",", ":")).encode("utf-8")
    payload = bytes((index % 251 for index in range(264)))
    path.write_bytes(struct.pack("<Q", len(header)) + header + payload)


def test_shape_signature_tracks_repetition() -> None:
    # Math: repeated text should compress below raw size because zlib captures
    # recurring token patterns.
    signature = shape_signature("alpha beta alpha beta alpha beta")
    assert signature["token_count"] == 6
    assert compression_ratio("alpha beta " * 40) < 0.5


def test_operator_bootstrap_and_cycle(tmp_path: Path) -> None:
    # Math: one cycle should transform pending bootstrap tasks into action
    # receipts and at least one compressed state artifact.
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    (workspace / "README.md").write_text("# Demo\n\nalpha beta alpha\n", encoding="utf-8")
    (workspace / "module.py").write_text("def inc(x):\n    return x + 1\n", encoding="utf-8")

    operator = AutonomousOperator(workspace, state_root=workspace / "state")
    tasks = operator.bootstrap("test autonomous loop")
    assert len(tasks) == 4

    cycle = operator.run_cycle(max_actions=3)
    status = operator.status()

    assert cycle.metrics["selected_count"] == 3
    assert status["action_count"] == 3
    assert status["observation_count"] >= 2
    assert (workspace / "state" / "compressed_context.md").exists()
    assert (workspace / "state" / "tasks.jsonl").exists()


def test_observation_identity_excludes_chronology() -> None:
    # Math: observation identity is f(source, kind, signature, metrics,
    # preview), so changing time does not change the present-key address.
    signature = {"token_count": 3, "shape_hash": "same"}
    metrics = {"byte_count": 16, "compression_ratio": 0.5}
    left = ObservationRecord(
        source="note.md",
        kind="file",
        signature=signature,
        metrics=metrics,
        preview="alpha beta",
        created_at="2026-01-01T00:00:00+00:00",
    )
    right = ObservationRecord(
        source="note.md",
        kind="file",
        signature=signature,
        metrics=metrics,
        preview="alpha beta",
        created_at="2026-02-01T00:00:00+00:00",
    )

    assert left.observation_id == right.observation_id
    assert left.observation_id == observation_fingerprint(left.summary(include_id=False))


def test_workspace_map_dedupes_legacy_timestamped_observation_ids(tmp_path: Path) -> None:
    # Math: a legacy row with a stale chronological id should still occupy the
    # same observation coordinate when its semantic present-key matches.
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    text = "shape creates pattern\n"
    (workspace / "note.md").write_text(text, encoding="utf-8")
    state = tmp_path / "state"
    operator = AutonomousOperator(workspace, state_root=state)
    signature = shape_signature(text)
    operator.ledger.observations.append(
        {
            "observation_id": "obs_legacy_timestamped",
            "source": "note.md",
            "kind": "file",
            "signature": signature,
            "metrics": signature_metrics(signature),
            "preview": text[:240],
            "created_at": "2026-01-01T00:00:00+00:00",
        }
    )
    task = TaskNode(
        objective="Map workspace evidence",
        task_family="workspace_map",
        payload={"max_files": 8},
    )

    action, _ = operator.execute_task(task)

    assert action.output["new_observations"] == 0
    assert len(operator.ledger.load_observations()) == 1


def test_present_attention_index_routes_shape_pressure(tmp_path: Path) -> None:
    # Math: when shape-law coverage is incomplete, the open/reflexive route
    # distribution should concentrate on the shape-pressure reducer key.
    state = tmp_path / "state"
    parent = TaskNode(
        objective="Index present operator state against shape laws",
        task_family="present_attention_index",
    )
    observation = ObservationRecord(
        source="note.md",
        kind="file",
        signature=shape_signature("alpha alpha beta"),
        metrics=signature_metrics(shape_signature("alpha alpha beta")),
        preview="alpha alpha beta",
    )
    manifest = (
        {
            "artifact_id": "law_partial",
            "observation_count": 0,
            "coverage_ratio": 0.25,
            "residual_pressure_estimate": 50_000.0,
            "created_at": "2026-01-01T00:00:00+00:00",
        },
    )

    artifact = PresentAttentionIndex(state).build(
        parent=parent,
        tasks=(parent,),
        observations=(observation.summary(),),
        actions=(),
        cycles=(),
        shape_law_manifest=manifest,
    )

    assert artifact.selected_route is not None
    assert artifact.selected_route.task_family == "shape_pressure_reduction"
    assert artifact.completion > artifact.null_mass


def test_present_attention_index_avoids_reread_when_memory_is_closed(tmp_path: Path) -> None:
    # Math: complete shape-law coverage with zero residual should suppress the
    # workspace-refresh route unless no observations exist.
    state = tmp_path / "state"
    parent = TaskNode(
        objective="Index present operator state against shape laws",
        task_family="present_attention_index",
    )
    signature = shape_signature("shape law memory")
    manifest = (
        {
            "artifact_id": "law_closed",
            "observation_count": 1,
            "coverage_ratio": 1.0,
            "residual_pressure_estimate": 0.0,
            "created_at": "2026-01-01T00:00:00+00:00",
        },
    )

    artifact = PresentAttentionIndex(state).build(
        parent=parent,
        tasks=(parent,),
        observations=(
            ObservationRecord(
                source="note.md",
                kind="file",
                signature=signature,
                metrics=signature_metrics(signature),
            ).summary(),
        ),
        actions=({"kind": "self_model", "status": "bounded"},),
        cycles=(),
        shape_law_manifest=manifest,
    )

    assert artifact.selected_route is not None
    assert artifact.selected_route.task_family != "workspace_map"


def test_present_attention_index_routes_external_on_closed_loop(tmp_path: Path) -> None:
    # Math: repeated closed self-model routes create loop pressure; with memory
    # already covered, that pressure should route to external data ingestion.
    state = tmp_path / "state"
    history = state / "present_attention"
    history.mkdir(parents=True)
    for index in range(2):
        row = {
            "artifact_id": f"old_{index}",
            "selected_route_id": "route_self",
            "routes": [{"route_id": "route_self", "task_family": "self_model"}],
            "created_at": f"2026-01-0{index + 1}T00:00:00+00:00",
        }
        (history / f"old_{index}.present_attention.json").write_text(canonical_json(row), encoding="utf-8")
    parent = TaskNode(
        objective="Index present operator state against shape laws",
        task_family="present_attention_index",
    )
    signature = shape_signature("shape law memory")
    manifest = (
        {
            "artifact_id": "law_closed",
            "observation_count": 1,
            "coverage_ratio": 1.0,
            "residual_pressure_estimate": 0.0,
            "created_at": "2026-01-01T00:00:00+00:00",
        },
    )

    artifact = PresentAttentionIndex(state).build(
        parent=parent,
        tasks=(parent,),
        observations=(
            ObservationRecord(
                source="note.md",
                kind="file",
                signature=signature,
                metrics=signature_metrics(signature),
            ).summary(),
        ),
        actions=({"kind": "self_model", "status": "bounded"},),
        cycles=(),
        shape_law_manifest=manifest,
    )

    assert artifact.selected_route is not None
    assert artifact.selected_route.task_family == "internet_research"
    assert "url" in artifact.selected_route.payload


def test_present_attention_task_writes_artifact_and_followup(tmp_path: Path) -> None:
    # Math: executing the index materializes one routing certificate and emits
    # at most one follow-up task from the selected non-null route.
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    operator = AutonomousOperator(workspace, state_root=workspace / "state")
    signature = shape_signature("heuristic route route route")
    operator.ledger.append_observation(
        ObservationRecord(
            source="memory.md",
            kind="file",
            signature=signature,
            metrics=signature_metrics(signature),
            preview="heuristic route route route",
        )
    )
    operator.ledger.append_action(ActionRecord(task_id="a0", kind="self_refine", status="heuristic", command="refine"))
    task = TaskNode(
        objective="Index present operator state against shape laws",
        task_family="present_attention_index",
    )

    action, followups = operator.execute_task(task)

    assert action.kind == "present_attention_index"
    assert action.status == "bounded"
    assert Path(action.output["path"]).exists()
    assert action.metrics["route_count"] == 7
    assert len(followups) <= 1


def test_external_research_structurer_extracts_paper_nodes(tmp_path: Path) -> None:
    # Math: one Atom entry should map to one stable paper node with compression
    # terms and a compression-law route hint.
    structurer = ExternalResearchStructurer(tmp_path / "state")

    artifact = structurer.build(source_url="https://example.test/feed", content_type="application/atom+xml", text=ATOM_SAMPLE)

    assert artifact.metrics["paper_count"] == 1
    paper = artifact.papers[0]
    assert paper.route_hint == "compression_law"
    assert paper.compression_alignment > 0.0
    assert "compression" in paper.claim_terms
    assert "compress" in paper.operation_terms
    assert artifact.selected_paper_ids == (paper.paper_id,)


def test_internet_research_writes_structured_external_artifact(tmp_path: Path) -> None:
    # Math: a successful fetch should create both a URL observation and a
    # structured external research artifact with paper-derived follow-ups.
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    operator = AutonomousOperator(workspace, state_root=workspace / "state")

    class FakeTools:
        def fetch_url(self, url: str) -> ToolResult:
            return ToolResult(True, {"url": url, "content_type": "application/atom+xml", "bytes": len(ATOM_SAMPLE), "text": ATOM_SAMPLE})

    operator.tools = FakeTools()  # type: ignore[assignment]
    task = TaskNode(
        objective="Ingest external compression-intelligence research into operator memory",
        task_family="internet_research",
        payload={"url": "https://example.test/feed"},
    )

    action, followups = operator.execute_task(task)

    assert action.kind == "internet_research"
    assert action.metrics["paper_count"] == 1
    assert Path(action.output["external_research"]["path"]).exists()
    assert len(operator.ledger.load_observations()) == 1
    assert any(item.task_family == "code_synthesis" for item in followups)


def test_metadata_channel_capsule_round_trips_compressed_dataset(tmp_path: Path) -> None:
    # Math: a metadata capsule should satisfy decompress(payload) = canonical
    # dataset, while the header stores exact offsets and payload digest lanes.
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    state = workspace / "state"
    engine = MetadataChannelPersister(state, workspace=workspace)
    signature = shape_signature("metadata seed channel " * 40)
    observations = tuple(
        ObservationRecord(
            source=f"sample_{index}.md",
            kind="file",
            signature=signature,
            metrics=signature_metrics(signature),
            preview="metadata seed channel",
        ).summary()
        for index in range(3)
    )
    actions = (
        ActionRecord(task_id="t0", kind="context_compression", status="heuristic", command="compress").summary(),
    )

    capsule, paths, manifest_path = engine.build_and_write(tasks=(), observations=observations, actions=actions, cycles=())
    unpacked = engine.unpack_capsule(Path(paths["capsule"]).read_bytes())
    metadata_json = json.loads(Path(paths["metadata"]).read_text(encoding="utf-8"))

    assert unpacked["metadata"]["capsule_id"] == capsule.capsule_id
    assert unpacked["dataset"]["ledger_counts"]["observations"] == 3
    assert unpacked["header"]["compressed_size"] == capsule.compressed_size
    assert capsule.compressed_size <= capsule.raw_size
    assert "compressed_payload_b64" in metadata_json
    assert manifest_path.name == METADATA_CHANNEL_MANIFEST
    if "seed_path" in paths["channel"]:
        assert Path(paths["channel"]["seed_path"]).exists()


def test_operator_metadata_channel_persistence_writes_vl_seed_capsule(tmp_path: Path) -> None:
    # Math: executing metadata persistence maps the operator ledgers into a
    # compressed capsule and valid VL CPU/GPU seed-coordinate receipts.
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    operator = AutonomousOperator(workspace, state_root=workspace / "state")
    signature = shape_signature("persist seed metadata channel " * 32)
    operator.ledger.append_observation(
        ObservationRecord(
            source="memory.md",
            kind="file",
            signature=signature,
            metrics=signature_metrics(signature),
            preview="persist seed metadata channel",
        )
    )
    operator.ledger.append_action(ActionRecord(task_id="a0", kind="context_compression", status="heuristic", command="compress"))
    task = TaskNode(
        objective="Persist compressed operator dataset into metadata/header VL seeds",
        task_family="metadata_channel_persistence",
        evidence_target="bounded",
    )

    action, followups = operator.execute_task(task)

    assert action.kind == "metadata_channel_persistence"
    assert Path(action.output["paths"]["capsule"]).exists()
    assert Path(action.output["paths"]["metadata"]).exists()
    coords = action.output["capsule"]["metadata"]["vl_coordinates"]
    assert coords["status"] == "bounded"
    assert coords["vl_cpu"]["seed_valid"] is True
    assert coords["vl_gpu"]["seed_valid"] is True
    assert any(item.task_family == "self_model" for item in followups)


def test_codonic_quine_seed_verifies_self_projection_and_depth_lanes(tmp_path: Path) -> None:
    # Math: the quine digest should equal H(self_projection), and each
    # transform coordinate should carry depth as the seed run-counter lane.
    engine = CodonicQuineEngine(tmp_path / "state")

    seed = engine.build_seed(
        ground_result={"answer": 0, "ground": "additive_identity"},
        logical_operation="addition_ground_transform",
        intention="navigate possible codonic answer transforms",
        base_chain=("ad", "id"),
        transform_codons=("xa", "ld", "st"),
        max_depth=2,
        iteration_count=7,
        entry_time=11,
    )

    assert seed.verify_quine() is True
    assert seed.entry_coordinate["run_counter"] == 11
    assert len(seed.transforms) == 6
    assert {coord.depth for coord in seed.transforms} == {1, 2}
    assert all(coord.coordinate["run_counter"] == coord.depth for coord in seed.transforms)


def test_codonic_quine_inverse_constraints_reduce_possible_transforms(tmp_path: Path) -> None:
    # Math: inverse metadata turns a codon delta into a reverse constraint;
    # `ld` should name `st`, and `st` should name `ld`.
    engine = CodonicQuineEngine(tmp_path / "state")

    seed, path, manifest = engine.build_and_write(
        ground_result={"capsule": "grounded"},
        logical_operation="load_store_round_trip",
        intention="treat inverse codon changes as constraints",
        base_chain=("id",),
        transform_codons=("ld", "st"),
        max_depth=1,
    )
    constraints = {coord.delta_codon: coord.inverse_constraint for coord in seed.transforms}

    assert path.exists()
    assert manifest.exists()
    assert seed.verify_quine() is True
    assert constraints["ld"]["inverse_symbol"] == "st"
    assert constraints["st"]["inverse_symbol"] == "ld"


def test_operator_codonic_quine_mapping_writes_seed_chart(tmp_path: Path) -> None:
    # Math: operator execution should materialize a quine seed chart whose
    # entry coordinate is a valid VL CPU seed when the emulation package exists.
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    operator = AutonomousOperator(workspace, state_root=workspace / "state")
    task = TaskNode(
        objective="Map confirmed ground state into codonic quine transform coordinates",
        task_family="codonic_quine_mapping",
        evidence_target="bounded",
        payload={
            "ground_result": {"answer": 1, "ground": "multiplicative_identity"},
            "logical_operation": "multiplication_ground_transform",
            "intention": "persist passive structural memory through quine seed",
            "base_chain": ("mu", "id"),
            "transform_codons": ("ng", "xa"),
            "max_depth": 1,
            "entry_time": 5,
            "iteration_count": 3,
        },
    )

    action, followups = operator.execute_task(task)

    assert action.kind == "codonic_quine_mapping"
    assert action.status == "bounded"
    assert Path(action.output["path"]).exists()
    assert action.metrics["quine_valid"] == 1
    assert action.metrics["entry_seed_valid"] == 1
    assert action.metrics["transform_count"] == 2
    assert any(item.task_family == "self_model" for item in followups)


def test_passive_memory_rehydrator_recovers_frontier_from_capsule_and_quine(tmp_path: Path) -> None:
    # Math: passive memory rehydration should compute frontier F from only the
    # latest metadata capsule D and quine packet Q, not from live pending tasks.
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    state = workspace / "state"
    pending = TaskNode(
        objective="Index old passive state",
        task_family="present_attention_index",
        priority=1.2,
        evidence_target="bounded",
        payload={"reason": "stored in capsule"},
    )
    signature = shape_signature("passive memory capsule " * 16)
    observations = (
        ObservationRecord(
            source="memory.md",
            kind="file",
            signature=signature,
            metrics=signature_metrics(signature),
            preview="passive memory capsule",
        ).summary(),
    )
    MetadataChannelPersister(state, workspace=workspace).build_and_write(
        tasks=(pending,),
        observations=observations,
        actions=(),
        cycles=(),
    )
    CodonicQuineEngine(state).build_and_write(
        ground_result={"ground": "known"},
        logical_operation="passive_ground_transform",
        intention="recover frontier from structural memory",
        base_chain=("id",),
        transform_codons=("ld", "st"),
        max_depth=1,
    )
    parent = TaskNode("Rehydrate passive memory", task_family="passive_memory_rehydration")

    artifact, frontier, artifact_path, manifest_path = PassiveMemoryRehydrator(state).build_and_write(parent=parent, max_frontier=8)

    families = {task.task_family for task in frontier}
    assert artifact_path.exists()
    assert manifest_path.name == PASSIVE_REHYDRATION_MANIFEST
    assert artifact.metrics["source_count"] >= 2
    assert artifact.metrics["recovered_task_count"] == 1
    assert {"present_attention_index", "codonic_quine_mapping", "metadata_channel_persistence"} <= families
    assert any(task.objective.startswith("Rehydrate pending task:") for task in frontier)


def test_operator_passive_memory_rehydration_writes_artifact_and_followups(tmp_path: Path) -> None:
    # Math: operator execution should map passive Channel artifacts into
    # follow-up tasks that the ordinary scheduler can append and consume.
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    state = workspace / "state"
    operator = AutonomousOperator(workspace, state_root=state)
    operator.ledger.append_task(TaskNode("Old pending task", task_family="self_model"))
    MetadataChannelPersister(state, workspace=workspace).build_and_write(
        tasks=operator.ledger.load_tasks(),
        observations=(),
        actions=(),
        cycles=(),
    )
    CodonicQuineEngine(state).build_and_write(
        ground_result={"capsule": "operator-passive"},
        logical_operation="operator_passive_rehydration",
        intention="resume from quine seed",
        transform_codons=("xa", "ng"),
        max_depth=1,
    )
    task = TaskNode(
        objective="Rehydrate runnable frontier from passive metadata and quine memory",
        task_family="passive_memory_rehydration",
        evidence_target="bounded",
        payload={"max_frontier": 8},
    )

    action, followups = operator.execute_task(task)

    assert action.kind == "passive_memory_rehydration"
    assert action.status == "bounded"
    assert Path(action.output["path"]).exists()
    assert action.metrics["source_count"] >= 2
    assert action.metrics["frontier_count"] == len(followups)
    assert any(item.task_family == "codonic_quine_mapping" for item in followups)
    assert any(item.task_family == "metadata_channel_persistence" for item in followups)


def test_model_vl_compression_engine_projects_kernel_to_chip_targets(tmp_path: Path) -> None:
    # Math: a model descriptor should compile one finite predictive kernel into
    # equivalent CHIP target coordinates while preserving the truth-table digest.
    state = tmp_path / "state"
    engine = ModelVLCompressionEngine(state)

    artifact, path, manifest, sidecars = engine.build_and_write(
        model_name="unit_transformer",
        architecture=("transformer", "attention", "linear"),
        parameter_count=128,
        precision="int4",
        input_bits=6,
        output_bits=2,
    )

    assert path.exists()
    assert manifest.name == MODEL_VL_COMPRESSION_MANIFEST
    assert artifact.predictive_kernel.proof_status == "exact"
    assert artifact.metrics["bounded"] == 1
    assert artifact.metrics["chip_target_count"] == 3
    assert {"verilog", "wasm_wat", "asm"} <= set(sidecars)
    assert all(Path(value).exists() for value in sidecars.values())
    assert "..." not in Path(sidecars["wasm_wat"]).read_text(encoding="utf-8")
    assert any(row.get("module") == "model_vl_compression" for row in SelfModelEngine(state).load_capability_manifest())


def test_agent_surface_builds_callable_subagent_contract(tmp_path: Path) -> None:
    # Math: the agent surface should expose C_AGI as roles plus command vectors,
    # making future delegation a bounded state transition rather than prose.
    workspace = tmp_path / "workspace"
    state = workspace / "state"
    workspace.mkdir()
    operator = AutonomousOperator(workspace, state_root=state)
    operator.bootstrap("agent surface")
    engine = AgentSurfaceEngine(state, workspace=workspace)

    artifact, path, manifest = engine.build_and_write()

    assert path.exists()
    assert manifest.name == AGENT_SURFACE_MANIFEST
    assert artifact.metrics["bounded"] == 1
    assert artifact.metrics["role_count"] >= 4
    assert any(role.name == "stream_coprocessor_scout" for role in artifact.roles)
    assert any(call.name == "bounded_cycle" for call in artifact.invocations)
    assert any(row.get("module") == "agent_surface" for row in SelfModelEngine(state).load_capability_manifest())


def test_operator_agent_surface_emits_persistence_followups(tmp_path: Path) -> None:
    # Math: operator agent-surface execution should write a callable contract
    # and continue into metadata persistence and self-model foldback.
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    operator = AutonomousOperator(workspace, state_root=workspace / "state")
    operator.bootstrap("agent surface")
    task = TaskNode(
        objective="Build callable C_AGI subagent contract",
        task_family="agent_surface",
        evidence_target="bounded",
    )

    action, followups = operator.execute_task(task)

    assert action.kind == "agent_surface"
    assert action.status == "bounded"
    assert Path(action.output["path"]).exists()
    assert action.metrics["invocation_count"] >= 3
    assert {"metadata_channel_persistence", "self_model"} <= {item.task_family for item in followups}


def test_scoped_subagent_task_leaves_unrelated_pending_frontier(tmp_path: Path) -> None:
    # Math: scoped execution appends one action for the requested subagent task
    # without selecting or consuming unrelated pending tasks.
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    operator = AutonomousOperator(workspace, state_root=workspace / "state")
    pending = TaskNode("Unrelated pending model work", task_family="self_model")
    operator.ledger.append_task(pending)
    scoped = TaskNode("Build scoped agent surface", task_family="agent_surface", evidence_target="bounded")

    action, _, cycle = operator.run_scoped_task(scoped)

    latest = {str(task.task_id): task for task in operator.ledger.load_tasks()}
    assert action.kind == "agent_surface"
    assert cycle.metrics["scoped_subagent"] is True
    assert latest[str(pending.task_id)].status == "pending"
    assert latest[str(scoped.task_id)].status == "bounded"


def test_cli_subagent_analyze_returns_stable_json(tmp_path: Path, capsys) -> None:
    # Math: CLI subagent mode should return parseable JSON with a request id,
    # bounded/heuristic status, artifacts, followups, and mutation flag.
    workspace = tmp_path / "workspace"
    workspace.mkdir()

    code = cli_main(
        [
            "--workspace",
            str(workspace),
            "--state-root",
            str(workspace / "state"),
            "subagent",
            "--mode",
            "analyze",
            "--objective",
            "Expose C_AGI as a callable subagent",
            "--json",
        ]
    )
    captured = capsys.readouterr()
    payload = json.loads(captured.out)

    assert code == 0
    assert payload["request_id"]
    assert payload["task_family"] == "agent_surface"
    assert payload["mutation_performed"] is False
    assert "artifacts" in payload


def test_operator_model_vl_compression_writes_artifact_and_followups(tmp_path: Path) -> None:
    # Math: operator execution should make pretrained-model compression a
    # bounded action and emit persistence/quine/self-model continuations.
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    operator = AutonomousOperator(workspace, state_root=workspace / "state")
    task = TaskNode(
        objective="Project pretrained model operations into VL/CHIP compression substrate",
        task_family="model_vl_compression",
        evidence_target="bounded",
        payload={
            "model_name": "descriptor_only_llm",
            "architecture": ("transformer", "attention", "mlp"),
            "parameter_count": 1024,
            "precision": "int4",
        },
    )

    action, followups = operator.execute_task(task)

    assert action.kind == "model_vl_compression"
    assert action.status == "bounded"
    assert Path(action.output["path"]).exists()
    assert action.metrics["kernel_proof_exact"] == 1
    assert action.metrics["chip_target_count"] == 3
    assert {"metadata_channel_persistence", "codonic_quine_mapping", "self_model"} <= {item.task_family for item in followups}


def test_pretrained_model_ingestion_parses_safetensors_and_layer_graph(tmp_path: Path) -> None:
    # Math: ingestion should read config plus safetensors header metadata and
    # partition the tensor file into passive digest blocks without loading tensors.
    model_root = tmp_path / "tiny_model"
    model_root.mkdir()
    (model_root / "config.json").write_text(
        json.dumps(
            {
                "model_type": "llama",
                "architectures": ["TinyForCausalLM"],
                "hidden_size": 4,
                "num_hidden_layers": 1,
                "num_attention_heads": 2,
                "torch_dtype": "float16",
            }
        ),
        encoding="utf-8",
    )
    _write_tiny_safetensors(model_root / "model.safetensors")
    engine = PretrainedModelIngestionEngine(tmp_path / "state")

    artifact, path, manifest = engine.build_and_write(model_path=model_root, chunk_size=64, max_blocks_per_file=32)

    kinds = {node.operation_kind for node in artifact.layer_graph}
    assert path.exists()
    assert manifest.name == PRETRAINED_MODEL_INGESTION_MANIFEST
    assert artifact.metrics["bounded"] == 1
    assert artifact.metrics["tensor_count"] == 6
    assert artifact.metrics["passive_block_count"] > 1
    assert {"attention_projection", "mlp_projection", "normalization", "embedding", "readout"} <= kinds
    assert any(row.get("module") == "pretrained_model_ingestion" for row in SelfModelEngine(tmp_path / "state").load_capability_manifest())


def test_model_vl_compression_consumes_ingestion_artifact(tmp_path: Path) -> None:
    # Math: compression should use the ingestion artifact's layer graph and
    # passive tensor blocks as the model descriptor basis.
    model_root = tmp_path / "tiny_model"
    model_root.mkdir()
    (model_root / "config.json").write_text('{"model_type":"tiny","architectures":["TinyTransformer"],"torch_dtype":"float16"}', encoding="utf-8")
    _write_tiny_safetensors(model_root / "model.safetensors")
    ingestion, ingestion_path, _ = PretrainedModelIngestionEngine(tmp_path / "state").build_and_write(model_path=model_root, chunk_size=128)
    engine = ModelVLCompressionEngine(tmp_path / "state")

    artifact, path, _, _ = engine.build_and_write(
        model_name="tiny_ingested",
        model_path=model_root,
        architecture=ingestion.architecture_terms,
        precision="float16->finite_kernel",
        ingestion_artifact_path=ingestion_path,
        input_bits=6,
        output_bits=2,
    )

    assert path.exists()
    assert artifact.metrics["bounded"] in (0, 1)
    assert artifact.metrics["ingested_tensor_count"] == 6
    assert artifact.metrics["ingested_layer_operation_count"] >= 5
    assert any(str(row.get("operation", "")).startswith("ingested_attention_projection") for row in artifact.operation_basis)


def test_operator_pretrained_model_ingestion_emits_compression_followup(tmp_path: Path) -> None:
    # Math: operator ingestion should produce a bounded action plus a concrete
    # model_vl_compression continuation carrying the ingestion artifact path.
    workspace = tmp_path / "workspace"
    model_root = workspace / "tiny_model"
    model_root.mkdir(parents=True)
    (model_root / "config.json").write_text('{"model_type":"tiny","architectures":["TinyTransformer"],"torch_dtype":"float16"}', encoding="utf-8")
    _write_tiny_safetensors(model_root / "model.safetensors")
    operator = AutonomousOperator(workspace, state_root=workspace / "state")
    task = TaskNode(
        objective="Ingest local pretrained model into VL passive memory blocks",
        task_family="pretrained_model_ingestion",
        evidence_target="bounded",
        payload={"model_path": str(model_root), "model_name": "tiny_model", "chunk_size": 128},
    )

    action, followups = operator.execute_task(task)

    assert action.kind == "pretrained_model_ingestion"
    assert action.status == "bounded"
    assert Path(action.output["path"]).exists()
    assert action.metrics["tensor_count"] == 6
    compression = [item for item in followups if item.task_family == "model_vl_compression"]
    assert compression
    assert Path(str(compression[0].payload["ingestion_artifact_path"])).exists()


def test_model_acquisition_records_local_cache(tmp_path: Path) -> None:
    # Math: local acquisition is the identity transform over an existing model
    # directory, recording byte mass without copying payload into active memory.
    state = tmp_path / "state"
    model_root = tmp_path / "tiny_model"
    model_root.mkdir()
    (model_root / "config.json").write_text('{"model_type":"tiny"}', encoding="utf-8")
    _write_tiny_safetensors(model_root / "model.safetensors")

    artifact, path, manifest = ModelAcquisitionEngine(state).build_and_write(
        source_kind="local_cache",
        model_path=model_root,
    )

    assert path.exists()
    assert manifest.name == MODEL_ACQUISITION_MANIFEST
    assert artifact.metrics["bounded"] == 1
    assert artifact.cache_dir == str(model_root)
    assert artifact.metrics["local_file_count"] == 2
    assert any(row.get("module") == "model_acquisition" for row in SelfModelEngine(state).load_capability_manifest())


def test_model_acquisition_hf_selection_is_byte_budgeted(tmp_path: Path) -> None:
    # Math: mocked HF acquisition proves the selection law: small metadata and
    # safetensors headers enter the cache while large opaque payloads are skipped.
    class MockHFModelAcquisitionEngine(ModelAcquisitionEngine):
        def _request_json(self, url):
            return {
                "id": "fake/tiny",
                "sha": "abc123",
                "siblings": [
                    {"rfilename": "config.json", "size": 48},
                    {"rfilename": "model.safetensors", "size": 1_000_000},
                    {"rfilename": "large.bin", "size": 999_999_999},
                ],
            }

        def _download_regular_file(self, *, repo_id, revision, filename, size, cache_dir):
            data = b'{"model_type":"tiny","architectures":["TinyTransformer"]}'
            path = cache_dir / filename
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            return AcquiredModelFile(
                relative_path=filename,
                path=str(path),
                source_url=f"mock://{repo_id}/{filename}",
                mode="full",
                original_size=int(size),
                bytes_written=len(data),
                digest="mock_config_digest",
            )

        def _download_safetensors_header(self, *, repo_id, revision, filename, size, cache_dir, max_header_bytes):
            path = cache_dir / filename
            path.parent.mkdir(parents=True, exist_ok=True)
            _write_tiny_safetensors(path)
            return AcquiredModelFile(
                relative_path=filename,
                path=str(path),
                source_url=f"mock://{repo_id}/{filename}",
                mode="safetensors_header",
                original_size=int(size),
                bytes_written=path.stat().st_size,
                digest="mock_header_digest",
            )

    artifact, path, _ = MockHFModelAcquisitionEngine(tmp_path / "state").build_and_write(
        source_kind="hf",
        repo_id="fake/tiny",
        byte_budget=200_000,
        max_file_bytes=100_000,
        max_safetensor_headers=1,
    )

    modes = {item.mode for item in artifact.acquired_files}
    assert path.exists()
    assert artifact.metrics["bounded"] == 1
    assert artifact.metrics["bytes_written"] <= 200_000
    assert modes == {"full", "safetensors_header"}
    assert (Path(artifact.cache_dir) / "config.json").exists()


def test_operator_model_acquisition_emits_ingestion_followup(tmp_path: Path) -> None:
    # Math: operator acquisition should transform a model source into a bounded
    # cache receipt and emit ingestion over that cache coordinate.
    workspace = tmp_path / "workspace"
    model_root = workspace / "tiny_model"
    model_root.mkdir(parents=True)
    (model_root / "config.json").write_text('{"model_type":"tiny"}', encoding="utf-8")
    _write_tiny_safetensors(model_root / "model.safetensors")
    operator = AutonomousOperator(workspace, state_root=workspace / "state")
    task = TaskNode(
        objective="Acquire local model cache for VL ingestion",
        task_family="model_acquisition",
        evidence_target="bounded",
        payload={"source_kind": "local_cache", "model_path": str(model_root), "model_name": "tiny_model"},
    )

    action, followups = operator.execute_task(task)

    assert action.kind == "model_acquisition"
    assert action.status == "bounded"
    assert Path(action.output["path"]).exists()
    ingestion = [item for item in followups if item.task_family == "pretrained_model_ingestion"]
    assert ingestion
    assert ingestion[0].payload["model_path"] == str(model_root)


def test_dataset_acquisition_records_local_cache_schema(tmp_path: Path) -> None:
    # Math: local dataset acquisition should infer a finite schema basis and
    # passive block coordinates without copying the dataset payload.
    state = tmp_path / "state"
    dataset_root = tmp_path / "tiny_dataset"
    dataset_root.mkdir()
    (dataset_root / "train.csv").write_text("text,label\nalpha,1\nbeta,0\n", encoding="utf-8")

    artifact, path, manifest = DatasetAcquisitionEngine(state).build_and_write(
        source_kind="local_cache",
        dataset_path=dataset_root,
        passive_chunk_size=8,
    )

    assert path.exists()
    assert manifest.name == DATASET_ACQUISITION_MANIFEST
    assert artifact.metrics["bounded"] == 1
    assert artifact.metrics["schema_column_count"] == 2
    assert artifact.metrics["passive_block_count"] >= 1
    assert {column.name for column in artifact.schema_columns} == {"label", "text"}
    assert any(row.get("module") == "dataset_acquisition" for row in SelfModelEngine(state).load_capability_manifest())


def test_dataset_acquisition_hf_viewer_is_byte_budgeted(tmp_path: Path) -> None:
    # Math: mocked Dataset Viewer acquisition proves that schema/sample JSON and
    # parquet footers can be acquired under a strict byte budget.
    class MockDatasetAcquisitionEngine(DatasetAcquisitionEngine):
        def _request_json(self, url):
            if "/is-valid" in url:
                return {"preview": True, "viewer": True, "statistics": True}
            if "/splits" in url:
                return {"splits": [{"dataset": "fake/tiny", "config": "default", "split": "train"}]}
            if "/size" in url:
                return {"size": {"dataset": {"num_rows": 2}, "splits": [{"config": "default", "split": "train", "num_rows": 2}]}}
            if "/parquet" in url:
                return {
                    "parquet_files": [
                        {
                            "dataset": "fake/tiny",
                            "config": "default",
                            "split": "train",
                            "url": "mock://fake/tiny/train/0000.parquet",
                            "filename": "0000.parquet",
                            "size": 2048,
                        }
                    ]
                }
            if "/first-rows" in url:
                return {
                    "features": [
                        {"name": "text", "type": {"dtype": "string", "_type": "Value"}},
                        {"name": "label", "type": {"dtype": "int64", "_type": "Value"}},
                    ],
                    "rows": [{"row_idx": 0, "row": {"text": "alpha", "label": 1}}],
                }
            if "/statistics" in url:
                return {"statistics": [{"column_name": "label", "nan_count": 0}]}
            return {}

        def _download_parquet_footer(self, *, source_url, cache_dir, relative_path, original_size, max_footer_bytes, config, split):
            data = b"PAR1footer" + struct.pack("<I", 6) + b"PAR1"
            path = cache_dir / relative_path
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            return AcquiredDatasetFile(
                relative_path=relative_path,
                path=str(path),
                source_url=source_url,
                mode="parquet_footer",
                original_size=int(original_size),
                bytes_written=len(data),
                digest="mock_footer_digest",
                config=config,
                split=split,
            )

    artifact, path, _ = MockDatasetAcquisitionEngine(tmp_path / "state").build_and_write(
        dataset_id="fake/tiny",
        byte_budget=20_000,
        max_parquet_footers=1,
        passive_chunk_size=16,
    )

    modes = {item.mode for item in artifact.acquired_files}
    assert path.exists()
    assert artifact.metrics["bounded"] == 1
    assert artifact.config == "default"
    assert artifact.split == "train"
    assert "parquet_footer" in modes
    assert artifact.metrics["bytes_written"] <= 20_000
    assert {column.name for column in artifact.schema_columns} == {"label", "text"}


def test_operator_dataset_acquisition_emits_persistence_and_quine_followups(tmp_path: Path) -> None:
    # Math: operator dataset acquisition should turn a dataset source into one
    # observation plus metadata/quine/self-model continuations.
    workspace = tmp_path / "workspace"
    dataset_root = workspace / "tiny_dataset"
    dataset_root.mkdir(parents=True)
    (dataset_root / "train.jsonl").write_text('{"text":"alpha","label":1}\n{"text":"beta","label":0}\n', encoding="utf-8")
    operator = AutonomousOperator(workspace, state_root=workspace / "state")
    task = TaskNode(
        objective="Acquire local dataset schema for VL passive memory",
        task_family="dataset_acquisition",
        evidence_target="bounded",
        payload={"source_kind": "local_cache", "dataset_path": str(dataset_root), "passive_chunk_size": 16},
    )

    action, followups = operator.execute_task(task)

    assert action.kind == "dataset_acquisition"
    assert action.status == "bounded"
    assert action.metrics["observation_added"] == 1
    assert Path(action.output["path"]).exists()
    assert {"metadata_channel_persistence", "codonic_quine_mapping", "self_model"} <= {item.task_family for item in followups}


def test_dataset_shape_compression_builds_transform_and_splat_basis(tmp_path: Path) -> None:
    # Math: dataset shape compression should map acquired schema/sample/passive
    # blocks into reusable transform coordinates plus machine-readable splats.
    state = tmp_path / "state"
    dataset_root = tmp_path / "tiny_dataset"
    dataset_root.mkdir()
    (dataset_root / "train.jsonl").write_text('{"text":"alpha","label":1}\n{"text":"beta","label":0}\n', encoding="utf-8")
    acquisition, acquisition_path, _ = DatasetAcquisitionEngine(state).build_and_write(
        source_kind="local_cache",
        dataset_path=dataset_root,
        passive_chunk_size=16,
    )

    artifact, path, manifest = DatasetShapeCompressionEngine(state).build_and_write(
        acquisition_artifact_path=acquisition_path,
        max_sample_rows=2,
        include_information_splats=True,
    )

    assert path.exists()
    assert manifest.name == DATASET_SHAPE_COMPRESSION_MANIFEST
    assert artifact.source_artifact_id == acquisition.artifact_id
    assert artifact.metrics["bounded"] == 1
    assert artifact.metrics["schema_column_count"] == 2
    assert artifact.metrics["transform_count"] >= artifact.metrics["shape_atom_count"]
    assert artifact.metrics["information_splat_count"] == artifact.metrics["shape_atom_count"]
    first_transform = artifact.transforms[0].summary()
    assert first_transform["time_t"] >= 1_000_000
    assert first_transform["reverse_coordinate"]
    assert first_transform["inverse_constraint"]["reverse_output_coordinate"]
    assert any(row.get("module") == "dataset_shape_compression" for row in SelfModelEngine(state).load_capability_manifest())


def test_model_vl_compression_consumes_dataset_shape_artifact(tmp_path: Path) -> None:
    # Math: model/VL compression should couple model operations to dataset
    # shape coordinates so data context can route compute before row materialization.
    state = tmp_path / "state"
    dataset_root = tmp_path / "tiny_dataset"
    dataset_root.mkdir()
    (dataset_root / "train.csv").write_text("text,label\nalpha,1\nbeta,0\n", encoding="utf-8")
    _, acquisition_path, _ = DatasetAcquisitionEngine(state).build_and_write(
        source_kind="local_cache",
        dataset_path=dataset_root,
    )
    dataset_shape, dataset_shape_path, _ = DatasetShapeCompressionEngine(state).build_and_write(
        acquisition_artifact_path=acquisition_path,
    )
    engine = ModelVLCompressionEngine(state)

    artifact, path, _, _ = engine.build_and_write(
        model_name="shape_conditioned_model",
        architecture=("transformer", "attention", "dataset_shape"),
        dataset_shape_artifact_path=dataset_shape_path,
    )

    assert path.exists()
    assert artifact.metrics["bounded"] in (0, 1)
    assert artifact.metrics["dataset_shape_connected"] == 1
    assert artifact.metrics["dataset_shape_atom_count"] == dataset_shape.metrics["shape_atom_count"]
    assert artifact.model_descriptor["dataset_shape_artifact_id"] == dataset_shape.artifact_id
    assert any(row.get("operation") == "dataset_transform_coordinate_basis" for row in artifact.operation_basis)


def test_operator_dataset_shape_compression_emits_persistence_and_quine_followups(tmp_path: Path) -> None:
    # Math: operator dataset-shape compression should write a bounded artifact
    # and continue into metadata persistence, quine mapping, and self-model.
    workspace = tmp_path / "workspace"
    dataset_root = workspace / "tiny_dataset"
    dataset_root.mkdir(parents=True)
    (dataset_root / "train.csv").write_text("text,label\nalpha,1\nbeta,0\n", encoding="utf-8")
    state = workspace / "state"
    _, acquisition_path, _ = DatasetAcquisitionEngine(state).build_and_write(
        source_kind="local_cache",
        dataset_path=dataset_root,
    )
    operator = AutonomousOperator(workspace, state_root=state)
    task = TaskNode(
        objective="Compress acquired dataset schema/sample/footer into VL shape transforms",
        task_family="dataset_shape_compression",
        evidence_target="bounded",
        payload={"acquisition_artifact_path": str(acquisition_path), "include_information_splats": True},
    )

    action, followups = operator.execute_task(task)

    assert action.kind == "dataset_shape_compression"
    assert action.status == "bounded"
    assert Path(action.output["path"]).exists()
    assert action.metrics["information_splat_count"] > 0
    assert {"metadata_channel_persistence", "model_vl_compression", "codonic_quine_mapping", "self_model"} <= {item.task_family for item in followups}
    bridge = [item for item in followups if item.task_family == "model_vl_compression"]
    assert bridge and Path(str(bridge[0].payload["dataset_shape_artifact_path"])).exists()


def test_status_frontier_is_replayable(tmp_path: Path) -> None:
    # Math: stable ledgers should reopen into the same pending frontier after a
    # new operator instance reads the JSONL state.
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    (workspace / "note.md").write_text("shape creates pattern\n", encoding="utf-8")
    state = workspace / "state"

    first = AutonomousOperator(workspace, state_root=state)
    first.bootstrap("frontier")
    before = first.status()["pending_count"]

    second = AutonomousOperator(workspace, state_root=state)
    after = second.status()["pending_count"]

    assert before == after
    assert second.status()["next_frontier"]


def test_code_synthesis_task_writes_proof_receipt(tmp_path: Path) -> None:
    # Math: code synthesis should map one task to a proposal and bounded proof
    # when its acceptance command exits successfully.
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    state = workspace / "state"
    operator = AutonomousOperator(workspace, state_root=state)
    task = TaskNode(
        objective="Design next C_AGI module for tool-backed code synthesis with proof receipts",
        task_family="code_synthesis",
        payload={
            "module": "code_synthesis",
            "acceptance_tests": [[sys.executable, "-c", "print('ok')"]],
        },
    )

    action, followups = operator.execute_task(task)

    assert action.kind == "code_synthesis"
    assert action.status == "bounded"
    assert followups == ()
    refs = action.output["artifact_refs"]
    assert Path(refs["proposal"]).exists()
    assert Path(refs["proof"]).exists()


def test_code_synthesis_targets_machine_module_scopes(tmp_path: Path) -> None:
    # Math: module-specific synthesis should map to the file support of that
    # capability instead of the generic observed-file prefix.
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    state = workspace / "state"
    operator = AutonomousOperator(workspace, state_root=state)
    task = TaskNode(
        objective="Build operation-planner route from self-model gaps to explicit patch operations",
        task_family="code_synthesis",
        payload={
            "module": "operation_planner",
            "acceptance_tests": [[sys.executable, "-c", "print('ok')"]],
        },
    )

    action, _ = operator.execute_task(task)

    files = set(action.output["proposal"]["files"])
    assert "C_AGI/c_agi/operation_planner.py" in files
    assert "C_AGI/c_agi/patch_application.py" in files


def test_frontier_dedupes_repeated_code_synthesis_tasks() -> None:
    # Math: repeated semantic tasks should collapse to one fingerprint even
    # when parent coordinates differ.
    left = TaskNode(
        objective="Design next C_AGI module for tool-backed code synthesis with proof receipts",
        task_family="code_synthesis",
        parent_ids=("a",),
        payload={"module": "code_synthesis", "needs": ["patch planning", "tests", "proof receipts"]},
    )
    right = TaskNode(
        objective="Design next C_AGI module for tool-backed code synthesis with proof receipts",
        task_family="general",
        parent_ids=("b",),
        payload={"module": "code_synthesis", "needs": ["patch planning", "tests", "proof receipts"]},
    )

    assert task_fingerprint(left) == task_fingerprint(right)
    assert filter_new_tasks((right,), (left,)) == ()


def test_code_synthesis_promotes_to_patch_job(tmp_path: Path) -> None:
    # Math: a bounded proposal proof should cross the promotion boundary into a
    # patch_job task instead of returning to generic self-refinement.
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    operator = AutonomousOperator(workspace, state_root=workspace / "state")
    task = TaskNode(
        objective="Design next C_AGI module for tool-backed code synthesis with proof receipts",
        task_family="code_synthesis",
        payload={
            "module": "code_synthesis",
            "acceptance_tests": [[sys.executable, "-c", "print('ok')"]],
        },
    )
    operator.ledger.append_task(task)
    cycle = operator.run_cycle(max_actions=1)
    tasks = operator.ledger.load_tasks()

    assert cycle.metrics["new_task_count"] == 1
    assert any(item.task_family == "patch_job" for item in tasks)


def test_patch_job_fingerprint_ignores_old_proposal_ids() -> None:
    # Math: proposal follow-ups with the same scope should share a fingerprint
    # even if historical proposal ids differ.
    base_proposal = {
        "objective": "Design next C_AGI module for tool-backed code synthesis with proof receipts",
        "files": ["C_AGI/c_agi/operator.py"],
    }
    left = TaskNode(
        objective="Apply or refine scoped patch proposal proposal_old",
        task_family="self_refine",
        evidence_target="heuristic",
        payload={"proposal": {**base_proposal, "proposal_id": "proposal_old"}, "proof": {"status": "bounded"}},
    )
    right = TaskNode(
        objective="Implement scoped patch proposal proposal_new",
        task_family="patch_job",
        evidence_target="bounded",
        payload={"proposal": {**base_proposal, "proposal_id": "proposal_new"}, "proof": {"status": "bounded"}},
    )

    assert task_fingerprint(left) == task_fingerprint(right)


def test_patch_job_applies_explicit_replace_and_verifies(tmp_path: Path) -> None:
    # Math: replace_once should apply only when the preimage occurs exactly
    # once, then bounded status requires the verification command to pass.
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    target = workspace / "target.txt"
    target.write_text("alpha\n", encoding="utf-8")
    operator = AutonomousOperator(workspace, state_root=workspace / "state")
    task = TaskNode(
        objective="Implement scoped patch proposal explicit",
        task_family="patch_job",
        evidence_target="bounded",
        payload={
            "proposal": {
                "proposal_id": "explicit",
                "acceptance_tests": [
                    [
                        sys.executable,
                        "-c",
                        "from pathlib import Path; assert Path('target.txt').read_text(encoding='utf-8') == 'beta\\n'",
                    ]
                ],
            },
            "proof": {"status": "bounded"},
            "operations": [
                {"path": "target.txt", "mode": "replace_once", "old_text": "alpha\n", "new_text": "beta\n"}
            ],
        },
    )

    action, _ = operator.execute_task(task)

    assert action.kind == "patch_job"
    assert action.status == "bounded"
    assert target.read_text(encoding="utf-8") == "beta\n"
    assert Path(action.output["patch_artifacts"]["diff"]).exists()


def test_patch_job_without_operations_is_heuristic(tmp_path: Path) -> None:
    # Math: absent operations have no file map to apply, so the receipt remains
    # heuristic and writes only proof artifacts.
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    operator = AutonomousOperator(workspace, state_root=workspace / "state")
    task = TaskNode(
        objective="Implement scoped patch proposal missing_ops",
        task_family="patch_job",
        payload={"proposal": {"proposal_id": "missing_ops"}, "proof": {"status": "bounded"}},
    )

    action, _ = operator.execute_task(task)

    assert action.kind == "patch_job"
    assert action.status == "heuristic"
    assert action.metrics["operation_count"] == 0


def test_append_or_create_once_is_replayable(tmp_path: Path) -> None:
    # Math: append_or_create_once should create a missing ledger, then replay as
    # an identity map when the same text row is already present.
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    operator = AutonomousOperator(workspace, state_root=workspace / "state")
    task = TaskNode(
        objective="Append machine ledger row",
        task_family="patch_job",
        evidence_target="bounded",
        payload={
            "proposal": {
                "proposal_id": "ledger",
                "acceptance_tests": [
                    [
                        sys.executable,
                        "-c",
                        "from pathlib import Path; assert Path('ledger.jsonl').read_text(encoding='utf-8').count('alpha') == 1",
                    ]
                ],
            },
            "proof": {"status": "bounded"},
            "operations": [{"path": "ledger.jsonl", "mode": "append_or_create_once", "text": "{\"alpha\":1}\n"}],
        },
    )

    first, _ = operator.execute_task(task)
    second, _ = operator.execute_task(task)

    assert first.status == "bounded"
    assert second.status == "bounded"
    assert (workspace / "ledger.jsonl").read_text(encoding="utf-8").count("alpha") == 1


def test_operation_planner_derives_readme_append(tmp_path: Path) -> None:
    # Math: a bounded recognized proposal can be mapped to an explicit
    # append_once operation, then verified through the patch application path.
    workspace = tmp_path / "workspace"
    readme = workspace / "C_AGI" / "README.md"
    readme.parent.mkdir(parents=True)
    readme.write_text("# C_AGI\n", encoding="utf-8")
    operator = AutonomousOperator(workspace, state_root=workspace / "state")
    task = TaskNode(
        objective="Implement scoped patch proposal planner",
        task_family="patch_job",
        evidence_target="bounded",
        payload={
            "proposal": {
                "proposal_id": "planner",
                "objective": "Design next C_AGI module for tool-backed code synthesis with proof receipts",
                "files": ["C_AGI/README.md"],
                "acceptance_tests": [
                    [
                        sys.executable,
                        "-c",
                        "from pathlib import Path; assert 'Operation Planning' in Path('C_AGI/README.md').read_text(encoding='utf-8')",
                    ]
                ],
            },
            "proof": {"status": "bounded"},
        },
    )

    action, _ = operator.execute_task(task)

    assert action.status == "bounded"
    assert OPERATION_PLANNING_SECTION in readme.read_text(encoding="utf-8")
    assert action.output["plan"]["planner"]["status"] == "bounded"


def test_operation_planner_derives_capability_manifest_append(tmp_path: Path) -> None:
    # Math: a bounded machine-module proposal should become an explicit
    # append_or_create_once operation against the capability manifest ledger.
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    operator = AutonomousOperator(workspace, state_root=workspace / "state")
    task = TaskNode(
        objective="Implement scoped patch proposal machine capability",
        task_family="patch_job",
        evidence_target="bounded",
        payload={
            "proposal": {
                "proposal_id": "opcap",
                "objective": "Extend operation planner to synthesize explicit patch operations",
                "files": ["C_AGI/c_agi/operation_planner.py"],
                "payload": {"task_payload": {"module": "operation_planner"}},
                "acceptance_tests": [
                    [
                        sys.executable,
                        "-c",
                        (
                            "from pathlib import Path; "
                            f"text = Path({CAPABILITY_MANIFEST_PATH!r}).read_text(encoding='utf-8'); "
                            "assert 'operation_planner' in text and 'proposal_to_operation_vector' in text"
                        ),
                    ]
                ],
            },
            "proof": {"status": "bounded"},
        },
    )

    action, _ = operator.execute_task(task)

    manifest = workspace / CAPABILITY_MANIFEST_PATH
    assert action.status == "bounded"
    assert manifest.exists()
    assert action.output["plan"]["operations"][0]["mode"] == "append_or_create_once"
    assert action.output["plan"]["planner"]["status"] == "bounded"


def test_historical_proposal_payload_routes_to_patch_job(tmp_path: Path) -> None:
    # Math: dispatch should use semantic patch coordinates, not only the old
    # task_family label, for replaying historical proposal follow-ups.
    workspace = tmp_path / "workspace"
    readme = workspace / "C_AGI" / "README.md"
    readme.parent.mkdir(parents=True)
    readme.write_text("# C_AGI\n", encoding="utf-8")
    operator = AutonomousOperator(workspace, state_root=workspace / "state")
    task = TaskNode(
        objective="Apply or refine scoped patch proposal old",
        task_family="self_refine",
        payload={
            "proposal": {
                "proposal_id": "old",
                "objective": "Design next C_AGI module for tool-backed code synthesis with proof receipts",
                "files": ["C_AGI/README.md"],
                "acceptance_tests": [[sys.executable, "-c", "print('ok')"]],
            },
            "proof": {"status": "bounded"},
        },
    )

    action, _ = operator.execute_task(task)

    assert action.kind == "patch_job"
    assert action.status == "bounded"


def test_idle_seed_frontier_creates_next_tasks() -> None:
    # Math: with no pending tasks, idle seeding should map evidence counts into
    # a non-empty deterministic frontier.
    tasks = (TaskNode("done", status="bounded"),)
    seeded = seed_idle_frontier(
        tasks,
        observations=(),
        actions=({"kind": "patch_job", "status": "bounded"},),
        cycles=({"cycle_id": "c0"},),
    )

    assert len(seeded) == 3
    assert {task.task_family for task in seeded} == {"workspace_map", "context_compression", "self_model"}
    assert all("dashboard" not in task.objective.lower() for task in seeded)
    assert all("frontier report" not in task.objective.lower() for task in seeded)


def test_idle_seed_uses_present_attention_when_memory_exists() -> None:
    # Math: once observations exist, idle seeding should route through memory
    # attention rather than defaulting to another workspace observation scan.
    signature = shape_signature("shape creates pattern")
    seeded = seed_idle_frontier(
        (TaskNode("done", status="bounded"),),
        observations=(
            ObservationRecord(
                source="note.md",
                kind="file",
                signature=signature,
                metrics=signature_metrics(signature),
            ).summary(),
        ),
        actions=({"kind": "self_model", "status": "bounded"},),
        cycles=({"cycle_id": "c0"},),
    )

    assert len(seeded) == 1
    assert seeded[0].task_family == "present_attention_index"


def test_self_model_task_writes_machine_artifact(tmp_path: Path) -> None:
    # Math: a self_model task should map current ledgers into one bounded
    # machine-readable artifact under state/self_model.
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    operator = AutonomousOperator(workspace, state_root=workspace / "state")
    prior = TaskNode("heuristic route", status="heuristic", task_family="self_refine")
    task = TaskNode(
        objective="Build machine-consumable self-model of C_AGI capability state",
        task_family="self_model",
        evidence_target="bounded",
    )
    operator.ledger.append_task(prior)
    operator.ledger.append_task(task)

    action, _ = operator.execute_task(task)

    assert action.kind == "self_model"
    assert action.status == "bounded"
    assert Path(action.output["path"]).exists()
    assert action.output["artifact"]["metrics"]["gap_count"] >= 1


def test_self_model_manifest_suppresses_obsolete_operation_gap(tmp_path: Path) -> None:
    # Math: once the capability manifest contains operation_planner support,
    # older zero-operation receipts should not keep regenerating the same gap.
    state = tmp_path / "state"
    state.mkdir()
    (state / "capability_manifest.jsonl").write_text('{"module":"operation_planner"}\n', encoding="utf-8")
    action = ActionRecord(
        task_id="t0",
        kind="patch_job",
        status="heuristic",
        command="patch",
        metrics={"operation_count": 0},
    )

    artifact = SelfModelEngine(state).build(tasks=(), observations=(), actions=(action.summary(),), cycles=())

    gap_kinds = {str(gap.get("gap", "")) for gap in artifact.gaps}
    assert "operation_planner_underspecified" not in gap_kinds
    assert artifact.evidence_vector["capability_manifest_modules"] == ["operation_planner"]


def test_legacy_dashboard_task_routes_to_self_model(tmp_path: Path) -> None:
    # Math: legacy dashboard/report coordinates now project to self_model so
    # historical pending tasks are retired as internal state, not UI work.
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    operator = AutonomousOperator(workspace, state_root=workspace / "state")
    task = TaskNode(
        objective="Design next C_AGI module for autonomous evidence dashboard and frontier report",
        task_family="code_synthesis",
        payload={"needs": ["evidence dashboard", "frontier report", "operator continuity"]},
    )

    action, _ = operator.execute_task(task)

    assert action.kind == "self_model"
    assert action.output["routed_from"] == "code_synthesis"


def test_gap_task_planner_promotes_specific_weak_capabilities(tmp_path: Path) -> None:
    # Math: self-refine should map weak action kinds to specific capability
    # promotion tasks, not regenerate the generic proof-receipt frontier.
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    operator = AutonomousOperator(workspace, state_root=workspace / "state")
    operator.ledger.append_action(
        ActionRecord(task_id="t0", kind="context_compression", status="heuristic", command="compress")
    )
    operator.ledger.append_action(
        ActionRecord(
            task_id="t1",
            kind="patch_job",
            status="heuristic",
            command="patch",
            metrics={"operation_count": 0},
        )
    )
    operator.ledger.append_action(
        ActionRecord(task_id="t2", kind="gap_task_planner", status="heuristic", command="plan_gap_tasks")
    )
    task = TaskNode(
        objective="Promote repeated heuristic operator routes into bounded proofs",
        task_family="gap_task_planner",
        payload={"source": "self_model", "gap": "evidence_promotion_pressure"},
    )

    action, followups = operator.execute_task(task)

    modules = {str(item.payload.get("module", "")) for item in followups}
    assert action.kind == "gap_task_planner"
    assert {"context_compression_verifier", "operation_planner", "gap_task_planner"} <= modules
    assert "code_synthesis" not in modules


def test_gap_task_planner_manifest_suppresses_resolved_promotions(tmp_path: Path) -> None:
    # Math: capability manifest modules subtract already-promoted weak routes
    # from the self-refine residual so historical receipts do not echo forever.
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    state = workspace / "state"
    state.mkdir()
    (state / "capability_manifest.jsonl").write_text(
        "\n".join(
            [
                '{"module":"context_compression_verifier"}',
                '{"module":"operation_planner"}',
                '{"module":"gap_task_planner"}',
                '{"module":"weak_action_promoter"}',
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    operator = AutonomousOperator(workspace, state_root=state)
    operator.ledger.append_action(
        ActionRecord(task_id="t0", kind="context_compression", status="heuristic", command="compress")
    )
    operator.ledger.append_action(
        ActionRecord(
            task_id="t1",
            kind="patch_job",
            status="heuristic",
            command="patch",
            metrics={"operation_count": 0},
        )
    )
    operator.ledger.append_action(
        ActionRecord(task_id="t2", kind="gap_task_planner", status="heuristic", command="plan_gap_tasks")
    )
    operator.ledger.append_action(
        ActionRecord(task_id="t3", kind="note", status="heuristic", command="record_unimplemented_task_family")
    )
    task = TaskNode("Promote repeated heuristic operator routes into bounded proofs", task_family="gap_task_planner")

    action, followups = operator.execute_task(task)

    assert action.output["generated_task_count"] == 0
    assert followups == ()


def test_empty_cycle_seeds_frontier(tmp_path: Path) -> None:
    # Math: a run cycle with an empty scheduler frontier should append seed
    # tasks and record a cycle transition with no actions.
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    operator = AutonomousOperator(workspace, state_root=workspace / "state")

    cycle = operator.run_cycle(max_actions=4)
    status = operator.status()

    assert cycle.metrics["idle_seeded"] is True
    assert cycle.metrics["new_task_count"] == 3
    assert status["pending_count"] == 3
