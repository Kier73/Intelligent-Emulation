"""Shape-pressure reduction into reusable internal laws."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

from .compression import cluster_by_simhash, compression_pressure
from .types import canonical_json, jsonable, stable_id, utc_now


SHAPE_LAW_MANIFEST = "shape_laws_manifest.jsonl"


def _metric(observation: Mapping[str, Any], key: str) -> float:
    # Math: metric projection reads one scalar channel from an observation's
    # metric vector, defaulting to zero for absent coordinates.
    metrics = observation.get("metrics", {})
    return float(metrics.get(key, 0.0)) if isinstance(metrics, Mapping) else 0.0


def _signature(observation: Mapping[str, Any]) -> Mapping[str, Any]:
    # Math: a signature projection maps an observation to its shape-statistic
    # vector, with the empty vector used for malformed rows.
    signature = observation.get("signature", {})
    return signature if isinstance(signature, Mapping) else {}


def _top_terms(cluster: Sequence[Mapping[str, Any]], key: str, *, limit: int) -> tuple[tuple[str, int], ...]:
    # Math: term law counts aggregate local token/ngram mass over a cluster:
    # C(term) = sum_o count_o(term), then keep the heaviest finite prefix.
    counts: Counter[str] = Counter()
    for observation in cluster:
        for term, count in _signature(observation).get(key, ()):
            counts[str(term)] += int(count)
    return tuple((term, int(count)) for term, count in counts.most_common(limit))


def _sources(cluster: Sequence[Mapping[str, Any]], *, limit: int) -> tuple[str, ...]:
    # Math: source support keeps a bounded ordered sample of observations that
    # instantiate the law; this is evidence, not a display surface.
    return tuple(str(observation.get("source", "")) for observation in cluster[:limit] if observation.get("source"))


def _cluster_scalars(cluster: Sequence[Mapping[str, Any]]) -> dict[str, float]:
    # Math: cluster scalars summarize repeated evidence mass as byte total,
    # mean structural redundancy, and pressure contribution.
    byte_total = sum(_metric(observation, "byte_count") for observation in cluster)
    structure_total = sum(_metric(observation, "structure") for observation in cluster)
    mean_structure = structure_total / max(len(cluster), 1)
    return {
        "byte_total": float(byte_total),
        "mean_structure": float(mean_structure),
        "pressure": float(byte_total * mean_structure),
    }


def _model_cost_bytes(payload: Mapping[str, Any]) -> int:
    # Math: model cost is the canonical byte length needed to store the law,
    # approximating the MDL penalty for adding that law to memory.
    return len(canonical_json(payload).encode("utf-8"))


def _estimated_gain(pressure: float, model_cost: int) -> float:
    # Math: gain = max(reducible_pressure - model_cost, 0); laws are useful
    # only when their compressed explanation is shorter than the pressure mass.
    return float(max(float(pressure) - float(model_cost), 0.0))


@dataclass(frozen=True)
class ShapeLaw:
    """One reusable shape law mined from repeated observations."""

    anchor_simhash: str
    support: int
    sources: tuple[str, ...]
    byte_total: float
    mean_structure: float
    model_cost_bytes: int
    estimated_gain: float
    top_tokens: tuple[tuple[str, int], ...]
    top_bigrams: tuple[tuple[str, int], ...]
    top_trigrams: tuple[tuple[str, int], ...]
    law_id: str | None = None

    def __post_init__(self) -> None:
        # Math: law identity hashes the cluster's anchor, support, sources, and
        # term laws so replayed mining reopens the same coordinate.
        if self.law_id is None:
            object.__setattr__(self, "law_id", stable_id("shapelaw", self.summary(include_id=False)))

    def summary(self, *, include_id: bool = True) -> dict[str, Any]:
        # Math: a law summary is the finite model vector that predicts a
        # repeated observation cluster.
        data = {
            "anchor_simhash": self.anchor_simhash,
            "support": int(self.support),
            "sources": list(self.sources),
            "byte_total": float(self.byte_total),
            "mean_structure": float(self.mean_structure),
            "model_cost_bytes": int(self.model_cost_bytes),
            "estimated_gain": float(self.estimated_gain),
            "top_tokens": [[term, int(count)] for term, count in self.top_tokens],
            "top_bigrams": [[term, int(count)] for term, count in self.top_bigrams],
            "top_trigrams": [[term, int(count)] for term, count in self.top_trigrams],
        }
        if include_id:
            data["law_id"] = self.law_id
        return data


@dataclass(frozen=True)
class ShapeLawArtifact:
    """A mined set of laws covering current shape pressure."""

    observation_count: int
    pressure_before: float
    laws: tuple[ShapeLaw, ...]
    total_estimated_gain: float
    residual_pressure_estimate: float
    coverage_ratio: float
    created_at: str = field(default_factory=utc_now)
    artifact_id: str | None = None

    def __post_init__(self) -> None:
        # Math: artifact identity hashes the pressure vector and law set while
        # excluding mutable wall-clock chronology.
        if self.artifact_id is None:
            payload = self.summary(include_id=False)
            payload.pop("created_at", None)
            object.__setattr__(self, "artifact_id", stable_id("shapelaws", payload))

    def summary(self, *, include_id: bool = True) -> dict[str, Any]:
        # Math: the artifact summary is the finite pressure-reduction witness
        # consumed by self-model gap suppression.
        data = {
            "observation_count": int(self.observation_count),
            "pressure_before": float(self.pressure_before),
            "laws": [law.summary() for law in self.laws],
            "total_estimated_gain": float(self.total_estimated_gain),
            "residual_pressure_estimate": float(self.residual_pressure_estimate),
            "coverage_ratio": float(self.coverage_ratio),
            "created_at": self.created_at,
        }
        if include_id:
            data["artifact_id"] = self.artifact_id
        return data


class ShapePressureReducer:
    """Mine repeated observation shape into reusable machine laws."""

    def __init__(self, state_root: str | Path) -> None:
        # Math: state_root fixes the artifact space for mined shape laws.
        self.state_root = Path(state_root).resolve()
        self.root = self.state_root / "shape_laws"
        self.root.mkdir(parents=True, exist_ok=True)

    def _law_from_cluster(self, cluster: Sequence[Mapping[str, Any]], *, term_limit: int) -> ShapeLaw:
        # Math: a cluster becomes one law by aggregating its signature support
        # and scoring the law with gain = pressure - model_cost.
        scalars = _cluster_scalars(cluster)
        anchor = str(_signature(cluster[0]).get("simhash64", "0" * 16))
        core = {
            "anchor_simhash": anchor,
            "support": len(cluster),
            "sources": _sources(cluster, limit=12),
            "top_tokens": _top_terms(cluster, "top_tokens", limit=term_limit),
            "top_bigrams": _top_terms(cluster, "top_bigrams", limit=max(4, term_limit // 2)),
            "top_trigrams": _top_terms(cluster, "top_trigrams", limit=max(3, term_limit // 3)),
        }
        model_cost = _model_cost_bytes(core)
        return ShapeLaw(
            anchor_simhash=anchor,
            support=len(cluster),
            sources=tuple(core["sources"]),
            byte_total=scalars["byte_total"],
            mean_structure=scalars["mean_structure"],
            model_cost_bytes=model_cost,
            estimated_gain=_estimated_gain(scalars["pressure"], model_cost),
            top_tokens=tuple(core["top_tokens"]),
            top_bigrams=tuple(core["top_bigrams"]),
            top_trigrams=tuple(core["top_trigrams"]),
        )

    def build(
        self,
        observations: Sequence[Mapping[str, Any]],
        *,
        radius: int = 12,
        min_support: int = 2,
        min_gain: float = 1.0,
        term_limit: int = 24,
    ) -> ShapeLawArtifact:
        # Math: build clusters observations, maps each repeated cluster to an
        # MDL-scored law, and estimates residual pressure after law storage.
        pressure = compression_pressure(observations)
        laws: list[ShapeLaw] = []
        for cluster in cluster_by_simhash(observations, radius=radius):
            if len(cluster) < min_support:
                continue
            law = self._law_from_cluster(cluster, term_limit=term_limit)
            if law.estimated_gain >= float(min_gain):
                laws.append(law)
        laws = sorted(laws, key=lambda law: (-law.estimated_gain, -law.support, str(law.law_id)))
        total_gain = min(sum(law.estimated_gain for law in laws), float(pressure))
        residual = max(float(pressure) - float(total_gain), 0.0)
        coverage = float(total_gain / max(float(pressure), 1.0))
        return ShapeLawArtifact(
            observation_count=len(observations),
            pressure_before=pressure,
            laws=tuple(laws),
            total_estimated_gain=total_gain,
            residual_pressure_estimate=residual,
            coverage_ratio=coverage,
        )

    def write_artifact(self, artifact: ShapeLawArtifact) -> Path:
        # Math: artifact path is f(artifact_id), giving future cycles direct
        # access to the pressure-reduction witness.
        path = self.root / f"{artifact.artifact_id}.shape_laws.json"
        path.write_text(canonical_json(artifact.summary()) + "\n", encoding="utf-8")
        return path

    def manifest_row(self, artifact: ShapeLawArtifact, artifact_path: str | Path) -> dict[str, Any]:
        # Math: the manifest row is a compact coverage certificate for the
        # self-model: pressure P, gain G, residual R, and covered observation n.
        return {
            "artifact_id": artifact.artifact_id,
            "path": str(artifact_path),
            "observation_count": artifact.observation_count,
            "pressure_before": artifact.pressure_before,
            "total_estimated_gain": artifact.total_estimated_gain,
            "residual_pressure_estimate": artifact.residual_pressure_estimate,
            "coverage_ratio": artifact.coverage_ratio,
            "law_count": len(artifact.laws),
            "created_at": artifact.created_at,
        }

    def append_manifest_once(self, row: Mapping[str, Any]) -> Path:
        # Math: manifest append is idempotent by artifact id, so replaying the
        # same reducer result leaves the coverage set unchanged.
        path = self.state_root / SHAPE_LAW_MANIFEST
        path.parent.mkdir(parents=True, exist_ok=True)
        text = canonical_json(row) + "\n"
        before = path.read_text(encoding="utf-8") if path.exists() else ""
        if str(row.get("artifact_id", "")) and str(row.get("artifact_id", "")) in before:
            return path
        with path.open("a", encoding="utf-8") as handle:
            handle.write(text)
        return path

    def build_and_write(self, observations: Sequence[Mapping[str, Any]]) -> tuple[ShapeLawArtifact, Path, Path]:
        # Math: build_and_write composes mining, artifact materialization, and
        # manifest coverage update into one bounded reducer transition.
        artifact = self.build(observations)
        artifact_path = self.write_artifact(artifact)
        manifest_path = self.append_manifest_once(self.manifest_row(artifact, artifact_path))
        return artifact, artifact_path, manifest_path
