from __future__ import annotations

"""Scaffold/debt inventory for promoting demos and placeholders into utilities."""

import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any, Iterable, Mapping


SCHEMA = "intelligent_emulation.scaffold_audit.v2"

PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("not_implemented", re.compile(r"\bNotImplementedError\b|not implemented", re.IGNORECASE)),
    ("todo", re.compile(r"\bTODO\b|\bFIXME\b|coming soon", re.IGNORECASE)),
    ("placeholder", re.compile(r"\bplaceholder\b|\bstub\b|\bmock\b|\bfake\b", re.IGNORECASE)),
    ("demo_toy", re.compile(r"\bdemo\b|\btoy\b|demo only", re.IGNORECASE)),
    ("pass_statement", re.compile(r"^\s*pass\s*(?:#.*)?$", re.MULTILINE)),
)

DEFAULT_EXCLUDES = (
    ".git",
    ".benchmarks",
    ".hypothesis",
    ".mypy_cache",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    ".venv",
    "agent_machine_state",
    "algorithm_logic_factory_state",
    "artifacts",
    "build",
    "cache",
    "Chrome_Optimization_Models",
    "dist",
    "env",
    "Lib",
    "logs",
    "probe_outputs",
    "node_modules",
    "outputs",
    "receipts",
    "state",
    "venv",
    "VL_Emulation_Monolith",
    "VL_Perception",
)

VENDOR_SEGMENTS = ("Industry Forms and Approaches", "mujoco")

BINARY_SUFFIXES = {
    ".7z",
    ".bin",
    ".bmp",
    ".dll",
    ".exe",
    ".gif",
    ".gz",
    ".ico",
    ".jpeg",
    ".jpg",
    ".model",
    ".onnx",
    ".parquet",
    ".pb",
    ".pkl",
    ".png",
    ".pt",
    ".pyc",
    ".safetensors",
    ".so",
    ".tflite",
    ".webp",
    ".zip",
}

PRODUCTION_AREA_HINTS: tuple[tuple[str, str, str], ...] = (
    (
        "RAI\\rai\\cp7_translation.py",
        "checkpoint_integrity",
        "Replace development attestations with replay-verified production attestations before CP7 can certify external translation.",
    ),
    (
        "VL_Dev Folder\\vl_GPU Full\\vl_gpu_full\\gpu.py",
        "gpu_semantics",
        "Promote demo graphics kernels into law-backed GPU semantics with explicit miss/hit and memory invariants.",
    ),
    (
        "G version",
        "core_interface_contracts",
        "Turn pass-only abstract interfaces into executable contracts or typed protocols with failure receipts.",
    ),
    (
        "A_Infra",
        "agent_service_surface",
        "Promote agent-facing demos into bounded, receipt-backed production routes with explicit limits and replay.",
    ),
)


def jsonable(value: Any) -> Any:
    # Math: audit output is projected into finite JSON carriers so equal scans
    # produce equal digest coordinates.
    if isinstance(value, Mapping):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(item) for item in value]
    if isinstance(value, Path):
        return str(value)
    return value


def canonical_json(value: Any) -> str:
    # Math: canonical JSON J(x) is the byte normal form for audit digests.
    return json.dumps(jsonable(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=repr)


def digest_payload(value: Any, *, size: int = 16) -> str:
    # Math: BLAKE2b(J(x)) compresses an audit state into a stable coordinate.
    return hashlib.blake2b(canonical_json(value).encode("utf-8"), digest_size=size).hexdigest()


def _segment_excluded(segment: str) -> bool:
    # Math: generated-state exclusion is a predicate over one path coordinate:
    # exclude(s)=1 when s is in E or s has the suffix "_state".
    lower = segment.lower()
    return segment in DEFAULT_EXCLUDES or lower.endswith("_state")


def _excluded_parts(parts_in_order: tuple[str, ...], *, include_vendor: bool) -> bool:
    # Math: path exclusion is finite set intersection
    # 1[(segments(path) intersection E) != empty] with an optional vendor quotient.
    parts = set(parts_in_order)
    if parts & set(DEFAULT_EXCLUDES):
        return True
    if any(_segment_excluded(part) for part in parts_in_order):
        return True
    if not include_vendor and any(segment in parts_in_order for segment in VENDOR_SEGMENTS):
        return True
    return False


def _path_excluded(path: Path, root: Path, *, include_vendor: bool) -> bool:
    # Math: a concrete path inherits the same segment predicate as its relative
    # coordinate vector p=(p_1,...,p_n).
    try:
        parts = tuple(path.relative_to(root).parts)
    except ValueError:
        parts = tuple(path.parts)
    if not include_vendor and any(segment in path.parts for segment in VENDOR_SEGMENTS):
        return True
    return _excluded_parts(parts, include_vendor=include_vendor)


def _iter_files(
    root: Path,
    *,
    include_vendor: bool,
    max_bytes: int,
    max_files: int | None = None,
) -> Iterable[tuple[Path, dict[str, int]]]:
    # Math: traversal is a pruned tree walk. At directory d, children C(d) are
    # replaced by C(d) \ E before descent, so excluded subtrees contribute zero
    # scan cost instead of being filtered after enumeration.
    base = root.resolve()
    metrics = {"files_seen": 0, "files_scanned": 0, "dirs_pruned": 0, "bytes_scanned": 0, "file_limit_reached": 0}
    for dirpath, dirnames, filenames in os.walk(base):
        current = Path(dirpath)
        try:
            rel_parts = tuple(current.relative_to(base).parts)
        except ValueError:
            rel_parts = tuple(current.parts)
        if rel_parts and _excluded_parts(rel_parts, include_vendor=include_vendor):
            metrics["dirs_pruned"] += 1
            dirnames[:] = []
            continue

        kept_dirs: list[str] = []
        for dirname in sorted(dirnames):
            child = current / dirname
            try:
                child_parts = tuple(child.relative_to(base).parts)
            except ValueError:
                child_parts = tuple(child.parts)
            if _excluded_parts(child_parts, include_vendor=include_vendor):
                metrics["dirs_pruned"] += 1
                continue
            kept_dirs.append(dirname)
        dirnames[:] = kept_dirs

        for filename in sorted(filenames):
            if max_files is not None and metrics["files_scanned"] >= max(1, int(max_files)):
                metrics["file_limit_reached"] = 1
                yield base, dict(metrics)
                return
            path = current / filename
            metrics["files_seen"] += 1
            if _path_excluded(path, base, include_vendor=include_vendor):
                continue
            if path.suffix.lower() in BINARY_SUFFIXES:
                continue
            try:
                size = path.stat().st_size
            except OSError:
                continue
            if size > int(max_bytes):
                continue
            metrics["files_scanned"] += 1
            metrics["bytes_scanned"] += int(size)
            yield path, dict(metrics)
    yield base, dict(metrics)


def _severity(kind: str, path: Path, line: str) -> int:
    # Math: severity is an ordinal priority coordinate: executable blockers
    # outrank docs, tests, and historical notes.
    suffix = path.suffix.lower()
    text = line.lower()
    if suffix in {".md", ".txt", ".json", ".jsonl"}:
        return 4
    if kind == "not_implemented":
        return 0
    if suffix == ".py" and kind == "pass_statement" and "tests" not in {part.lower() for part in path.parts}:
        return 1
    if kind == "placeholder" and suffix == ".py":
        return 1
    if kind == "todo" and suffix in {".py", ".ts", ".js", ".rs", ".c", ".cc", ".h"}:
        return 2
    if "demo" in text or kind == "demo_toy":
        return 3
    return 4


def _production_area(path: str) -> tuple[str, str]:
    # Math: area assignment is a first-match projection from a path coordinate
    # into a finite production-domain basis {checkpoint, GPU, core, service}.
    normalized = path.replace("/", "\\")
    for prefix, area, action in PRODUCTION_AREA_HINTS:
        if normalized.startswith(prefix):
            return area, action
    if path.endswith(".py"):
        return "source_runtime", "Promote executable source markers into checked contracts, tests, or explicit failure paths."
    return "documentation_or_artifact", "Use as supporting evidence; production promotion should target the executable surface it describes."


def _promotion_plan(items: list[dict[str, Any]], *, limit: int = 12) -> list[dict[str, Any]]:
    # Math: promotion ranking groups debt coordinates by path and scores each
    # group as S(path)=sum_i w(severity_i, kind_i), a stable priority functional.
    weights = {
        "not_implemented": 12.0,
        "pass_statement": 8.0,
        "placeholder": 7.0,
        "todo": 4.0,
        "demo_toy": 2.0,
        "promote_file": 2.5,
    }
    grouped: dict[str, dict[str, Any]] = {}
    for item in items:
        path = str(item["path"])
        bucket = grouped.setdefault(
            path,
            {
                "path": path,
                "score": 0.0,
                "marker_count": 0,
                "kinds": {},
                "max_severity": 4,
                "sample_lines": [],
            },
        )
        severity = int(item.get("severity", 4))
        kind = str(item.get("kind", "unknown"))
        bucket["score"] = float(bucket["score"]) + weights.get(kind, 1.0) * float(5 - severity)
        bucket["marker_count"] = int(bucket["marker_count"]) + 1
        bucket["max_severity"] = min(int(bucket["max_severity"]), severity)
        kinds = dict(bucket["kinds"])
        kinds[kind] = int(kinds.get(kind, 0)) + 1
        bucket["kinds"] = kinds
        if len(bucket["sample_lines"]) < 3:
            bucket["sample_lines"].append(
                {"line": int(item.get("line", 0)), "kind": kind, "preview": str(item.get("preview", ""))}
            )
    plan: list[dict[str, Any]] = []
    for bucket in grouped.values():
        area, action = _production_area(str(bucket["path"]))
        bucket["production_area"] = area
        bucket["recommended_action"] = action
        bucket["plan_digest"] = digest_payload(bucket, size=12)
        plan.append(bucket)
    plan.sort(key=lambda row: (-float(row["score"]), int(row["max_severity"]), str(row["path"])))
    return plan[: max(1, int(limit))]


def _line_items(path: Path, root: Path, *, max_line_length: int = 240) -> list[dict[str, Any]]:
    # Math: every matched line becomes one debt coordinate keyed by relative
    # path, line number, pattern kind, and bounded preview text.
    if path.resolve() == Path(__file__).resolve():
        return []
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return []
    items: list[dict[str, Any]] = []
    lines = text.splitlines()
    for number, line in enumerate(lines, start=1):
        for kind, pattern in PATTERNS:
            if not pattern.search(line):
                continue
            if kind == "pass_statement":
                # Math: an exception-handler pass is an explicit control-flow
                # null action, not necessarily an unfinished implementation.
                previous = ""
                for prior in reversed(lines[: number - 1]):
                    if prior.strip():
                        previous = prior.strip()
                        break
                if previous.startswith("except "):
                    continue
            preview = line.strip()[:max_line_length]
            severity = _severity(kind, path, line)
            item = {
                "path": str(path.relative_to(root)),
                "line": number,
                "kind": kind,
                "severity": severity,
                "preview": preview,
                "item_digest": digest_payload({"path": str(path.relative_to(root)), "line": number, "kind": kind, "preview": preview}, size=12),
            }
            items.append(item)
            break
    return items


def _filename_items(path: Path, root: Path) -> list[dict[str, Any]]:
    # Math: demo/toy/stub filenames are structural signals even when no line
    # contains a marker; each file becomes one promotion candidate coordinate.
    name = path.name.lower()
    if not any(token in name for token in ("demo", "toy", "stub", "mock", "todo", "prototype")):
        return []
    relative = str(path.relative_to(root))
    kind = "promote_file"
    return [
        {
            "path": relative,
            "line": 0,
            "kind": kind,
            "severity": 3,
            "preview": f"filename:{path.name}",
            "item_digest": digest_payload({"path": relative, "kind": kind}, size=12),
        }
    ]


def scan_scaffold_debt(
    root: str | Path,
    *,
    include_vendor: bool = False,
    limit: int = 200,
    max_bytes: int = 1_000_000,
    max_files: int | None = None,
) -> dict[str, Any]:
    # Math: scan(root)=sorted debt vector, grouped counts, and digest. Sorting
    # by severity then path makes the next utility-promotion frontier stable.
    base = Path(root).resolve()
    items: list[dict[str, Any]] = []
    scan_metrics = {"files_seen": 0, "files_scanned": 0, "dirs_pruned": 0, "bytes_scanned": 0, "file_limit_reached": 0}
    for path, metrics in _iter_files(
        base,
        include_vendor=include_vendor,
        max_bytes=max(1, int(max_bytes)),
        max_files=max_files,
    ):
        scan_metrics = metrics
        if path == base:
            break
        items.extend(_filename_items(path, base))
        items.extend(_line_items(path, base))
    items.sort(key=lambda item: (int(item["severity"]), str(item["path"]), int(item["line"]), str(item["kind"])))
    counts_by_kind: dict[str, int] = {}
    counts_by_severity: dict[str, int] = {}
    for item in items:
        counts_by_kind[str(item["kind"])] = counts_by_kind.get(str(item["kind"]), 0) + 1
        counts_by_severity[str(item["severity"])] = counts_by_severity.get(str(item["severity"]), 0) + 1
    active_limit = max(1, int(limit))
    result = {
        "schema": SCHEMA,
        "status": "modeled",
        "root": str(base),
        "include_vendor": bool(include_vendor),
        "max_bytes": int(max_bytes),
        "max_files": None if max_files is None else int(max_files),
        "scan_metrics": scan_metrics,
        "item_count": len(items),
        "counts_by_kind": counts_by_kind,
        "counts_by_severity": counts_by_severity,
        "items": items[:active_limit],
        "promotion_plan": _promotion_plan(items, limit=min(active_limit, 12)),
        "truncated": len(items) > active_limit,
    }
    result["audit_digest"] = digest_payload({key: value for key, value in result.items() if key != "items"}, size=24)
    result["frontier_digest"] = digest_payload(items[:active_limit], size=24)
    return result
