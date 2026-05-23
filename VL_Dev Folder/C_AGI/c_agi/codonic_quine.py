"""Codonic Quine seeds and grounded transform coordinates.

This module turns a confirmed ground result, logical operation, and observing
intention into a self-reconstructing codonic seed packet. The packet is not a
UI artifact; it is passive structural memory: a seed that carries enough
canonical structure to recompute its own coordinate chart.
"""

from __future__ import annotations

import hashlib
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence

from .types import canonical_json, jsonable, stable_id, utc_now


SCHEMA = "c_agi.codonic_quine.v1"
CODONIC_QUINE_DIR = "codonic_quine"
CODONIC_QUINE_MANIFEST = "codonic_quine_manifest.jsonl"
DEFAULT_BASE_CHAIN = ("h2", "f4", "rs", "cr", "id")
DEFAULT_TRANSFORM_CODONS = ("xa", "ng", "ld", "st", "mv", "sw2", "qs2", "h2", "f4", "rs", "cr")


def _system_root() -> Path:
    # Math: the codebase root is the origin for optional VL CPU imports, so the
    # same quine packet can bind to the existing codonic address compiler.
    return Path(__file__).resolve().parents[2]


def _canonical_bytes(value: Any) -> bytes:
    # Math: canonical JSON sigma(x) is the quine's printable self-description;
    # all identities are hashes of this normal form.
    return canonical_json(value).encode("utf-8")


def _hash64(value: Any) -> int:
    # Math: H64(sigma(x)) projects arbitrary finite structure into the 64-bit
    # address lanes used by codonic navigation.
    return int.from_bytes(hashlib.blake2b(_canonical_bytes(value), digest_size=8).digest(), "big")


def _optional_cpu_modules() -> tuple[Any | None, Any | None]:
    # Math: optional imports preserve a total fallback map; when VL CPU exists,
    # the quine uses its native registry and seed compiler.
    root = _system_root()
    cpu_path = root / "vl_CPU Full"
    if cpu_path.exists() and str(cpu_path) not in sys.path:
        sys.path.insert(0, str(cpu_path))
    try:
        from vl_cpu_full import codonic as cpu_codonic
        from vl_cpu_full import seed as cpu_seed

        return cpu_codonic, cpu_seed
    except Exception:  # pragma: no cover - fallback for extracted packages
        return None, None


def _optional_virtual_layer_modules() -> tuple[Any | None, Any | None]:
    # Math: the src/virtual_layer modules provide proof objects for inverse
    # promotion; absence keeps the quine total by returning heuristic metadata.
    root = _system_root()
    src_path = root / "src"
    if src_path.exists() and str(src_path) not in sys.path:
        sys.path.insert(0, str(src_path))
    try:
        from virtual_layer import codonic as vl_codonic
        from virtual_layer import reversibility as vl_reversibility

        return vl_codonic, vl_reversibility
    except Exception:
        from . import vl_bridge
        return vl_bridge, vl_bridge


def _registry() -> Any | None:
    # Math: registry lookup is the finite codon basis R; absent R leaves the
    # builder with a hash-only coordinate fallback.
    cpu_codonic, _ = _optional_cpu_modules()
    if cpu_codonic is None:
        return None
    return cpu_codonic.CodonRegistry.with_defaults()


def _normalize_chain(chain: Iterable[str], registry: Any | None = None) -> tuple[str, ...]:
    # Math: normalization reduces a codon word by cancelling adjacent inverse
    # pairs and repeated self-inverse symbols, producing the reduced structure.
    active = _registry() if registry is None else registry
    symbols = tuple(str(symbol) for symbol in chain if str(symbol))
    if active is None:
        return symbols
    return tuple(active.normalize(symbols))


def _codon_inverse(symbol: str, registry: Any | None = None) -> tuple[str, bool, str]:
    # Math: inverse metadata turns a delta codon into a constraint coordinate:
    # applying c admits only histories compatible with c^-1 or self-inversion.
    active = _registry() if registry is None else registry
    if active is None:
        return "", False, "unknown inverse metadata"
    codon = active.ensure(str(symbol))
    inverse = str(codon.inverse or "")
    self_inverse = bool(codon.self_inverse)
    if self_inverse:
        return str(codon.symbol), True, "self-inverse codon constrains transform by round-trip identity"
    if inverse:
        return inverse, False, "declared inverse codon constrains valid reverse traversal"
    return "", False, "no declared inverse; transform remains one-way unless separately proven"


def _reversibility_certificate(symbols: Sequence[str], registry: Any | None = None) -> Mapping[str, Any]:
    # Math: inverse metadata is only a constraint until certified. This helper
    # lifts a CPU codon chain into src/virtual_layer's proof policy when that
    # module is available.
    vl_codonic, vl_reversibility = _optional_virtual_layer_modules()
    active = _registry() if registry is None else registry
    if vl_codonic is None or vl_reversibility is None or active is None:
        return {
            "available": False,
            "reversible": False,
            "condition": "proof module unavailable",
            "status": "heuristic",
        }
    codons = []
    for symbol in symbols:
        codon = active.ensure(str(symbol))
        codons.append(
            vl_codonic.Codon(
                symbol=str(codon.symbol),
                group=str(codon.group),
                local_id=int(codon.code) & ((1 << min(int(codon.bits), 8)) - 1),
                bits=min(max(int(codon.bits), 1), 8),
                arity=1,
                description=str(getattr(codon, "note", "")),
                inverse=codon.inverse,
                self_inverse=bool(codon.self_inverse),
            )
        )
    certificate = vl_reversibility.prove_codon_chain_reversibility(vl_codonic.CodonChain(tuple(codons)))
    summary = certificate.summary()
    return {
        "available": True,
        "reversible": bool(summary.get("reversible", False)),
        "condition": str(summary.get("condition", "")),
        "status": str(summary.get("report", {}).get("status", "heuristic")),
        "report": jsonable(summary.get("report", {})),
    }


def _compile_coordinate(
    chain: Sequence[str],
    *,
    input_x: int,
    state_id: int,
    time_t: int,
    depth: int,
    flags: int = 0,
    nonce: int = 0,
) -> Mapping[str, Any]:
    # Math: coordinate compilation maps (chain, input, state, time, depth) into
    # the VL CPU address compiler when available; otherwise the same tuple is
    # hashed into a deterministic fallback coordinate.
    cpu_codonic, cpu_seed = _optional_cpu_modules()
    if cpu_codonic is not None:
        address = cpu_codonic.compile_codon_address(
            chain,
            input_x=input_x,
            state_id=state_id,
            time_t=time_t,
            depth=depth,
            flags=flags,
            nonce=nonce,
        )
        summary = address.summary()
        seed_hex = str(summary["seed"]["hex"])
        seed_valid = bool(cpu_seed.verify_seed(bytes.fromhex(seed_hex))) if cpu_seed is not None else bool(summary["seed"]["valid"])
        return {
            "status": "bounded",
            "address": summary["address"],
            "nav_seed": summary["nav_seed"],
            "seed_hex": seed_hex,
            "seed_valid": seed_valid,
            "chain": summary["chain"],
            "time_t": int(summary["time_t"]),
            "depth": int(summary["depth"]),
            "run_counter": int(summary["seed"]["run_counter"]),
            "quaternion_k": int(summary["seed"]["quaternion_k"]),
        }
    payload = {
        "chain": list(chain),
        "input_x": f"{int(input_x) & ((1 << 64) - 1):016x}",
        "state_id": f"{int(state_id) & ((1 << 64) - 1):016x}",
        "time_t": int(time_t),
        "depth": int(depth),
        "flags": int(flags),
        "nonce": int(nonce),
    }
    return {
        "status": "heuristic",
        "address": f"{_hash64(payload):016x}",
        "nav_seed": f"{_hash64({'nav': payload}):016x}",
        "seed_hex": "",
        "seed_valid": False,
        "chain": list(chain),
        "time_t": int(time_t),
        "depth": int(depth),
        "run_counter": int(depth if depth > 0 else time_t),
        "quaternion_k": int(time_t) & ((1 << 32) - 1),
    }


def _codon_kernel(symbol: str, *, modulus: int, mask: int) -> Callable[[tuple[int, ...]], tuple[int, ...]]:
    # Math: each codon symbol is projected to a total endomap on Z_modulus. The
    # map is intentionally tiny: it is only the finite process used to reference
    # VL's grounded closure, while CPU Seed256 remains the canonical seed math.
    name = str(symbol)

    def kernel(state: tuple[int, ...]) -> tuple[int, ...]:
        x = int(state[0]) % int(modulus)
        if name in {"id", "mv"}:
            y = x
        elif name in {"xa", "sw2"}:
            y = x ^ int(mask)
        elif name == "ng":
            y = (-x) % int(modulus)
        elif name == "ld":
            y = (x + 1) % int(modulus)
        elif name == "st":
            y = (x - 1) % int(modulus)
        elif name == "qs2":
            y = ((x * 3) + 1) % int(modulus)
        elif name == "rs":
            y = ((x * 5) + 7) % int(modulus)
        elif name == "cr":
            y = ((x - 7) * 13) % int(modulus)
        else:
            y = _hash64({"codon": name, "state": x}) % int(modulus)
        return (int(y),)

    return kernel


def _grounded_transform_reference(
    *,
    ground: GroundState,
    transform_codons: Sequence[str],
    max_depth: int,
) -> Mapping[str, Any]:
    # Math: this is the native VL closure bridge. A small finite process S =
    # Z_m is built from codon-labelled endomaps, then VL's
    # build_grounded_transform_space computes Gamma_g and exact coordinates.
    root = _system_root()
    src_path = root / "src"
    if src_path.exists() and str(src_path) not in sys.path:
        sys.path.insert(0, str(src_path))
    try:
        from virtual_layer import (
            FiniteProcessSpec,
            algorithm_space_from_grounded_transform_space,
            build_grounded_transform_space,
            flatten_node,
        )
    except Exception:
        from .vl_bridge import (
            FiniteProcessSpec,
            algorithm_space_from_grounded_transform_space,
            build_grounded_transform_space,
            flatten_node,
        )

    modulus = 64
    states = tuple((index,) for index in range(modulus))
    ground_node = (_hash64({"ground": ground.summary()}) % modulus,)
    unique_codons = tuple(dict.fromkeys(str(symbol) for symbol in transform_codons if str(symbol))) or ("id",)
    kernels = {
        symbol: _codon_kernel(symbol, modulus=modulus, mask=(1 + (_hash64({"mask": symbol}) % (modulus - 1))))
        for symbol in unique_codons
    }
    spec = FiniteProcessSpec(
        name=f"c_agi_quine_{ground.ground_id[-12:]}",
        states=states,
        modulus=modulus,
        kernels=kernels,
        default_schedule=unique_codons,
    )
    space = build_grounded_transform_space(spec, ground=ground_node, mode="operator_closure")
    atlas = algorithm_space_from_grounded_transform_space(
        space,
        name=f"{spec.name}:atlas",
        source_kind="codonic_quine_grounded_transform",
        runtime_summary={"modulus": modulus, "kernel_count": len(kernels), "max_depth_requested": int(max_depth)},
    )
    sample_nodes = sorted(space.nodes, key=lambda node: (space.coordinate_of(node).depth, flatten_node(node)))[:16]
    coordinate_sample = []
    for node in sample_nodes:
        coord = space.coordinate_of(node)
        coordinate_sample.append(
            {
                "node": list(flatten_node(node)),
                "address": f"0x{int(coord.address):016X}",
                "depth": int(coord.depth),
                "entry_time": int(coord.entry_time),
                "component_id": int(coord.component_id),
                "component_rank": int(coord.component_rank),
                "component_size": int(coord.component_size),
                "recurrent": bool(coord.recurrent),
                "path": [(label, list(flatten_node(path_node))) for label, path_node in space.path_to(node)],
            }
        )
    return {
        "available": True,
        "spec": {"name": spec.name, "modulus": modulus, "kernels": list(unique_codons), "ground_node": list(ground_node)},
        "space_summary": space.summary(),
        "algorithm_space": atlas.summary(),
        "coordinate_sample": coordinate_sample,
    }


@dataclass(frozen=True)
class GroundState:
    """Confirmed entry coordinate for a transform space."""

    result: Any
    logical_operation: str
    intention: str
    observer: str = "C_AGI"
    proof_status: str = "bounded"

    @property
    def ground_id(self) -> str:
        # Math: ground identity hashes result, operation, intention, observer,
        # and proof tier; this is the entry point into transform time.
        return stable_id("ground", self.summary(include_id=False))

    def summary(self, *, include_id: bool = True) -> dict[str, Any]:
        # Math: the ground summary is the finite consensus packet g from which
        # all reachable transform coordinates are generated.
        data = {
            "result": jsonable(self.result),
            "logical_operation": self.logical_operation,
            "intention": self.intention,
            "observer": self.observer,
            "proof_status": self.proof_status,
        }
        if include_id:
            data["ground_id"] = self.ground_id
        return data


@dataclass(frozen=True)
class TransformCoordinate:
    """One codonic transform coordinate after the ground entry."""

    depth: int
    iteration_count: int
    time_t: int
    delta_codon: str
    chain: tuple[str, ...]
    normalized_chain: tuple[str, ...]
    inverse_constraint: Mapping[str, Any]
    coordinate: Mapping[str, Any]
    coordinate_id: str | None = None

    def __post_init__(self) -> None:
        # Math: coordinate identity excludes chronology and hashes the transform
        # law, depth/time lanes, inverse constraint, and codonic address.
        if self.coordinate_id is None:
            object.__setattr__(
                self,
                "coordinate_id",
                stable_id(
                    "qcoord",
                    {
                        "depth": self.depth,
                        "iteration_count": self.iteration_count,
                        "time_t": self.time_t,
                        "delta_codon": self.delta_codon,
                        "normalized_chain": self.normalized_chain,
                        "inverse_constraint": self.inverse_constraint,
                        "coordinate": self.coordinate,
                    },
                ),
            )

    def summary(self, *, include_id: bool = True) -> dict[str, Any]:
        # Math: transform summary is a point in the procedural memory space:
        # chain coordinate plus its inverse constraint and time/depth lanes.
        data = {
            "depth": int(self.depth),
            "iteration_count": int(self.iteration_count),
            "time_t": int(self.time_t),
            "delta_codon": self.delta_codon,
            "chain": list(self.chain),
            "normalized_chain": list(self.normalized_chain),
            "inverse_constraint": jsonable(self.inverse_constraint),
            "coordinate": jsonable(self.coordinate),
        }
        if include_id:
            data["coordinate_id"] = self.coordinate_id
        return data


@dataclass(frozen=True)
class CodonicQuineSeed:
    """Self-reconstructing codonic seed packet."""

    ground: GroundState
    base_chain: tuple[str, ...]
    normalized_chain: tuple[str, ...]
    entry_coordinate: Mapping[str, Any]
    transforms: tuple[TransformCoordinate, ...]
    quine_digest: str = ""
    grounded_space: Mapping[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=utc_now)
    quine_id: str | None = None

    def __post_init__(self) -> None:
        # Math: quine_id = H(self_projection), so verifying the quine requires
        # recomputing the same projection from its carried structure.
        if self.quine_id is None:
            object.__setattr__(self, "quine_id", stable_id("quine", self.self_projection()))

    def self_projection(self) -> Mapping[str, Any]:
        # Math: the self projection is the quine preimage: it contains the
        # ground, chain, entry coordinate, and transform chart needed to rebuild
        # the packet, excluding volatile time and assigned identifiers.
        return {
            "schema": SCHEMA,
            "ground": self.ground.summary(),
            "base_chain": list(self.base_chain),
            "normalized_chain": list(self.normalized_chain),
            "entry_coordinate": jsonable(self.entry_coordinate),
            "transforms": [transform.summary(include_id=False) for transform in self.transforms],
            "grounded_space": jsonable(self.grounded_space),
            "reconstructor": "CodonicQuineEngine.build_seed(...).self_projection()",
        }

    def verify_quine(self) -> bool:
        # Math: verification is the fixed-point predicate stored_digest =
        # H(sigma(self_projection)); the structure names its own coordinate.
        digest = hashlib.blake2b(_canonical_bytes(self.self_projection()), digest_size=32).hexdigest()
        return digest == self.quine_digest and self.quine_id == stable_id("quine", self.self_projection())

    def summary(self, *, include_id: bool = True) -> dict[str, Any]:
        # Math: summary carries both the self projection and the verification
        # digest, making the packet passive memory recoverable from JSON alone.
        data = {
            "schema": SCHEMA,
            "ground": self.ground.summary(),
            "base_chain": list(self.base_chain),
            "normalized_chain": list(self.normalized_chain),
            "entry_coordinate": jsonable(self.entry_coordinate),
            "transforms": [transform.summary() for transform in self.transforms],
            "grounded_space": jsonable(self.grounded_space),
            "quine_digest": self.quine_digest,
            "quine_valid": self.verify_quine(),
            "created_at": self.created_at,
        }
        if include_id:
            data["quine_id"] = self.quine_id
        return data


class CodonicQuineEngine:
    """Construct and persist codonic quine seed charts."""

    def __init__(self, state_root: str | Path) -> None:
        # Math: state_root fixes where quine seeds become durable operator
        # memory, distinct from transient reasoning context.
        self.state_root = Path(state_root).resolve()
        self.root = self.state_root / CODONIC_QUINE_DIR
        self.root.mkdir(parents=True, exist_ok=True)

    def _transform_coordinate(
        self,
        *,
        ground: GroundState,
        base_chain: tuple[str, ...],
        delta_codon: str,
        depth: int,
        iteration_count: int,
        entry_time: int,
        registry: Any | None,
    ) -> TransformCoordinate:
        # Math: each delta extends the base chain, normalizes under inverse
        # cancellation, then compiles at time t = entry_time + depth.
        chain = tuple(base_chain) + (str(delta_codon),)
        normalized = _normalize_chain(chain, registry=registry)
        inverse_symbol, self_inverse, reason = _codon_inverse(str(delta_codon), registry=registry)
        inverse_constraint = {
            "delta_codon": str(delta_codon),
            "inverse_symbol": inverse_symbol,
            "self_inverse": bool(self_inverse),
            "constraint": reason,
            "reversibility_certificate": _reversibility_certificate(normalized, registry=registry),
        }
        coordinate = _compile_coordinate(
            normalized,
            input_x=_hash64({"ground": ground.summary(), "delta": str(delta_codon)}),
            state_id=_hash64({"observer": ground.observer, "intention": ground.intention}),
            time_t=int(entry_time) + int(depth),
            depth=int(depth),
            flags=1 if inverse_symbol or self_inverse else 0,
            nonce=iteration_count,
        )
        return TransformCoordinate(
            depth=int(depth),
            iteration_count=int(iteration_count),
            time_t=int(entry_time) + int(depth),
            delta_codon=str(delta_codon),
            chain=chain,
            normalized_chain=normalized,
            inverse_constraint=inverse_constraint,
            coordinate=coordinate,
        )

    def build_seed(
        self,
        *,
        ground_result: Any,
        logical_operation: str,
        intention: str,
        observer: str = "C_AGI",
        proof_status: str = "bounded",
        base_chain: Sequence[str] = DEFAULT_BASE_CHAIN,
        transform_codons: Sequence[str] = DEFAULT_TRANSFORM_CODONS,
        max_depth: int = 2,
        iteration_count: int = 0,
        entry_time: int = 0,
    ) -> CodonicQuineSeed:
        # Math: build_seed creates the ground entry coordinate chi(g,0), then a
        # bounded transform chart chi(c_i(g), depth), with depth/iteration
        # stored as navigation lanes rather than by replaying loops.
        registry = _registry()
        ground = GroundState(
            result=ground_result,
            logical_operation=str(logical_operation),
            intention=str(intention),
            observer=str(observer),
            proof_status=str(proof_status),
        )
        base = tuple(str(symbol) for symbol in base_chain if str(symbol))
        normalized_base = _normalize_chain(base, registry=registry)
        entry_coordinate = _compile_coordinate(
            normalized_base,
            input_x=_hash64({"ground": ground.summary()}),
            state_id=_hash64({"observer": observer, "intention": intention, "ground_id": ground.ground_id}),
            time_t=int(entry_time),
            depth=0,
            flags=0,
            nonce=int(iteration_count),
        )
        transforms: list[TransformCoordinate] = []
        unique_codons = tuple(dict.fromkeys(str(symbol) for symbol in transform_codons if str(symbol)))
        for depth in range(1, max(1, int(max_depth)) + 1):
            for symbol in unique_codons:
                transforms.append(
                    self._transform_coordinate(
                        ground=ground,
                        base_chain=normalized_base,
                        delta_codon=symbol,
                        depth=depth,
                        iteration_count=int(iteration_count),
                        entry_time=int(entry_time),
                        registry=registry,
                )
            )
        grounded_space = _grounded_transform_reference(
            ground=ground,
            transform_codons=unique_codons,
            max_depth=int(max_depth),
        )
        provisional = CodonicQuineSeed(
            ground=ground,
            base_chain=base,
            normalized_chain=normalized_base,
            entry_coordinate=entry_coordinate,
            transforms=tuple(transforms),
            grounded_space=grounded_space,
            quine_digest="",
        )
        digest = hashlib.blake2b(_canonical_bytes(provisional.self_projection()), digest_size=32).hexdigest()
        return CodonicQuineSeed(
            ground=ground,
            base_chain=base,
            normalized_chain=normalized_base,
            entry_coordinate=entry_coordinate,
            transforms=tuple(transforms),
            grounded_space=grounded_space,
            quine_digest=digest,
        )

    def write_seed(self, seed: CodonicQuineSeed) -> Path:
        # Math: artifact path is keyed by quine_id, so the same self-projection
        # reopens the same passive structural memory file.
        path = self.root / f"{seed.quine_id}.codonic_quine.json"
        path.write_text(canonical_json(seed.summary()) + "\n", encoding="utf-8")
        return path

    def write_channel_artifacts(self, seed: CodonicQuineSeed) -> Mapping[str, Any]:
        # Math: Channel export maps one quine seed into trace, seed-log, tandem,
        # and macro-packet channels so the quine can participate in consensus
        # memory without requiring active attention.
        root = _system_root()
        if str(root) not in sys.path:
            sys.path.insert(0, str(root))
        try:
            from Channel.codonic_runtime import CodonicRuntime
            from Channel.macro_virtual_layer import MacroEncodedVirtualLayer
            from Channel.vl_log_seed import VLLogSeed, VLTandemCollection

            runtime = CodonicRuntime(min_support=1, min_success_rate=0.5, min_chain_length=2)
            trace = runtime.begin_trace("c_agi_codonic_quine_seed", constraints={"c_agi", "codonic", "quine", "ground"})
            runtime.add_event(
                trace,
                "ground",
                channel="metadata",
                content=str(seed.ground.ground_id),
                tags=("ground", "entry"),
                metadata=seed.ground.summary(),
            )
            runtime.add_event(
                trace,
                "navigate",
                channel="seed",
                content=str(seed.entry_coordinate.get("address", "")),
                tags=("entry_coordinate", "seed256"),
                metadata=seed.entry_coordinate,
            )
            runtime.add_event(
                trace,
                "transform",
                channel="codon",
                content=str(len(seed.transforms)),
                tags=("depth", "iteration", "inverse_constraint"),
                metadata={
                    "transform_count": len(seed.transforms),
                    "max_depth": max((coord.depth for coord in seed.transforms), default=0),
                    "grounded_space": seed.grounded_space,
                    "sample_constraints": [coord.inverse_constraint for coord in seed.transforms[:8]],
                },
            )
            runtime.add_event(
                trace,
                "persist",
                channel="metadata",
                content=str(seed.quine_id),
                tags=("quine", "self_projection"),
                metadata={"quine_digest": seed.quine_digest, "quine_valid": seed.verify_quine()},
            )
            runtime.end_trace(
                trace,
                status="bounded" if seed.verify_quine() else "heuristic",
                reason="codonic quine seed persisted through Channel metadata",
                metrics={"transform_count": len(seed.transforms), "quine_valid": int(seed.verify_quine())},
            )
            runtime_path = self.root / f"{seed.quine_id}.channel_runtime.json"
            runtime.save(runtime_path)

            log_seed = VLLogSeed(
                seed_id=str(seed.quine_id).replace("quine_", "qseed_")[:32],
                title="c_agi_codonic_quine_seed",
                purpose="persist ground-state quine seed and transform coordinates through Channel",
                canon=dict(runtime.canon),
                provenance={"schema": SCHEMA, "quine_id": seed.quine_id},
                tags=["c_agi", "codonic", "quine", "ground_transform"],
            )
            log_seed.add_entry(
                "codonic_quine_seed",
                str(seed.quine_id),
                {
                    "ground": seed.ground.summary(),
                    "entry_coordinate": seed.entry_coordinate,
                    "quine_digest": seed.quine_digest,
                    "transform_count": len(seed.transforms),
                    "grounded_space": seed.grounded_space,
                    "self_projection": seed.self_projection(),
                },
                source="C_AGI",
            )
            seed_path = self.root / f"{seed.quine_id}.vl_log_seed.json"
            log_seed.save(seed_path)

            collection = VLTandemCollection(
                collection_id=stable_id("qtandem", {"quine_id": seed.quine_id}, size=8),
                title="c_agi_codonic_quine_tandem",
                notes=["single codonic quine seed projection for Channel consensus"],
            )
            collection.add_seed(log_seed)
            collection_path = self.root / f"{seed.quine_id}.tandem_collection.json"
            collection.save(collection_path)

            layer = MacroEncodedVirtualLayer.from_runtime(
                runtime,
                layer_name=f"c_agi_quine_{str(seed.quine_id)[-12:]}",
                include_seed=True,
                max_receipts=8,
            )
            layer.metadata.update(
                {
                    "schema": SCHEMA,
                    "quine_id": seed.quine_id,
                    "ground_id": seed.ground.ground_id,
                    "quine_digest": seed.quine_digest,
                    "entry_address": seed.entry_coordinate.get("address", ""),
                }
            )
            packet = layer.as_dict()
            packet_path = self.root / f"{seed.quine_id}.macro_packet.json"
            packet_path.write_text(json.dumps(packet, indent=2, ensure_ascii=False), encoding="utf-8")
            return {
                "runtime_path": str(runtime_path),
                "seed_path": str(seed_path),
                "collection_path": str(collection_path),
                "packet_path": str(packet_path),
                "packet_id": packet.get("packet_id", ""),
                "packet_signature": packet.get("signature", ""),
                "layer_address": packet.get("metadata", {}).get("layer_address", ""),
            }
        except Exception as exc:  # pragma: no cover - optional Channel fallback
            return {"channel_error": repr(exc)}

    def append_manifest_once(self, seed: CodonicQuineSeed, artifact_path: str | Path, channel_refs: Mapping[str, Any] | None = None) -> Path:
        # Math: manifest append is idempotent by quine id, preserving one row
        # per self-reconstructing seed chart under replay.
        path = self.state_root / CODONIC_QUINE_MANIFEST
        existing: list[Mapping[str, Any]] = []
        if path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                try:
                    raw = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(raw, Mapping):
                    existing.append(raw)
        row = {
            "schema": SCHEMA,
            "quine_id": seed.quine_id,
            "ground_id": seed.ground.ground_id,
            "quine_digest": seed.quine_digest,
            "entry_address": seed.entry_coordinate.get("address", ""),
            "transform_count": len(seed.transforms),
            "path": str(artifact_path),
            "channel": jsonable(channel_refs or {}),
            "created_at": seed.created_at,
        }
        if not any(str(item.get("quine_id", "")) == str(seed.quine_id) for item in existing):
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as handle:
                handle.write(canonical_json(row) + "\n")
        return path

    def build_and_write(self, **kwargs: Any) -> tuple[CodonicQuineSeed, Path, Path]:
        # Math: build_and_write composes quine chart construction, artifact
        # materialization, and manifest indexing into one transition.
        seed = self.build_seed(**kwargs)
        artifact_path = self.write_seed(seed)
        channel_refs = self.write_channel_artifacts(seed)
        manifest_path = self.append_manifest_once(seed, artifact_path, channel_refs)
        return seed, artifact_path, manifest_path


__all__ = [
    "CODONIC_QUINE_DIR",
    "CODONIC_QUINE_MANIFEST",
    "CodonicQuineEngine",
    "CodonicQuineSeed",
    "GroundState",
    "TransformCoordinate",
]
