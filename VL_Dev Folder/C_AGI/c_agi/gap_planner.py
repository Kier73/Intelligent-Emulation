"""Machine gap-to-task planning for C_AGI."""

from pathlib import Path
from typing import Any, Mapping, Sequence

from .types import TaskNode


def tasks_from_self_model_gaps(
    parent: TaskNode,
    gaps: Sequence[Mapping[str, Any]],
) -> tuple[TaskNode, ...]:
    # Math: each self-model residual g maps to zero or one stable task vector;
    # the union over gaps is the next machine frontier basis.
    tasks: list[TaskNode] = []
    for gap in gaps:
        gap_kind = str(gap.get("gap", ""))
        if gap_kind == "evidence_promotion_pressure":
            tasks.append(
                TaskNode(
                    objective="Promote repeated heuristic operator routes into bounded proofs",
                    task_family="gap_task_planner",
                    priority=float(gap.get("priority", 1.0)),
                    evidence_target="bounded",
                    parent_ids=(str(parent.task_id),),
                    payload={
                        "source": "self_model",
                        "gap": gap_kind,
                        "machine_instruction": gap.get("machine_instruction", ""),
                    },
                )
            )
        elif gap_kind == "operation_planner_underspecified":
            tasks.append(
                TaskNode(
                    objective="Build operation-planner route from self-model gaps to explicit patch operations",
                    task_family="code_synthesis",
                    priority=float(gap.get("priority", 1.0)),
                    evidence_target="heuristic",
                    parent_ids=(str(parent.task_id),),
                    payload={
                        "module": "operation_planner",
                        "source": "self_model",
                        "gap": gap_kind,
                        "needs": ["patch operation synthesis", "preimage constraints", "acceptance proofs"],
                    },
                )
            )
        elif gap_kind == "shape_pressure_high":
            tasks.append(
                TaskNode(
                    objective="Reduce high-pressure observed shapes into reusable internal laws",
                    task_family="shape_pressure_reduction",
                    priority=float(gap.get("priority", 1.0)),
                    evidence_target="bounded",
                    parent_ids=(str(parent.task_id),),
                    payload={"source": "self_model", "gap": gap_kind, "pressure": gap.get("pressure", 0.0)},
                )
            )
        elif gap_kind == "metadata_channel_unseeded":
            tasks.append(
                TaskNode(
                    objective="Persist compressed operator dataset into metadata/header VL seeds",
                    task_family="metadata_channel_persistence",
                    priority=float(gap.get("priority", 1.0)),
                    evidence_target="bounded",
                    parent_ids=(str(parent.task_id),),
                    payload={
                        "source": "self_model",
                        "gap": gap_kind,
                        "machine_instruction": gap.get("machine_instruction", ""),
                    },
                )
            )
    return tuple(tasks)


def weak_action_kinds(weak_actions: Sequence[Mapping[str, Any]]) -> set[str]:
    # Math: weak action kinds are the categorical support of weak evidence,
    # i.e. K = {kind(a) | status(a) is weak}.
    return {str(action.get("kind", "")) for action in weak_actions}


def zero_operation_patch_count(weak_actions: Sequence[Mapping[str, Any]]) -> int:
    # Math: zero-operation patch pressure counts patch receipts where the edit
    # vector length is exactly zero, signaling planner underspecification.
    return sum(
        1
        for action in weak_actions
        if str(action.get("kind", "")) == "patch_job"
        and int(action.get("metrics", {}).get("operation_count", -1)) == 0
    )


def tasks_from_weak_actions(
    parent: TaskNode,
    weak_actions: Sequence[Mapping[str, Any]],
    capability_manifest: Sequence[Mapping[str, Any]] = (),
) -> tuple[TaskNode, ...]:
    # Math: weak-action promotion maps grouped weak evidence to capability
    # repair tasks; manifest modules subtract already-promoted capabilities.
    kinds = weak_action_kinds(weak_actions)
    manifest_modules = {str(row.get("module", "")) for row in capability_manifest}
    tasks: list[TaskNode] = []
    if "context_compression" in kinds and "context_compression_verifier" not in manifest_modules:
        tasks.append(
            TaskNode(
                objective="Build bounded verifier for context-compression artifacts",
                task_family="code_synthesis",
                priority=1.1,
                evidence_target="bounded",
                parent_ids=(str(parent.task_id),),
                payload={
                    "module": "context_compression_verifier",
                    "files": [
                        "C_AGI/c_agi/compression.py",
                        "C_AGI/c_agi/shape.py",
                        "C_AGI/c_agi/operator.py",
                        "C_AGI/tests/test_operator.py",
                    ],
                    "needs": ["deterministic summary invariants", "compression pressure bounds", "artifact validation"],
                },
            )
        )
    if zero_operation_patch_count(weak_actions) > 0 and "operation_planner" not in manifest_modules:
        tasks.append(
            TaskNode(
                objective="Extend operation planner to synthesize explicit patch operations",
                task_family="code_synthesis",
                priority=1.12,
                evidence_target="bounded",
                parent_ids=(str(parent.task_id),),
                payload={
                    "module": "operation_planner",
                    "files": [
                        "C_AGI/c_agi/operation_planner.py",
                        "C_AGI/c_agi/patch_application.py",
                        "C_AGI/tests/test_operator.py",
                    ],
                    "needs": ["operation synthesis", "preimage constraints", "acceptance proof routing"],
                },
            )
        )
    if "gap_task_planner" in kinds and "gap_task_planner" not in manifest_modules:
        tasks.append(
            TaskNode(
                objective="Replace self-refine echo with self-model gap planner",
                task_family="code_synthesis",
                priority=1.09,
                evidence_target="bounded",
                parent_ids=(str(parent.task_id),),
                payload={
                    "module": "gap_task_planner",
                    "files": [
                        "C_AGI/c_agi/operator.py",
                        "C_AGI/c_agi/self_model.py",
                        "C_AGI/c_agi/frontier.py",
                        "C_AGI/tests/test_operator.py",
                    ],
                    "needs": ["self-model gaps", "specific task synthesis", "semantic dedupe"],
                },
            )
        )
    recognized_kinds = {"context_compression", "patch_job", "gap_task_planner"}
    unknown_weak = [action for action in weak_actions if str(action.get("kind", "")) not in recognized_kinds]
    if not tasks and unknown_weak and "weak_action_promoter" not in manifest_modules:
        recent = unknown_weak[-1]
        tasks.append(
            TaskNode(
                objective=f"Build bounded route for weak operator action {recent.get('kind', 'unknown')}",
                task_family="code_synthesis",
                priority=1.0,
                evidence_target="bounded",
                parent_ids=(str(parent.task_id),),
                payload={
                    "module": "weak_action_promoter",
                    "weak_kind": recent.get("kind", "unknown"),
                    "needs": ["bounded verifier", "failure compression", "acceptance proof"],
                },
            )
        )
    return tuple(tasks)


def tasks_from_missing_structure(
    parent: TaskNode,
    workspace: Path,
) -> tuple[TaskNode, ...]:
    # Math: missing structure is the set S = {d in expected_dirs | not exists(d)}.
    # Each missing d maps to a reconstruction task to recover system integrity.
    expected = [
        ("CHIP", "Base compilation targets for silicon, wasm, and asm bridges"),
        ("vl_CPU Full", "Virtual Layer CPU instruction-set emulation and proofs"),
        ("vl_GPU Full", "Virtual Layer GPU kernel acceleration and proofs"),
    ]
    tasks: list[TaskNode] = []
    for dir_name, purpose in expected:
        target = workspace / dir_name
        if not target.exists():
            tasks.append(
                TaskNode(
                    objective=f"Reconstruct missing architectural component: {dir_name}",
                    task_family="workspace_reconstruction",
                    priority=1.2,
                    evidence_target="bounded",
                    parent_ids=(str(parent.task_id),),
                    payload={
                        "directory": dir_name,
                        "purpose": purpose,
                        "source": "missing_structure_detection",
                    },
                )
            )
    return tuple(tasks)
