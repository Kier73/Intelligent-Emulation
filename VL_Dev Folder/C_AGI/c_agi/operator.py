"""Autonomous operator loop for the C_AGI Virtual Layer system."""

from __future__ import annotations

import os
import json
import sys
import threading
import concurrent.futures
from pathlib import Path
from typing import Any, Mapping, List, Tuple

from .agent_surface import AgentSurfaceEngine
from .code_synthesis import CodeSynthesisEngine
from .compression import compression_pressure, write_context_summary
from .codonic_quine import CodonicQuineEngine
from .dataset_acquisition import DatasetAcquisitionEngine
from .dataset_shape_compression import DatasetShapeCompressionEngine
from .external_research import ExternalResearchStructurer
from .frontier import filter_new_tasks, promotion_task_from_code_synthesis, task_fingerprint
from .frontier_seed import seed_idle_frontier
from .gap_planner import tasks_from_missing_structure, tasks_from_self_model_gaps, tasks_from_weak_actions
from .memory import LedgerStore
from .metadata_channel import METADATA_CHANNEL_MANIFEST, MetadataChannelPersister
from .model_acquisition import ModelAcquisitionEngine
from .model_vl_compression import ModelVLCompressionEngine
from .passive_memory import PassiveMemoryRehydrator
from .patch_application import PatchApplicationEngine
from .pretrained_model_ingestion import PretrainedModelIngestionEngine
from .present_attention_index import PresentAttentionIndex
from .scheduler import Scheduler
from .self_model import SelfModelEngine
from .shape_reducer import ShapePressureReducer
from .workspace_reconstruction import WorkspaceReconstructor
from .shape import shape_signature, signature_metrics
from .tools import LocalToolset
from .types import ActionRecord, CycleRecord, ObservationRecord, TaskNode, canonical_json, jsonable, observation_fingerprint


DEFAULT_IGNORE_DIRS = {
    ".git",
    ".pytest_cache",
    "__pycache__",
    "target",
    "node_modules",
    ".venv",
    "venv",
    "qemu-master",
}

DEFAULT_EXTENSIONS = {".py", ".md", ".toml", ".json", ".jsonl", ".txt"}


class AutonomousOperator:
    """Replayable observe-score-act-refine loop."""

    def __init__(
        self,
        workspace: str | Path,
        *,
        state_root: str | Path | None = None,
        scheduler: Scheduler | None = None,
    ) -> None:
        # Math: the operator is the tuple (workspace, ledger, scheduler, tools)
        # that maps state S_t to S_t+1 during each cycle.
        self.workspace = Path(workspace).resolve()
        self.state_root = Path(state_root).resolve() if state_root is not None else self.workspace / "C_AGI" / "state"
        self.ledger = LedgerStore(self.state_root)
        self.scheduler = scheduler or Scheduler()
        self.tools = LocalToolset(self.workspace)
        self._lock = threading.Lock()

    def bootstrap(self, goal: str) -> tuple[TaskNode, ...]:
        # Math: bootstrap seeds a finite task basis B_0 covering mapping,
        # evaluation, compression, and refinement.
        tasks = (
            TaskNode(
                objective=f"Map workspace evidence for goal: {goal}",
                task_family="workspace_map",
                priority=1.4,
                evidence_target="bounded",
                payload={"goal": goal, "max_files": 96},
            ),
            TaskNode(
                objective="Run the Virtual Layer AGI foundation suite and store proof evidence",
                task_family="vl_foundation_eval",
                priority=1.2,
                evidence_target="bounded",
                payload={"suite": "vl_agi_foundation"},
            ),
            TaskNode(
                objective="Compress observed context into a small operator memory surface",
                task_family="context_compression",
                priority=1.1,
                evidence_target="heuristic",
                payload={"target": "compressed_context.md"},
            ),
            TaskNode(
                objective="Plan self-directed gap tasks from capability models",
                task_family="gap_task_planner",
                priority=1.0,
                evidence_target="bounded",
                payload={"goal": goal},
            ),
        )
        existing_ids = {str(task.task_id) for task in self.ledger.load_tasks()}
        for task in tasks:
            if str(task.task_id) not in existing_ids:
                self.ledger.append_task(task)
        self.write_status()
        return tasks

    def run_cycle(self, *, max_actions: int | None = None) -> CycleRecord:
        # Math: one cycle selects top-k pending tasks, executes each transition,
        # appends resulting evidence, and records generated frontier tasks.
        tasks = self.ledger.load_tasks()
        actions_before = self.ledger.load_actions()
        selected = self.scheduler.select(tasks, completed=actions_before)
        if not selected:
            observations = self.ledger.load_observations()
            cycles = self.ledger.load_cycles()
            seeded = seed_idle_frontier(tasks, observations, actions_before, cycles)
            for task in seeded:
                self.ledger.append_task(task)
            cycle = CycleRecord(
                selected_task_ids=(),
                action_ids=(),
                new_task_ids=tuple(str(task.task_id) for task in seeded),
                metrics={
                    "selected_count": 0,
                    "new_task_count": len(seeded),
                    "idle_seeded": bool(seeded),
                    "idle_reason": "no pending scheduler frontier",
                },
            )
            self.ledger.append_cycle(cycle)
            self.write_status()
            return cycle
        if max_actions is not None:
            selected = selected[: max(0, int(max_actions))]
        selected = tuple(sorted(selected, key=lambda item: (self._execution_phase(item.task), -item.score, str(item.task.task_id))))

        def execute_one(scored) -> Tuple[ActionRecord, Tuple[TaskNode, ...]]:
            action, generated = self.execute_task(scored.task)
            promoted = promotion_task_from_code_synthesis(action)
            if promoted is not None:
                generated = tuple(generated) + (promoted,)
            return action, generated

        action_records: list[ActionRecord] = []
        new_tasks: list[TaskNode] = []
        selected_ids: list[str] = []
        active_tasks = list(tasks)

        # Parallel execution of selected tasks
        max_workers = min(len(selected), 4)
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_scored = {executor.submit(execute_one, s): s for s in selected}
            for future in concurrent.futures.as_completed(future_to_scored):
                scored = future_to_scored[future]
                task = scored.task
                try:
                    action, generated = future.result()

                    with self._lock:
                        selected_ids.append(str(task.task_id))
                        filtered_generated = filter_new_tasks(generated, active_tasks)
                        action_records.append(action)
                        new_tasks.extend(filtered_generated)

                        self.ledger.append_action(action)
                        updated = task.with_status(action.status, {"last_action_id": action.action_id})
                        self.ledger.append_task(updated)
                        active_tasks.append(updated)
                        for new_task in filtered_generated:
                            self.ledger.append_task(new_task)
                            active_tasks.append(new_task)
                except Exception as exc:
                    # Math: failed transition returns a failed action record to
                    # preserve the ledger's total trace.
                    failed_action = ActionRecord(
                        task_id=str(task.task_id),
                        kind=task.task_family,
                        status="failed",
                        command="parallel_execution_trap",
                        output={"error": str(exc)},
                        metrics={"error": 1},
                    )
                    with self._lock:
                        selected_ids.append(str(task.task_id))
                        action_records.append(failed_action)
                        self.ledger.append_action(failed_action)
                        updated = task.with_status("failed", {"error": str(exc)})
                        self.ledger.append_task(updated)
                        active_tasks.append(updated)
        cycle = CycleRecord(
            selected_task_ids=tuple(selected_ids),
            action_ids=tuple(str(action.action_id) for action in action_records),
            new_task_ids=tuple(str(task.task_id) for task in new_tasks),
            metrics={
                "selected_count": len(selected_ids),
                "new_task_count": len(new_tasks),
                "scores": [scored.summary() for scored in selected],
            },
        )
        self.ledger.append_cycle(cycle)
        self.write_status()
        return cycle

    def run_scoped_task(self, task: TaskNode) -> tuple[ActionRecord, tuple[TaskNode, ...], CycleRecord]:
        # Math: scoped execution is a one-task transition T -> A -> F that does
        # not consume the scheduler frontier. It lets external callers use C_AGI
        # as a subagent while preserving unrelated pending tasks.
        active_tasks = list(self.ledger.load_tasks())
        if str(task.task_id) not in {str(item.task_id) for item in active_tasks}:
            self.ledger.append_task(task)
            active_tasks.append(task)
        action, generated = self.execute_task(task)
        promoted = promotion_task_from_code_synthesis(action)
        if promoted is not None:
            generated = tuple(generated) + (promoted,)
        updated = task.with_status(action.status, {"last_action_id": action.action_id, "scoped": True})
        generated = filter_new_tasks(generated, active_tasks + [updated])
        self.ledger.append_action(action)
        self.ledger.append_task(updated)
        for new_task in generated:
            self.ledger.append_task(new_task)
        cycle = CycleRecord(
            selected_task_ids=(str(task.task_id),),
            action_ids=(str(action.action_id),),
            new_task_ids=tuple(str(item.task_id) for item in generated),
            metrics={
                "selected_count": 1,
                "new_task_count": len(generated),
                "scoped_subagent": True,
                "task_family": task.task_family,
            },
        )
        self.ledger.append_cycle(cycle)
        self.write_status()
        return action, generated, cycle

    def _execution_phase(self, task: TaskNode) -> int:
        # Math: selected tasks are topologically phased so observation evidence
        # O is produced before compression C(O) and refinement R(C).
        if self._is_patch_payload(task):
            return 5
        if self._is_self_model_request(task):
            return 3
        phases = {
            "workspace_map": 0,
            "internet_research": 0,
            "agent_surface": 3,
            "vl_foundation_eval": 1,
            "context_compression": 2,
            "metadata_channel_persistence": 2,
            "codonic_quine_mapping": 3,
            "dataset_acquisition": 3,
            "dataset_shape_compression": 3,
            "model_acquisition": 3,
            "model_vl_compression": 3,
            "pretrained_model_ingestion": 3,
            "passive_memory_rehydration": 3,
            "present_attention_index": 3,
            "shape_pressure_reduction": 3,
            "self_model": 3,
            "gap_task_planner": 3,
            "code_synthesis": 4,
            "patch_job": 5,
        }
        return int(phases.get(task.task_family, 4))

    def execute_task(self, task: TaskNode) -> tuple[ActionRecord, tuple[TaskNode, ...]]:
        # Math: task execution dispatches by task_family, which is a finite
        # partition of the operator action space.
        if task.task_family == "workspace_map":
            return self._execute_workspace_map(task)
        if task.task_family == "agent_surface":
            return self._execute_agent_surface(task)
        if task.task_family == "vl_foundation_eval":
            return self._execute_vl_foundation_eval(task)
        if task.task_family == "context_compression":
            return self._execute_context_compression(task)
        if task.task_family == "metadata_channel_persistence":
            return self._execute_metadata_channel_persistence(task)
        if task.task_family == "codonic_quine_mapping":
            return self._execute_codonic_quine_mapping(task)
        if task.task_family == "dataset_acquisition":
            return self._execute_dataset_acquisition(task)
        if task.task_family == "dataset_shape_compression":
            return self._execute_dataset_shape_compression(task)
        if task.task_family == "model_acquisition":
            return self._execute_model_acquisition(task)
        if task.task_family == "model_vl_compression":
            return self._execute_model_vl_compression(task)
        if task.task_family == "pretrained_model_ingestion":
            return self._execute_pretrained_model_ingestion(task)
        if task.task_family == "passive_memory_rehydration":
            return self._execute_passive_memory_rehydration(task)
        if task.task_family == "present_attention_index":
            return self._execute_present_attention_index(task)
        if task.task_family == "shape_pressure_reduction":
            return self._execute_shape_pressure_reduction(task)
        if self._is_patch_payload(task):
            return self._execute_patch_job(task)
        if self._is_self_model_request(task):
            return self._execute_self_model(task)
        if task.task_family == "self_refine" or task.task_family == "gap_task_planner":
            return self._execute_gap_task_planner(task)
        if task.task_family == "workspace_reconstruction":
            return self._execute_workspace_reconstruction(task)
        if task.task_family == "code_synthesis" or task.payload.get("module") == "code_synthesis":
            return self._execute_code_synthesis(task)
        if task.task_family == "patch_job":
            return self._execute_patch_job(task)
        if task.task_family == "internet_research":
            return self._execute_internet_research(task)
        return self._execute_note(task)

    def _is_patch_payload(self, task: TaskNode) -> bool:
        # Math: historical tasks may carry the patch-job coordinates
        # <proposal, bounded proof> even if their original family was generic.
        proof = task.payload.get("proof")
        return (
            task.task_family == "patch_job"
            or ("proposal" in task.payload and isinstance(proof, dict) and proof.get("status") == "bounded")
        )

    def _is_self_model_request(self, task: TaskNode) -> bool:
        # Math: self-model routing is the union of explicit family membership
        # and legacy dashboard/report coordinates now mapped to internal state.
        objective = task.objective.lower()
        needs_value = task.payload.get("needs", ())
        if isinstance(needs_value, str):
            needs = needs_value.lower()
        else:
            needs = " ".join(str(item).lower() for item in needs_value)
        return (
            task.task_family == "self_model"
            or "machine-consumable self-model" in objective
            or "evidence dashboard" in needs
            or "frontier report" in needs
            or "autonomous evidence dashboard" in objective
            or "frontier report" in objective
        )

    def _iter_workspace_files(self, *, max_files: int = 96) -> list[Path]:
        # Math: workspace mapping samples a bounded sorted prefix of files after
        # ignoring high-cost directories, making observation energy finite.
        files: list[Path] = []
        for root, dirs, names in os.walk(self.workspace):
            dirs[:] = [name for name in dirs if name not in DEFAULT_IGNORE_DIRS]
            root_path = Path(root)
            for name in sorted(names):
                path = root_path / name
                if path.suffix.lower() not in DEFAULT_EXTENSIONS:
                    continue
                files.append(path)
                if len(files) >= max_files:
                    return files
        return files

    def _execute_workspace_map(self, task: TaskNode) -> tuple[ActionRecord, tuple[TaskNode, ...]]:
        # Math: every sampled file f maps to signature sigma(f), then aggregate
        # metrics estimate the evidence mass of the workspace.
        max_files = int(task.payload.get("max_files", 96))
        observations_before = self.ledger.load_observations()
        # Math: compare observations by their stable present-key projection,
        # not by chronological row id, so repeated scans form an identity map.
        known_observation_keys = {observation_fingerprint(row) for row in observations_before}
        files = self._iter_workspace_files(max_files=max_files)
        new_count = 0
        byte_total = 0.0
        for path in files:
            result = self.tools.read_text(path, limit=80_000)
            if not result.ok:
                continue
            text = str(result.output.get("text", ""))
            signature = shape_signature(text)
            metrics = signature_metrics(signature)
            byte_total += float(metrics["byte_count"])
            observation = ObservationRecord(
                source=str(path.relative_to(self.workspace)),
                kind="file",
                signature=signature,
                metrics=metrics,
                preview=text[:240],
            )
            observation_key = observation_fingerprint(observation.summary(include_id=False))
            if observation_key not in known_observation_keys:
                self.ledger.append_observation(observation)
                known_observation_keys.add(observation_key)
                new_count += 1
        followups = (
            TaskNode(
                objective="Compress the new workspace shape map into operator context",
                task_family="context_compression",
                priority=1.05,
                evidence_target="heuristic",
                parent_ids=(str(task.task_id),),
                payload={"source": "workspace_map", "new_observations": new_count},
            ),
        )
        action = ActionRecord(
            task_id=str(task.task_id),
            kind="workspace_map",
            status="bounded",
            command=f"observe_workspace(max_files={max_files})",
            output={"files_sampled": len(files), "new_observations": new_count},
            metrics={"byte_total": byte_total},
        )
        return action, followups

    def _execute_agent_surface(self, task: TaskNode) -> tuple[ActionRecord, tuple[TaskNode, ...]]:
        # Math: agent-surface execution maps current ledgers and capability
        # rows into a callable subagent contract S=(roles,routes,commands).
        engine = AgentSurfaceEngine(self.state_root, workspace=self.workspace)
        artifact, artifact_path, manifest_path = engine.build_and_write()
        bounded = bool(artifact.metrics.get("bounded", 0))
        followups = (
            TaskNode(
                objective="Persist C_AGI callable agent surface into metadata/header VL seeds",
                task_family="metadata_channel_persistence",
                priority=1.05,
                evidence_target="bounded",
                parent_ids=(str(task.task_id),),
                payload={"source": "agent_surface", "artifact_id": artifact.artifact_id, "manifest": str(manifest_path)},
            ),
            TaskNode(
                objective="Rebuild self-model after C_AGI agent surface update",
                task_family="self_model",
                priority=1.04,
                evidence_target="bounded",
                parent_ids=(str(task.task_id),),
                payload={"source": "agent_surface", "artifact_id": artifact.artifact_id},
            ),
        )
        action = ActionRecord(
            task_id=str(task.task_id),
            kind="agent_surface",
            status="bounded" if bounded else "heuristic",
            command="AgentSurfaceEngine.build_and_write()",
            output={
                "path": str(artifact_path),
                "manifest": str(manifest_path),
                "artifact": artifact.summary(),
                "generated_task_count": len(followups),
            },
            metrics=dict(artifact.metrics),
        )
        return action, followups if bounded else followups[:1]

    def _latest_metadata_capsule_row(self) -> Mapping[str, Any]:
        # Math: the metadata-channel manifest is append-only; the latest row is
        # the rightmost capsule coordinate and can serve as a grounded result.
        path = self.state_root / METADATA_CHANNEL_MANIFEST
        if not path.exists():
            return {}
        rows: list[Mapping[str, Any]] = []
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(row, Mapping):
                rows.append(row)
        if not rows:
            return {}
        return max(rows, key=lambda row: str(row.get("created_at", "")))

    def _execute_codonic_quine_mapping(self, task: TaskNode) -> tuple[ActionRecord, tuple[TaskNode, ...]]:
        # Math: codonic quine mapping converts a confirmed ground result into a
        # self-reconstructing seed chart: entry coordinate at depth 0 plus
        # transform coordinates whose depth/time lanes replace loop replay.
        latest_capsule = self._latest_metadata_capsule_row()
        ground_result = task.payload.get("ground_result") or {
            "kind": "metadata_capsule",
            "capsule_id": latest_capsule.get("capsule_id", ""),
            "dataset_digest": latest_capsule.get("dataset_digest", ""),
            "compressed_digest": latest_capsule.get("compressed_digest", ""),
            "path": latest_capsule.get("path", ""),
        }
        if isinstance(ground_result, Mapping):
            has_ground = any(str(value) for value in ground_result.values())
        else:
            has_ground = bool(ground_result)
        if not has_ground:
            ground_result = {"kind": "operator_status", "status": self.status()}
        default_proof_status = "bounded" if has_ground else "heuristic"
        base_chain = task.payload.get("base_chain")
        transform_codons = task.payload.get("transform_codons")
        engine = CodonicQuineEngine(self.state_root)
        build_kwargs: dict[str, Any] = {
            "ground_result": ground_result,
            "logical_operation": str(task.payload.get("logical_operation", "codonic_quine_navigation")),
            "intention": str(task.payload.get("intention", task.objective)),
            "observer": str(task.payload.get("observer", "C_AGI")),
            "proof_status": str(task.payload.get("proof_status", default_proof_status)),
            "max_depth": int(task.payload.get("max_depth", 2)),
            "iteration_count": int(task.payload.get("iteration_count", len(self.ledger.load_actions()))),
            "entry_time": int(task.payload.get("entry_time", len(self.ledger.load_cycles()))),
        }
        if base_chain:
            build_kwargs["base_chain"] = tuple(base_chain)
        if transform_codons:
            build_kwargs["transform_codons"] = tuple(transform_codons)
        seed, artifact_path, manifest_path = engine.build_and_write(**build_kwargs)
        followups = (
            TaskNode(
                objective="Rebuild self-model after codonic quine seed mapping",
                task_family="self_model",
                priority=1.02,
                evidence_target="bounded",
                parent_ids=(str(task.task_id),),
                payload={
                    "source": "codonic_quine_mapping",
                    "quine_id": seed.quine_id,
                    "ground_id": seed.ground.ground_id,
                    "manifest": str(manifest_path),
                },
            ),
        )
        action = ActionRecord(
            task_id=str(task.task_id),
            kind="codonic_quine_mapping",
            status="bounded" if seed.verify_quine() and bool(seed.entry_coordinate.get("seed_valid", False)) else "heuristic",
            command="CodonicQuineEngine.build_and_write()",
            output={
                "path": str(artifact_path),
                "manifest": str(manifest_path),
                "seed": seed.summary(),
            },
            metrics={
                "transform_count": len(seed.transforms),
                "quine_valid": int(seed.verify_quine()),
                "entry_seed_valid": int(bool(seed.entry_coordinate.get("seed_valid", False))),
                "max_depth": max((coord.depth for coord in seed.transforms), default=0),
            },
        )
        return action, followups

    def _execute_vl_foundation_eval(self, task: TaskNode) -> tuple[ActionRecord, tuple[TaskNode, ...]]:
        # Math: Virtual Layer suite execution maps package state to a proof
        # status; that proof status becomes operator evidence for this task.
        import sys

        commands = [
            [sys.executable, "-m", "pytest", str(self.workspace / "vl_CPU Full" / "tests"), "-q"],
            [sys.executable, "-m", "pytest", str(self.workspace / "vl_GPU Full" / "tests"), "-q"],
            [sys.executable, "-m", "pytest", str(self.workspace / "C_AGI" / "tests"), "-q"],
        ]

        outputs = {}
        ok_count = 0
        run_count = 0
        for cmd in commands:
            target_dir = Path(cmd[3])
            if target_dir.exists() and target_dir.is_dir():
                run_count += 1
                res = self.tools.run_command(cmd)
                outputs[str(target_dir.relative_to(self.workspace))] = res.summary()
                if res.ok:
                    ok_count += 1

        status = "bounded" if run_count > 0 and ok_count == run_count else "failed"

        action = ActionRecord(
            task_id=str(task.task_id),
            kind="vl_foundation_eval",
            status=status,
            command="pytest available_components",
            output={"suites": outputs},
            metrics={"ok_count": ok_count, "run_count": run_count},
        )

        followups = (
            TaskNode(
                objective="Promote weak AGI foundation evidence into a stronger verifier or exact route",
                task_family="gap_task_planner",
                priority=1.15,
                evidence_target="bounded",
                parent_ids=(str(task.task_id),),
                payload={"suite_status": status},
            ),
        )
        return action, followups

    def _execute_context_compression(self, task: TaskNode) -> tuple[ActionRecord, tuple[TaskNode, ...]]:
        # Math: compression maps observations O and actions A into a smaller
        # context surface C, then pressure P estimates remaining redundancy.
        observations = self.ledger.load_observations()
        actions = self.ledger.load_actions()
        path = write_context_summary(self.state_root / "compressed_context.md", observations, actions)
        pressure = compression_pressure(observations)
        followups: tuple[TaskNode, ...] = (
            TaskNode(
                objective="Persist compressed operator dataset into metadata/header VL seeds",
                task_family="metadata_channel_persistence",
                priority=1.08,
                evidence_target="bounded",
                parent_ids=(str(task.task_id),),
                payload={
                    "source": "context_compression",
                    "compressed_context_path": str(path),
                    "compression_pressure": pressure,
                },
            ),
        )
        if pressure > 10_000.0:
            followups = followups + (
                TaskNode(
                    objective="Mine repeated workspace patterns into reusable code-generation laws",
                    task_family="gap_task_planner",
                    priority=1.2,
                    evidence_target="heuristic",
                    parent_ids=(str(task.task_id),),
                    payload={"compression_pressure": pressure},
                ),
            )
        action = ActionRecord(
            task_id=str(task.task_id),
            kind="context_compression",
            status="heuristic",
            command=f"write_context_summary({path})",
            output={"path": str(path), "observation_count": len(observations), "action_count": len(actions)},
            metrics={"compression_pressure": pressure},
        )
        return action, followups

    def _execute_metadata_channel_persistence(self, task: TaskNode) -> tuple[ActionRecord, tuple[TaskNode, ...]]:
        # Math: metadata persistence maps ledgers L to a compressed dataset
        # capsule zlib(sigma(L)), then binds that capsule to header, Channel,
        # VL CPU seed, and VL GPU spatial-address coordinates.
        tasks = self.ledger.load_tasks()
        observations = self.ledger.load_observations()
        actions = self.ledger.load_actions()
        cycles = self.ledger.load_cycles()
        engine = MetadataChannelPersister(self.state_root, workspace=self.workspace)
        capsule, paths, manifest_path = engine.build_and_write(
            tasks=tasks,
            observations=observations,
            actions=actions,
            cycles=cycles,
            compression_level=int(task.payload.get("compression_level", 9)),
            max_tasks=int(task.payload.get("max_tasks", 512)),
            max_observations=int(task.payload.get("max_observations", 1024)),
            max_actions=int(task.payload.get("max_actions", 512)),
            max_cycles=int(task.payload.get("max_cycles", 256)),
        )
        vl_coordinates = dict(capsule.metadata.get("vl_coordinates", {}))
        followups = (
            TaskNode(
                objective="Rebuild self-model after metadata-channel seed persistence",
                task_family="self_model",
                priority=1.03,
                evidence_target="bounded",
                parent_ids=(str(task.task_id),),
                payload={
                    "source": "metadata_channel_persistence",
                    "capsule_id": capsule.capsule_id,
                    "dataset_digest": capsule.dataset_digest,
                    "manifest": str(manifest_path),
                },
            ),
        )
        action = ActionRecord(
            task_id=str(task.task_id),
            kind="metadata_channel_persistence",
            status="bounded" if vl_coordinates.get("status") == "bounded" else "heuristic",
            command="MetadataChannelPersister.build_and_write()",
            output={
                "capsule": capsule.summary(include_payload=False),
                "paths": paths,
                "manifest": str(manifest_path),
            },
            metrics={
                "raw_size": capsule.raw_size,
                "compressed_size": capsule.compressed_size,
                "compression_ratio": capsule.compression_ratio,
                "observation_count": len(observations),
                "action_count": len(actions),
                "vl_cpu_seed_valid": int(bool(vl_coordinates.get("vl_cpu", {}).get("seed_valid", False))),
                "vl_gpu_seed_valid": int(bool(vl_coordinates.get("vl_gpu", {}).get("seed_valid", False))),
            },
        )
        return action, followups

    def _execute_passive_memory_rehydration(self, task: TaskNode) -> tuple[ActionRecord, tuple[TaskNode, ...]]:
        # Math: passive-memory rehydration maps persisted metadata/quine
        # channels P into a frontier F(P); no pending scheduler state is needed
        # because P already carries compressed ledgers and transform coordinates.
        engine = PassiveMemoryRehydrator(self.state_root)
        artifact, followups, artifact_path, manifest_path = engine.build_and_write(
            parent=task,
            max_frontier=int(task.payload.get("max_frontier", 8)),
        )
        metrics = dict(artifact.metrics)
        action = ActionRecord(
            task_id=str(task.task_id),
            kind="passive_memory_rehydration",
            status="bounded" if metrics.get("bounded_source_count", 0) and followups else "heuristic",
            command="PassiveMemoryRehydrator.build_and_write()",
            output={
                "path": str(artifact_path),
                "manifest": str(manifest_path),
                "artifact": artifact.summary(),
                "generated_task_count": len(followups),
            },
            metrics=metrics,
        )
        return action, followups

    def _execute_model_vl_compression(self, task: TaskNode) -> tuple[ActionRecord, tuple[TaskNode, ...]]:
        # Math: model/VL compression maps a pretrained-model descriptor M into
        # an operation graph G, exact CHIP kernel K, and passive portability
        # contract C; the triple (G,K,C) becomes durable operator memory.
        engine = ModelVLCompressionEngine(self.state_root, workspace=self.workspace)
        artifact, artifact_path, manifest_path, sidecar_paths = engine.build_and_write(
            model_name=str(task.payload.get("model_name", "pretrained_model")),
            model_path=task.payload.get("model_path"),
            architecture=task.payload.get("architecture", ("transformer", "attention", "linear")),
            parameter_count=int(task.payload.get("parameter_count", 0)),
            precision=str(task.payload.get("precision", "unknown")),
            input_bits=int(task.payload.get("input_bits", 6)),
            output_bits=int(task.payload.get("output_bits", 2)),
            ingestion_artifact_path=task.payload.get("ingestion_artifact_path"),
            dataset_shape_artifact_path=task.payload.get("dataset_shape_artifact_path"),
        )
        bounded = bool(artifact.metrics.get("bounded", 0))
        followups = (
            TaskNode(
                objective="Persist model/VL compression artifact into metadata/header VL seeds",
                task_family="metadata_channel_persistence",
                priority=1.09,
                evidence_target="bounded",
                parent_ids=(str(task.task_id),),
                payload={
                    "source": "model_vl_compression",
                    "artifact_id": artifact.artifact_id,
                    "manifest": str(manifest_path),
                },
            ),
            TaskNode(
                objective="Map model/VL compression artifact into codonic quine transform memory",
                task_family="codonic_quine_mapping",
                priority=1.08,
                evidence_target="bounded",
                parent_ids=(str(task.task_id),),
                payload={
                    "ground_result": {
                        "kind": "model_vl_compression",
                        "artifact_id": artifact.artifact_id,
                        "path": str(artifact_path),
                        "kernel_truth_table_digest": artifact.predictive_kernel.truth_table_digest,
                    },
                    "logical_operation": "pretrained_model_vl_chip_projection_ground",
                    "intention": "navigate possible model-operation transforms across VL-capable devices",
                    "proof_status": "bounded" if bounded else "heuristic",
                    "base_chain": ("h2", "f4", "rs", "cr", "id"),
                    "transform_codons": ("xa", "ng", "ld", "st", "mv", "sw2", "qs2"),
                    "max_depth": 2,
                },
            ),
            TaskNode(
                objective="Rebuild self-model after model/VL compression capability proof",
                task_family="self_model",
                priority=1.05,
                evidence_target="bounded",
                parent_ids=(str(task.task_id),),
                payload={"source": "model_vl_compression", "artifact_id": artifact.artifact_id},
            ),
        )
        action = ActionRecord(
            task_id=str(task.task_id),
            kind="model_vl_compression",
            status="bounded" if bounded else "heuristic",
            command="ModelVLCompressionEngine.build_and_write()",
            output={
                "path": str(artifact_path),
                "manifest": str(manifest_path),
                "sidecar_paths": jsonable(sidecar_paths),
                "artifact": artifact.summary(),
                "generated_task_count": len(followups),
            },
            metrics={
                **dict(artifact.metrics),
                "chip_target_count": len(artifact.predictive_kernel.targets),
                "kernel_proof_exact": int(artifact.predictive_kernel.proof_status == "exact"),
            },
        )
        return action, followups

    def _execute_model_acquisition(self, task: TaskNode) -> tuple[ActionRecord, tuple[TaskNode, ...]]:
        # Math: model acquisition maps source S to bounded cache C(S) under a
        # byte budget, then emits ingestion over C(S) rather than downloading
        # unbounded pretrained-model payloads.
        engine = ModelAcquisitionEngine(self.state_root, workspace=self.workspace)
        artifact, artifact_path, manifest_path = engine.build_and_write(
            repo_id=str(task.payload.get("repo_id", "")),
            model_path=task.payload.get("model_path"),
            revision=str(task.payload.get("revision", "main")),
            source_kind=str(task.payload.get("source_kind", "hf")),
            byte_budget=int(task.payload.get("byte_budget", 2_000_000)),
            max_file_bytes=int(task.payload.get("max_file_bytes", 1_000_000)),
            max_safetensor_headers=int(task.payload.get("max_safetensor_headers", 2)),
            max_header_bytes=int(task.payload.get("max_header_bytes", 1_000_000)),
            download_small_safetensors=bool(task.payload.get("download_small_safetensors", False)),
        )
        bounded = bool(artifact.metrics.get("bounded", 0))
        model_name = str(task.payload.get("model_name", artifact.repo_id.replace("/", "__") or "acquired_model"))
        followups = (
            TaskNode(
                objective="Ingest acquired model cache into VL passive tensor memory",
                task_family="pretrained_model_ingestion",
                priority=1.24,
                evidence_target="bounded",
                parent_ids=(str(task.task_id),),
                payload={
                    "source": "model_acquisition",
                    "model_name": model_name,
                    "model_path": artifact.cache_dir,
                    "chunk_size": int(task.payload.get("chunk_size", 1_048_576)),
                    "max_blocks_per_file": int(task.payload.get("max_blocks_per_file", 4096)),
                    "precision": str(task.payload.get("precision", "acquired_metadata")),
                    "input_bits": int(task.payload.get("input_bits", 6)),
                    "output_bits": int(task.payload.get("output_bits", 2)),
                    "acquisition_artifact_path": str(artifact_path),
                },
            ),
            TaskNode(
                objective="Persist acquired model cache receipt into metadata/header VL seeds",
                task_family="metadata_channel_persistence",
                priority=1.05,
                evidence_target="bounded",
                parent_ids=(str(task.task_id),),
                payload={"source": "model_acquisition", "artifact_id": artifact.artifact_id},
            ),
        )
        action = ActionRecord(
            task_id=str(task.task_id),
            kind="model_acquisition",
            status="bounded" if bounded else "heuristic",
            command="ModelAcquisitionEngine.build_and_write()",
            output={
                "path": str(artifact_path),
                "manifest": str(manifest_path),
                "artifact": artifact.summary(),
                "generated_task_count": len(followups),
            },
            metrics=dict(artifact.metrics),
        )
        return action, followups if bounded else followups[:1]

    def _execute_dataset_acquisition(self, task: TaskNode) -> tuple[ActionRecord, tuple[TaskNode, ...]]:
        # Math: dataset acquisition maps a remote/local dataset D to a bounded
        # schema/sample/footer cache C(D). The acquired shape enters the
        # observation ledger while row payloads remain passive.
        engine = DatasetAcquisitionEngine(self.state_root, workspace=self.workspace)
        artifact, artifact_path, manifest_path = engine.build_and_write(
            dataset_id=str(task.payload.get("dataset_id", "")),
            dataset_path=task.payload.get("dataset_path"),
            source_kind=str(task.payload.get("source_kind", "hf_dataset_viewer")),
            config=str(task.payload.get("config", "")),
            split=str(task.payload.get("split", "")),
            byte_budget=int(task.payload.get("byte_budget", 500_000)),
            max_json_bytes=int(task.payload.get("max_json_bytes", 200_000)),
            max_parquet_footers=int(task.payload.get("max_parquet_footers", 1)),
            max_footer_bytes=int(task.payload.get("max_footer_bytes", 131_072)),
            preview_rows=int(task.payload.get("preview_rows", 10)),
            passive_chunk_size=int(task.payload.get("passive_chunk_size", 65_536)),
            max_local_files=int(task.payload.get("max_local_files", 8)),
            max_local_bytes=int(task.payload.get("max_local_bytes", 2_000_000)),
        )
        bounded = bool(artifact.metrics.get("bounded", 0))
        observation_payload = {
            "artifact_id": artifact.artifact_id,
            "dataset_id": artifact.dataset_id,
            "config": artifact.config,
            "split": artifact.split,
            "schema_digest": artifact.schema_digest,
            "schema_columns": [column.summary() for column in artifact.schema_columns],
            "metrics": artifact.metrics,
        }
        signature = shape_signature(canonical_json(observation_payload))
        observation = ObservationRecord(
            source=f"{artifact.source_kind}:{artifact.dataset_id}:{artifact.config}:{artifact.split}",
            kind="dataset",
            signature=signature,
            metrics=signature_metrics(signature),
            preview=canonical_json(observation_payload)[:240],
        )
        known_observation_keys = {observation_fingerprint(row) for row in self.ledger.load_observations()}
        observation_added = 0
        if observation_fingerprint(observation.summary(include_id=False)) not in known_observation_keys:
            self.ledger.append_observation(observation)
            observation_added = 1
        followups = (
            TaskNode(
                objective="Persist acquired dataset schema/sample/footer cache into metadata/header VL seeds",
                task_family="metadata_channel_persistence",
                priority=1.08,
                evidence_target="bounded",
                parent_ids=(str(task.task_id),),
                payload={
                    "source": "dataset_acquisition",
                    "artifact_id": artifact.artifact_id,
                    "manifest": str(manifest_path),
                },
            ),
            TaskNode(
                objective="Map acquired dataset schema into codonic quine transform memory",
                task_family="codonic_quine_mapping",
                priority=1.07,
                evidence_target="bounded",
                parent_ids=(str(task.task_id),),
                payload={
                    "ground_result": {
                        "kind": "dataset_acquisition",
                        "artifact_id": artifact.artifact_id,
                        "path": str(artifact_path),
                        "dataset_id": artifact.dataset_id,
                        "config": artifact.config,
                        "split": artifact.split,
                        "schema_digest": artifact.schema_digest,
                    },
                    "logical_operation": "dataset_schema_sample_footer_transform_space_ground",
                    "intention": "navigate external dataset schema, sample, and parquet-footer transforms as passive VL memory",
                    "proof_status": "bounded" if bounded else "heuristic",
                    "base_chain": ("h2", "f4", "rs", "cr", "id"),
                    "transform_codons": ("ds", "sc", "rw", "ft", "pk", "md"),
                    "max_depth": 2,
                },
            ),
            TaskNode(
                objective="Rebuild self-model after dataset acquisition capability proof",
                task_family="self_model",
                priority=1.04,
                evidence_target="bounded",
                parent_ids=(str(task.task_id),),
                payload={"source": "dataset_acquisition", "artifact_id": artifact.artifact_id},
            ),
        )
        action = ActionRecord(
            task_id=str(task.task_id),
            kind="dataset_acquisition",
            status="bounded" if bounded else "heuristic",
            command="DatasetAcquisitionEngine.build_and_write()",
            output={
                "path": str(artifact_path),
                "manifest": str(manifest_path),
                "artifact": artifact.summary(),
                "observation_added": observation_added,
                "generated_task_count": len(followups),
            },
            metrics={**dict(artifact.metrics), "observation_added": observation_added},
        )
        return action, followups if bounded else followups[:1]

    def _execute_dataset_shape_compression(self, task: TaskNode) -> tuple[ActionRecord, tuple[TaskNode, ...]]:
        # Math: dataset shape compression maps acquisition artifact A to a
        # smaller atom/transform/law/splat basis S(A), preserving external data
        # as passive coordinates instead of active row materialization.
        engine = DatasetShapeCompressionEngine(self.state_root, workspace=self.workspace)
        artifact, artifact_path, manifest_path = engine.build_and_write(
            acquisition_artifact_path=task.payload.get("acquisition_artifact_path"),
            max_sample_rows=int(task.payload.get("max_sample_rows", 8)),
            include_information_splats=bool(task.payload.get("include_information_splats", True)),
        )
        bounded = bool(artifact.metrics.get("bounded", 0))
        followups = (
            TaskNode(
                objective="Persist dataset shape-compression transform basis into metadata/header VL seeds",
                task_family="metadata_channel_persistence",
                priority=1.07,
                evidence_target="bounded",
                parent_ids=(str(task.task_id),),
                payload={
                    "source": "dataset_shape_compression",
                    "artifact_id": artifact.artifact_id,
                    "manifest": str(manifest_path),
                },
            ),
            TaskNode(
                objective="Couple dataset shape-compression artifact into model/VL operation basis",
                task_family="model_vl_compression",
                priority=1.08,
                evidence_target="bounded",
                parent_ids=(str(task.task_id),),
                payload={
                    "source": "dataset_shape_compression",
                    "model_name": f"dataset_shape_bridge_{artifact.dataset_id}".replace("/", "__"),
                    "architecture": ("transformer", "attention", "linear", "dataset_shape"),
                    "precision": "dataset_shape_conditioned_finite_kernel",
                    "dataset_shape_artifact_path": str(artifact_path),
                    "input_bits": int(task.payload.get("model_input_bits", 6)),
                    "output_bits": int(task.payload.get("model_output_bits", 2)),
                },
            ),
            TaskNode(
                objective="Map dataset shape-compression transforms into codonic quine memory",
                task_family="codonic_quine_mapping",
                priority=1.06,
                evidence_target="bounded",
                parent_ids=(str(task.task_id),),
                payload={
                    "ground_result": {
                        "kind": "dataset_shape_compression",
                        "artifact_id": artifact.artifact_id,
                        "path": str(artifact_path),
                        "source_artifact_id": artifact.source_artifact_id,
                        "schema_digest": artifact.schema_digest,
                        "transform_digest": artifact.transform_digest,
                    },
                    "logical_operation": "dataset_shape_transform_basis_ground",
                    "intention": "navigate dataset schema, sample row, passive footer, and information density transforms",
                    "proof_status": "bounded" if bounded else "heuristic",
                    "base_chain": ("h2", "f4", "rs", "cr", "id"),
                    "transform_codons": ("ds", "sh", "rw", "ft", "sp", "iv"),
                    "max_depth": 2,
                },
            ),
            TaskNode(
                objective="Rebuild self-model after dataset shape-compression proof",
                task_family="self_model",
                priority=1.03,
                evidence_target="bounded",
                parent_ids=(str(task.task_id),),
                payload={"source": "dataset_shape_compression", "artifact_id": artifact.artifact_id},
            ),
        )
        action = ActionRecord(
            task_id=str(task.task_id),
            kind="dataset_shape_compression",
            status="bounded" if bounded else "heuristic",
            command="DatasetShapeCompressionEngine.build_and_write()",
            output={
                "path": str(artifact_path),
                "manifest": str(manifest_path),
                "artifact": artifact.summary(),
                "generated_task_count": len(followups),
            },
            metrics=dict(artifact.metrics),
        )
        return action, followups if bounded else followups[:1]

    def _execute_pretrained_model_ingestion(self, task: TaskNode) -> tuple[ActionRecord, tuple[TaskNode, ...]]:
        # Math: pretrained-model ingestion maps model folder M to passive
        # blocks B and layer graph G; compression can then operate over (B,G)
        # without loading dense tensors into active context.
        model_path = task.payload.get("model_path")
        if not model_path:
            action = ActionRecord(
                task_id=str(task.task_id),
                kind="pretrained_model_ingestion",
                status="failed",
                command="PretrainedModelIngestionEngine.build_and_write(<missing>)",
                output={"reason": "missing model_path"},
                metrics={},
            )
            return action, ()
        engine = PretrainedModelIngestionEngine(self.state_root, workspace=self.workspace)
        artifact, artifact_path, manifest_path = engine.build_and_write(
            model_path=model_path,
            chunk_size=int(task.payload.get("chunk_size", 1_048_576)),
            max_blocks_per_file=int(task.payload.get("max_blocks_per_file", 4096)),
        )
        bounded = bool(artifact.metrics.get("bounded", 0))
        followups = (
            TaskNode(
                objective="Compress ingested pretrained model through VL/CHIP operation basis",
                task_family="model_vl_compression",
                priority=1.25,
                evidence_target="bounded",
                parent_ids=(str(task.task_id),),
                payload={
                    "source": "pretrained_model_ingestion",
                    "model_name": str(task.payload.get("model_name", Path(str(model_path)).name or "pretrained_model")),
                    "model_path": str(model_path),
                    "architecture": artifact.architecture_terms,
                    "parameter_count": int(artifact.metrics.get("parameter_count_estimate", 0)),
                    "precision": str(task.payload.get("precision", artifact.config.get("torch_dtype", "unknown"))),
                    "ingestion_artifact_path": str(artifact_path),
                    "input_bits": int(task.payload.get("input_bits", 6)),
                    "output_bits": int(task.payload.get("output_bits", 2)),
                },
            ),
            TaskNode(
                objective="Persist ingested pretrained-model passive memory into metadata/header VL seeds",
                task_family="metadata_channel_persistence",
                priority=1.06,
                evidence_target="bounded",
                parent_ids=(str(task.task_id),),
                payload={"source": "pretrained_model_ingestion", "artifact_id": artifact.artifact_id},
            ),
        )
        action = ActionRecord(
            task_id=str(task.task_id),
            kind="pretrained_model_ingestion",
            status="bounded" if bounded else "heuristic",
            command="PretrainedModelIngestionEngine.build_and_write()",
            output={
                "path": str(artifact_path),
                "manifest": str(manifest_path),
                "artifact": artifact.summary(),
                "generated_task_count": len(followups),
            },
            metrics=dict(artifact.metrics),
        )
        return action, followups if bounded else followups[:1]

    def _execute_shape_pressure_reduction(self, task: TaskNode) -> tuple[ActionRecord, tuple[TaskNode, ...]]:
        # Math: shape-pressure reduction maps observation pressure P into a set
        # of reusable laws L, then records residual pressure P - gain(L).
        observations = self.ledger.load_observations()
        engine = ShapePressureReducer(self.state_root)
        artifact, artifact_path, manifest_path = engine.build_and_write(observations)
        followups = (
            TaskNode(
                objective="Rebuild self-model after shape-pressure reduction",
                task_family="self_model",
                priority=1.05,
                evidence_target="bounded",
                parent_ids=(str(task.task_id),),
                payload={
                    "source": "shape_pressure_reduction",
                    "shape_law_artifact": str(artifact.artifact_id),
                    "pressure_before": artifact.pressure_before,
                    "pressure_after": artifact.residual_pressure_estimate,
                },
            ),
        )
        action = ActionRecord(
            task_id=str(task.task_id),
            kind="shape_pressure_reduction",
            status="bounded" if artifact.laws else "heuristic",
            command="ShapePressureReducer.build_and_write()",
            output={
                "artifact": artifact.summary(),
                "path": str(artifact_path),
                "manifest": str(manifest_path),
            },
            metrics={
                "law_count": len(artifact.laws),
                "pressure_before": artifact.pressure_before,
                "pressure_after": artifact.residual_pressure_estimate,
                "coverage_ratio": artifact.coverage_ratio,
            },
        )
        return action, followups if artifact.laws else ()

    def _execute_self_model(self, task: TaskNode) -> tuple[ActionRecord, tuple[TaskNode, ...]]:
        # Math: self-model execution maps ledgers L into artifact A, then maps
        # residual gaps G(A) into machine-first follow-up tasks.
        tasks = self.ledger.load_tasks()
        observations = self.ledger.load_observations()
        actions = self.ledger.load_actions()
        cycles = self.ledger.load_cycles()
        engine = SelfModelEngine(self.state_root)
        artifact = engine.build(tasks=tasks, observations=observations, actions=actions, cycles=cycles)
        path = engine.write_artifact(artifact)
        followups = tasks_from_self_model_gaps(task, artifact.gaps)
        action = ActionRecord(
            task_id=str(task.task_id),
            kind="self_model",
            status="bounded",
            command="SelfModelEngine.build()",
            output={
                "path": str(path),
                "artifact": artifact.summary(),
                "routed_from": task.task_family,
            },
            metrics={**dict(artifact.metrics), "generated_task_count": len(followups)},
        )
        return action, followups

    def _execute_present_attention_index(self, task: TaskNode) -> tuple[ActionRecord, tuple[TaskNode, ...]]:
        # Math: present-attention indexing maps ledgers and law memory into an
        # open route distribution, then emits at most one selected route task.
        tasks = self.ledger.load_tasks()
        observations = self.ledger.load_observations()
        actions = self.ledger.load_actions()
        cycles = self.ledger.load_cycles()
        self_model_engine = SelfModelEngine(self.state_root)
        engine = PresentAttentionIndex(self.state_root)
        artifact = engine.build(
            parent=task,
            tasks=tasks,
            observations=observations,
            actions=actions,
            cycles=cycles,
            capability_manifest=self_model_engine.load_capability_manifest(),
            shape_law_manifest=self_model_engine.load_shape_law_manifest(),
        )
        path = engine.write_artifact(artifact)
        followup = engine.followup_from_artifact(task, artifact)
        followups = () if followup is None else (followup,)
        selected = artifact.selected_route
        action = ActionRecord(
            task_id=str(task.task_id),
            kind="present_attention_index",
            status="bounded",
            command="PresentAttentionIndex.build()",
            output={
                "path": str(path),
                "artifact": artifact.summary(),
                "selected_route": selected.summary() if selected is not None else None,
                "generated_task_count": len(followups),
            },
            metrics={
                "completion": artifact.completion,
                "null_mass": artifact.null_mass,
                "entropy": artifact.entropy,
                "route_count": len(artifact.routes),
                "generated_task_count": len(followups),
            },
        )
        return action, followups

    def _execute_gap_task_planner(self, task: TaskNode) -> tuple[ActionRecord, tuple[TaskNode, ...]]:
        # Math: gap-task planning converts explicit self-model gaps into scoped
        # tasks, ensuring operator continuity over bounded evidence rather than
        # blindly echoing weak actions.
        actions = self.ledger.load_actions()
        weak = [action for action in actions if action.get("status") in {"failed", "heuristic"}]
        manifest = SelfModelEngine(self.state_root).load_capability_manifest()
        tasks = list(tasks_from_weak_actions(task, weak, manifest))
        include_missing_structure = bool(task.payload.get("include_missing_structure") or not weak)
        if include_missing_structure:
            # Math: missing-structure reconstruction is orthogonal to weak
            # action promotion, so it is only added when the weak residual is
            # empty or the caller explicitly asks to inspect structure gaps.
            tasks.extend(tasks_from_missing_structure(task, self.workspace))
        action = ActionRecord(
            task_id=str(task.task_id),
            kind="gap_task_planner",
            status="heuristic",
            command="plan_gap_tasks()",
            output={"weak_action_count": len(weak), "generated_task_count": len(tasks)},
            metrics={"frontier_size": len(tasks)},
        )
        return action, tuple(tasks)

    def _execute_code_synthesis(self, task: TaskNode) -> tuple[ActionRecord, tuple[TaskNode, ...]]:
        # Math: code synthesis maps task evidence E to a proposal P, then maps P
        # through acceptance tests into proof receipt Q(P).
        observations = self.ledger.load_observations()
        actions = self.ledger.load_actions()
        engine = CodeSynthesisEngine(self.workspace, self.state_root)
        proposal = engine.propose(task, observations=observations, actions=actions)
        proof = engine.verify(proposal, self.tools)
        artifact_refs = engine.write_artifacts(proposal, proof)
        action = ActionRecord(
            task_id=str(task.task_id),
            kind="code_synthesis",
            status=proof.status,
            command="CodeSynthesisEngine.propose_and_verify()",
            output={"proposal": proposal.summary(), "proof": proof.summary(), "artifact_refs": artifact_refs},
            metrics=proof.metrics,
        )
        return action, ()

    def _execute_patch_job(self, task: TaskNode) -> tuple[ActionRecord, tuple[TaskNode, ...]]:
        # Math: patch-job execution maps explicit operation plans to applied
        # file deltas plus verification receipts; absent operations stay
        # heuristic and do not mutate files.
        engine = PatchApplicationEngine(self.workspace, self.state_root)
        plan = engine.plan_from_task(task)
        receipt = engine.apply_and_verify(plan, self.tools)
        artifact_refs = engine.write_artifacts(plan, receipt)
        action = ActionRecord(
            task_id=str(task.task_id),
            kind="patch_job",
            status=receipt.status,
            command="PatchApplicationEngine.apply_and_verify()",
            output={
                "plan": plan.summary(),
                "implementation": receipt.summary(),
                "artifact_refs": task.payload.get("artifact_refs", {}),
                "patch_artifacts": artifact_refs,
            },
            metrics={**dict(receipt.metrics), "fingerprint": task_fingerprint(task)},
        )

        followups: list[TaskNode] = []
        if receipt.status == "failed":
            errors = [r.error for r in receipt.file_receipts if r.error]
            cmd_errors = [c.stderr_tail or c.error for c in receipt.command_receipts if not c.ok]
            followups.append(
                TaskNode(
                    objective=f"Fix patch failures for proposal {plan.proposal_id}",
                    task_family="code_synthesis",
                    priority=1.15,  # Higher priority to fix errors
                    evidence_target="bounded",
                    parent_ids=(str(task.task_id),),
                    payload={
                        "module": "patch_failure_remediation",
                        "proposal_id": plan.proposal_id,
                        "failed_plan": plan.summary(),
                        "errors": errors + cmd_errors,
                        "files": [op.path for op in plan.operations],
                    },
                )
            )

        return action, tuple(followups)

    def _execute_internet_research(self, task: TaskNode) -> tuple[ActionRecord, tuple[TaskNode, ...]]:
        # Math: internet research maps URL bytes into a bounded observation,
        # then projects parseable feeds into structured paper-node memory.
        url = str(task.payload.get("url", ""))
        if not url:
            action = ActionRecord(
                task_id=str(task.task_id),
                kind="internet_research",
                status="failed",
                command="fetch_url(<missing>)",
                output={"reason": "missing url"},
                metrics={},
            )
            return action, ()
        result = self.tools.fetch_url(url)
        external_output: dict[str, Any] = {}
        followups: tuple[TaskNode, ...] = ()
        if result.ok:
            text = str(result.output.get("text", ""))
            signature = shape_signature(text)
            observation = ObservationRecord(
                source=url,
                kind="url",
                signature=signature,
                metrics=signature_metrics(signature),
                preview=text[:240],
            )
            known_observation_keys = {observation_fingerprint(row) for row in self.ledger.load_observations()}
            if observation_fingerprint(observation.summary(include_id=False)) not in known_observation_keys:
                self.ledger.append_observation(observation)
            structurer = ExternalResearchStructurer(self.state_root)
            artifact, artifact_path, manifest_path = structurer.build_and_write(
                source_url=url,
                content_type=str(result.output.get("content_type", "")),
                text=text,
            )
            followups = structurer.followups(task, artifact)
            external_output = {
                "artifact": artifact.summary(),
                "path": str(artifact_path),
                "manifest": str(manifest_path),
            }
        action = ActionRecord(
            task_id=str(task.task_id),
            kind="internet_research",
            status="heuristic" if result.ok else "failed",
            command=f"fetch_url({url})",
            output={**result.summary(), "external_research": external_output, "generated_task_count": len(followups)},
            metrics={
                "bytes": result.output.get("bytes", 0),
                "paper_count": external_output.get("artifact", {}).get("metrics", {}).get("paper_count", 0),
                "selected_paper_count": external_output.get("artifact", {}).get("metrics", {}).get("selected_count", 0),
                "generated_task_count": len(followups),
            },
        )
        return action, followups

    def _execute_note(self, task: TaskNode) -> tuple[ActionRecord, tuple[TaskNode, ...]]:
        # Math: a note action preserves unresolved tasks as heuristic evidence
        # instead of silently dropping them from the frontier.
        action = ActionRecord(
            task_id=str(task.task_id),
            kind="note",
            status="heuristic",
            command="record_unimplemented_task_family",
            output={"objective": task.objective, "task_family": task.task_family},
            metrics={},
        )
        return action, ()

    def _execute_workspace_reconstruction(self, task: TaskNode) -> tuple[ActionRecord, tuple[TaskNode, ...]]:
        # Math: reconstruction maps missing directory coordinates into physical
        # workspace skeletons + audit artifacts.
        directory = str(task.payload.get("directory", ""))
        purpose = str(task.payload.get("purpose", ""))
        if not directory:
            return ActionRecord(task_id=str(task.task_id), kind="workspace_reconstruction", status="failed", command="reconstruct(<missing>)"), ()

        engine = WorkspaceReconstructor(self.workspace, self.state_root)
        result = engine.reconstruct(directory, purpose)
        path = engine.write_artifact(result)

        action = ActionRecord(
            task_id=str(task.task_id),
            kind="workspace_reconstruction",
            status="bounded",
            command=f"WorkspaceReconstructor.reconstruct({directory})",
            output={**result, "artifact": str(path)},
            metrics={"files_created": len(result.get("files_created", []))},
        )
        return action, ()

    def status(self) -> dict[str, Any]:
        # Math: status is a finite projection of latest task rows and complete
        # observation/action/cycle counts.
        tasks = self.ledger.load_tasks()
        observations = self.ledger.load_observations()
        actions = self.ledger.load_actions()
        cycles = self.ledger.load_cycles()
        pending = [task for task in tasks if task.status == "pending"]
        status_counts: dict[str, int] = {}
        for task in tasks:
            status_counts[task.status] = status_counts.get(task.status, 0) + 1
        return {
            "workspace": str(self.workspace),
            "state_root": str(self.state_root),
            "task_count": len(tasks),
            "pending_count": len(pending),
            "observation_count": len(observations),
            "action_count": len(actions),
            "cycle_count": len(cycles),
            "task_status_counts": status_counts,
            "semantic_frontier_count": len({task_fingerprint(task) for task in pending}),
            "next_frontier": [scored.summary() for scored in self.scheduler.select(tasks, completed=actions)],
        }

    def write_status(self) -> Path:
        # Math: write the current latest-state projection so humans and future
        # operators can reopen state in O(1) file reads.
        return self.ledger.write_status(self.status())

    def export_status_json(self) -> str:
        # Math: CLI export uses the same canonical JSON normal form as ledgers.
        return canonical_json(self.status())
