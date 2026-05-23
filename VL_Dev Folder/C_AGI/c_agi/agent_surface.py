"""Machine-callable C_AGI agent surface.

The surface produced here is not a human UI. It is a compact contract that
lets a future operator call C_AGI as a bounded subagent: which ledgers define
state, which task families it can execute, which CLI commands reopen it, and
which roles are safe to delegate into.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

from .types import canonical_json, jsonable, stable_id, utc_now


SCHEMA = "c_agi.agent_surface.v1"
AGENT_SURFACE_DIR = "agent_surface"
AGENT_SURFACE_MANIFEST = "agent_surface_manifest.jsonl"
CAPABILITY_MANIFEST = "capability_manifest.jsonl"


def _load_json(path: Path) -> Mapping[str, Any]:
    # Math: JSON loading is the partial inverse from bytes to a finite mapping;
    # malformed files become the empty state surface.
    if not path.exists():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return raw if isinstance(raw, Mapping) else {}


def _load_jsonl(path: Path) -> tuple[Mapping[str, Any], ...]:
    # Math: JSONL rows form an ordered finite support set. Invalid rows are
    # assigned zero support and skipped.
    if not path.exists():
        return ()
    rows: list[Mapping[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            raw = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(raw, Mapping):
            rows.append(raw)
    return tuple(rows)


def _as_tuple(value: Any) -> tuple[str, ...]:
    # Math: role task families are represented as a finite tuple carrier so the
    # same set of symbols hashes consistently.
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return tuple(str(item) for item in value if str(item))
    if value:
        return (str(value),)
    return ()


@dataclass(frozen=True)
class AgentRole:
    """One callable role exposed by C_AGI."""

    name: str
    purpose: str
    task_families: tuple[str, ...]
    input_contract: Mapping[str, Any]
    output_contract: Mapping[str, Any]
    evidence_policy: str = "bounded_or_explicitly_heuristic"
    role_id: str | None = None

    def __post_init__(self) -> None:
        # Math: role identity hashes purpose, family set, and I/O contracts so
        # equivalent agent roles reopen the same delegation coordinate.
        if self.role_id is None:
            object.__setattr__(
                self,
                "role_id",
                stable_id(
                    "agentrole",
                    {
                        "name": self.name,
                        "purpose": self.purpose,
                        "task_families": self.task_families,
                        "input_contract": self.input_contract,
                        "output_contract": self.output_contract,
                        "evidence_policy": self.evidence_policy,
                    },
                ),
            )

    def summary(self) -> dict[str, Any]:
        # Math: summary is the delegation vector for one role.
        return {
            "role_id": self.role_id,
            "name": self.name,
            "purpose": self.purpose,
            "task_families": list(self.task_families),
            "input_contract": jsonable(self.input_contract),
            "output_contract": jsonable(self.output_contract),
            "evidence_policy": self.evidence_policy,
        }


@dataclass(frozen=True)
class AgentInvocation:
    """One command or payload template for calling C_AGI."""

    name: str
    command: tuple[str, ...]
    payload_template: Mapping[str, Any]
    expected_artifacts: tuple[str, ...]
    invocation_id: str | None = None

    def __post_init__(self) -> None:
        # Math: invocation identity is a hash of command, payload template, and
        # expected outputs; it is a stable subagent call coordinate.
        if self.invocation_id is None:
            object.__setattr__(
                self,
                "invocation_id",
                stable_id(
                    "agentcall",
                    {
                        "name": self.name,
                        "command": self.command,
                        "payload_template": self.payload_template,
                        "expected_artifacts": self.expected_artifacts,
                    },
                ),
            )

    def summary(self) -> dict[str, Any]:
        # Math: invocation summary is a direct machine-callable command vector.
        return {
            "invocation_id": self.invocation_id,
            "name": self.name,
            "command": list(self.command),
            "payload_template": jsonable(self.payload_template),
            "expected_artifacts": list(self.expected_artifacts),
        }


@dataclass(frozen=True)
class AgentSurfaceArtifact:
    """The current C_AGI subagent contract."""

    workspace: str
    state_root: str
    status: Mapping[str, Any]
    capability_routes: tuple[Mapping[str, Any], ...]
    roles: tuple[AgentRole, ...]
    invocations: tuple[AgentInvocation, ...]
    metrics: Mapping[str, Any]
    created_at: str = field(default_factory=utc_now)
    artifact_id: str | None = None

    def __post_init__(self) -> None:
        # Math: artifact id hashes the callable surface and current state
        # projection while excluding wall-clock time.
        if self.artifact_id is None:
            payload = self.summary(include_id=False)
            payload.pop("created_at", None)
            object.__setattr__(self, "artifact_id", stable_id("agentsurface", payload))

    def summary(self, *, include_id: bool = True) -> dict[str, Any]:
        # Math: the surface is S=(state, routes, roles, calls), a finite
        # self-description sufficient for bounded subagent delegation.
        data = {
            "schema": SCHEMA,
            "workspace": self.workspace,
            "state_root": self.state_root,
            "status": jsonable(self.status),
            "capability_routes": list(jsonable(self.capability_routes)),
            "roles": [role.summary() for role in self.roles],
            "invocations": [call.summary() for call in self.invocations],
            "metrics": jsonable(self.metrics),
            "created_at": self.created_at,
        }
        if include_id:
            data["artifact_id"] = self.artifact_id
        return data


class AgentSurfaceEngine:
    """Build and persist the C_AGI subagent contract."""

    def __init__(self, state_root: str | Path, *, workspace: str | Path) -> None:
        # Math: workspace and state_root are the two coordinates required to
        # reopen C_AGI as a subagent: code location plus persistent memory.
        self.state_root = Path(state_root).resolve()
        self.workspace = Path(workspace).resolve()
        self.root = self.state_root / AGENT_SURFACE_DIR
        self.root.mkdir(parents=True, exist_ok=True)

    def _capability_routes(self) -> tuple[Mapping[str, Any], ...]:
        # Math: capability rows become route vectors keyed by module and task
        # family. Duplicate modules are folded by latest row order.
        rows = _load_jsonl(self.state_root / CAPABILITY_MANIFEST)
        latest: dict[str, Mapping[str, Any]] = {}
        for row in rows:
            module = str(row.get("module", ""))
            if module:
                latest[module] = row
        routes = []
        for module, row in sorted(latest.items()):
            routes.append(
                {
                    "module": module,
                    "capability": row.get("capability", ""),
                    "status": row.get("status", "bounded" if row.get("record_id") else "heuristic"),
                    "artifact_id": row.get("artifact_id", row.get("record_id", "")),
                    "path": row.get("path", ""),
                }
            )
        return tuple(routes)

    def _roles(self) -> tuple[AgentRole, ...]:
        # Math: roles partition the current task-family space into delegation
        # subspaces. These are not personalities; they are bounded action sets.
        return (
            AgentRole(
                name="state_mapper",
                purpose="Observe workspace/state shape and compress it into reusable operator memory.",
                task_families=("workspace_map", "context_compression", "shape_pressure_reduction", "self_model"),
                input_contract={"goal": "string", "max_files": "bounded integer"},
                output_contract={"ledgers": ("observations.jsonl", "compressed_context.md", "self_model/*.json")},
            ),
            AgentRole(
                name="memory_persistence",
                purpose="Persist operational state through metadata, Channel packets, and codonic quine seeds.",
                task_families=("metadata_channel_persistence", "codonic_quine_mapping", "passive_memory_rehydration"),
                input_contract={"ground_result": "mapping", "logical_operation": "string", "intention": "string"},
                output_contract={"artifacts": ("metadata_channel/*", "codonic_quine/*", "passive_memory/*")},
            ),
            AgentRole(
                name="builder",
                purpose="Turn bounded proposals into code changes and proof receipts.",
                task_families=("code_synthesis", "patch_job", "gap_task_planner"),
                input_contract={"module": "string", "files": "bounded path list", "acceptance_tests": "command list"},
                output_contract={"artifacts": ("code_synthesis/*.json", "patch_application/*.json", "capability_manifest.jsonl")},
            ),
            AgentRole(
                name="data_model_bridge",
                purpose="Acquire external models/datasets and bind them into VL passive memory and finite operation bases.",
                task_families=(
                    "model_acquisition",
                    "pretrained_model_ingestion",
                    "model_vl_compression",
                    "dataset_acquisition",
                    "dataset_shape_compression",
                ),
                input_contract={"source": "hf or local path", "byte_budget": "bounded integer", "artifact_path": "optional"},
                output_contract={"artifacts": ("model_acquisition/*", "pretrained_model_ingestion/*", "model_vl_compression/*", "dataset_*/*")},
            ),
            AgentRole(
                name="stream_coprocessor_scout",
                purpose="Prepare arbitrary information streams for future sensor/co-processor offload by mapping stream shape, residuals, and route laws.",
                task_families=("workspace_map", "internet_research", "dataset_acquisition", "dataset_shape_compression", "code_synthesis"),
                input_contract={"stream_descriptor": "path/url/text source", "target_operation": "prediction or compression law"},
                output_contract={"artifacts": ("observations.jsonl", "dataset_shape_compression/*", "code_synthesis/*.json")},
            ),
        )

    def _invocations(self) -> tuple[AgentInvocation, ...]:
        # Math: invocations are the finite command basis for external callers.
        workspace = str(self.workspace)
        state_root = str(self.state_root)
        cli = ("C:\\Python314\\python.exe", "-m", "c_agi.cli", "--workspace", workspace, "--state-root", state_root)
        return (
            AgentInvocation(
                name="status_probe",
                command=cli + ("status",),
                payload_template={},
                expected_artifacts=("operator_status.json",),
            ),
            AgentInvocation(
                name="bounded_cycle",
                command=cli + ("cycle", "--max-actions", "{max_actions}"),
                payload_template={"max_actions": 4},
                expected_artifacts=("actions.jsonl", "cycles.jsonl", "operator_status.json"),
            ),
            AgentInvocation(
                name="bounded_run",
                command=cli + ("run", "--goal", "{goal}", "--cycles", "{cycles}", "--max-actions", "{max_actions}"),
                payload_template={"goal": "delegated bounded objective", "cycles": 1, "max_actions": 4},
                expected_artifacts=("tasks.jsonl", "actions.jsonl", "cycles.jsonl", "operator_status.json"),
            ),
            AgentInvocation(
                name="scoped_subagent_analyze",
                command=cli + ("subagent", "--mode", "analyze", "--objective", "{objective}", "--json"),
                payload_template={
                    "objective": "bounded read/state analysis request",
                    "working_directory": str(self.workspace / "C_AGI"),
                },
                expected_artifacts=("agent_surface/*.json", "actions.jsonl", "cycles.jsonl"),
            ),
        )

    def build(self) -> AgentSurfaceArtifact:
        # Math: build maps current status and capability manifest to a callable
        # subagent contract with explicit role partitions and command vectors.
        status = _load_json(self.state_root / "operator_status.json")
        routes = self._capability_routes()
        roles = self._roles()
        invocations = self._invocations()
        route_modules = {str(route.get("module", "")) for route in routes}
        role_families = {family for role in roles for family in role.task_families}
        metrics = {
            "bounded": int(bool(roles) and bool(invocations)),
            "role_count": len(roles),
            "invocation_count": len(invocations),
            "capability_route_count": len(routes),
            "task_family_count": len(role_families),
            "route_module_count": len(route_modules),
            "status_task_count": int(status.get("task_count", 0) or 0),
            "status_pending_count": int(status.get("pending_count", 0) or 0),
        }
        return AgentSurfaceArtifact(
            workspace=str(self.workspace),
            state_root=str(self.state_root),
            status=status,
            capability_routes=routes,
            roles=roles,
            invocations=invocations,
            metrics=metrics,
        )

    def write_artifact(self, artifact: AgentSurfaceArtifact) -> Path:
        # Math: artifact path is keyed by the surface id, giving future callers
        # a stable reopen coordinate for the same contract.
        path = self.root / f"{artifact.artifact_id}.agent_surface.json"
        path.write_text(canonical_json(artifact.summary()) + "\n", encoding="utf-8")
        return path

    def append_manifest_once(self, artifact: AgentSurfaceArtifact, artifact_path: str | Path) -> Path:
        # Math: manifest rows are idempotent by artifact id.
        path = self.state_root / AGENT_SURFACE_MANIFEST
        existing = _load_jsonl(path)
        row = {
            "schema": SCHEMA,
            "artifact_id": artifact.artifact_id,
            "path": str(artifact_path),
            "role_count": artifact.metrics.get("role_count", 0),
            "invocation_count": artifact.metrics.get("invocation_count", 0),
            "capability_route_count": artifact.metrics.get("capability_route_count", 0),
            "created_at": artifact.created_at,
        }
        if not any(str(item.get("artifact_id", "")) == str(artifact.artifact_id) for item in existing):
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as handle:
                handle.write(canonical_json(row) + "\n")
        return path

    def append_capability_manifest_once(self, artifact: AgentSurfaceArtifact, artifact_path: str | Path) -> Path:
        # Math: capability row lets the self-model see C_AGI as a callable
        # agent surface rather than only as an internal loop.
        path = self.state_root / CAPABILITY_MANIFEST
        existing = _load_jsonl(path)
        row = {
            "schema": SCHEMA,
            "module": "agent_surface",
            "capability": "c_agi_callable_subagent_contract",
            "artifact_id": artifact.artifact_id,
            "path": str(artifact_path),
            "status": "bounded" if artifact.metrics.get("bounded", 0) else "heuristic",
            "role_count": artifact.metrics.get("role_count", 0),
            "invocation_count": artifact.metrics.get("invocation_count", 0),
            "created_at": artifact.created_at,
        }
        if not any(str(item.get("module", "")) == "agent_surface" and str(item.get("artifact_id", "")) == str(artifact.artifact_id) for item in existing):
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as handle:
                handle.write(canonical_json(row) + "\n")
        return path

    def build_and_write(self) -> tuple[AgentSurfaceArtifact, Path, Path]:
        # Math: build_and_write composes surface construction, persistence, and
        # capability registration into one replayable transition.
        artifact = self.build()
        artifact_path = self.write_artifact(artifact)
        manifest_path = self.append_manifest_once(artifact, artifact_path)
        self.append_capability_manifest_once(artifact, artifact_path)
        return artifact, artifact_path, manifest_path


__all__ = [
    "AGENT_SURFACE_MANIFEST",
    "AgentInvocation",
    "AgentRole",
    "AgentSurfaceArtifact",
    "AgentSurfaceEngine",
]
