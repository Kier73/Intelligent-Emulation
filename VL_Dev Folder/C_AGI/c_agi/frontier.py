"""Frontier deduplication and promotion rules."""

from __future__ import annotations

import re
from typing import Any, Mapping, Sequence

from .types import ActionRecord, EvidenceStatus, TaskNode, jsonable, stable_id


VOLATILE_KEYS = {
    "action_count",
    "created_at",
    "last_action_id",
    "observation_count",
    "pressure",
    "pressure_after",
    "pressure_before",
    "weak_action",
}


def normalize_objective(text: str) -> str:
    # Math: normalization maps equivalent task prose onto one lexical carrier
    # by lowercasing and collapsing whitespace.
    return re.sub(r"\s+", " ", text.strip().lower())


def stable_payload(value: Any) -> Any:
    # Math: payload normalization removes volatile evidence coordinates while
    # preserving semantic task coordinates such as module, proposal, and proof.
    data = jsonable(value)
    if isinstance(data, Mapping):
        result: dict[str, Any] = {}
        for key, val in sorted(data.items(), key=lambda item: str(item[0])):
            text_key = str(key)
            if text_key in VOLATILE_KEYS:
                continue
            if text_key == "artifact_refs":
                continue
            if text_key == "proposal" and isinstance(val, Mapping):
                result[text_key] = {
                    "proposal_id": val.get("proposal_id"),
                    "objective": normalize_objective(str(val.get("objective", ""))),
                    "files": val.get("files", ()),
                }
                continue
            if text_key == "proof" and isinstance(val, Mapping):
                result[text_key] = {
                    "proposal_id": val.get("proposal_id"),
                    "status": val.get("status"),
                    "metrics": val.get("metrics", {}),
                }
                continue
            result[text_key] = stable_payload(val)
        return result
    if isinstance(data, list):
        return [stable_payload(item) for item in data]
    return data


def task_fingerprint(task: TaskNode) -> str:
    # Math: a task fingerprint is the semantic quotient of task identity:
    # objective, family, target tier, and stable payload without parent/time.
    task_family = task.task_family
    objective = normalize_objective(task.objective)
    evidence_target = task.evidence_target
    if task.payload.get("module") == "code_synthesis":
        task_family = "code_synthesis"
    payload = stable_payload(task.payload)
    if task.payload.get("module") == "code_synthesis":
        payload = {"module": "code_synthesis", "needs": task.payload.get("needs", ())}
    if "proposal" in task.payload and isinstance(task.payload.get("proposal"), Mapping):
        proposal = task.payload["proposal"]
        proof = task.payload.get("proof", {})
        if isinstance(proof, Mapping) and proof.get("status") == "bounded":
            task_family = "patch_job"
            evidence_target = "bounded"
        objective = normalize_objective(str(proposal.get("objective", task.objective)))
        payload = {
            "kind": "proposal_followup",
            "files": proposal.get("files", ()),
            "proof_status": proof.get("status") if isinstance(proof, Mapping) else None,
        }
    return stable_id(
        "taskfp",
        {
            "objective": objective,
            "task_family": task_family,
            "evidence_target": evidence_target,
            "payload": payload,
        },
    )


def dedupe_tasks(tasks: Sequence[TaskNode]) -> tuple[TaskNode, ...]:
    # Math: right-biased dedupe keeps the highest-priority/latest task per
    # semantic fingerprint, reducing frontier echo while retaining history.
    chosen: dict[str, TaskNode] = {}
    for task in tasks:
        key = task_fingerprint(task)
        prior = chosen.get(key)
        if prior is None or (float(task.priority), task.created_at) >= (float(prior.priority), prior.created_at):
            chosen[key] = task
    return tuple(chosen.values())


def active_fingerprints(tasks: Sequence[TaskNode]) -> set[str]:
    # Math: active fingerprints are the semantic coordinates already present in
    # pending or weak-evidence frontier state.
    return {task_fingerprint(task) for task in tasks if task.status in {"pending", "heuristic", "failed"}}


def filter_new_tasks(new_tasks: Sequence[TaskNode], existing_tasks: Sequence[TaskNode]) -> tuple[TaskNode, ...]:
    # Math: filter computes N \\ A over semantic fingerprints, then also removes
    # duplicates inside N by the same quotient map.
    seen = active_fingerprints(existing_tasks)
    kept: list[TaskNode] = []
    for task in new_tasks:
        key = task_fingerprint(task)
        if key in seen:
            continue
        seen.add(key)
        kept.append(task)
    return tuple(kept)


def promotion_task_from_code_synthesis(action: ActionRecord) -> TaskNode | None:
    # Math: a bounded proposal proof promotes from candidate P to actionable
    # patch job J(P); weaker proofs cannot cross this promotion boundary.
    if action.kind != "code_synthesis" or action.status != "bounded":
        return None
    proposal = action.output.get("proposal")
    proof = action.output.get("proof")
    artifact_refs = action.output.get("artifact_refs", {})
    if not isinstance(proposal, Mapping) or not isinstance(proof, Mapping):
        return None
    proposal_id = str(proposal.get("proposal_id", "proposal"))
    return TaskNode(
        objective=f"Implement scoped patch proposal {proposal_id}",
        task_family="patch_job",
        priority=1.05,
        evidence_target="bounded",
        parent_ids=(str(action.task_id),),
        payload={
            "proposal": proposal,
            "proof": proof,
            "artifact_refs": artifact_refs,
            "promotion_rule": "bounded_code_synthesis_to_patch_job",
        },
    )
