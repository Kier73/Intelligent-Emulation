from pathlib import Path

from vl_blm import CoordinateResolutionEngine
from vl_geometry import (
    CHIRAL_LEFT,
    CHIRAL_RIGHT,
    Feistel4,
    Quaternion,
    QuaternionSemanticSphere,
    TemporalDaemon,
    byte_parity_flip,
    rotor,
)
from vl_map import JSONLGroundValidator, LateralTransferIndex, LivingMap
from vl_map import verify_ground_record
from vl_model_stage import ModelStageNavigator, ModelStageSpec
from vl_model_stage import combined_artifact_digest, digest_file
from vl_stage_grounder import ground_and_navigate
from vl_observer import ObserverClient, ObserverState


def test_quaternion_multiplication_is_chiral() -> None:
    q = Quaternion(0.5, 0.5, 0.5, 0.5).normalized()
    r = Quaternion(0.25, -0.75, 0.5, 0.35).normalized()
    left = q * r
    right = r * q
    assert left.as_tuple() != right.as_tuple()


def test_antipodal_tension_shares_axis() -> None:
    sphere = QuaternionSemanticSphere()
    query = Quaternion.from_seed(b"query")
    pole = Quaternion.from_seed(b"pole")
    want = sphere.antipodal_tension(query, pole)
    worry = sphere.antipodal_tension(query, pole.antipodal())
    assert abs(want - worry) < 1.0e-12


def test_temporal_daemon_jumps_match_rotor_composition() -> None:
    daemon = TemporalDaemon.from_seed(b"daemon", theta=0.25)
    jumped = daemon.state_at(4.0)
    repeated_rotor = rotor(daemon.axis, 4.0 * daemon.theta)
    expected = (repeated_rotor * daemon.q0).normalized()
    assert jumped.geodesic_distance(expected) < 1.0e-12
    assert daemon.orbit_key[1] == -1.0


def test_feistel_roundtrip_and_orientation() -> None:
    feistel = Feistel4.from_seed(b"test-seed")
    payload = b"byte language model state"
    packet = feistel.encode_bytes(payload)
    assert feistel.decode_bytes(packet) == payload
    assert abs(feistel.orientation_for_bytes(payload).norm - 1.0) < 1.0e-12


def test_lateral_transfer_enantiomorphic_retrieval() -> None:
    index = LateralTransferIndex(c1_tol=1.0e-6, c2_tol=1.0e-9)
    orbit_key = (1.25, -1.0)
    result = b"\x00\x0f\xf0"
    index.register("task_a", orbit_key, CHIRAL_LEFT, result)
    match = index.lookup(orbit_key, CHIRAL_RIGHT)
    assert match is not None
    assert match.mode == "enantiomorphic"
    assert match.result == byte_parity_flip(result)


def test_living_map_validator_and_engine(tmp_path: Path) -> None:
    root = tmp_path / "vl"
    living_map = LivingMap(root / "data" / "living_map.jsonl")
    feistel = Feistel4.from_seed(b"validator")
    jsonl = root / "grounds.jsonl"
    jsonl.parent.mkdir(parents=True, exist_ok=True)
    jsonl.write_text('{"text":"ground one"}\n{"hex":"564c"}\n', encoding="utf-8")
    report = JSONLGroundValidator(living_map, feistel).ingest(jsonl)
    assert report["accepted"] == 2
    assert len(living_map.records) == 2
    engine = CoordinateResolutionEngine(living_map, feistel)
    record = engine.ingest(b"ground one", timestamp=1.0)
    resolved = engine.resolve(b"ground one", timestamp=1.0)
    assert resolved.nearest_ground is not None
    assert resolved.decoded_ground_bytes in {b"ground one", b"VL"}
    assert record.payload_digest in engine.dense_memory.traces
    assert record.evidence["feistel_roundtrip_ok"] is True
    receipt = verify_ground_record(record, feistel=feistel)
    assert receipt["evidence_hash_ok"] is True
    assert receipt["feistel_ok"] is True
    assert receipt["replay_ok"] is True


def test_observer_branch_and_undo(tmp_path: Path) -> None:
    engine = CoordinateResolutionEngine.create_default(tmp_path)
    observer = ObserverClient(engine, ObserverState("initial"))
    observer.register_current()
    edited = ObserverState("edited", history=["initial"]).to_bytes()
    branch = observer.branch(2.0, edited)
    assert branch["branch_id"].startswith("branch_")
    undone = observer.undo()
    assert undone is not None
    assert undone["branch_id"].startswith("branch_")


def test_model_stage_navigation(tmp_path: Path) -> None:
    engine = CoordinateResolutionEngine.create_default(tmp_path)
    navigator = ModelStageNavigator(engine)
    bgpt = ModelStageSpec(
        name="bgpt",
        stage_label="ground",
        architecture_digest="arch-bgpt",
        weights_digest="weights-bgpt",
        hardware_profile={"emulation": "byte-ring"},
        capability_vector={"coherence": 0.2, "scale": 0.1},
    )
    target = ModelStageSpec(
        name="bgpt",
        stage_label="better-v1",
        architecture_digest="arch-bgpt-plus",
        weights_digest="synthetic-target-receipt",
        hardware_profile={"emulation": "byte-ring", "procedural": True},
        capability_vector={"coherence": 0.7, "scale": 0.8},
    )
    record = navigator.ground_stage(bgpt)
    path = navigator.navigate(bgpt, target, timestamp=5.5, samples=5)
    assert record.metadata["kind"] == "model_stage"
    assert path.source_ground_id == record.ground_id
    assert path.distance > 0.0
    assert len(path.samples) == 5
    assert abs(path.capability_delta["coherence"] - 0.5) < 1.0e-12


def test_artifact_digest_stage_grounder(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    root = workspace / "VL_Continuity"
    (workspace / "Intelligent Emulator").mkdir(parents=True)
    (workspace / "Address 168108").mkdir(parents=True)
    (workspace / "A_Infra").mkdir(parents=True)
    (workspace / "General Tests").mkdir(parents=True)
    (workspace / "Industry Forms and Approaches" / "bgpt").mkdir(parents=True)
    (root / "data").mkdir(parents=True)
    (root / "BLM_D.py").write_text("byte daemon\n", encoding="utf-8")
    (root / "map 05-07.md").write_text("map\n", encoding="utf-8")
    (workspace / "Intelligent Emulator" / "vl_simchip_bgpt.py").write_text("bgpt\n", encoding="utf-8")
    (workspace / "Intelligent Emulator" / "weights-cpu.pth").write_bytes(b"weights")
    (workspace / "Address 168108" / "substrate_10t.py").write_text("substrate\n", encoding="utf-8")
    (workspace / "A_Infra" / "BLUEPRINT_10T_SUBSTRATE.md").write_text("blueprint\n", encoding="utf-8")
    (workspace / "General Tests" / "agent_genesis_10t.py").write_text("agent\n", encoding="utf-8")
    (workspace / "Industry Forms and Approaches" / "bgpt" / "README.md").write_text("readme\n", encoding="utf-8")
    (workspace / "Industry Forms and Approaches" / "bgpt" / "config.py").write_text("config\n", encoding="utf-8")
    artifact = digest_file(workspace / "Intelligent Emulator" / "vl_simchip_bgpt.py", "source")
    assert artifact.size_bytes > 0
    assert len(artifact.sha256) == 64
    assert len(combined_artifact_digest([artifact])) == 64
    report = ground_and_navigate(workspace=workspace, root=root, include_weights=True, timestamp=3.0)
    assert report["source_ground_id"].startswith("ground_")
    assert report["target_ground_id"].startswith("ground_")
    assert report["navigation"]["distance"] > 0.0
    assert (root / "data" / "model_stage_navigation.json").exists()
