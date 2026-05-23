"""Context compression for the autonomous operator."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any, Mapping, Sequence

from .shape import hamming_distance_hex


def aggregate_tokens(observations: Sequence[Mapping[str, Any]], *, limit: int = 40) -> list[tuple[str, int]]:
    # Math: aggregate token mass C(t) = sum_o c_o(t) over observation top-token
    # sketches, then keep the heaviest finite prefix.
    counts: Counter[str] = Counter()
    for observation in observations:
        signature = observation.get("signature", {})
        for token, count in signature.get("top_tokens", []):
            counts[str(token)] += int(count)
    return [(token, int(count)) for token, count in counts.most_common(limit)]


def cluster_by_simhash(observations: Sequence[Mapping[str, Any]], *, radius: int = 12) -> list[list[Mapping[str, Any]]]:
    # Math: greedy clustering groups observations whose SimHash Hamming distance
    # is <= radius from the first item in a cluster.
    clusters: list[list[Mapping[str, Any]]] = []
    for observation in observations:
        active = str(observation.get("signature", {}).get("simhash64", "0" * 16))
        placed = False
        for cluster in clusters:
            anchor = str(cluster[0].get("signature", {}).get("simhash64", "0" * 16))
            if hamming_distance_hex(active, anchor) <= radius:
                cluster.append(observation)
                placed = True
                break
        if not placed:
            clusters.append([observation])
    return clusters


def compression_pressure(observations: Sequence[Mapping[str, Any]]) -> float:
    # Math: pressure = total_bytes * mean_structure, estimating how much repeated
    # shape is available for compression into operator memory.
    if not observations:
        return 0.0
    total_bytes = 0.0
    total_structure = 0.0
    for observation in observations:
        metrics = observation.get("metrics", {})
        total_bytes += float(metrics.get("byte_count", 0.0))
        total_structure += float(metrics.get("structure", 0.0))
    return float(total_bytes * (total_structure / max(len(observations), 1)))


def build_context_summary(observations: Sequence[Mapping[str, Any]], actions: Sequence[Mapping[str, Any]]) -> str:
    # Math: the summary is a lossy projection that preserves top token mass,
    # cluster counts, action status counts, and compression pressure.
    clusters = cluster_by_simhash(observations)
    tokens = aggregate_tokens(observations)
    status_counts: Counter[str] = Counter(str(action.get("status", "unknown")) for action in actions)
    lines = [
        "# C_AGI Compressed Context",
        "",
        f"- observations: {len(observations)}",
        f"- shape_clusters: {len(clusters)}",
        f"- compression_pressure: {compression_pressure(observations):.6f}",
        f"- actions: {len(actions)}",
        f"- action_status_counts: {dict(sorted(status_counts.items()))}",
        "",
        "## Dominant Tokens",
    ]
    for token, count in tokens[:24]:
        lines.append(f"- `{token}`: {count}")
    lines.extend(["", "## Shape Clusters"])
    for index, cluster in enumerate(clusters[:12]):
        anchor = cluster[0]
        lines.append(
            f"- cluster_{index}: size={len(cluster)} anchor={anchor.get('source')} "
            f"simhash={anchor.get('signature', {}).get('simhash64')}"
        )
    lines.extend(["", "## Recent Actions"])
    for action in actions[-12:]:
        lines.append(f"- {action.get('kind')} status={action.get('status')} task={action.get('task_id')}")
    return "\n".join(lines) + "\n"


def write_context_summary(path: str | Path, observations: Sequence[Mapping[str, Any]], actions: Sequence[Mapping[str, Any]]) -> Path:
    # Math: writing context materializes the compressed projection C(O,A) so a
    # later operator can reopen useful state without replaying every artifact.
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(build_context_summary(observations, actions), encoding="utf-8")
    return output
