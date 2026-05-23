"""Preimage-checked patch application for C_AGI."""

from __future__ import annotations

import difflib
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

from .code_synthesis import CommandReceipt
from .operation_planner import OperationPlanner
from .tools import LocalToolset
from .types import EvidenceStatus, TaskNode, canonical_json, jsonable, stable_id, utc_now


DEFAULT_PATCH_TESTS = (
    (sys.executable, "-m", "pytest", "C_AGI/tests", "-q"),
)


@dataclass(frozen=True)
class PatchOperation:
    """One explicit text operation over one workspace file."""

    path: str
    mode: str
    old_text: str = ""
    new_text: str = ""
    text: str = ""

    def summary(self) -> dict[str, Any]:
        # Math: an operation is a finite partial function over file text. The
        # tuple (path, mode, old, new/text) is enough to replay it.
        return {
            "path": self.path,
            "mode": self.mode,
            "old_text": self.old_text,
            "new_text": self.new_text,
            "text": self.text,
        }


@dataclass(frozen=True)
class PatchPlan:
    """A bounded patch plan derived from a patch_job task."""

    source_task_id: str
    proposal_id: str
    operations: tuple[PatchOperation, ...]
    acceptance_tests: tuple[tuple[str, ...], ...] = DEFAULT_PATCH_TESTS
    planner: Mapping[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=utc_now)
    plan_id: str | None = None

    def __post_init__(self) -> None:
        # Math: plan identity hashes proposal, operations, and test commands,
        # excluding wall-clock time so identical plans reopen one coordinate.
        if self.plan_id is None:
            payload = self.summary(include_id=False)
            payload.pop("created_at", None)
            object.__setattr__(self, "plan_id", stable_id("patchplan", payload))

    def summary(self, *, include_id: bool = True) -> dict[str, Any]:
        # Math: plan summary is the finite patch vector consumed by the apply
        # function and stored as proof context.
        data = {
            "source_task_id": self.source_task_id,
            "proposal_id": self.proposal_id,
            "operations": [operation.summary() for operation in self.operations],
            "acceptance_tests": [list(command) for command in self.acceptance_tests],
            "planner": jsonable(self.planner),
            "created_at": self.created_at,
        }
        if include_id:
            data["plan_id"] = self.plan_id
        return data


@dataclass(frozen=True)
class FilePatchReceipt:
    """Result of applying one file operation."""

    path: str
    mode: str
    status: EvidenceStatus
    before_hash: str = ""
    after_hash: str = ""
    diff: str = ""
    error: str = ""

    def summary(self) -> dict[str, Any]:
        # Math: file receipt stores before/after hashes plus the bounded diff,
        # making the edit auditable without embedding full file contents.
        return {
            "path": self.path,
            "mode": self.mode,
            "status": self.status,
            "before_hash": self.before_hash,
            "after_hash": self.after_hash,
            "diff": self.diff,
            "error": self.error,
        }


@dataclass(frozen=True)
class ImplementationReceipt:
    """Full patch application plus verification receipt."""

    plan_id: str
    status: EvidenceStatus
    file_receipts: tuple[FilePatchReceipt, ...]
    command_receipts: tuple[CommandReceipt, ...]
    metrics: Mapping[str, Any]
    created_at: str = field(default_factory=utc_now)
    implementation_id: str | None = None

    def __post_init__(self) -> None:
        # Math: implementation identity is the hash of plan id, file receipts,
        # command receipts, and metrics.
        if self.implementation_id is None:
            payload = self.summary(include_id=False)
            payload.pop("created_at", None)
            object.__setattr__(self, "implementation_id", stable_id("impl", payload))

    def summary(self, *, include_id: bool = True) -> dict[str, Any]:
        # Math: this receipt is the bounded proof atom for applying plan P.
        data = {
            "plan_id": self.plan_id,
            "status": self.status,
            "file_receipts": [receipt.summary() for receipt in self.file_receipts],
            "command_receipts": [receipt.summary() for receipt in self.command_receipts],
            "metrics": jsonable(self.metrics),
            "created_at": self.created_at,
        }
        if include_id:
            data["implementation_id"] = self.implementation_id
        return data


def _commands_from_payload(value: Any) -> tuple[tuple[str, ...], ...]:
    # Math: command coercion turns JSON-like argv data into a tuple of finite
    # command vectors.
    if not value:
        return DEFAULT_PATCH_TESTS
    commands: list[tuple[str, ...]] = []
    for command in value:
        if isinstance(command, str):
            commands.append(tuple(command.split()))
        else:
            commands.append(tuple(str(part) for part in command))
    return tuple(commands) or DEFAULT_PATCH_TESTS


def _operations_from_payload(value: Any) -> tuple[PatchOperation, ...]:
    # Math: operation coercion rejects implicit edits by requiring explicit
    # operation dictionaries with path and mode coordinates.
    if not value:
        return ()
    operations: list[PatchOperation] = []
    for raw in value:
        if not isinstance(raw, Mapping):
            continue
        operations.append(
            PatchOperation(
                path=str(raw.get("path", "")),
                mode=str(raw.get("mode", "")),
                old_text=str(raw.get("old_text", "")),
                new_text=str(raw.get("new_text", "")),
                text=str(raw.get("text", "")),
            )
        )
    return tuple(operation for operation in operations if operation.path and operation.mode)


class PatchApplicationEngine:
    """Apply explicit text patches with verification receipts."""

    def __init__(self, workspace: str | Path, state_root: str | Path) -> None:
        # Math: workspace constrains file coordinates; state root stores plan,
        # diff, and implementation proof artifacts.
        self.workspace = Path(workspace).resolve()
        self.state_root = Path(state_root).resolve()
        self.root = self.state_root / "patch_application"
        self.root.mkdir(parents=True, exist_ok=True)

    def plan_from_task(self, task: TaskNode) -> PatchPlan:
        # Math: a task payload is projected into one patch plan by selecting
        # explicit operations and inherited proposal acceptance tests.
        proposal = task.payload.get("proposal", {})
        proposal_id = str(proposal.get("proposal_id", "proposal")) if isinstance(proposal, Mapping) else "proposal"
        operations = _operations_from_payload(task.payload.get("operations") or task.payload.get("patch_operations"))
        planner_summary: Mapping[str, Any] = {}
        if not operations and isinstance(proposal, Mapping):
            planned = OperationPlanner(self.workspace, self.state_root).plan(
                proposal,
                task.payload.get("proof") if isinstance(task.payload.get("proof"), Mapping) else None,
            )
            planner_path = OperationPlanner(self.workspace, self.state_root).write_artifact(planned)
            operations = _operations_from_payload(planned.operations)
            planner_summary = {**planned.summary(), "artifact": planner_path}
        tests_source = task.payload.get("acceptance_tests")
        if not tests_source and isinstance(proposal, Mapping):
            tests_source = proposal.get("acceptance_tests")
        return PatchPlan(
            source_task_id=str(task.task_id),
            proposal_id=proposal_id,
            operations=operations,
            acceptance_tests=_commands_from_payload(tests_source),
            planner=planner_summary,
        )

    def _resolve_path(self, relative_path: str) -> Path:
        # Math: safe path resolution requires resolved target T to remain inside
        # workspace W, i.e. T.relative_to(W) is defined.
        target = (self.workspace / relative_path).resolve()
        try:
            target.relative_to(self.workspace)
        except ValueError as exc:
            raise ValueError(f"patch path escapes workspace: {relative_path}") from exc
        return target

    def _diff(self, path: str, before: str, after: str) -> str:
        # Math: unified diff is a compact delta D such that reviewers can audit
        # before -> after without storing unrelated files.
        return "".join(
            difflib.unified_diff(
                before.splitlines(keepends=True),
                after.splitlines(keepends=True),
                fromfile=f"a/{path}",
                tofile=f"b/{path}",
            )
        )

    def _apply_operation(self, operation: PatchOperation) -> FilePatchReceipt:
        # Math: apply f(text) only when the operation's precondition holds,
        # making each edit a partial deterministic map.
        try:
            target = self._resolve_path(operation.path)
            if operation.mode == "create":
                if target.exists():
                    return FilePatchReceipt(operation.path, operation.mode, "failed", error="target already exists")
                target.parent.mkdir(parents=True, exist_ok=True)
                before = ""
                after = operation.text
            elif operation.mode == "append_or_create_once":
                if target.exists():
                    before = target.read_text(encoding="utf-8", errors="replace")
                    after = before if operation.text in before else before + operation.text
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    before = ""
                    after = operation.text
            else:
                if not target.exists():
                    return FilePatchReceipt(operation.path, operation.mode, "failed", error="target does not exist")
                before = target.read_text(encoding="utf-8", errors="replace")
                if operation.mode == "replace_once":
                    count = before.count(operation.old_text)
                    if count != 1:
                        return FilePatchReceipt(
                            operation.path,
                            operation.mode,
                            "failed",
                            before_hash=stable_id("text", before),
                            error=f"old_text occurrence count is {count}, expected 1",
                        )
                    after = before.replace(operation.old_text, operation.new_text, 1)
                elif operation.mode == "append_once":
                    if operation.text in before:
                        after = before
                    else:
                        after = before + operation.text
                else:
                    return FilePatchReceipt(operation.path, operation.mode, "failed", error=f"unsupported mode: {operation.mode}")
            if after != before:
                target.write_text(after, encoding="utf-8")
            return FilePatchReceipt(
                operation.path,
                operation.mode,
                "bounded",
                before_hash=stable_id("text", before),
                after_hash=stable_id("text", after),
                diff=self._diff(operation.path, before, after),
            )
        except Exception as exc:
            return FilePatchReceipt(operation.path, operation.mode, "failed", error=str(exc))

    def apply_and_verify(self, plan: PatchPlan, toolset: LocalToolset) -> ImplementationReceipt:
        # Math: aggregate status is bounded iff every operation and every
        # acceptance command succeeds; missing operations remain heuristic.
        if not plan.operations:
            return ImplementationReceipt(
                plan_id=str(plan.plan_id),
                status="heuristic",
                file_receipts=(),
                command_receipts=(),
                metrics={"operation_count": 0, "reason": "no explicit patch operations"},
            )
        file_receipts = tuple(self._apply_operation(operation) for operation in plan.operations)
        failed_files = [receipt for receipt in file_receipts if receipt.status != "bounded"]
        command_receipts: list[CommandReceipt] = []
        if not failed_files:
            env_patch = {
                "PYTHONPATH": os.pathsep.join(["C_AGI", "src", os.environ.get("PYTHONPATH", "")]).strip(os.pathsep)
            }
            for command in plan.acceptance_tests:
                result = toolset.run_command(list(command), timeout_seconds=180, env_patch=env_patch)
                output = result.output
                command_receipts.append(
                    CommandReceipt(
                        command=command,
                        ok=bool(result.ok),
                        returncode=int(output["returncode"]) if "returncode" in output else None,
                        stdout_tail=str(output.get("stdout", "")),
                        stderr_tail=str(output.get("stderr", "")),
                        error=result.error,
                    )
                )
        failed_commands = [receipt for receipt in command_receipts if not receipt.ok]
        status: EvidenceStatus = "bounded" if not failed_files and not failed_commands and command_receipts else "failed"
        return ImplementationReceipt(
            plan_id=str(plan.plan_id),
            status=status,
            file_receipts=file_receipts,
            command_receipts=tuple(command_receipts),
            metrics={
                "operation_count": len(plan.operations),
                "file_success_count": len(file_receipts) - len(failed_files),
                "file_failed_count": len(failed_files),
                "command_count": len(command_receipts),
                "command_failed_count": len(failed_commands),
            },
        )

    def write_artifacts(self, plan: PatchPlan, receipt: ImplementationReceipt) -> dict[str, str]:
        # Math: artifacts are deterministic finite projections of plan and
        # receipt; diff text is split out for quick human inspection.
        plan_path = self.root / f"{plan.plan_id}.plan.json"
        receipt_path = self.root / f"{receipt.implementation_id}.implementation.json"
        diff_path = self.root / f"{receipt.implementation_id}.diff"
        plan_path.write_text(canonical_json(plan.summary()) + "\n", encoding="utf-8")
        receipt_path.write_text(canonical_json(receipt.summary()) + "\n", encoding="utf-8")
        diff_text = "".join(file_receipt.diff for file_receipt in receipt.file_receipts if file_receipt.diff)
        diff_path.write_text(diff_text, encoding="utf-8")
        return {"plan": str(plan_path), "implementation": str(receipt_path), "diff": str(diff_path)}
