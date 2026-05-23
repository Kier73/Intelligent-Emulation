"""Deterministic operation planning for bounded proposals.

When no hardcoded rule matches, falls through to the DynamicCodeSynthesizer
which reads actual file contents, performs AST analysis, and generates
concrete PatchOperations from synthesis templates.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

from .types import EvidenceStatus, canonical_json, jsonable, stable_id, utc_now


OPERATION_PLANNING_SECTION = """
## Operation Planning

Bounded proposals can be promoted into explicit patch operations. The planner
starts with conservative text operations whose preconditions are checked before
writing, then patch application records a diff and reruns acceptance tests.
""".lstrip()

CAPABILITY_MANIFEST_PATH = "C_AGI/state/capability_manifest.jsonl"

CAPABILITY_MODULES = {
    "operation_planner": "proposal_to_operation_vector",
    "gap_task_planner": "gap_residual_to_task_vector",
    "context_compression_verifier": "compression_artifact_verification",
    "weak_action_promoter": "weak_action_to_bounded_route",
    "shape_pressure_reducer": "shape_pressure_to_law_manifest",
    "dataset_shape_compression": "dataset_schema_sample_footer_to_shape_transform_basis",
    "agent_surface": "c_agi_callable_subagent_contract",
}


def _proposal_module(proposal: Mapping[str, Any]) -> str:
    # Math: module extraction projects nested proposal payloads onto one module
    # coordinate, preferring the original task payload when present.
    payload = proposal.get("payload", {})
    if isinstance(payload, Mapping):
        task_payload = payload.get("task_payload", {})
        if isinstance(task_payload, Mapping) and task_payload.get("module"):
            return str(task_payload.get("module", "")).strip()
        if payload.get("module"):
            return str(payload.get("module", "")).strip()
    return ""


def _proposal_files(proposal: Mapping[str, Any]) -> tuple[str, ...]:
    # Math: proposal files are normalized to a tuple so manifest records have a
    # stable ordered support set.
    return tuple(str(path) for path in proposal.get("files", ()) if str(path))


def _capability_manifest_text(proposal: Mapping[str, Any], module: str) -> str:
    # Math: a capability manifest row hashes module, proposal id, objective, and
    # file support into one replayable machine-readable record.
    proposal_id = str(proposal.get("proposal_id", "proposal"))
    files = _proposal_files(proposal)
    record = {
        "record_id": stable_id(
            "capability",
            {
                "module": module,
                "proposal_id": proposal_id,
                "objective": proposal.get("objective", ""),
                "files": files,
            },
        ),
        "module": module,
        "capability": CAPABILITY_MODULES[module],
        "proposal_id": proposal_id,
        "objective": proposal.get("objective", ""),
        "files": files,
        "operation_rule": "append_or_create_once",
    }
    return canonical_json(record) + "\n"


def _capability_manifest_operation(proposal: Mapping[str, Any], module: str) -> Mapping[str, Any]:
    # Math: recognized capability proposals become one idempotent ledger append
    # operation, turning bounded proof evidence into concrete machine state.
    return {
        "path": CAPABILITY_MANIFEST_PATH,
        "mode": "append_or_create_once",
        "text": _capability_manifest_text(proposal, module),
    }


@dataclass(frozen=True)
class PlannedOperationSet:
    """A planner result that can become patch operations."""

    proposal_id: str
    status: EvidenceStatus
    operations: tuple[Mapping[str, Any], ...]
    rationale: tuple[str, ...]
    created_at: str = field(default_factory=utc_now)
    planner_id: str | None = None

    def __post_init__(self) -> None:
        # Math: planner identity hashes proposal id, operations, and rationale,
        # excluding wall-clock time so the same plan reopens one coordinate.
        if self.planner_id is None:
            payload = self.summary(include_id=False)
            payload.pop("created_at", None)
            object.__setattr__(self, "planner_id", stable_id("opplan", payload))

    def summary(self, *, include_id: bool = True) -> dict[str, Any]:
        # Math: the planner summary is a finite proposal -> operations witness.
        data = {
            "proposal_id": self.proposal_id,
            "status": self.status,
            "operations": jsonable(self.operations),
            "rationale": list(self.rationale),
            "created_at": self.created_at,
        }
        if include_id:
            data["planner_id"] = self.planner_id
        return data


class OperationPlanner:
    """Convert recognized bounded proposals into explicit patch operations.

    Math: planning is a cascade of increasingly general synthesis stages:
    (1) hardcoded deterministic rules, (2) dynamic AST-based code synthesis.
    The cascade terminates at the first stage producing non-empty operations.
    """

    def __init__(self, workspace: str | Path, state_root: str | Path) -> None:
        # Math: workspace provides file-existence context; state root stores
        # planner artifacts as durable evidence.
        self.workspace = Path(workspace).resolve()
        self.state_root = Path(state_root).resolve()
        self.root = self.state_root / "operation_planning"
        self.root.mkdir(parents=True, exist_ok=True)

    def plan(self, proposal: Mapping[str, Any], proof: Mapping[str, Any] | None = None) -> PlannedOperationSet:
        # Math: planning is only bounded when the incoming proof is bounded and
        # the proposal scope matches a known deterministic rule.
        proposal_id = str(proposal.get("proposal_id", "proposal"))
        proof_status = str((proof or {}).get("status", "heuristic"))
        if proof_status != "bounded":
            return PlannedOperationSet(
                proposal_id=proposal_id,
                status="heuristic",
                operations=(),
                rationale=("proposal proof is not bounded, so no operations are promoted",),
            )
        objective = str(proposal.get("objective", "")).lower()
        files = tuple(str(path) for path in proposal.get("files", ()))
        module = _proposal_module(proposal)
        if module in CAPABILITY_MODULES:
            return PlannedOperationSet(
                proposal_id=proposal_id,
                status="bounded",
                operations=(_capability_manifest_operation(proposal, module),),
                rationale=(
                    f"recognized {module} capability proposal",
                    "capability manifest is append-only machine state",
                    "append_or_create_once makes the operation idempotent under replay",
                ),
            )
        if ("code synthesis" in objective or "code_synthesis" in objective) and "C_AGI/README.md" in files:
            return PlannedOperationSet(
                proposal_id=proposal_id,
                status="bounded",
                operations=(
                    {
                        "path": "C_AGI/README.md",
                        "mode": "append_once",
                        "text": OPERATION_PLANNING_SECTION,
                    },
                ),
                rationale=(
                    "recognized C_AGI code-synthesis scope",
                    "README documents the planner boundary before deeper automatic code mutation",
                    "append_once makes the operation idempotent under replay",
                ),
            )
        # Fallback: attempt dynamic code synthesis from file analysis
        return self._dynamic_synthesis_fallback(proposal, proof, proposal_id)

    def _dynamic_synthesis_fallback(
        self,
        proposal: Mapping[str, Any],
        proof: Mapping[str, Any] | None,
        proposal_id: str,
    ) -> PlannedOperationSet:
        """Fallback synthesis via AST-based dynamic code generation.

        Math: when no hardcoded rule matches, the dynamic synthesizer
        reads the actual workspace files, analyzes their AST structure,
        and generates concrete PatchOperations from synthesis templates.
        The result is bounded only when the synthesizer produces non-empty
        operations and the incoming proof is bounded.
        """
        try:
            from .dynamic_synthesis import DynamicCodeSynthesizer
            synthesizer = DynamicCodeSynthesizer(self.workspace, self.state_root)
            result = synthesizer.synthesize(proposal, proof)
            synthesizer.write_artifact(result)
            if result.operations:
                return PlannedOperationSet(
                    proposal_id=proposal_id,
                    status=result.status,
                    operations=result.operations,
                    rationale=result.rationale,
                )
        except Exception as exc:
            return PlannedOperationSet(
                proposal_id=proposal_id,
                status="heuristic",
                operations=(),
                rationale=(
                    "dynamic synthesis raised an exception",
                    str(exc)[:500],
                ),
            )
        return PlannedOperationSet(
            proposal_id=proposal_id,
            status="heuristic",
            operations=(),
            rationale=("no deterministic or dynamic synthesis rule matched this proposal scope",),
        )

    def write_artifact(self, planned: PlannedOperationSet) -> str:
        # Math: planner artifact materializes the proposal -> operation witness
        # so patch application can be audited separately.
        path = self.root / f"{planned.planner_id}.operation_plan.json"
        path.write_text(canonical_json(planned.summary()) + "\n", encoding="utf-8")
        return str(path)
