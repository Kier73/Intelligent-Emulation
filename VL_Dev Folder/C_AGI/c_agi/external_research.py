"""Structured external research memory for C_AGI."""

from __future__ import annotations

import json
import math
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

from .shape import tokenize
from .types import TaskNode, canonical_json, jsonable, stable_id, utc_now


EXTERNAL_RESEARCH_DIR = "external_research"
ATOM_NS = "{http://www.w3.org/2005/Atom}"
ARXIV_NS = "{http://arxiv.org/schemas/atom}"

CLAIM_TERMS = {
    "abstraction",
    "adaptive",
    "agent",
    "arc",
    "compression",
    "compositional",
    "description",
    "discover",
    "general",
    "hierarchical",
    "induction",
    "intelligence",
    "knowledge",
    "length",
    "mdl",
    "minimum",
    "model",
    "pattern",
    "representation",
    "search",
    "substructure",
}

OPERATION_TERMS = {
    "compress",
    "discover",
    "generate",
    "guide",
    "identify",
    "learn",
    "mine",
    "model",
    "optimize",
    "parse",
    "replace",
    "represent",
    "search",
    "select",
}


def _text(element: ET.Element | None) -> str:
    # Math: XML text projection maps a possibly missing node to the empty
    # scalar, making parser output total over malformed feeds.
    if element is None or element.text is None:
        return ""
    return " ".join(element.text.split())


def _entry_links(entry: ET.Element) -> tuple[str, ...]:
    # Math: link extraction maps an entry to the ordered finite set of href
    # coordinates advertised by the feed.
    links: list[str] = []
    for link in entry.findall(f"{ATOM_NS}link"):
        href = str(link.attrib.get("href", "")).strip()
        if href:
            links.append(href)
    return tuple(dict.fromkeys(links))


def _entry_authors(entry: ET.Element) -> tuple[str, ...]:
    # Math: author extraction maps author nodes to a finite ordered support
    # set; duplicates collapse by insertion order.
    names: list[str] = []
    for author in entry.findall(f"{ATOM_NS}author"):
        name = _text(author.find(f"{ATOM_NS}name"))
        if name:
            names.append(name)
    return tuple(dict.fromkeys(names))


def _entry_categories(entry: ET.Element) -> tuple[str, ...]:
    # Math: category extraction projects taxonomy labels onto a set coordinate
    # used as weak domain evidence.
    categories = [str(node.attrib.get("term", "")).strip() for node in entry.findall(f"{ATOM_NS}category")]
    return tuple(category for category in dict.fromkeys(categories) if category)


def _extract_terms(text: str, vocabulary: set[str], *, limit: int = 16) -> tuple[str, ...]:
    # Math: term extraction computes intersection(counted_tokens, vocabulary),
    # then keeps the highest-frequency prefix as a compact claim vector.
    counts = Counter(token for token in tokenize(text) if token in vocabulary)
    return tuple(term for term, _ in counts.most_common(limit))


def _compression_alignment(claim_terms: Sequence[str], operation_terms: Sequence[str], categories: Sequence[str]) -> float:
    # Math: alignment score is a bounded weighted sum of semantic evidence:
    # compression claims, operation verbs, and AI/IT category support.
    claim_set = set(claim_terms)
    op_set = set(operation_terms)
    category_set = {str(category).lower() for category in categories}
    compression_hits = len(claim_set & {"compression", "description", "length", "minimum", "mdl", "pattern"})
    operation_hits = len(op_set & {"compress", "discover", "mine", "model", "search", "select"})
    category_hits = sum(1 for category in category_set if category in {"cs.ai", "cs.it", "cs.db", "cs.cl"})
    raw = 0.22 * compression_hits + 0.16 * operation_hits + 0.08 * category_hits
    return float(min(raw, 1.0))


def _route_hint(title: str, summary: str, claim_terms: Sequence[str], operation_terms: Sequence[str]) -> str:
    # Math: route hint is an argmax over coarse external-use classes induced by
    # term evidence; it is a hint, not a proof of usefulness.
    text = f"{title} {summary}".lower()
    claim_set = set(claim_terms)
    op_set = set(operation_terms)
    if "minimum description length" in text or {"compression", "pattern"} <= claim_set or "substructure" in claim_set:
        return "compression_law"
    if {"representation", "intelligence"} <= claim_set or "induction" in claim_set:
        return "capability_expansion"
    if "arc" in claim_set or {"parse", "generate"} & op_set:
        return "task_modeling"
    return "external_memory"


@dataclass(frozen=True)
class ExternalPaperNode:
    """One structured paper or external research item."""

    source_url: str
    paper_url: str
    title: str
    abstract: str
    authors: tuple[str, ...]
    categories: tuple[str, ...]
    links: tuple[str, ...]
    published: str
    updated: str
    claim_terms: tuple[str, ...]
    operation_terms: tuple[str, ...]
    compression_alignment: float
    route_hint: str
    paper_id: str | None = None

    def __post_init__(self) -> None:
        # Math: paper identity hashes stable bibliographic coordinates and
        # extracted term vectors, excluding chronology of ingestion.
        if self.paper_id is None:
            object.__setattr__(
                self,
                "paper_id",
                stable_id(
                    "paper",
                    {
                        "paper_url": self.paper_url,
                        "title": self.title,
                        "authors": self.authors,
                        "published": self.published,
                        "claim_terms": self.claim_terms,
                        "operation_terms": self.operation_terms,
                    },
                ),
            )

    def summary(self, *, include_id: bool = True) -> dict[str, Any]:
        # Math: paper summary is the finite external knowledge vector consumed
        # by future operator routes.
        data = {
            "source_url": self.source_url,
            "paper_url": self.paper_url,
            "title": self.title,
            "summary": self.abstract,
            "authors": list(self.authors),
            "categories": list(self.categories),
            "links": list(self.links),
            "published": self.published,
            "updated": self.updated,
            "claim_terms": list(self.claim_terms),
            "operation_terms": list(self.operation_terms),
            "compression_alignment": float(self.compression_alignment),
            "route_hint": self.route_hint,
        }
        if include_id:
            data["paper_id"] = self.paper_id
        return data


@dataclass(frozen=True)
class ExternalResearchArtifact:
    """Structured artifact produced from one external fetch."""

    source_url: str
    content_type: str
    papers: tuple[ExternalPaperNode, ...]
    selected_paper_ids: tuple[str, ...]
    metrics: Mapping[str, Any]
    created_at: str = field(default_factory=utc_now)
    artifact_id: str | None = None

    def __post_init__(self) -> None:
        # Math: artifact identity hashes source, paper ids, and metrics while
        # excluding ingestion time.
        if self.artifact_id is None:
            payload = self.summary(include_id=False)
            payload.pop("created_at", None)
            object.__setattr__(self, "artifact_id", stable_id("extresearch", payload))

    def summary(self, *, include_id: bool = True) -> dict[str, Any]:
        # Math: artifact summary is the bounded structured projection of one
        # external byte stream.
        data = {
            "source_url": self.source_url,
            "content_type": self.content_type,
            "papers": [paper.summary() for paper in self.papers],
            "selected_paper_ids": list(self.selected_paper_ids),
            "metrics": jsonable(self.metrics),
            "created_at": self.created_at,
        }
        if include_id:
            data["artifact_id"] = self.artifact_id
        return data


class ExternalResearchStructurer:
    """Parse external research bytes into paper nodes and follow-up tasks."""

    def __init__(self, state_root: str | Path) -> None:
        # Math: state_root fixes the external research artifact coordinate.
        self.state_root = Path(state_root).resolve()
        self.root = self.state_root / EXTERNAL_RESEARCH_DIR
        self.root.mkdir(parents=True, exist_ok=True)

    def parse_atom(self, text: str, *, source_url: str) -> tuple[ExternalPaperNode, ...]:
        # Math: Atom parsing maps each entry e_i to one paper vector p_i; parse
        # failure contributes the empty tuple.
        try:
            root = ET.fromstring(text)
        except ET.ParseError:
            return ()
        papers: list[ExternalPaperNode] = []
        for entry in root.findall(f"{ATOM_NS}entry"):
            title = _text(entry.find(f"{ATOM_NS}title"))
            abstract = _text(entry.find(f"{ATOM_NS}summary"))
            paper_url = _text(entry.find(f"{ATOM_NS}id")) or next(iter(_entry_links(entry)), source_url)
            authors = _entry_authors(entry)
            categories = _entry_categories(entry)
            links = _entry_links(entry)
            published = _text(entry.find(f"{ATOM_NS}published"))
            updated = _text(entry.find(f"{ATOM_NS}updated"))
            full_text = f"{title} {abstract}"
            claim_terms = _extract_terms(full_text, CLAIM_TERMS)
            operation_terms = _extract_terms(full_text, OPERATION_TERMS)
            papers.append(
                ExternalPaperNode(
                    source_url=source_url,
                    paper_url=paper_url,
                    title=title,
                    abstract=abstract,
                    authors=authors,
                    categories=categories,
                    links=links,
                    published=published,
                    updated=updated,
                    claim_terms=claim_terms,
                    operation_terms=operation_terms,
                    compression_alignment=_compression_alignment(claim_terms, operation_terms, categories),
                    route_hint=_route_hint(title, abstract, claim_terms, operation_terms),
                )
            )
        return tuple(papers)

    def build(self, *, source_url: str, content_type: str, text: str) -> ExternalResearchArtifact:
        # Math: build parses candidate paper nodes, scores them, and selects the
        # top useful subset by compression alignment.
        papers = self.parse_atom(text, source_url=source_url)
        ranked = sorted(papers, key=lambda paper: (-paper.compression_alignment, paper.title))
        selected = tuple(str(paper.paper_id) for paper in ranked if paper.compression_alignment >= 0.34)[:5]
        route_counts = Counter(paper.route_hint for paper in papers)
        metrics = {
            "paper_count": len(papers),
            "selected_count": len(selected),
            "max_compression_alignment": max((paper.compression_alignment for paper in papers), default=0.0),
            "route_hint_counts": dict(sorted(route_counts.items())),
        }
        return ExternalResearchArtifact(
            source_url=source_url,
            content_type=content_type,
            papers=papers,
            selected_paper_ids=selected,
            metrics=metrics,
        )

    def followups(self, parent: TaskNode, artifact: ExternalResearchArtifact) -> tuple[TaskNode, ...]:
        # Math: each selected external paper maps to at most one machine task;
        # repeated route hints are collapsed to a bounded prefix.
        selected = {paper_id for paper_id in artifact.selected_paper_ids}
        tasks: list[TaskNode] = []
        used_routes: set[str] = set()
        for paper in sorted(artifact.papers, key=lambda item: (-item.compression_alignment, item.title)):
            if paper.paper_id not in selected or paper.route_hint in used_routes:
                continue
            used_routes.add(paper.route_hint)
            if paper.route_hint == "compression_law":
                tasks.append(
                    TaskNode(
                        objective="Assimilate external MDL pattern-mining evidence into shape-law reducer heuristics",
                        task_family="code_synthesis",
                        priority=1.06 + min(paper.compression_alignment, 0.4),
                        evidence_target="bounded",
                        parent_ids=(str(parent.task_id),),
                        payload={
                            "module": "shape_pressure_reducer",
                            "source": "external_research",
                            "external_paper_id": paper.paper_id,
                            "paper_url": paper.paper_url,
                            "title": paper.title,
                            "needs": ["external MDL evidence", "law scoring", "compression usefulness"],
                        },
                    )
                )
            elif paper.route_hint == "capability_expansion":
                tasks.append(
                    TaskNode(
                        objective="Map external representation-learning research into operator capability routes",
                        task_family="code_synthesis",
                        priority=1.02 + min(paper.compression_alignment, 0.35),
                        evidence_target="bounded",
                        parent_ids=(str(parent.task_id),),
                        payload={
                            "module": "weak_action_promoter",
                            "source": "external_research",
                            "external_paper_id": paper.paper_id,
                            "paper_url": paper.paper_url,
                            "title": paper.title,
                            "needs": ["representation evidence", "capability expansion", "bounded route"],
                        },
                    )
                )
        return tuple(tasks[:2])

    def write_artifact(self, artifact: ExternalResearchArtifact) -> Path:
        # Math: artifact path is f(artifact_id), making structured external
        # memory addressable by later cycles.
        path = self.root / f"{artifact.artifact_id}.external_research.json"
        path.write_text(canonical_json(artifact.summary()) + "\n", encoding="utf-8")
        return path

    def append_manifest_once(self, artifact: ExternalResearchArtifact, artifact_path: str | Path) -> Path:
        # Math: external research manifest is idempotent by artifact id.
        path = self.state_root / "external_research_manifest.jsonl"
        row = {
            "artifact_id": artifact.artifact_id,
            "path": str(artifact_path),
            "source_url": artifact.source_url,
            "paper_count": len(artifact.papers),
            "selected_count": len(artifact.selected_paper_ids),
            "max_compression_alignment": float(artifact.metrics.get("max_compression_alignment", 0.0)),
            "created_at": artifact.created_at,
        }
        text = canonical_json(row) + "\n"
        before = path.read_text(encoding="utf-8") if path.exists() else ""
        if str(artifact.artifact_id) and str(artifact.artifact_id) in before:
            return path
        with path.open("a", encoding="utf-8") as handle:
            handle.write(text)
        return path

    def build_and_write(self, *, source_url: str, content_type: str, text: str) -> tuple[ExternalResearchArtifact, Path, Path]:
        # Math: build_and_write composes parsing, artifact materialization, and
        # manifest update into one bounded structuring transition.
        artifact = self.build(source_url=source_url, content_type=content_type, text=text)
        artifact_path = self.write_artifact(artifact)
        manifest_path = self.append_manifest_once(artifact, artifact_path)
        return artifact, artifact_path, manifest_path


def read_external_research_artifact(path: str | Path) -> Mapping[str, Any]:
    # Math: reading an artifact maps its canonical JSON bytes back into a finite
    # structured external-memory vector.
    try:
        row = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return row if isinstance(row, Mapping) else {}
