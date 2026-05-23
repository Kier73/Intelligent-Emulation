"""Code synthesis planning and proof receipts for C_AGI.

This module does not blindly edit files. It creates scoped patch proposals,
runs bounded verification commands, and writes replayable proof receipts. The
editing step remains a separate operator capability so proposal, patch, and
verification can be audited independently.
"""

from __future__ import annotations

import os
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

from .frontier import normalize_objective, stable_payload
from .tools import LocalToolset
from .types import EvidenceStatus, TaskNode, canonical_json, jsonable, stable_id, utc_now


DEFAULT_ACCEPTANCE_TESTS = (
    (sys.executable, "-m", "pytest", "C_AGI/tests", "-q"),
)


@dataclass(frozen=True)
class PatchProposal:
    """One scoped patch proposal generated from operator evidence."""

    objective: str
    source_task_id: str
    files: tuple[str, ...]
    rationale: tuple[str, ...]
    acceptance_tests: tuple[tuple[str, ...], ...] = DEFAULT_ACCEPTANCE_TESTS
    constraints: tuple[str, ...] = ()
    payload: Mapping[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=utc_now)
    proposal_id: str | None = None

    def __post_init__(self) -> None:
        # Math: proposal identity is the canonical scope/objective/test tuple,
        # so equivalent proposals reopen the same coordinate across cycles.
        if self.proposal_id is None:
            payload = {
                "objective": normalize_objective(self.objective),
                "files": list(self.files),
                "acceptance_tests": [list(command) for command in self.acceptance_tests],
                "constraints": list(self.constraints),
                "payload": stable_payload(self.payload.get("task_payload", self.payload)),
            }
            object.__setattr__(self, "proposal_id", stable_id("proposal", payload))

    def summary(self, *, include_id: bool = True) -> dict[str, Any]:
        # Math: the proposal summary is the finite vector P consumed by proof
        # receipts and future patch-application tasks.
        data = {
            "objective": self.objective,
            "source_task_id": self.source_task_id,
            "files": list(self.files),
            "rationale": list(self.rationale),
            "acceptance_tests": [list(command) for command in self.acceptance_tests],
            "constraints": list(self.constraints),
            "payload": jsonable(self.payload),
            "created_at": self.created_at,
        }
        if include_id:
            data["proposal_id"] = self.proposal_id
        return data


@dataclass(frozen=True)
class CommandReceipt:
    """One bounded verification command result."""

    command: tuple[str, ...]
    ok: bool
    returncode: int | None
    stdout_tail: str
    stderr_tail: str
    error: str = ""

    def summary(self) -> dict[str, Any]:
        # Math: command receipt stores only bounded stdout/stderr suffixes, so
        # proof size is finite while return code preserves pass/fail evidence.
        return {
            "command": list(self.command),
            "ok": bool(self.ok),
            "returncode": self.returncode,
            "stdout_tail": self.stdout_tail,
            "stderr_tail": self.stderr_tail,
            "error": self.error,
        }


@dataclass(frozen=True)
class ProofReceipt:
    """Verification receipt for a patch proposal."""

    proposal_id: str
    status: EvidenceStatus
    commands: tuple[CommandReceipt, ...]
    metrics: Mapping[str, Any]
    created_at: str = field(default_factory=utc_now)
    proof_id: str | None = None

    def __post_init__(self) -> None:
        # Math: proof identity hashes proposal id, command receipts, and
        # aggregate metrics as one replayable evidence atom.
        if self.proof_id is None:
            payload = {
                "proposal_id": self.proposal_id,
                "status": self.status,
                "commands": [command.summary() for command in self.commands],
                "metrics": self.metrics,
            }
            object.__setattr__(self, "proof_id", stable_id("proof", payload))

    def summary(self, *, include_id: bool = True) -> dict[str, Any]:
        # Math: proof summary is the finite certificate Q(P) for proposal P.
        data = {
            "proposal_id": self.proposal_id,
            "status": self.status,
            "commands": [command.summary() for command in self.commands],
            "metrics": jsonable(self.metrics),
            "created_at": self.created_at,
        }
        if include_id:
            data["proof_id"] = self.proof_id
        return data


def _tuple_commands(value: Any) -> tuple[tuple[str, ...], ...]:
    # Math: command coercion maps user/task payload data onto a finite tuple of
    # argv tuples, rejecting malformed scalar command surfaces.
    if not value:
        return DEFAULT_ACCEPTANCE_TESTS
    commands: list[tuple[str, ...]] = []
    for command in value:
        if isinstance(command, str):
            commands.append(tuple(command.split()))
        else:
            commands.append(tuple(str(part) for part in command))
    return tuple(commands) or DEFAULT_ACCEPTANCE_TESTS


def _infer_files(task: TaskNode, observations: Sequence[Mapping[str, Any]]) -> tuple[str, ...]:
    # Math: file inference is a bounded set union of payload scope hints,
    # code-synthesis defaults, and observed C_AGI source files.
    payload_files = tuple(str(path) for path in task.payload.get("files", ()) if str(path))
    if payload_files:
        return payload_files

    module = str(task.payload.get("module", "")).strip().lower()
    objective = task.objective.lower()
    if module == "code_synthesis" or "code synthesis" in objective or "code_synthesis" in objective:
        return (
            "C_AGI/c_agi/code_synthesis.py",
            "C_AGI/c_agi/operator.py",
            "C_AGI/c_agi/tools.py",
            "C_AGI/tests/test_operator.py",
            "C_AGI/README.md",
        )
    if module == "operation_planner":
        return (
            "C_AGI/c_agi/operation_planner.py",
            "C_AGI/c_agi/patch_application.py",
            "C_AGI/c_agi/operator.py",
            "C_AGI/tests/test_operator.py",
        )
    if module == "gap_task_planner":
        return (
            "C_AGI/c_agi/operator.py",
            "C_AGI/c_agi/self_model.py",
            "C_AGI/c_agi/frontier.py",
            "C_AGI/tests/test_operator.py",
        )
    if module == "context_compression_verifier":
        return (
            "C_AGI/c_agi/compression.py",
            "C_AGI/c_agi/shape.py",
            "C_AGI/c_agi/operator.py",
            "C_AGI/tests/test_operator.py",
        )
    if module == "self_model":
        return (
            "C_AGI/c_agi/self_model.py",
            "C_AGI/c_agi/operator.py",
            "C_AGI/tests/test_operator.py",
        )
    if module == "weak_action_promoter":
        return (
            "C_AGI/c_agi/gap_planner.py",
            "C_AGI/c_agi/operation_planner.py",
            "C_AGI/c_agi/operator.py",
            "C_AGI/tests/test_operator.py",
        )
    if module == "shape_pressure_reducer":
        return (
            "C_AGI/c_agi/shape_reducer.py",
            "C_AGI/c_agi/compression.py",
            "C_AGI/c_agi/self_model.py",
            "C_AGI/c_agi/gap_planner.py",
            "C_AGI/c_agi/operator.py",
            "C_AGI/tests/test_operator.py",
        )
    if module in {"metadata_channel", "metadata_channel_persistence"}:
        return (
            "C_AGI/c_agi/metadata_channel.py",
            "C_AGI/c_agi/operator.py",
            "C_AGI/c_agi/present_attention_index.py",
            "C_AGI/tests/test_operator.py",
        )
    if module in {"codonic_quine", "codonic_quine_mapping"}:
        return (
            "C_AGI/c_agi/codonic_quine.py",
            "C_AGI/c_agi/operator.py",
            "C_AGI/tests/test_operator.py",
        )
    if module in {"model_vl_compression", "pretrained_model_compression"}:
        return (
            "C_AGI/c_agi/model_vl_compression.py",
            "C_AGI/c_agi/pretrained_model_ingestion.py",
            "C_AGI/c_agi/operator.py",
            "CHIP/vl_metaprogrammer.py",
            "CHIP/vl_silicon_bridge.py",
            "CHIP/vl_wasm_bridge.py",
            "CHIP/vl_asm_bridge.py",
            "C_AGI/tests/test_operator.py",
        )
    if module in {"model_acquisition", "hf_model_acquisition"}:
        return (
            "C_AGI/c_agi/model_acquisition.py",
            "C_AGI/c_agi/pretrained_model_ingestion.py",
            "C_AGI/c_agi/model_vl_compression.py",
            "C_AGI/c_agi/operator.py",
            "C_AGI/tests/test_operator.py",
        )
    if module in {"dataset_acquisition", "hf_dataset_acquisition"}:
        return (
            "C_AGI/c_agi/dataset_acquisition.py",
            "C_AGI/c_agi/metadata_channel.py",
            "C_AGI/c_agi/codonic_quine.py",
            "C_AGI/c_agi/operator.py",
            "C_AGI/tests/test_operator.py",
        )
    if module in {"dataset_shape_compression", "dataset_shape_reducer"}:
        return (
            "C_AGI/c_agi/dataset_shape_compression.py",
            "C_AGI/c_agi/dataset_acquisition.py",
            "C_AGI/c_agi/operator.py",
            "C_AGI/c_agi/code_synthesis.py",
            "C_AGI/tests/test_operator.py",
        )
    if module in {"agent_surface", "c_agi_agent"}:
        return (
            "C_AGI/c_agi/agent_surface.py",
            "C_AGI/c_agi/operator.py",
            "C_AGI/c_agi/self_model.py",
            "C_AGI/c_agi/metadata_channel.py",
            "C_AGI/tests/test_operator.py",
        )
    if module == "pretrained_model_ingestion":
        return (
            "C_AGI/c_agi/pretrained_model_ingestion.py",
            "C_AGI/c_agi/model_vl_compression.py",
            "C_AGI/c_agi/operator.py",
            "C_AGI/tests/test_operator.py",
        )
    if "compression" in objective:
        return (
            "C_AGI/c_agi/compression.py",
            "C_AGI/c_agi/shape.py",
            "C_AGI/c_agi/operator.py",
            "C_AGI/tests/test_operator.py",
        )

    observed_sources = [
        str(observation.get("source", ""))
        for observation in observations
        if str(observation.get("source", "")).startswith("C_AGI/")
    ]
    return tuple(observed_sources[:5]) or (
        "C_AGI/c_agi/operator.py",
        "C_AGI/tests/test_operator.py",
    )


def _rationale_from_evidence(task: TaskNode, actions: Sequence[Mapping[str, Any]]) -> tuple[str, ...]:
    # Math: rationale summarizes weak evidence counts and recent failures as
    # low-dimensional coordinates for the proposed patch.
    status_counts = Counter(str(action.get("status", "unknown")) for action in actions)
    kind_counts = Counter(str(action.get("kind", "unknown")) for action in actions)
    lines = [
        f"Task objective: {task.objective}",
        f"Action status counts: {dict(sorted(status_counts.items()))}",
        f"Action kind counts: {dict(sorted(kind_counts.items()))}",
    ]
    weak = [action for action in actions if action.get("status") in {"failed", "heuristic"}]
    if weak:
        recent = weak[-1]
        lines.append(f"Recent weak evidence: {recent.get('kind')} -> {recent.get('status')}")
    return tuple(lines)


class CodeSynthesisEngine:
    """Proposal and proof receipt engine."""

    def __init__(self, workspace: str | Path, state_root: str | Path) -> None:
        # Math: workspace and state root define the coordinate product where
        # proposals refer to files and receipts are materialized.
        self.workspace = Path(workspace).resolve()
        self.state_root = Path(state_root).resolve()
        self.root = self.state_root / "code_synthesis"
        self.root.mkdir(parents=True, exist_ok=True)

    def propose(
        self,
        task: TaskNode,
        *,
        observations: Sequence[Mapping[str, Any]],
        actions: Sequence[Mapping[str, Any]],
    ) -> PatchProposal:
        # Math: proposal generation maps (task, observations, actions) to one
        # scoped patch vector P with file support, rationale, and tests.
        files = _infer_files(task, observations)
        tests = _tuple_commands(task.payload.get("acceptance_tests"))
        constraints = (
            "Keep edits scoped to the listed files unless verification discovers a direct dependency.",
            "Comment mathematics directly in any algorithmic code added or changed.",
            "Run every acceptance command and store bounded stdout/stderr receipts.",
        )
        payload = {
            "task_payload": task.payload,
            "observation_count": len(observations),
            "action_count": len(actions),
        }
        return PatchProposal(
            objective=task.objective,
            source_task_id=str(task.task_id),
            files=files,
            rationale=_rationale_from_evidence(task, actions),
            acceptance_tests=tests,
            constraints=constraints,
            payload=payload,
        )

    def verify(self, proposal: PatchProposal, toolset: LocalToolset) -> ProofReceipt:
        # Math: verification applies each command c_i to the current workspace
        # and aggregates status as bounded iff every c_i succeeds.
        receipts: list[CommandReceipt] = []
        env_patch = {
            "PYTHONPATH": os.pathsep.join(["C_AGI", "src", os.environ.get("PYTHONPATH", "")]).strip(os.pathsep)
        }
        for command in proposal.acceptance_tests:
            result = toolset.run_command(list(command), timeout_seconds=180, env_patch=env_patch)
            output = result.output
            receipts.append(
                CommandReceipt(
                    command=command,
                    ok=bool(result.ok),
                    returncode=int(output["returncode"]) if "returncode" in output else None,
                    stdout_tail=str(output.get("stdout", "")),
                    stderr_tail=str(output.get("stderr", "")),
                    error=result.error,
                )
            )
        ok_count = sum(1 for receipt in receipts if receipt.ok)
        status: EvidenceStatus = "bounded" if ok_count == len(receipts) and receipts else "failed"
        return ProofReceipt(
            proposal_id=str(proposal.proposal_id),
            status=status,
            commands=tuple(receipts),
            metrics={
                "command_count": len(receipts),
                "ok_count": ok_count,
                "failed_count": len(receipts) - ok_count,
                "file_count": len(proposal.files),
            },
        )

    def write_artifacts(self, proposal: PatchProposal, receipt: ProofReceipt) -> dict[str, str]:
        # Math: artifact paths are deterministic projections by proposal/proof
        # id, so receipts can be reopened without scanning the whole ledger.
        proposal_path = self.root / f"{proposal.proposal_id}.proposal.json"
        proof_path = self.root / f"{receipt.proof_id}.proof.json"
        proposal_path.write_text(canonical_json(proposal.summary()) + "\n", encoding="utf-8")
        proof_path.write_text(canonical_json(receipt.summary()) + "\n", encoding="utf-8")
        return {"proposal": str(proposal_path), "proof": str(proof_path)}
