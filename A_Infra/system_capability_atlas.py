from __future__ import annotations

"""Public-safe capability atlas for the Intelligent Emulation workspace.

The atlas is a deterministic shape projection over the whole workspace. It
counts every visible file coordinate that is not an obvious cache/build tree,
indexes source/doc/artifact files below a bounded byte size, parses Python
symbol surfaces, and optionally folds in the live AgentMachineAPI discovery
surface. It does not publish file contents, private local paths, secrets, or
private-ops trees.
"""

import argparse
import ast
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import warnings
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence


SCHEMA = "intelligent_emulation.system_capability_atlas.v1"

SOURCE_SUFFIXES = {
    ".c",
    ".cc",
    ".cpp",
    ".cu",
    ".h",
    ".hpp",
    ".json",
    ".jsonl",
    ".md",
    ".py",
    ".rs",
    ".sol",
    ".toml",
    ".ts",
    ".txt",
    ".wat",
}

BINARY_SUFFIXES = {
    ".7z",
    ".bin",
    ".bmp",
    ".cache",
    ".cubin",
    ".dll",
    ".exe",
    ".fatbin",
    ".gif",
    ".gz",
    ".ico",
    ".jpeg",
    ".jpg",
    ".lib",
    ".model",
    ".obj",
    ".onnx",
    ".parquet",
    ".pb",
    ".pkl",
    ".png",
    ".pt",
    ".pth",
    ".pyc",
    ".safetensors",
    ".so",
    ".tflite",
    ".webp",
    ".zip",
}

GENERATED_SEGMENTS = {
    ".benchmarks",
    ".git",
    ".hypothesis",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".tools",
    ".venv",
    "__pycache__",
    "agent_machine_state",
    "artifacts",
    "build",
    "cache",
    "cell_surface",
    "dist",
    "logs",
    "node_modules",
    "outputs",
    "receipts",
    "runs",
    "state",
    "target",
    "venv",
}

PRIVATE_SEGMENTS = {
    "_private_ops",
    "Coinbase",
    "coinbase",
}

SENSITIVE_NAME_RE_PARTS = (
    "secret",
    "token",
    "bearer",
    "password",
    "credential",
    "api_key",
    "api-key",
    "cdp_api",
    "key_file",
    "local_path",
    "payment_signature",
    "private_key",
    "receipt_path",
)

TOP_LEVEL_ROLE_HINTS: Mapping[str, str] = {
    "A_Infra": "agent-facing service, receipts, proof benchmarks, funding packets, and Cell-0 distribution",
    "RAI": "recursive AI evolution kernel, byte-row certification, VL ground operations, and autonomy loop",
    "BitMine": "proof-of-work and mining signal lab over SHA-256d/Scrypt and VL candidate geometry",
    "Byte Channel": "byte reservoir, byte interpreter, FPGA reservoir, and byte-channel theory",
    "VL_Dev Folder": "standalone VL CPU/GPU/C_AGI/CHIP development substrates",
    "VL_Continuity": "geometric continuity, holonomy, rotor, and living-map layer",
    "Intelligent Emulator": "simchip/BGPT emulator, manifold generation, recursive refinement, and training experiments",
    "General Bit Predict": "general recurrence extraction, orbit prediction, and universal emulator direction",
    "8bit Predict": "6502 byte prediction and structural recurrence experiments",
    "16bit Predict": "65816 halfword prediction experiments",
    "32bit Predict": "RV32/Unicorn 32-bit prediction experiments",
    "64bit Predict": "64-bit architecture prediction experiments",
    "2048bit predict": "wide-state decoder and high-dimensional prediction experiments",
    "Chaotic CPU": "chaotic CPU emulator and mining/architecture manifest",
    "G version": "small agent OS scheduler, IPC, core, cache, and memory model",
    "x402": "HTTP 402 payment gateway, wallet, JWT, and paid-call demo rail",
    "MCP": "MCP bridge/server surface",
    "MathByte Structure Docs": "formula/codon library for MathByte and VL translation",
    "Math Exploration": "mathematical probes and exploratory proofs",
    "Robotics": "robotics and simulator integration/reference surface",
    "Industry Forms and Approaches": "external industry/reference substrates for comparison and VL rebuilding",
    "Procedural Architecture Generation": "model/agent architecture synthesis prototypes",
    "Address 168108": "substrate and bridge experiments around a fixed address coordinate",
    "Gauntlet": "multi-domain proof gauntlet runs and extraction tools",
    "Use Case": "use-case experiments and integration sketches",
    "Personal Utility": "local utility and receipt experiments",
}

TAG_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("emulation", ("emulat", "vm", "hypervisor", "qemu", "unicorn", "simchip", "cpu", "gpu", "fpga", "wasm", "chip")),
    ("virtual_layer", ("virtual layer", "vl_", "mathbyte", "codonic", "holonomy", "rotor", "manifold", "geodesic", "quine")),
    ("agent", ("agent", "c_agi", "rai", "scheduler", "operator", "autonom", "distributed", "fabric", "mcp")),
    ("proof", ("proof", "receipt", "benchmark", "verifier", "digest", "exact", "shadow", "gauntlet")),
    ("funding", ("funding", "x402", "payment", "settlement", "bazaar", "revenue", "capital", "mining", "bitmine")),
    ("compression", ("compress", "recurrence", "predict", "byte", "reservoir", "entropy", "codec")),
    ("robotics", ("robot", "mujoco", "actuator", "simulation")),
    ("reference", ("industry forms", "reference", "approaches", "unicorn", "rr", "nyx", "libafl")),
)


def jsonable(value: Any) -> Any:
    # Math: JSON projection J maps arbitrary local values into a finite carrier
    # so equality and digesting are defined independent of Python object ids.
    if isinstance(value, Mapping):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(item) for item in value]
    if isinstance(value, set):
        return [jsonable(item) for item in sorted(value, key=repr)]
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, bytes):
        return value.hex()
    return value


def canonical_json(value: Any) -> str:
    # Math: C(x)=sort_keys(J(x)) is the canonical byte normal form used by all
    # atlas digests.
    return json.dumps(jsonable(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=repr)


def digest_payload(value: Any, *, size: int = 16) -> str:
    # Math: BLAKE2b(C(x)) embeds each finite atlas coordinate into a fixed-size
    # address.
    return hashlib.blake2b(canonical_json(value).encode("utf-8"), digest_size=size).hexdigest()


def file_digest(path: Path, *, size: int = 16) -> str:
    # Math: raw file digest H(bytes(path)) proves the indexed file coordinate
    # without publishing its contents.
    digest = hashlib.blake2b(digest_size=size)
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def utc_now() -> str:
    # Math: wall-clock time labels one atlas observation; structural identity is
    # carried by digest fields over observed finite coordinates.
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def project_root_from_workspace(workspace: str | Path) -> Path:
    # Math: A_Infra is a coordinate patch; the full product space is its parent
    # when the workspace argument points directly at that patch.
    root = Path(workspace).resolve()
    return root.parent if root.name == "A_Infra" else root


def _relpath(path: Path, root: Path) -> str:
    # Math: pi_rel maps absolute paths to project-relative coordinates and
    # returns the empty coordinate outside the project root.
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return ""


def _parts(path: Path, root: Path) -> tuple[str, ...]:
    # Math: a path is treated as a finite word over directory/file segments.
    rel = _relpath(path, root)
    return tuple(Path(rel).parts) if rel else tuple(path.parts)


def _top_level(path: Path, root: Path) -> str:
    # Math: top-level subsystem projection tau(p)=p_0, with root files mapped
    # to their own filename coordinate.
    parts = _parts(path, root)
    return parts[0] if parts else path.name


def _public_subsystem_name(top: str) -> str:
    # Math: private subsystem names are quotient-mapped to digest labels so
    # aggregate counts survive while private path coordinates do not.
    if top in PRIVATE_SEGMENTS:
        return "redacted_private_subsystem_" + digest_payload(top, size=8)
    return top


def _has_generated_segment(parts: Sequence[str]) -> bool:
    # Math: generated exclusion is set membership over path word segments plus
    # a prefix test for temporary state coordinates.
    return any(part in GENERATED_SEGMENTS or part.startswith(".tmp") or part.endswith("_state") for part in parts)


def _has_private_segment(parts: Sequence[str]) -> bool:
    # Math: private exclusion is a Boolean predicate over path segments; private
    # coordinates contribute counts but not public file/symbol names.
    return any(part in PRIVATE_SEGMENTS for part in parts)


def _is_sensitive_text(value: str) -> bool:
    # Math: sensitive-name filtering is substring membership over a lower-case
    # symbolic coordinate, preventing public leakage through filenames/symbols.
    lower = value.lower()
    return any(part in lower for part in SENSITIVE_NAME_RE_PARTS)


def _is_indexable(path: Path, root: Path, *, max_file_bytes: int, public_safe: bool) -> bool:
    # Math: indexability I(p) is an intersection of source suffix, byte bound,
    # generated/private/sensitive predicates, and ordinary-file existence.
    parts = _parts(path, root)
    if _has_generated_segment(parts):
        return False
    if public_safe and (_has_private_segment(parts) or _is_sensitive_text("/".join(parts))):
        return False
    if path.suffix.lower() in BINARY_SUFFIXES or path.suffix.lower() not in SOURCE_SUFFIXES:
        return False
    try:
        return path.is_file() and path.stat().st_size <= int(max_file_bytes)
    except OSError:
        return False


def classify_tags(*values: str) -> tuple[str, ...]:
    # Math: tags are a finite feature vector phi(text) where each coordinate is
    # activated by substring membership in path, symbol, role, and heading text.
    text = " ".join(values).lower()
    tags = [tag for tag, needles in TAG_RULES if any(needle in text for needle in needles)]
    return tuple(tags)


def _safe_symbol_name(name: str, *, public_safe: bool) -> str:
    # Math: symbol projection either preserves a public coordinate or replaces a
    # sensitive coordinate with a digest address.
    if public_safe and _is_sensitive_text(name):
        return "redacted_symbol_" + digest_payload(name, size=8)
    return name


def _function_signature(node: ast.FunctionDef | ast.AsyncFunctionDef) -> Mapping[str, Any]:
    # Math: a function signature is reduced to arity and Boolean feature counts,
    # not source text, preserving the call-shape geometry.
    args = node.args
    positional = len(args.posonlyargs) + len(args.args)
    keyword_only = len(args.kwonlyargs)
    defaults = len(args.defaults) + sum(1 for item in args.kw_defaults if item is not None)
    return {
        "async": isinstance(node, ast.AsyncFunctionDef),
        "positional_count": positional,
        "keyword_only_count": keyword_only,
        "vararg": bool(args.vararg),
        "kwarg": bool(args.kwarg),
        "default_count": defaults,
    }


def parse_python_surface(path: Path, root: Path, *, public_safe: bool) -> Mapping[str, Any]:
    # Math: Python AST parsing projects source bytes to a syntax tree; symbols
    # are the finite relation (kind,name,line,shape) over that tree.
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            tree = ast.parse(text)
    except (OSError, SyntaxError, ValueError) as exc:
        return {
            "parse_status": "failed",
            "parse_error": type(exc).__name__,
            "class_count": 0,
            "function_count": 0,
            "symbols": [],
        }

    symbols: list[Mapping[str, Any]] = []
    class_stack: list[str] = []

    class Visitor(ast.NodeVisitor):
        # Math: AST visitation is a preorder traversal over the syntax tree,
        # emitting each class/function coordinate once.

        def visit_ClassDef(self, node: ast.ClassDef) -> Any:
            symbol = {
                "kind": "class",
                "name": _safe_symbol_name(node.name, public_safe=public_safe),
                "line": int(getattr(node, "lineno", 0)),
                "method_count": sum(isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) for child in node.body),
            }
            symbols.append(symbol)
            class_stack.append(node.name)
            self.generic_visit(node)
            class_stack.pop()

        def visit_FunctionDef(self, node: ast.FunctionDef) -> Any:
            self._visit_function(node)

        def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> Any:
            self._visit_function(node)

        def _visit_function(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
            owner = ".".join(class_stack)
            symbol = {
                "kind": "method" if owner else "function",
                "name": _safe_symbol_name(node.name, public_safe=public_safe),
                "line": int(getattr(node, "lineno", 0)),
                "owner": _safe_symbol_name(owner, public_safe=public_safe) if owner else "",
                "signature_shape": _function_signature(node),
            }
            symbols.append(symbol)
            self.generic_visit(node)

    Visitor().visit(tree)
    return {
        "parse_status": "ok",
        "class_count": sum(1 for item in symbols if item.get("kind") == "class"),
        "function_count": sum(1 for item in symbols if item.get("kind") in {"function", "method"}),
        "symbols": symbols,
    }


def markdown_headings(path: Path, *, limit: int = 16) -> tuple[str, ...]:
    # Math: Markdown is projected to a bounded ordered heading vector h_0..h_n,
    # preserving document shape without copying body text.
    headings: list[str] = []
    try:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            stripped = line.strip()
            if stripped.startswith("#"):
                heading = stripped.lstrip("#").strip()
                if heading and not _is_sensitive_text(heading):
                    headings.append(heading[:120])
            if len(headings) >= int(limit):
                break
    except OSError:
        return ()
    return tuple(headings)


def json_shape(path: Path, *, limit: int = 24) -> Mapping[str, Any]:
    # Math: JSON projection keeps schema and top-level key basis; nested values
    # are intentionally discarded to avoid accidental secret publication.
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"parse_status": "failed", "keys": []}
    if isinstance(raw, Mapping):
        keys = [str(key) for key in raw.keys() if not _is_sensitive_text(str(key))]
        return {
            "parse_status": "ok",
            "schema": str(raw.get("schema", ""))[:160] if not _is_sensitive_text(str(raw.get("schema", ""))) else "",
            "top_level_keys": sorted(keys)[: int(limit)],
            "top_level_key_count": len(keys),
        }
    if isinstance(raw, Sequence) and not isinstance(raw, (str, bytes, bytearray)):
        return {"parse_status": "ok", "array_length": len(raw), "keys": []}
    return {"parse_status": "ok", "scalar_type": type(raw).__name__, "keys": []}


def _source_surface(path: Path, root: Path, *, public_safe: bool) -> Mapping[str, Any]:
    # Math: one source row is the tuple (relative path, suffix, bytes, digest,
    # tags, optional shape projection).
    rel = _relpath(path, root)
    stat = path.stat()
    role_hint = TOP_LEVEL_ROLE_HINTS.get(_top_level(path, root), "")
    base: dict[str, Any] = {
        "source_ref": rel,
        "suffix": path.suffix.lower() or "<none>",
        "bytes": int(stat.st_size),
        "file_digest": file_digest(path),
        "top_level": _top_level(path, root),
        "role_hint": role_hint,
    }
    shape_values = [rel, role_hint]
    if path.suffix.lower() == ".py":
        surface = parse_python_surface(path, root, public_safe=public_safe)
        base["python_surface"] = surface
        for symbol in surface.get("symbols", []):
            if isinstance(symbol, Mapping):
                shape_values.append(str(symbol.get("name", "")))
    elif path.suffix.lower() == ".md":
        headings = markdown_headings(path)
        base["markdown_surface"] = {"heading_count": len(headings), "headings": list(headings)}
        shape_values.extend(headings)
    elif path.suffix.lower() in {".json", ".jsonl"}:
        base["json_surface"] = json_shape(path)
    base["tags"] = list(classify_tags(*shape_values))
    return base


@dataclass
class ScanState:
    """Mutable counters for one atlas traversal."""

    # Math: ScanState is the finite counting measure mu over workspace files,
    # partitions, and visibility predicates.

    file_count: int = 0
    byte_count: int = 0
    generated_file_count: int = 0
    private_file_count: int = 0
    sensitive_name_file_count: int = 0
    oversize_file_count: int = 0
    binary_file_count: int = 0
    indexed_file_count: int = 0
    parse_error_count: int = 0
    by_top_level: Counter[str] = field(default_factory=Counter)
    by_suffix: Counter[str] = field(default_factory=Counter)
    indexed_by_top_level: Counter[str] = field(default_factory=Counter)
    indexed_by_suffix: Counter[str] = field(default_factory=Counter)
    symbol_counts_by_top_level: defaultdict[str, Counter[str]] = field(default_factory=lambda: defaultdict(Counter))
    tag_counts_by_top_level: defaultdict[str, Counter[str]] = field(default_factory=lambda: defaultdict(Counter))


def _walk_workspace(root: Path) -> Iterable[Path]:
    # Math: traversal is a rooted tree walk with generated/cache subtrees pruned
    # before descent so the cost is proportional to relevant workspace shape.
    for dirpath, dirnames, filenames in os.walk(root):
        current = Path(dirpath)
        parts = _parts(current, root)
        if parts and _has_generated_segment(parts):
            dirnames[:] = []
            continue
        kept: list[str] = []
        for dirname in sorted(dirnames):
            if (current / dirname).is_symlink():
                continue
            child_parts = _parts(current / dirname, root)
            if _has_generated_segment(child_parts):
                continue
            kept.append(dirname)
        dirnames[:] = kept
        for filename in sorted(filenames):
            yield current / filename


def _tracked_workspace_files(root: Path) -> tuple[Path, ...]:
    # Math: when a git membrane exists, public atlas support is the finite set
    # T=tracked files. This prevents public descriptors from claiming local-only
    # coordinates that a clean clone cannot observe.
    git_dir = root / ".git"
    if not git_dir.exists():
        return ()
    try:
        result = subprocess.run(
            ["git", "ls-files"],
            cwd=root,
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
    except (OSError, subprocess.CalledProcessError):
        return ()
    paths: list[Path] = []
    for line in result.stdout.splitlines():
        rel = line.strip()
        if rel:
            paths.append(root / rel)
    return tuple(paths)


def _atlas_file_iter(root: Path) -> Iterable[Path]:
    # Math: atlas support chooses tracked files when available; otherwise it
    # falls back to the raw workspace tree for non-git fixtures and archives.
    tracked = _tracked_workspace_files(root)
    if tracked:
        for path in tracked:
            yield path
        return
    yield from _walk_workspace(root)


def _runtime_capabilities(project_root: Path, *, public_safe: bool) -> Mapping[str, Any]:
    # Math: runtime discovery samples the live capability basis C(api) and
    # projects it to public id/subsystem/contract metadata.
    a_infra = project_root / "A_Infra"
    if not (a_infra / "agent_machine_api.py").exists():
        return {"status": "unavailable", "capability_count": 0, "capabilities": []}
    old_path = list(sys.path)
    inserted = str(a_infra.resolve())
    if inserted not in sys.path:
        sys.path.insert(0, inserted)
    try:
        from agent_machine_api import AgentMachineAPI

        with tempfile.TemporaryDirectory(prefix="ie_atlas_state_") as tempdir:
            api = AgentMachineAPI(root=a_infra.resolve(), state_root=Path(tempdir))
            discovery = api.discover()
    except Exception as exc:
        return {"status": "failed", "capability_count": 0, "capabilities": [], "error": type(exc).__name__}
    finally:
        sys.path[:] = old_path

    capabilities: list[Mapping[str, Any]] = []
    for item in discovery.get("capabilities", []):
        if not isinstance(item, Mapping):
            continue
        capability_id = str(item.get("capability_id", ""))
        if public_safe and _is_sensitive_text(capability_id):
            continue
        projected = {
            "capability_id": capability_id,
            "subsystem": str(item.get("subsystem", ""))[:120],
            "purpose_digest": digest_payload(str(item.get("purpose", "")), size=12),
            "input_keys": sorted(
                str(key)
                for key in (item.get("input_contract", {}) if isinstance(item.get("input_contract"), Mapping) else {}).keys()
                if not _is_sensitive_text(str(key))
            ),
            "proof_keys": sorted(
                str(key)
                for key in (item.get("proof_contract", {}) if isinstance(item.get("proof_contract"), Mapping) else {}).keys()
                if not _is_sensitive_text(str(key))
            ),
            "tags": list(classify_tags(capability_id, str(item.get("subsystem", "")), str(item.get("purpose", "")))),
        }
        capabilities.append(projected)
    capabilities.sort(key=lambda row: str(row.get("capability_id", "")))
    return {
        "status": "ok",
        "capability_count": len(capabilities),
        "capabilities": capabilities,
        "capability_basis_digest": digest_payload(capabilities, size=32),
    }


def _subsystem_rows(state: ScanState) -> tuple[Mapping[str, Any], ...]:
    # Math: subsystem rows aggregate file and symbol counts by top-level path
    # coordinate, creating a coarse product-space decomposition.
    rows: list[Mapping[str, Any]] = []
    for top in sorted(state.by_top_level):
        public_top = _public_subsystem_name(top)
        tag_counts = state.tag_counts_by_top_level[top]
        symbol_counts = state.symbol_counts_by_top_level[top]
        payload = {
            "subsystem": public_top,
            "role_hint": "" if top in PRIVATE_SEGMENTS else TOP_LEVEL_ROLE_HINTS.get(top, ""),
            "file_count": int(state.by_top_level[top]),
            "indexed_file_count": int(state.indexed_by_top_level[top]),
            "python_class_count": int(symbol_counts.get("class", 0)),
            "python_function_count": int(symbol_counts.get("function", 0) + symbol_counts.get("method", 0)),
            "dominant_tags": [tag for tag, _ in tag_counts.most_common(8)],
            "visibility": "redacted_private" if top in PRIVATE_SEGMENTS else "public_safe",
        }
        rows.append({**payload, "subsystem_digest": digest_payload(payload, size=12)})
    return tuple(rows)


def build_system_capability_atlas(
    workspace: str | Path,
    *,
    public_safe: bool = True,
    max_file_bytes: int = 512 * 1024,
) -> Mapping[str, Any]:
    # Math: atlas construction is the finite projection
    # A = pi_public(files, symbols, docs, runtime_capabilities), then digest(A).
    project_root = project_root_from_workspace(workspace)
    generated_at = utc_now()
    state = ScanState()
    sources: list[Mapping[str, Any]] = []

    for path in _atlas_file_iter(project_root):
        if not _relpath(path, project_root):
            continue
        try:
            stat = path.stat()
        except OSError:
            continue
        parts = _parts(path, project_root)
        top = _top_level(path, project_root)
        suffix = path.suffix.lower() or "<none>"
        state.file_count += 1
        state.byte_count += int(stat.st_size)
        state.by_top_level[top] += 1
        state.by_suffix[suffix] += 1
        if _has_private_segment(parts):
            state.private_file_count += 1
        if _is_sensitive_text("/".join(parts)):
            state.sensitive_name_file_count += 1
        if suffix in BINARY_SUFFIXES:
            state.binary_file_count += 1
        if stat.st_size > int(max_file_bytes):
            state.oversize_file_count += 1

        if not _is_indexable(path, project_root, max_file_bytes=max_file_bytes, public_safe=public_safe):
            continue
        try:
            row = _source_surface(path, project_root, public_safe=public_safe)
        except OSError:
            continue
        sources.append(row)
        state.indexed_file_count += 1
        state.indexed_by_top_level[top] += 1
        state.indexed_by_suffix[suffix] += 1
        if row.get("tags"):
            for tag in row.get("tags", []):
                state.tag_counts_by_top_level[top][str(tag)] += 1
        python_surface = row.get("python_surface", {})
        if "python_surface" in row and isinstance(python_surface, Mapping):
            if python_surface.get("parse_status") != "ok":
                state.parse_error_count += 1
            for symbol in python_surface.get("symbols", []):
                if isinstance(symbol, Mapping):
                    state.symbol_counts_by_top_level[top][str(symbol.get("kind", ""))] += 1

    sources.sort(key=lambda row: str(row.get("source_ref", "")))
    runtime = _runtime_capabilities(project_root, public_safe=public_safe)
    scan_summary = {
        "file_count": state.file_count,
        "byte_count": state.byte_count,
        "indexed_file_count": state.indexed_file_count,
        "binary_file_count": state.binary_file_count,
        "oversize_file_count": state.oversize_file_count,
        "private_file_count": state.private_file_count,
        "sensitive_name_file_count": state.sensitive_name_file_count,
        "python_parse_error_count": state.parse_error_count,
        "top_level_count": len(state.by_top_level),
        "suffix_count": len(state.by_suffix),
        "by_suffix": dict(sorted(state.by_suffix.items())),
        "indexed_by_suffix": dict(sorted(state.indexed_by_suffix.items())),
    }
    payload = {
        "schema": SCHEMA,
        "generated_at": generated_at,
        "public_safe": bool(public_safe),
        "scan_summary": scan_summary,
        "subsystems": list(_subsystem_rows(state)),
        "runtime_capabilities": runtime,
        "source_surfaces": sources,
    }
    digest_basis = {
        "schema": payload["schema"],
        "generated_at": payload["generated_at"],
        "public_safe": payload["public_safe"],
        "scan_summary": payload["scan_summary"],
        "subsystems": payload["subsystems"],
        "runtime_capability_digest": runtime.get("capability_basis_digest", ""),
        "source_surface_digests": [row.get("file_digest", "") for row in sources],
    }
    return {
        **payload,
        "source_surface_count": len(sources),
        "atlas_digest": digest_payload(digest_basis, size=32),
    }


def write_json(path: Path, payload: Mapping[str, Any]) -> None:
    # Math: W(path,A)=pretty_json(J(A)) materializes one atlas coordinate for
    # Cell-0 publication and later digest re-reading.
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(jsonable(payload), indent=2, sort_keys=True, ensure_ascii=True) + "\n", encoding="utf-8")


def write_system_capability_atlas(
    workspace: str | Path,
    output_path: str | Path,
    *,
    public_safe: bool = True,
    max_file_bytes: int = 512 * 1024,
) -> Mapping[str, Any]:
    # Math: helper composition g(workspace,path)=write(build_atlas(workspace)).
    atlas = build_system_capability_atlas(workspace, public_safe=public_safe, max_file_bytes=max_file_bytes)
    write_json(Path(output_path), atlas)
    return atlas


def main(argv: Sequence[str] | None = None) -> int:
    # Math: CLI maps finite argv into one atlas JSON coordinate; success is the
    # existence of a digest-bound emitted atlas.
    parser = argparse.ArgumentParser(description="Generate a public-safe Intelligent Emulation capability atlas.")
    parser.add_argument("--workspace", default=".", help="Project root or A_Infra directory.")
    parser.add_argument("--output", default="", help="Optional output JSON path.")
    parser.add_argument("--max-file-bytes", type=int, default=512 * 1024, help="Maximum per-file scan size.")
    parser.add_argument("--include-private", action="store_true", help="Internal-only mode; do not use for public Cell-0 output.")
    args = parser.parse_args(argv)
    atlas = build_system_capability_atlas(
        args.workspace,
        public_safe=not bool(args.include_private),
        max_file_bytes=int(args.max_file_bytes),
    )
    if args.output:
        write_json(Path(args.output), atlas)
    print(json.dumps({"atlas_digest": atlas["atlas_digest"], "scan_summary": atlas["scan_summary"]}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
