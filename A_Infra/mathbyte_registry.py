from __future__ import annotations

"""Machine-readable registry for the MathByte structure documents.

The registry converts the Markdown corpus into a compact indexed basis agents
can search, cite, and compose into procedural model blueprints.
"""

import hashlib
import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Mapping, Sequence


SCHEMA = "intelligent_emulation.mathbyte_registry.v1"
MATHBYTE_DOC_DIR = "MathByte Structure Docs"

_TOKEN_RE = re.compile(r"[a-z0-9_]+")
_TITLE_RE = re.compile(r"^\s*#\s+(.+?)\s*$", re.MULTILINE)
_CHAIN_RE = re.compile(r"\*\*Chain\*\*\s*:\s*(.+)", re.IGNORECASE)
_BACKTICK_RE = re.compile(r"`([^`]+)`")
_ORDINAL_RE = re.compile(r"^(\d+)_")


def codon_hash64(text: str) -> int:
    # Math: SHA-256 projected to 64 bits gives a stable codon/chain coordinate
    # that survives process restarts and cross-machine registry rebuilds.
    return int(hashlib.sha256(str(text).encode("utf-8")).hexdigest()[:16], 16)


def codon_byte_id(atom: str) -> int:
    # Math: the current byte-model embedding has 256 codon slots, so a codon
    # atom is projected into Z/(256Z) for direct byte-level conditioning.
    return codon_hash64(atom) & 0xFF


def chain_address(atoms: Sequence[str]) -> int:
    # Math: an ordered codon chain C=(c0...ck) is addressed by H(c0.c1...ck);
    # preserving order distinguishes non-commutative execution paths.
    return codon_hash64(".".join(str(atom) for atom in atoms))


def _jsonable(value: Any) -> Any:
    # Math: every carrier is projected into finite JSON coordinates before
    # hashing, so equal document states reopen equal registry digests.
    if isinstance(value, Mapping):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if isinstance(value, set):
        return [_jsonable(item) for item in sorted(value, key=repr)]
    if isinstance(value, Path):
        return str(value)
    return value


def _canonical_json(value: Any) -> str:
    # Math: canonical JSON J(x) is the deterministic byte normal form for
    # registry identity and search receipts.
    return json.dumps(_jsonable(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=repr)


def digest_payload(value: Any, *, size: int = 16) -> str:
    # Math: digest(x)=BLAKE2b(J(x)) compresses a finite MathByte projection into
    # a stable address coordinate.
    return hashlib.blake2b(_canonical_json(value).encode("utf-8"), digest_size=size).hexdigest()


def digest_bytes(payload: bytes, *, size: int = 16) -> str:
    # Math: raw byte digesting addresses source text without interpreting its
    # Markdown structure.
    return hashlib.blake2b(bytes(payload), digest_size=size).hexdigest()


def workspace_root_from(root: str | Path | None = None) -> Path:
    # Math: root discovery searches a finite candidate set until the MathByte
    # document basis is found, allowing callers to pass either workspace or
    # A_Infra coordinates.
    base = Path(root).resolve() if root is not None else Path(__file__).resolve().parents[1]
    candidates: list[Path] = [base]
    if base.name == "A_Infra":
        candidates.append(base.parent)
    for parent in (base, *base.parents):
        candidates.extend((parent, parent / "Intelligent Emulation"))
    seen: set[str] = set()
    for candidate in candidates:
        key = str(candidate)
        if key in seen:
            continue
        seen.add(key)
        if (candidate / MATHBYTE_DOC_DIR).exists():
            return candidate
    return base.parent if base.name == "A_Infra" else base


def tokens_from_text(text: str) -> set[str]:
    # Math: tokenization maps arbitrary text into a finite support set T used
    # for deterministic overlap scoring.
    return set(_TOKEN_RE.findall(str(text).lower()))


def _relative_path(path: Path, root: Path) -> str:
    # Math: relative paths remove host-specific prefixes from source
    # coordinates while preserving corpus-local address identity.
    try:
        return str(path.relative_to(root)).replace("\\", "/")
    except ValueError:
        return str(path).replace("\\", "/")


def _extract_title(text: str, path: Path) -> str:
    # Math: title extraction projects a document into its first heading; the
    # filename stem is the fallback coordinate when no heading exists.
    match = _TITLE_RE.search(text)
    if match:
        return match.group(1).strip()
    return path.stem.replace("_", " ").strip()


def _extract_ordinal(path: Path) -> int:
    # Math: filename prefixes define a corpus order coordinate; files without
    # one are sorted after numbered documents.
    match = _ORDINAL_RE.match(path.name)
    return int(match.group(1)) if match else 10_000


def _slug_from_title(title: str) -> str:
    # Math: slugging maps a title token sequence onto a compact id suffix.
    slug = "_".join(_TOKEN_RE.findall(title.lower()))
    return slug or "untitled"


def _extract_sections(text: str) -> tuple[str, ...]:
    # Math: section headings form a low-dimensional map of the document's
    # internal shape for agents that want structure without full prose.
    sections: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            label = stripped.lstrip("#").strip()
            if label:
                sections.append(label)
    return tuple(sections[:16])


def _chain_atoms(chain_text: str) -> tuple[str, ...]:
    # Math: a codonic chain is reduced to ordered atoms, so chain length k and
    # shared operators can be compared across documents.
    atoms = tuple(atom for atom in _TOKEN_RE.findall(chain_text.lower()) if atom not in {"or", "bits", "bit", "single", "round"})
    return atoms


def _extract_codonic_chains(text: str) -> tuple[dict[str, Any], ...]:
    # Math: each declared Chain line becomes one or more ordered codon paths;
    # alternatives are preserved as separate finite paths.
    chains: list[dict[str, Any]] = []
    for line in text.splitlines():
        match = _CHAIN_RE.search(line)
        if not match:
            continue
        raw = match.group(1).strip()
        snippets = _BACKTICK_RE.findall(raw) or [raw.split("(", 1)[0].strip()]
        for snippet in snippets:
            for option in re.split(r"\bor\b|[,/]", snippet):
                atoms = _chain_atoms(option)
                if not atoms:
                    continue
                active_chain_id = chain_address(atoms)
                chains.append(
                    {
                        "chain": " · ".join(atoms),
                        "atoms": list(atoms),
                        "k": len(atoms),
                        "chain_id": active_chain_id,
                        "chain_hex": f"0x{active_chain_id:016x}",
                        "codon_ids": [codon_byte_id(atom) for atom in atoms],
                    }
                )
    unique: dict[str, dict[str, Any]] = {}
    for chain in chains:
        unique[str(chain["chain"])] = chain
    return tuple(unique[key] for key in sorted(unique))


@dataclass(frozen=True)
class MathByteDocument:
    """One indexed MathByte document."""

    doc_id: str
    title: str
    ordinal: int
    path: Path
    relative_path: str
    digest: str
    tokens: frozenset[str]
    sections: tuple[str, ...]
    codonic_chains: tuple[dict[str, Any], ...]

    def summary(self) -> dict[str, Any]:
        # Math: the summary exposes source coordinates, chain coordinates, and
        # digest identity while keeping the full text out of the API packet.
        return {
            "schema": SCHEMA,
            "doc_id": self.doc_id,
            "title": self.title,
            "ordinal": self.ordinal,
            "path": self.relative_path,
            "digest": self.digest,
            "token_count": len(self.tokens),
            "sections": list(self.sections),
            "codonic_chains": _jsonable(self.codonic_chains),
        }


def _read_document(path: Path, workspace_root: Path) -> MathByteDocument:
    # Math: reading maps one Markdown file into an immutable document vector
    # containing title, ordinal, tokens, chain atoms, and content digest.
    raw = path.read_bytes()
    text = raw.decode("utf-8", errors="replace")
    title = _extract_title(text, path)
    ordinal = _extract_ordinal(path)
    doc_id = f"mathbyte.{ordinal:03d}.{_slug_from_title(title)}"
    chains = _extract_codonic_chains(text)
    token_text = " ".join(
        (
            title,
            path.stem,
            text,
            " ".join(str(chain["chain"]) for chain in chains),
        )
    )
    return MathByteDocument(
        doc_id=doc_id,
        title=title,
        ordinal=ordinal,
        path=path,
        relative_path=_relative_path(path, workspace_root),
        digest=digest_bytes(raw),
        tokens=frozenset(tokens_from_text(token_text)),
        sections=_extract_sections(text),
        codonic_chains=chains,
    )


@lru_cache(maxsize=16)
def _load_mathbyte_documents_cached(workspace_root_text: str) -> tuple[MathByteDocument, ...]:
    # Math: caching preserves the indexed corpus vector for a root coordinate,
    # avoiding repeated O(n documents) scans during agent route planning.
    workspace_root = Path(workspace_root_text).resolve()
    doc_root = workspace_root / MATHBYTE_DOC_DIR
    if not doc_root.exists():
        return ()
    documents = [_read_document(path, workspace_root) for path in sorted(doc_root.glob("*.md"), key=lambda item: (_extract_ordinal(item), item.name))]
    return tuple(documents)


def load_mathbyte_documents(root: str | Path | None = None) -> tuple[MathByteDocument, ...]:
    # Math: public loading first resolves the workspace coordinate, then opens
    # the cached immutable MathByte document tuple.
    workspace_root = workspace_root_from(root)
    return _load_mathbyte_documents_cached(str(workspace_root))


def index_mathbyte_docs(root: str | Path | None = None, *, limit: int | None = None) -> dict[str, Any]:
    # Math: indexing returns the finite MathByte basis and a registry digest
    # over all document ids/digests/chains, independent of presentation limit.
    workspace_root = workspace_root_from(root)
    documents = load_mathbyte_documents(workspace_root)
    active_limit = len(documents) if limit is None else max(0, int(limit))
    shown = documents[:active_limit]
    unique_codons = sorted({atom for document in documents for chain in document.codonic_chains for atom in chain.get("atoms", [])})
    registry_basis = [
        {
            "doc_id": document.doc_id,
            "digest": document.digest,
            "chains": document.codonic_chains,
        }
        for document in documents
    ]
    return {
        "schema": SCHEMA,
        "kind": "mathbyte_index",
        "status": "modeled" if documents else "heuristic",
        "workspace_root": str(workspace_root),
        "document_count": len(documents),
        "shown_count": len(shown),
        "codonic_chain_count": sum(len(document.codonic_chains) for document in documents),
        "unique_codon_count": len(unique_codons),
        "codon_byte_ids": {atom: codon_byte_id(atom) for atom in unique_codons},
        "trace_dataset": _trace_dataset_summary(workspace_root),
        "registry_digest": digest_payload(registry_basis, size=24),
        "documents": [document.summary() for document in shown],
    }


def _trace_dataset_summary(workspace_root: Path) -> dict[str, Any]:
    # Math: the optional trace dataset is another finite projection of the same
    # document corpus, compiled as length-prefixed byte traces for training.
    data_root = workspace_root / "Procedural Architecture Generation" / "data"
    manifest_path = data_root / "mathbyte_registry.json"
    trace_path = data_root / "mathbyte_traces.mbtr"
    summary: dict[str, Any] = {
        "present": trace_path.exists(),
        "manifest_present": manifest_path.exists(),
        "trace_path": _relative_path(trace_path, workspace_root),
        "manifest_path": _relative_path(manifest_path, workspace_root),
    }
    if trace_path.exists():
        payload = trace_path.read_bytes()
        summary["trace_bytes"] = len(payload)
        summary["trace_digest"] = digest_bytes(payload, size=24)
    if manifest_path.exists():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            manifest = {}
        if isinstance(manifest, Mapping):
            summary["record_count"] = int(manifest.get("record_count", 0))
            summary["codon_count"] = int(manifest.get("codon_count", 0))
    return summary


def _score_document(document: MathByteDocument, query_tokens: set[str], query_text: str) -> tuple[float, tuple[str, ...]]:
    # Math: score is lexical overlap plus title/chain priors. It is a cheap
    # deterministic navigation heuristic over the document basis.
    score = 0.0
    reasons: list[str] = []
    overlap = query_tokens & set(document.tokens)
    if overlap:
        score += float(len(overlap))
        reasons.extend(f"overlap:{token}" for token in sorted(overlap)[:8])
    title_tokens = tokens_from_text(document.title)
    title_overlap = query_tokens & title_tokens
    if title_overlap:
        score += 4.0 + len(title_overlap)
        reasons.append(f"title:{','.join(sorted(title_overlap))}")
    title_lower = document.title.lower()
    if query_text and query_text in title_lower:
        score += 6.0
        reasons.append("phrase:title")
    chain_atoms = {atom for chain in document.codonic_chains for atom in chain.get("atoms", [])}
    chain_overlap = query_tokens & chain_atoms
    if chain_overlap:
        score += 2.0 * len(chain_overlap)
        reasons.append(f"chain:{','.join(sorted(chain_overlap))}")
    if not query_tokens:
        score += max(0.0, 1.0 - (document.ordinal / 10_000.0))
        reasons.append("empty_query:corpus_order")
    return score, tuple(reasons)


def search_mathbyte_docs(root: str | Path | None = None, *, query: str = "", limit: int = 10) -> dict[str, Any]:
    # Math: search projects a query into tokens, ranks every MathByte document,
    # and returns the top-k finite coordinates with a proof digest.
    workspace_root = workspace_root_from(root)
    documents = load_mathbyte_documents(workspace_root)
    query_text = str(query).strip().lower()
    query_tokens = tokens_from_text(query_text)
    scored: list[dict[str, Any]] = []
    for document in documents:
        score, reasons = _score_document(document, query_tokens, query_text)
        if score <= 0.0 and query_tokens:
            continue
        scored.append(
            {
                **document.summary(),
                "score": round(score, 3),
                "reason": list(reasons),
            }
        )
    scored.sort(key=lambda item: (-float(item["score"]), int(item["ordinal"]), str(item["doc_id"])))
    active_limit = max(1, int(limit))
    selected = scored[:active_limit]
    return {
        "schema": SCHEMA,
        "kind": "mathbyte_search",
        "status": "modeled" if documents else "heuristic",
        "query": query,
        "limit": active_limit,
        "result_count": len(selected),
        "results": selected,
        "search_digest": digest_payload({"query": query, "results": [(item["doc_id"], item["digest"], item["score"]) for item in selected]}, size=24),
    }


def mathbyte_document_map(root: str | Path | None = None) -> dict[str, MathByteDocument]:
    # Math: the document map is an address lookup from doc id and ordinal key
    # into the indexed corpus vector.
    documents = load_mathbyte_documents(root)
    mapping: dict[str, MathByteDocument] = {}
    for document in documents:
        mapping[document.doc_id] = document
        mapping[f"{document.ordinal:03d}"] = document
    return mapping
