from __future__ import annotations

from pathlib import Path
import sys

from c_agi.gap_planner import tasks_from_self_model_gaps
from c_agi.operator import AutonomousOperator
from c_agi.self_model import SelfModelEngine
from c_agi.shape import shape_signature, signature_metrics
from c_agi.shape_reducer import SHAPE_LAW_MANIFEST, ShapePressureReducer
from c_agi.types import ObservationRecord, TaskNode


def _observation(source: str, text: str) -> ObservationRecord:
    # Math: test observations use the same signature -> metrics projection as
    # workspace mapping so reducer behavior matches live operator evidence.
    signature = shape_signature(text)
    return ObservationRecord(
        source=source,
        kind="file",
        signature=signature,
        metrics=signature_metrics(signature),
        preview=text[:120],
    )


def _observation_rows() -> tuple[dict, ...]:
    # Math: repeated high-structure rows create reducible pressure because
    # byte_total is large and structure = 1 - compression_ratio is high.
    alpha = "alpha beta gamma " * 600
    delta = "delta epsilon zeta " * 240
    records = [
        _observation("alpha_a.md", alpha),
        _observation("alpha_b.md", alpha),
        _observation("alpha_c.md", alpha),
        _observation("delta_a.md", delta),
        _observation("delta_b.md", delta),
    ]
    return tuple(record.summary() for record in records)


def test_shape_pressure_reducer_lowers_residual_pressure(tmp_path: Path) -> None:
    # Math: an MDL-style law set should reduce pressure when repeated clusters
    # have more reducible mass than their canonical model cost.
    reducer = ShapePressureReducer(tmp_path / "state")
    observations = _observation_rows()

    artifact, artifact_path, manifest_path = reducer.build_and_write(observations)

    assert artifact.laws
    assert artifact.total_estimated_gain > 0.0
    assert artifact.residual_pressure_estimate < artifact.pressure_before
    assert 0.0 <= artifact.coverage_ratio <= 1.0
    assert artifact_path.exists()
    assert manifest_path.name == SHAPE_LAW_MANIFEST
    assert str(artifact.artifact_id) in manifest_path.read_text(encoding="utf-8")


def test_gap_planner_routes_shape_pressure_to_reducer() -> None:
    # Math: shape-pressure gaps should create reducer tasks, not another plain
    # context-compression cycle.
    parent = TaskNode("self model", task_family="self_model")
    tasks = tasks_from_self_model_gaps(
        parent,
        ({"gap": "shape_pressure_high", "pressure": 500_000.0, "priority": 1.04},),
    )

    assert len(tasks) == 1
    assert tasks[0].task_family == "shape_pressure_reduction"
    assert tasks[0].evidence_target == "bounded"


def test_self_model_uses_shape_law_manifest_as_pressure_coverage(tmp_path: Path) -> None:
    # Math: once shape laws cover the current observation count, self-model gaps
    # use residual pressure instead of raw pressure.
    state = tmp_path / "state"
    observations = _observation_rows()
    ShapePressureReducer(state).build_and_write(observations)

    artifact = SelfModelEngine(state).build(tasks=(), observations=observations, actions=(), cycles=())

    gap_kinds = {str(gap.get("gap", "")) for gap in artifact.gaps}
    assert "shape_pressure_high" not in gap_kinds
    assert artifact.evidence_vector["shape_law_manifest_count"] == 1
    assert artifact.evidence_vector["shape_law_covered_observation_count"] == len(observations)


def test_operator_executes_shape_pressure_reduction(tmp_path: Path) -> None:
    # Math: operator execution should map raw observations into a bounded law
    # artifact and queue a self-model rebuild over the new residual.
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    operator = AutonomousOperator(workspace, state_root=workspace / "state")
    for observation in _observation_rows():
        operator.ledger.observations.append(observation)
    task = TaskNode(
        objective="Reduce high-pressure observed shapes into reusable internal laws",
        task_family="shape_pressure_reduction",
        evidence_target="bounded",
    )

    action, followups = operator.execute_task(task)

    assert action.kind == "shape_pressure_reduction"
    assert action.status == "bounded"
    assert action.metrics["pressure_after"] < action.metrics["pressure_before"]
    assert Path(action.output["path"]).exists()
    assert followups and followups[0].task_family == "self_model"


def test_code_synthesis_targets_shape_pressure_reducer_scope(tmp_path: Path) -> None:
    # Math: module-specific code synthesis should select the reducer support
    # files so future patches stay on the machine-pressure route.
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    operator = AutonomousOperator(workspace, state_root=workspace / "state")
    task = TaskNode(
        objective="Build bounded route for shape-pressure reduction",
        task_family="code_synthesis",
        payload={
            "module": "shape_pressure_reducer",
            "acceptance_tests": [[sys.executable, "-c", "print('ok')"]],
        },
    )

    action, _ = operator.execute_task(task)

    files = set(action.output["proposal"]["files"])
    assert "C_AGI/c_agi/shape_reducer.py" in files
    assert "C_AGI/c_agi/self_model.py" in files
    assert "C_AGI/c_agi/gap_planner.py" in files
