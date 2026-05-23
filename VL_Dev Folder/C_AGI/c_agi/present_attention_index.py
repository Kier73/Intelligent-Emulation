"""Present-attention routing over operator state.

This module is not a UI surface. It is a compact machine index that lets the
operator route from current evidence without rereading the whole workspace.
"""

from __future__ import annotations

import json
import math
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

from .frontier import task_fingerprint
from .self_model import evidence_vector
from .shape import tokenize
from .shape_reducer import SHAPE_LAW_MANIFEST
from .types import TaskNode, canonical_json, jsonable, stable_id, utc_now


PRESENT_ATTENTION_DIR = "present_attention"
DEFAULT_NULL_LOGIT = -0.35
EXTERNAL_RESEARCH_URL = (
    "https://export.arxiv.org/api/query?"
    "search_query=all:minimum%20description%20length%20AND%20all:intelligence"
    "&start=0&max_results=5"
)


def _counter_from_terms(terms: Sequence[str], *, weight: float = 1.0) -> Counter[str]:
    # Math: a term sequence maps to vector v where v_i = weight * count(term_i).
    counts: Counter[str] = Counter()
    for term in terms:
        token = str(term).strip().lower()
        if token:
            counts[token] += float(weight)
    return counts


def _counter_from_value(value: Any, *, weight: float = 1.0) -> Counter[str]:
    # Math: arbitrary state is projected to canonical JSON, then tokenized into
    # a sparse vector so heterogeneous evidence can share one dot-product space.
    return _counter_from_terms(tokenize(canonical_json(value)), weight=weight)


def _merge_counters(*counters: Counter[str]) -> Counter[str]:
    # Math: vector union is sparse addition, v = sum_i v_i, preserving repeated
    # evidence as larger coordinates.
    merged: Counter[str] = Counter()
    for counter in counters:
        for key, value in counter.items():
            merged[key] += float(value)
    return merged


def _cosine(left: Mapping[str, float], right: Mapping[str, float]) -> float:
    # Math: cos(a,b) = <a,b> / (||a|| ||b||), giving scale-invariant alignment.
    if not left or not right:
        return 0.0
    if len(left) > len(right):
        left, right = right, left
    dot = sum(float(value) * float(right.get(key, 0.0)) for key, value in left.items())
    left_norm = math.sqrt(sum(float(value) ** 2 for value in left.values()))
    right_norm = math.sqrt(sum(float(value) ** 2 for value in right.values()))
    denom = left_norm * right_norm
    if denom <= 1e-12:
        return 0.0
    return float(dot / denom)


def _open_softmax(logits: Sequence[float], *, null_logit: float) -> tuple[tuple[float, ...], float]:
    # Math: w_i = exp(s_i)/(sum_j exp(s_j)+exp(null)); completion C=sum_i w_i.
    if not logits:
        return (), 0.0
    max_logit = max(max(logits), float(null_logit))
    exps = [math.exp(float(logit) - max_logit) for logit in logits]
    null_mass = math.exp(float(null_logit) - max_logit)
    total = sum(exps) + null_mass
    if total <= 1e-12:
        return tuple(0.0 for _ in logits), 0.0
    weights = tuple(float(value / total) for value in exps)
    return weights, float(sum(weights))


def _open_entropy(weights: Sequence[float], completion: float) -> float:
    # Math: H_open = -sum_i w_i log2(w_i) - (1-C)log2(1-C).
    entropy = 0.0
    for weight in weights:
        if weight > 1e-15:
            entropy -= float(weight) * math.log2(float(weight))
    null_mass = max(0.0, 1.0 - float(completion))
    if null_mass > 1e-15:
        entropy -= null_mass * math.log2(null_mass)
    return float(entropy)


def _latest_by_created(rows: Sequence[Mapping[str, Any]]) -> Mapping[str, Any]:
    # Math: latest row is the maximal chronological coordinate in an
    # append-only manifest, with the empty row as identity for absent input.
    if not rows:
        return {}
    return max(rows, key=lambda row: str(row.get("created_at", "")))


def _shape_law_terms(artifact: Mapping[str, Any], *, limit: int = 64) -> Counter[str]:
    # Math: shape-law terms are weighted by support and estimated gain, so
    # repeated high-gain laws become stronger present keys.
    counts: Counter[str] = Counter()
    laws = artifact.get("laws", ())
    if not isinstance(laws, Sequence) or isinstance(laws, (str, bytes)):
        return counts
    for law in laws:
        if not isinstance(law, Mapping):
            continue
        support = max(float(law.get("support", 1.0)), 1.0)
        gain = max(float(law.get("estimated_gain", 0.0)), 0.0)
        term_weight = math.log1p(support) * math.log1p(gain) / 24.0
        for key in ("top_tokens", "top_bigrams", "top_trigrams"):
            for item in law.get(key, ())[:limit]:
                if isinstance(item, Sequence) and not isinstance(item, (str, bytes)) and item:
                    counts[str(item[0]).lower()] += term_weight
    return counts


def _action_kind_counts(actions: Sequence[Mapping[str, Any]]) -> Counter[str]:
    # Math: action kind counts estimate route frequency, forming the empirical
    # prior used to penalize repeated no-new-information routes.
    counts: Counter[str] = Counter()
    for action in actions:
        counts[str(action.get("kind", ""))] += 1.0
    return counts


def _steps_since_kind(actions: Sequence[Mapping[str, Any]], kind: str) -> int:
    # Math: route staleness is the distance from the right edge of the action
    # sequence to the most recent matching action kind.
    for offset, action in enumerate(reversed(actions), start=0):
        if str(action.get("kind", "")) == kind:
            return offset
    return len(actions) + 1


@dataclass(frozen=True)
class PresentRoute:
    """One route candidate after present-attention scoring."""

    name: str
    task_family: str
    objective: str
    payload: Mapping[str, Any]
    key_terms: tuple[str, ...]
    base_logit: float
    present_alignment: float
    reflexive_weight: float
    open_weight: float
    completion: float
    reason: str
    route_id: str | None = None

    def __post_init__(self) -> None:
        # Math: route identity hashes semantic task coordinates and key terms,
        # excluding volatile scores so replayed candidates keep one address.
        if self.route_id is None:
            object.__setattr__(
                self,
                "route_id",
                stable_id(
                    "presentroute",
                    {
                        "name": self.name,
                        "task_family": self.task_family,
                        "objective": self.objective,
                        "payload": self.payload,
                        "key_terms": self.key_terms,
                    },
                ),
            )

    def as_task(self, parent: TaskNode) -> TaskNode:
        # Math: route-to-task maps the selected route coordinate back into the
        # scheduler task space while preserving the attention score as payload.
        payload = dict(self.payload)
        payload.update(
            {
                "source": "present_attention_index",
                "present_route_id": self.route_id,
                "present_attention_weight": self.open_weight,
                "present_completion": self.completion,
            }
        )
        return TaskNode(
            objective=self.objective,
            task_family=self.task_family,
            priority=max(0.6, 1.0 + float(self.open_weight)),
            evidence_target=(
                "bounded"
                if self.task_family in {"workspace_map", "shape_pressure_reduction", "self_model", "metadata_channel_persistence"}
                else "heuristic"
            ),
            parent_ids=(str(parent.task_id),),
            payload=payload,
        )

    def summary(self, *, include_id: bool = True) -> dict[str, Any]:
        # Math: route summary is the finite scored candidate vector.
        data = {
            "name": self.name,
            "task_family": self.task_family,
            "objective": self.objective,
            "payload": jsonable(self.payload),
            "key_terms": list(self.key_terms),
            "base_logit": float(self.base_logit),
            "present_alignment": float(self.present_alignment),
            "reflexive_weight": float(self.reflexive_weight),
            "open_weight": float(self.open_weight),
            "completion": float(self.completion),
            "reason": self.reason,
        }
        if include_id:
            data["route_id"] = self.route_id
        return data


@dataclass(frozen=True)
class PresentAttentionArtifact:
    """Machine-readable attention index over current operator routes."""

    query_terms: tuple[str, ...]
    present_terms: tuple[str, ...]
    routes: tuple[PresentRoute, ...]
    selected_route_id: str
    completion: float
    null_mass: float
    entropy: float
    iterations: int
    created_at: str = field(default_factory=utc_now)
    artifact_id: str | None = None

    def __post_init__(self) -> None:
        # Math: artifact identity hashes query, present key, and route weights
        # while excluding chronology so repeated state reopens one coordinate.
        if self.artifact_id is None:
            payload = self.summary(include_id=False)
            payload.pop("created_at", None)
            object.__setattr__(self, "artifact_id", stable_id("presentidx", payload))

    @property
    def selected_route(self) -> PresentRoute | None:
        # Math: selected route is argmax over open weights, addressed by id so
        # downstream tasks do not depend on list order.
        for route in self.routes:
            if route.route_id == self.selected_route_id:
                return route
        return None

    def summary(self, *, include_id: bool = True) -> dict[str, Any]:
        # Math: the artifact summary is the replayable routing certificate.
        data = {
            "query_terms": list(self.query_terms),
            "present_terms": list(self.present_terms),
            "routes": [route.summary() for route in self.routes],
            "selected_route_id": self.selected_route_id,
            "completion": float(self.completion),
            "null_mass": float(self.null_mass),
            "entropy": float(self.entropy),
            "iterations": int(self.iterations),
            "created_at": self.created_at,
        }
        if include_id:
            data["artifact_id"] = self.artifact_id
        return data


class PresentAttentionIndex:
    """Build a present-attention route index from ledgers and law artifacts."""

    def __init__(self, state_root: str | Path) -> None:
        # Math: state_root fixes the memory coordinate; present_attention/ is
        # the materialized routing-index space.
        self.state_root = Path(state_root).resolve()
        self.root = self.state_root / PRESENT_ATTENTION_DIR
        self.root.mkdir(parents=True, exist_ok=True)

    def load_shape_law_manifest(self) -> tuple[Mapping[str, Any], ...]:
        # Math: the shape-law manifest is a finite coverage sequence; absent or
        # malformed rows project to the empty sequence.
        path = self.state_root / SHAPE_LAW_MANIFEST
        if not path.exists():
            return ()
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
        return tuple(rows)

    def load_latest_shape_laws(self, manifest: Sequence[Mapping[str, Any]] | None = None) -> Mapping[str, Any]:
        # Math: latest laws are selected by maximum observation coverage first,
        # then by chronology, matching self-model coverage semantics.
        rows = tuple(manifest) if manifest is not None else self.load_shape_law_manifest()
        if not rows:
            return {}
        latest = max(rows, key=lambda row: (int(row.get("observation_count", 0)), str(row.get("created_at", ""))))
        path_text = str(latest.get("path", "")).strip()
        if not path_text:
            return {}
        path = Path(path_text)
        if not path.exists() or not path.is_file():
            return {}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {}
        return data if isinstance(data, Mapping) else {}

    def load_recent_artifacts(self, *, limit: int = 8) -> tuple[Mapping[str, Any], ...]:
        # Math: recent present-attention artifacts are the rightmost route
        # history window H_t used to estimate loop pressure.
        if not self.root.exists():
            return ()
        files = sorted(self.root.glob("*.present_attention.json"), key=lambda path: path.stat().st_mtime, reverse=True)
        rows: list[Mapping[str, Any]] = []
        for path in files[: max(0, int(limit))]:
            try:
                row = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                continue
            if isinstance(row, Mapping):
                rows.append(row)
        return tuple(rows)

    def _route_history_pressure(self, recent_artifacts: Sequence[Mapping[str, Any]]) -> Mapping[str, Any]:
        # Math: loop pressure is max_route_count / |H| over selected route
        # families in the recent artifact window.
        selected_families: list[str] = []
        for artifact in recent_artifacts:
            selected_id = str(artifact.get("selected_route_id", ""))
            routes = artifact.get("routes", ())
            if not isinstance(routes, Sequence) or isinstance(routes, (str, bytes)):
                continue
            for route in routes:
                if isinstance(route, Mapping) and str(route.get("route_id", "")) == selected_id:
                    selected_families.append(str(route.get("task_family", "")))
                    break
        counts = Counter(family for family in selected_families if family)
        if not counts:
            return {"loop_family": "", "loop_count": 0, "loop_pressure": 0.0}
        family, count = counts.most_common(1)[0]
        return {
            "loop_family": family,
            "loop_count": int(count),
            "loop_pressure": float(max(0, count - 1) / max(len(selected_families), 1)),
        }

    def _query_vector(
        self,
        *,
        parent: TaskNode,
        tasks: Sequence[TaskNode],
        observations: Sequence[Mapping[str, Any]],
        actions: Sequence[Mapping[str, Any]],
        cycles: Sequence[Mapping[str, Any]],
        capability_manifest: Sequence[Mapping[str, Any]],
        shape_law_manifest: Sequence[Mapping[str, Any]],
    ) -> Counter[str]:
        # Math: query q is the weighted sum of current task request, evidence
        # vector residuals, latest action, and manifest state.
        vector = evidence_vector(tasks, observations, actions, cycles, capability_manifest, shape_law_manifest)
        route_history = self._route_history_pressure(self.load_recent_artifacts())
        latest_action = actions[-1] if actions else {}
        status_counts = dict(vector.get("action_status_counts", {}))
        query = _merge_counters(
            _counter_from_value(parent.objective, weight=2.0),
            _counter_from_value(parent.payload, weight=1.2),
            _counter_from_value(vector, weight=0.6),
            _counter_from_value(latest_action, weight=0.5),
        )
        if int(vector.get("semantic_frontier_count", 0)) <= 1:
            query.update(_counter_from_terms(("frontier", "exhaustion", "route", "next", "self_model"), weight=3.0))
        if float(vector.get("shape_law_residual_pressure", 0.0)) > 1.0 or float(vector.get("shape_law_coverage_ratio", 0.0)) < 1.0:
            query.update(_counter_from_terms(("shape", "pressure", "reduction", "law", "compression"), weight=3.0))
        heuristic_count = int(status_counts.get("heuristic", 0))
        bounded_count = int(status_counts.get("bounded", 0)) + int(status_counts.get("exact", 0))
        if heuristic_count > bounded_count:
            query.update(_counter_from_terms(("heuristic", "weak", "proof", "bounded", "gap_task_planner"), weight=3.0))
        if observations:
            query.update(_counter_from_terms(("observed", "shape", "law", "memory"), weight=1.0))
        if float(route_history.get("loop_pressure", 0.0)) > 0.0:
            query.update(_counter_from_terms(("loop", "external", "internet", "research", "data"), weight=3.0))
        return query

    def _present_vector(
        self,
        *,
        actions: Sequence[Mapping[str, Any]],
        shape_law_artifact: Mapping[str, Any],
        capability_manifest: Sequence[Mapping[str, Any]],
    ) -> Counter[str]:
        # Math: present key p is addressable memory: latest action plus current
        # shape-law terms and capability manifest modules.
        latest_action = actions[-1] if actions else {}
        manifest_terms = [str(row.get("module", "")) for row in capability_manifest if str(row.get("module", ""))]
        return _merge_counters(
            _counter_from_value(latest_action, weight=1.5),
            _shape_law_terms(shape_law_artifact, limit=24),
            _counter_from_terms(manifest_terms, weight=1.2),
        )

    def _candidate_templates(
        self,
        *,
        vector: Mapping[str, Any],
        actions: Sequence[Mapping[str, Any]],
        shape_law_artifact: Mapping[str, Any],
        route_history: Mapping[str, Any],
    ) -> tuple[Mapping[str, Any], ...]:
        # Math: candidate templates are the finite route basis K; scalar bias
        # terms encode residual pressure, staleness, and route repetition.
        kind_counts = _action_kind_counts(actions)
        latest_action = actions[-1] if actions else {}
        latest_kind = str(latest_action.get("kind", ""))
        observation_count = int(vector.get("observation_count", 0))
        pressure = float(vector.get("compression_pressure", 0.0))
        residual = float(vector.get("shape_law_residual_pressure", 0.0))
        coverage = float(vector.get("shape_law_coverage_ratio", 0.0))
        heuristic_ratio = float(vector.get("heuristic_action_ratio", 0.0))
        staleness_map = min(_steps_since_kind(actions, "workspace_map") / 8.0, 1.0)
        staleness_model = min(_steps_since_kind(actions, "self_model") / 4.0, 1.0)
        memory_complete = observation_count > 0 and coverage >= 1.0 and residual <= 1.0
        workspace_bias = (
            1.0
            if observation_count == 0
            else (-0.25 + 0.20 * staleness_map if memory_complete else 0.15 + 0.45 * staleness_map)
        )
        loop_pressure = float(route_history.get("loop_pressure", 0.0))
        external_bias = 0.10 + 0.75 * loop_pressure + (0.55 if memory_complete and latest_kind == "self_model" else 0.0)
        law_id = str(shape_law_artifact.get("artifact_id", ""))
        repeat_penalty = {
            "workspace_map": 0.05 * float(kind_counts.get("workspace_map", 0.0)),
            "context_compression": 0.04 * float(kind_counts.get("context_compression", 0.0)),
            "self_model": 0.04 * float(kind_counts.get("self_model", 0.0)),
            "shape_pressure_reduction": 0.06 * float(kind_counts.get("shape_pressure_reduction", 0.0)),
            "gap_task_planner": 0.04 * float(kind_counts.get("gap_task_planner", 0.0)),
            "internet_research": 0.08 * float(kind_counts.get("internet_research", 0.0)),
            "metadata_channel_persistence": 0.06 * float(kind_counts.get("metadata_channel_persistence", 0.0)),
        }
        pressure_ratio = min(residual / max(pressure, 1.0), 1.0)
        return (
            {
                "name": "workspace_refresh",
                "task_family": "workspace_map",
                "objective": "Refresh workspace evidence only when present index marks state stale",
                "payload": {"max_files": 128, "reason": "present_attention_staleness"},
                "terms": ("workspace", "observe", "file", "shape", "novelty", "refresh", "evidence"),
                "bias": workspace_bias - repeat_penalty["workspace_map"],
                "reason": "state has no observations or workspace evidence is stale",
            },
            {
                "name": "shape_law_reduce",
                "task_family": "shape_pressure_reduction",
                "objective": "Reduce unresolved shape pressure into reusable internal laws",
                "payload": {"reason": "present_attention_shape_pressure", "pressure": residual or pressure},
                "terms": ("shape", "pressure", "law", "compression", "simhash", "mdl", "reduction"),
                "bias": (1.2 * pressure_ratio + (0.5 if coverage < 1.0 else 0.0)) - repeat_penalty["shape_pressure_reduction"],
                "reason": "shape-law residual or incomplete coverage remains",
            },
            {
                "name": "self_model_rebuild",
                "task_family": "self_model",
                "objective": "Rebuild machine self-model from present attention route state",
                "payload": {"reason": "present_attention_self_model", "shape_law_artifact": law_id},
                "terms": ("self_model", "frontier", "gap", "capability", "recursive", "route", "state"),
                "bias": 0.25 + 0.35 * staleness_model - repeat_penalty["self_model"],
                "reason": "self-model is the present-state attractor for closed gaps",
            },
            {
                "name": "context_compress",
                "task_family": "context_compression",
                "objective": "Compress current operator evidence after present-attention routing",
                "payload": {"reason": "present_attention_context", "shape_law_artifact": law_id},
                "terms": ("context", "compression", "summary", "memory", "operator", "evidence"),
                "bias": (0.45 if latest_kind == "workspace_map" else 0.12) - repeat_penalty["context_compression"],
                "reason": "context memory should follow new workspace evidence",
            },
            {
                "name": "metadata_seed_persist",
                "task_family": "metadata_channel_persistence",
                "objective": "Persist compressed operator dataset into metadata/header VL seeds",
                "payload": {"reason": "present_attention_metadata_channel", "shape_law_artifact": law_id},
                "terms": ("metadata", "header", "seed", "channel", "dataset", "compression", "vl_cpu", "vl_gpu", "capsule"),
                "bias": (
                    0.18
                    + (0.35 if observation_count > 0 else -0.20)
                    + (0.28 if latest_kind in {"context_compression", "shape_pressure_reduction", "internet_research"} else 0.0)
                )
                - repeat_penalty["metadata_channel_persistence"],
                "reason": "compressed datasets should persist through metadata, headers, and VL seed channels",
            },
            {
                "name": "weak_route_promote",
                "task_family": "gap_task_planner",
                "objective": "Promote remaining weak operator routes using present-attention evidence",
                "payload": {"reason": "present_attention_weak_routes"},
                "terms": ("heuristic", "weak", "bounded", "proof", "gap_task_planner", "capability"),
                "bias": 0.8 * heuristic_ratio - repeat_penalty["gap_task_planner"],
                "reason": "weak evidence still occupies part of the action history",
            },
            {
                "name": "external_knowledge_ingest",
                "task_family": "internet_research",
                "objective": "Ingest external compression-intelligence research into operator memory",
                "payload": {
                    "reason": "present_attention_external_learning",
                    "url": EXTERNAL_RESEARCH_URL,
                    "loop_family": route_history.get("loop_family", ""),
                    "loop_pressure": loop_pressure,
                },
                "terms": ("external", "internet", "research", "data", "compression", "intelligence", "mdl", "arxiv"),
                "bias": external_bias - repeat_penalty["internet_research"],
                "reason": "closed internal route history should invite external data",
            },
        )

    def build(
        self,
        *,
        parent: TaskNode,
        tasks: Sequence[TaskNode],
        observations: Sequence[Mapping[str, Any]],
        actions: Sequence[Mapping[str, Any]],
        cycles: Sequence[Mapping[str, Any]],
        capability_manifest: Sequence[Mapping[str, Any]] = (),
        shape_law_manifest: Sequence[Mapping[str, Any]] = (),
        lambda_: float = 0.55,
        present_gamma: float = 0.65,
        null_logit: float = DEFAULT_NULL_LOGIT,
        max_iter: int = 32,
        tol: float = 1e-7,
    ) -> PresentAttentionArtifact:
        # Math: build solves vector present attention over candidate routes:
        # w* = open_softmax(S + gamma<p,K> + lambda*w*w), then selects argmax.
        shape_law_artifact = self.load_latest_shape_laws(shape_law_manifest)
        vector = evidence_vector(tasks, observations, actions, cycles, capability_manifest, shape_law_manifest)
        query = self._query_vector(
            parent=parent,
            tasks=tasks,
            observations=observations,
            actions=actions,
            cycles=cycles,
            capability_manifest=capability_manifest,
            shape_law_manifest=shape_law_manifest,
        )
        present = self._present_vector(
            actions=actions,
            shape_law_artifact=shape_law_artifact,
            capability_manifest=capability_manifest,
        )
        route_history = self._route_history_pressure(self.load_recent_artifacts())
        templates = self._candidate_templates(
            vector=vector,
            actions=actions,
            shape_law_artifact=shape_law_artifact,
            route_history=route_history,
        )
        key_vectors = [_counter_from_terms(tuple(template["terms"]), weight=1.0) for template in templates]
        base_logits = [
            _cosine(query, key_vector) + float(template.get("bias", 0.0))
            for template, key_vector in zip(templates, key_vectors)
        ]
        present_alignments = [_cosine(present, key_vector) for key_vector in key_vectors]
        weights, completion = _open_softmax(
            [base + present_gamma * align for base, align in zip(base_logits, present_alignments)],
            null_logit=null_logit,
        )
        iterations = 0
        for iterations in range(1, max(1, int(max_iter)) + 1):
            logits = [
                base + present_gamma * align + float(lambda_) * (float(weight) ** 2)
                for base, align, weight in zip(base_logits, present_alignments, weights)
            ]
            next_weights, next_completion = _open_softmax(logits, null_logit=null_logit)
            delta = sum(abs(float(left) - float(right)) for left, right in zip(weights, next_weights))
            weights, completion = next_weights, next_completion
            if delta < float(tol):
                break
        route_rows: list[PresentRoute] = []
        for template, base, align, weight in zip(templates, base_logits, present_alignments, weights):
            route_rows.append(
                PresentRoute(
                    name=str(template["name"]),
                    task_family=str(template["task_family"]),
                    objective=str(template["objective"]),
                    payload=dict(template.get("payload", {})),
                    key_terms=tuple(str(term) for term in template.get("terms", ())),
                    base_logit=float(base),
                    present_alignment=float(align),
                    reflexive_weight=float(weight) ** 2,
                    open_weight=float(weight),
                    completion=float(completion),
                    reason=str(template.get("reason", "")),
                )
            )
        selected = max(route_rows, key=lambda route: (route.open_weight, route.base_logit, route.name), default=None)
        query_terms = tuple(term for term, _ in query.most_common(32))
        present_terms = tuple(term for term, _ in present.most_common(32))
        return PresentAttentionArtifact(
            query_terms=query_terms,
            present_terms=present_terms,
            routes=tuple(sorted(route_rows, key=lambda route: (-route.open_weight, route.name))),
            selected_route_id=str(selected.route_id) if selected is not None else "",
            completion=float(completion),
            null_mass=float(max(0.0, 1.0 - completion)),
            entropy=_open_entropy(weights, completion),
            iterations=iterations,
        )

    def followup_from_artifact(self, parent: TaskNode, artifact: PresentAttentionArtifact) -> TaskNode | None:
        # Math: the null slot is an explicit non-route; only sufficiently
        # complete attention crosses the boundary back into task space.
        route = artifact.selected_route
        if route is None:
            return None
        if artifact.completion < 0.42 or route.open_weight <= artifact.null_mass:
            return None
        task = route.as_task(parent)
        fingerprint = task_fingerprint(task)
        payload = dict(task.payload)
        payload["present_task_fingerprint"] = fingerprint
        return TaskNode(
            objective=task.objective,
            task_family=task.task_family,
            payload=payload,
            priority=task.priority,
            evidence_target=task.evidence_target,
            parent_ids=task.parent_ids,
        )

    def write_artifact(self, artifact: PresentAttentionArtifact) -> Path:
        # Math: artifact path is f(artifact_id), giving future operators direct
        # access to the routing certificate.
        path = self.root / f"{artifact.artifact_id}.present_attention.json"
        path.write_text(canonical_json(artifact.summary()) + "\n", encoding="utf-8")
        return path
