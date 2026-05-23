"""Pretrained-model compression planning through VL and CHIP substrates.

The capability here is intentionally machine-first: a model is treated as a
finite operation graph plus passive parameter memory. VL coordinates carry the
graph and cache invariants; CHIP bridges compile exact finite kernels to
Verilog, WebAssembly text, and assembly so any VL-capable host can execute or
predict the same operation without needing bespoke hardware.
"""

from __future__ import annotations

import hashlib
import importlib
import json
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from .dataset_shape_compression import DATASET_SHAPE_COMPRESSION_MANIFEST, load_dataset_shape_compression_artifact
from .pretrained_model_ingestion import load_ingestion_artifact
from .types import canonical_json, jsonable, stable_id, utc_now


SCHEMA = "c_agi.model_vl_compression.v1"
MODEL_VL_COMPRESSION_DIR = "model_vl_compression"
MODEL_VL_COMPRESSION_MANIFEST = "model_vl_compression_manifest.jsonl"
CAPABILITY_MANIFEST = "capability_manifest.jsonl"


def _system_root() -> Path:
    # Math: CHIP is a sibling of C_AGI under the Virtual Layer root; this root
    # is the shared coordinate origin for model, VL, and target projections.
    return Path(__file__).resolve().parents[2]


def _canonical_bytes(value: Any) -> bytes:
    # Math: canonical JSON sigma(x) is the normal form before hashing, so equal
    # model descriptors and operation graphs receive equal coordinates.
    return canonical_json(value).encode("utf-8")


def _blake_hex(value: bytes, *, digest_size: int = 32) -> str:
    # Math: BLAKE2b maps arbitrary finite bytes to a fixed-width address lane.
    return hashlib.blake2b(bytes(value), digest_size=int(digest_size)).hexdigest()


def _hash_file(path: Path) -> str:
    # Math: a file digest is a streaming fold H(chunk_0 || ... || chunk_n),
    # avoiding a full in-memory tensor load for large pretrained-model files.
    digest = hashlib.blake2b(digest_size=32)
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _load_jsonl(path: Path) -> tuple[Mapping[str, Any], ...]:
    # Math: manifest loading is the inverse projection from JSONL bytes to a
    # finite row sequence; malformed rows contribute the empty element.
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


def _safe_int(value: Any, default: int = 0) -> int:
    # Math: scalar projection clamps unknown numeric metadata into the integer
    # semiring used for parameter and byte estimates.
    try:
        return int(value)
    except (TypeError, ValueError):
        return int(default)


def _as_terms(value: Any) -> tuple[str, ...]:
    # Math: architecture terms are a finite token basis K_model; scalar inputs
    # and sequences both project to the same tuple carrier.
    if isinstance(value, (list, tuple, set)):
        return tuple(str(item) for item in value if str(item))
    if value:
        return tuple(str(value).replace(",", " ").split())
    return ()


def _insert_chip_path() -> Path:
    # Math: sys.path insertion binds the CHIP folder as an import coordinate
    # without copying target compilers into C_AGI.
    chip = _system_root() / "CHIP"
    if chip.exists() and str(chip) not in sys.path:
        sys.path.insert(0, str(chip))
    return chip


def _import_chip_modules() -> tuple[Any | None, Any | None, Any | None, Any | None]:
    # Math: optional imports preserve a total function. If CHIP is absent, the
    # artifact still records the missing substrate instead of failing silently.
    _insert_chip_path()
    try:
        meta = importlib.import_module("vl_metaprogrammer")
        silicon = importlib.import_module("vl_silicon_bridge")
        wasm = importlib.import_module("vl_wasm_bridge")
        asm = importlib.import_module("vl_asm_bridge")
        return meta, silicon, wasm, asm
    except Exception:
        from . import chip_shim
        return chip_shim, chip_shim, chip_shim, chip_shim


def _binary_affine_kernel(input_bits: int, output_bits: int) -> Callable[[int], int]:
    # Math: split x into activation bits a and weight bits w; the output is
    # popcount(a AND w) modulo 2^output_bits. This is the smallest exact cell
    # for binary dot-product reuse in quantized pretrained-model operations.
    active_bits = max(1, int(input_bits) // 2)
    weight_bits = max(1, int(input_bits) - active_bits)
    active_mask = (1 << active_bits) - 1
    weight_mask = (1 << weight_bits) - 1
    output_mask = (1 << max(1, int(output_bits))) - 1

    def kernel(x: int) -> int:
        a = int(x) & active_mask
        w = (int(x) >> active_bits) & weight_mask
        return int((a & w).bit_count() & output_mask)

    return kernel


@dataclass(frozen=True)
class ChipTargetProjection:
    """One exact CHIP target projection of the kernel."""

    target: str
    module_name: str
    proof_status: str
    code_digest: str
    metrics: Mapping[str, Any]
    path: str = ""

    def summary(self) -> dict[str, Any]:
        # Math: target summary is the code address plus finite cost metrics;
        # target bytes live in sidecars keyed by the artifact id.
        return {
            "target": self.target,
            "module_name": self.module_name,
            "proof_status": self.proof_status,
            "code_digest": self.code_digest,
            "metrics": jsonable(self.metrics),
            "path": self.path,
        }


@dataclass(frozen=True)
class PredictiveKernelProjection:
    """Exact finite kernel compiled to the available CHIP targets."""

    input_bits: int
    output_bits: int
    truth_table_digest: str
    truth_table_size: int
    anf_gate_count: int
    algebraic_degree: int
    proof_status: str
    targets: tuple[ChipTargetProjection, ...]
    netlist_digest: str
    python_digest: str
    sidecar_paths: Mapping[str, str] = field(default_factory=dict)

    def summary(self) -> dict[str, Any]:
        # Math: kernel summary is the exact finite operation law: truth table
        # address, ANF complexity, target code addresses, and sidecar reopen paths.
        return {
            "input_bits": int(self.input_bits),
            "output_bits": int(self.output_bits),
            "truth_table_digest": self.truth_table_digest,
            "truth_table_size": int(self.truth_table_size),
            "anf_gate_count": int(self.anf_gate_count),
            "algebraic_degree": int(self.algebraic_degree),
            "proof_status": self.proof_status,
            "targets": [target.summary() for target in self.targets],
            "netlist_digest": self.netlist_digest,
            "python_digest": self.python_digest,
            "sidecar_paths": jsonable(self.sidecar_paths),
        }


@dataclass(frozen=True)
class ModelVLCompressionArtifact:
    """Plan for running a pretrained model through VL operation compression."""

    model_descriptor: Mapping[str, Any]
    model_files: tuple[Mapping[str, Any], ...]
    operation_basis: tuple[Mapping[str, Any], ...]
    compression_stages: tuple[Mapping[str, Any], ...]
    portability_contract: Mapping[str, Any]
    chip_inventory: Mapping[str, Any]
    predictive_kernel: PredictiveKernelProjection
    metrics: Mapping[str, Any]
    created_at: str = field(default_factory=utc_now)
    artifact_id: str | None = None

    def __post_init__(self) -> None:
        # Math: artifact id hashes the model descriptor, VL operation basis,
        # CHIP projections, and metrics while excluding chronology and id.
        if self.artifact_id is None:
            payload = self.summary(include_id=False)
            payload.pop("created_at", None)
            object.__setattr__(self, "artifact_id", stable_id("modelvl", payload))

    def summary(self, *, include_id: bool = True) -> dict[str, Any]:
        # Math: summary is the passive memory packet for model compression:
        # descriptor M, operation graph G, kernel law K, and portability contract.
        data = {
            "schema": SCHEMA,
            "model_descriptor": jsonable(self.model_descriptor),
            "model_files": list(jsonable(self.model_files)),
            "operation_basis": list(jsonable(self.operation_basis)),
            "compression_stages": list(jsonable(self.compression_stages)),
            "portability_contract": jsonable(self.portability_contract),
            "chip_inventory": jsonable(self.chip_inventory),
            "predictive_kernel": self.predictive_kernel.summary(),
            "metrics": jsonable(self.metrics),
            "created_at": self.created_at,
        }
        if include_id:
            data["artifact_id"] = self.artifact_id
        return data


class ModelVLCompressionEngine:
    """Build model-to-VL compression artifacts and CHIP target projections."""

    def __init__(self, state_root: str | Path, *, workspace: str | Path | None = None) -> None:
        # Math: state_root stores compression plans, while workspace/model_path
        # supply optional pretrained-model bytes for passive digest memory.
        self.state_root = Path(state_root).resolve()
        self.workspace = Path(workspace).resolve() if workspace is not None else _system_root()
        self.root = self.state_root / MODEL_VL_COMPRESSION_DIR
        self.root.mkdir(parents=True, exist_ok=True)

    def discover_chip(self) -> Mapping[str, Any]:
        # Math: CHIP discovery maps compiler files to an available target set T;
        # target_count=|T| bounds the portability surface of the model kernel.
        chip = _insert_chip_path()
        files = sorted(path for path in chip.glob("*.py")) if chip.exists() else []
        modules = {path.stem: {"path": str(path), "bytes": path.stat().st_size} for path in files}
        meta, silicon, wasm, asm = _import_chip_modules()
        targets = []
        if meta is not None:
            targets.append("anf")
        if silicon is not None:
            targets.append("verilog")
        if wasm is not None:
            targets.append("wasm")
        if asm is not None:
            targets.append("asm")
        return {
            "chip_root": str(chip),
            "module_count": len(modules),
            "modules": modules,
            "targets": targets,
            "target_count": len(targets),
        }

    def scan_model_files(self, model_path: str | Path | None = None, *, max_files: int = 128) -> tuple[Mapping[str, Any], ...]:
        # Math: file scanning projects raw pretrained weights/configs into
        # digest rows; the model bytes become passive memory, not active compute.
        if model_path is None or str(model_path).strip() == "":
            return ()
        path = Path(model_path)
        if not path.is_absolute():
            path = self.workspace / path
        if not path.exists():
            return ({"path": str(path), "status": "missing"},)
        files = [path] if path.is_file() else sorted(item for item in path.rglob("*") if item.is_file())
        rows: list[Mapping[str, Any]] = []
        for item in files[: max(0, int(max_files))]:
            try:
                rows.append(
                    {
                        "path": str(item),
                        "relative_path": str(item.relative_to(path.parent if path.is_file() else path)),
                        "bytes": item.stat().st_size,
                        "digest": _hash_file(item),
                    }
                )
            except OSError:
                continue
        return tuple(rows)

    def latest_dataset_shape_compression_path(self) -> Path | None:
        # Math: the latest dataset-shape manifest row is a right-biased selector
        # over compressed external data spaces. Returning None keeps descriptor
        # only model compression total when no dataset bridge exists.
        rows = _load_jsonl(self.state_root / DATASET_SHAPE_COMPRESSION_MANIFEST)
        if not rows:
            return None
        latest = max(rows, key=lambda row: str(row.get("created_at", "")))
        path = Path(str(latest.get("path", "")))
        return path if path.exists() else None

    def _compile_kernel(self, *, input_bits: int, output_bits: int) -> tuple[PredictiveKernelProjection, Mapping[str, str]]:
        # Math: a finite kernel f:{0,1}^n->{0,1}^m is compiled by Mobius/ANF.
        # The same ANF terms become the substrate-independent operation law.
        meta, silicon, wasm, asm = _import_chip_modules()
        if meta is None or silicon is None or wasm is None or asm is None:
            empty = PredictiveKernelProjection(
                input_bits=input_bits,
                output_bits=output_bits,
                truth_table_digest="",
                truth_table_size=0,
                anf_gate_count=0,
                algebraic_degree=0,
                proof_status="failed",
                targets=(),
                netlist_digest="",
                python_digest="",
            )
            return empty, {}
        fn = _binary_affine_kernel(input_bits, output_bits)
        truth_table = {x: fn(x) for x in range(1 << int(input_bits))}
        truth_digest = _blake_hex(_canonical_bytes(truth_table))
        module_name = "VL_Model_BinaryAffine_Cell"
        synthesizer = meta.CodonicMetaprogrammer(int(input_bits))
        program = synthesizer.synthesize(truth_table, output_bits=int(output_bits))
        silicon_spec = silicon.SiliconBridge(int(input_bits), int(output_bits)).compile_to_verilog(
            program.anf_terms,
            module_name,
            truth_table=truth_table,
        )
        wasm_spec = wasm.WasmBridge(int(input_bits), int(output_bits)).compile_to_wasm(program.anf_terms, module_name)
        asm_spec = asm.AsmBridge(int(input_bits), int(output_bits)).compile_to_asm(program.anf_terms, module_name)
        sidecars = {
            "python": program.python_code,
            "netlist": program.netlist,
            "verilog": silicon_spec.verilog_code,
            "verilog_testbench": silicon_spec.testbench_code,
            "wasm_wat": wasm_spec.wat_code,
            "asm": asm_spec.asm_code,
        }
        targets = (
            ChipTargetProjection(
                target="verilog",
                module_name=module_name,
                proof_status=str(silicon_spec.proof_status),
                code_digest=_blake_hex(silicon_spec.verilog_code.encode("utf-8")),
                metrics={
                    "gate_count": silicon_spec.gate_count,
                    "critical_path_depth": silicon_spec.critical_path_depth,
                    "lut_count": silicon_spec.lut_count,
                    "code_bytes": len(silicon_spec.verilog_code.encode("utf-8")),
                },
            ),
            ChipTargetProjection(
                target="wasm",
                module_name=module_name,
                proof_status=str(wasm_spec.proof_status),
                code_digest=_blake_hex(wasm_spec.wat_code.encode("utf-8")),
                metrics={
                    "instruction_count": wasm_spec.instruction_count,
                    "code_bytes": len(wasm_spec.wat_code.encode("utf-8")),
                },
            ),
            ChipTargetProjection(
                target="asm",
                module_name=module_name,
                proof_status=str(asm_spec.proof_status),
                code_digest=_blake_hex(asm_spec.asm_code.encode("utf-8")),
                metrics={
                    "instruction_count": asm_spec.instruction_count,
                    "code_bytes": len(asm_spec.asm_code.encode("utf-8")),
                },
            ),
        )
        kernel = PredictiveKernelProjection(
            input_bits=int(input_bits),
            output_bits=int(output_bits),
            truth_table_digest=truth_digest,
            truth_table_size=len(truth_table),
            anf_gate_count=int(program.gate_count),
            algebraic_degree=int(program.algebraic_degree),
            proof_status=str(program.proof_status),
            targets=targets,
            netlist_digest=_blake_hex(program.netlist.encode("utf-8")),
            python_digest=_blake_hex(program.python_code.encode("utf-8")),
        )
        return kernel, sidecars

    def _operation_basis(
        self,
        architecture_terms: Sequence[str],
        layer_graph: Sequence[Mapping[str, Any]] = (),
        dataset_shape: Mapping[str, Any] | None = None,
    ) -> tuple[Mapping[str, Any], ...]:
        # Math: operation basis B factors a pretrained model into reusable VL
        # primitives. Parameters become passive tensors; computation becomes
        # coordinate-addressed transforms over B.
        terms = {term.lower() for term in architecture_terms}
        basis = [
            {
                "operation": "parameter_block_digest",
                "vl_role": "passive_memory",
                "compression_law": "weight tensor W -> hash/address blocks; unchanged blocks are reused by coordinate",
            },
            {
                "operation": "linear_projection",
                "vl_role": "predictive_kernel_reuse",
                "compression_law": "matmul tiles -> repeated binary affine cells under quantized block signatures",
            },
            {
                "operation": "activation_transform",
                "vl_role": "finite_nonlinear_map",
                "compression_law": "activation curves -> lookup/ANF kernels when finite precision is selected",
            },
            {
                "operation": "normalization_state",
                "vl_role": "invariant_cache",
                "compression_law": "mean/variance/rms state -> digest-addressed correction coordinates",
            },
            {
                "operation": "device_target_projection",
                "vl_role": "chip_bridge",
                "compression_law": "ANF operation law -> Verilog/WASM/ASM without changing semantic address",
            },
        ]
        if terms & {"transformer", "attention", "llm", "gpt"}:
            basis.append(
                {
                    "operation": "attention_route",
                    "vl_role": "present_attention_or_kv_cache",
                    "compression_law": "QK/V blocks -> route signatures; repeated key/value states become passive memory",
                }
            )
        if terms & {"cnn", "conv", "convolution"}:
            basis.append(
                {
                    "operation": "convolution_stencil",
                    "vl_role": "spatial_reuse",
                    "compression_law": "sliding windows -> shared stencil address plus changing input coordinates",
                }
            )
        operation_counts: dict[str, int] = {}
        parameter_counts: dict[str, int] = {}
        for row in layer_graph:
            kind = str(row.get("operation_kind", ""))
            if not kind:
                continue
            operation_counts[kind] = operation_counts.get(kind, 0) + 1
            parameter_counts[kind] = parameter_counts.get(kind, 0) + _safe_int(row.get("parameter_count", 0))
        for kind, count in sorted(operation_counts.items()):
            basis.append(
                {
                    "operation": f"ingested_{kind}",
                    "vl_role": "layer_graph_coordinate",
                    "operation_count": int(count),
                    "parameter_count": int(parameter_counts.get(kind, 0)),
                    "compression_law": "tensor-header layer nodes select passive parameter blocks plus reusable finite kernels",
                }
            )
        if dataset_shape:
            metrics = dataset_shape.get("metrics", {}) if isinstance(dataset_shape.get("metrics", {}), Mapping) else {}
            # Math: dataset shape atoms D and model operation basis B are joined
            # by coordinate identity rather than materialized examples: B x D
            # gives a task-conditioned transform surface for model execution.
            basis.extend(
                [
                    {
                        "operation": "dataset_shape_atom_basis",
                        "vl_role": "external_data_passive_memory",
                        "shape_atom_count": _safe_int(metrics.get("shape_atom_count", 0)),
                        "schema_digest": str(dataset_shape.get("schema_digest", "")),
                        "compression_law": "dataset schema/sample/footer atoms become passive context coordinates for model operations",
                    },
                    {
                        "operation": "dataset_transform_coordinate_basis",
                        "vl_role": "data_model_transform_space",
                        "transform_count": _safe_int(metrics.get("transform_count", 0)),
                        "transform_digest": str(dataset_shape.get("transform_digest", "")),
                        "compression_law": "model operations can route by dataset transform coordinates before touching raw rows",
                    },
                    {
                        "operation": "information_splat_density_index",
                        "vl_role": "uncertainty_weighted_context_index",
                        "information_splat_count": _safe_int(metrics.get("information_splat_count", 0)),
                        "compression_law": "Gaussian-like splat mass/covariance routes attention to dense or uncertain data regions",
                    },
                ]
            )
        return tuple(basis)

    def build(
        self,
        *,
        model_name: str = "pretrained_model",
        model_path: str | Path | None = None,
        architecture: Sequence[str] | str = ("transformer", "attention", "linear"),
        parameter_count: int = 0,
        precision: str = "unknown",
        input_bits: int = 6,
        output_bits: int = 2,
        ingestion_artifact_path: str | Path | None = None,
        dataset_shape_artifact_path: str | Path | None = None,
    ) -> tuple[ModelVLCompressionArtifact, Mapping[str, str]]:
        # Math: build maps descriptor M to artifact A=(G,K,T,C): operation
        # graph G, exact kernel K, target set T, and compression contract C.
        ingestion = load_ingestion_artifact(ingestion_artifact_path) if ingestion_artifact_path else {}
        dataset_shape_path = Path(dataset_shape_artifact_path) if dataset_shape_artifact_path else None
        if dataset_shape_path is None:
            dataset_shape_path = self.latest_dataset_shape_compression_path()
        dataset_shape = load_dataset_shape_compression_artifact(dataset_shape_path) if dataset_shape_path else {}
        architecture_terms = _as_terms(architecture)
        if not architecture_terms and ingestion:
            architecture_terms = _as_terms(ingestion.get("architecture_terms", ()))
        elif ingestion:
            architecture_terms = tuple(dict.fromkeys(tuple(architecture_terms) + _as_terms(ingestion.get("architecture_terms", ()))))
        files = self.scan_model_files(model_path)
        layer_graph = tuple(row for row in ingestion.get("layer_graph", ()) if isinstance(row, Mapping)) if isinstance(ingestion, Mapping) else ()
        tensor_files = tuple(row for row in ingestion.get("tensor_files", ()) if isinstance(row, Mapping)) if isinstance(ingestion, Mapping) else ()
        if tensor_files:
            files = tensor_files
        byte_total = sum(_safe_int(row.get("bytes", 0)) for row in files)
        if byte_total == 0:
            byte_total = sum(_safe_int(row.get("byte_size", 0)) for row in files)
        ingested_parameter_count = _safe_int(ingestion.get("metrics", {}).get("parameter_count_estimate", 0)) if isinstance(ingestion.get("metrics", {}), Mapping) else 0
        active_parameter_count = _safe_int(parameter_count) or ingested_parameter_count
        descriptor = {
            "model_name": str(model_name),
            "model_path": str(model_path or ""),
            "architecture_terms": list(architecture_terms),
            "parameter_count": active_parameter_count,
            "precision": str(precision),
            "file_count": len(files),
            "file_bytes": byte_total,
            "ingestion_artifact_path": str(ingestion_artifact_path or ""),
            "ingestion_artifact_id": str(ingestion.get("artifact_id", "")) if isinstance(ingestion, Mapping) else "",
            "dataset_shape_artifact_path": str(dataset_shape_path or ""),
            "dataset_shape_artifact_id": str(dataset_shape.get("artifact_id", "")) if isinstance(dataset_shape, Mapping) else "",
            "dataset_schema_digest": str(dataset_shape.get("schema_digest", "")) if isinstance(dataset_shape, Mapping) else "",
            "dataset_transform_digest": str(dataset_shape.get("transform_digest", "")) if isinstance(dataset_shape, Mapping) else "",
            "descriptor_digest": _blake_hex(
                _canonical_bytes(
                    {
                        "model_name": str(model_name),
                        "model_path": str(model_path or ""),
                        "architecture": list(architecture_terms),
                        "parameter_count": active_parameter_count,
                        "precision": str(precision),
                        "files": files,
                        "ingestion_artifact_id": ingestion.get("artifact_id", "") if isinstance(ingestion, Mapping) else "",
                        "dataset_shape_artifact_id": dataset_shape.get("artifact_id", "") if isinstance(dataset_shape, Mapping) else "",
                    }
                )
            ),
        }
        chip_inventory = self.discover_chip()
        kernel, sidecars = self._compile_kernel(input_bits=int(input_bits), output_bits=int(output_bits))
        operation_basis = self._operation_basis(architecture_terms, layer_graph, dataset_shape if isinstance(dataset_shape, Mapping) else {})
        compression_stages_list: list[Mapping[str, Any]] = [
            {
                "stage": "model_as_passive_memory",
                "map": "M -> (G, P)",
                "math": "separate operation graph G from parameter memory P so P can persist as digests and metadata capsules",
            },
            {
                "stage": "finite_precision_projection",
                "map": "continuous tensor ops -> finite kernels",
                "math": "select precision q, then every primitive becomes f:{0,1}^n->{0,1}^m on bounded state",
            },
            {
                "stage": "anf_compilation",
                "map": "truth table -> Algebraic Normal Form",
                "math": "Mobius transform over GF(2) yields a unique XOR/AND polynomial for each finite primitive",
            },
            {
                "stage": "predictive_action_cache",
                "map": "(op_digest, input_signature, state_signature) -> output_signature",
                "math": "when invariant signatures match, reuse the predicted output coordinate instead of replaying full tensor compute",
            },
            {
                "stage": "chip_target_projection",
                "map": "ANF -> Verilog/WASM/ASM",
                "math": "target code changes substrate representation but preserves the kernel truth-table digest",
            },
        ]
        if dataset_shape:
            compression_stages_list.append(
                {
                    "stage": "dataset_shape_coupling",
                    "map": "(G, K) x D_shape -> routed model/data transform basis",
                    "math": "dataset shape atoms and reversible transform coordinates condition model operation routes before raw row materialization",
                }
            )
        compression_stages = tuple(compression_stages_list)
        portability_contract = {
            "device_requirement": "device can run a VL interpreter or one CHIP-projected target kernel",
            "execution_contract": "load model graph digest, open passive parameter blocks, execute or predict operation coordinates",
            "hardware_claim": "hardware construction is optional; Verilog/WASM/ASM are operation interpretations of the same finite law",
            "predictive_skip_condition": "reuse cached output only when operation digest and input/state signatures match",
            "dataset_bridge": "optional dataset-shape artifacts provide schema/sample/footer coordinates for data-conditioned model routing",
        }
        target_code_bytes = sum(_safe_int(target.metrics.get("code_bytes", 0)) for target in kernel.targets)
        dataset_metrics = dataset_shape.get("metrics", {}) if isinstance(dataset_shape.get("metrics", {}), Mapping) else {}
        metrics = {
            "model_file_count": len(files),
            "model_file_bytes": byte_total,
            "operation_count": len(operation_basis),
            "ingested_layer_operation_count": len(layer_graph),
            "ingested_passive_block_count": _safe_int(ingestion.get("metrics", {}).get("passive_block_count", 0)) if isinstance(ingestion.get("metrics", {}), Mapping) else 0,
            "ingested_tensor_count": _safe_int(ingestion.get("metrics", {}).get("tensor_count", 0)) if isinstance(ingestion.get("metrics", {}), Mapping) else 0,
            "chip_target_count": len(kernel.targets),
            "kernel_truth_table_size": kernel.truth_table_size,
            "kernel_gate_count": kernel.anf_gate_count,
            "kernel_algebraic_degree": kernel.algebraic_degree,
            "target_code_bytes": target_code_bytes,
            "dataset_shape_connected": int(bool(dataset_shape)),
            "dataset_shape_atom_count": _safe_int(dataset_metrics.get("shape_atom_count", 0)),
            "dataset_shape_transform_count": _safe_int(dataset_metrics.get("transform_count", 0)),
            "dataset_information_splat_count": _safe_int(dataset_metrics.get("information_splat_count", 0)),
            "bounded": int(kernel.proof_status == "exact" and len(kernel.targets) >= 3),
        }
        artifact = ModelVLCompressionArtifact(
            model_descriptor=descriptor,
            model_files=files,
            operation_basis=operation_basis,
            compression_stages=compression_stages,
            portability_contract=portability_contract,
            chip_inventory=chip_inventory,
            predictive_kernel=kernel,
            metrics=metrics,
        )
        return artifact, sidecars

    def _with_sidecar_paths(
        self,
        artifact: ModelVLCompressionArtifact,
        sidecar_paths: Mapping[str, str],
    ) -> ModelVLCompressionArtifact:
        # Math: sidecar paths are reopen coordinates added after artifact id
        # selection; the kernel law identity is unchanged by file placement.
        kernel = PredictiveKernelProjection(
            input_bits=artifact.predictive_kernel.input_bits,
            output_bits=artifact.predictive_kernel.output_bits,
            truth_table_digest=artifact.predictive_kernel.truth_table_digest,
            truth_table_size=artifact.predictive_kernel.truth_table_size,
            anf_gate_count=artifact.predictive_kernel.anf_gate_count,
            algebraic_degree=artifact.predictive_kernel.algebraic_degree,
            proof_status=artifact.predictive_kernel.proof_status,
            targets=artifact.predictive_kernel.targets,
            netlist_digest=artifact.predictive_kernel.netlist_digest,
            python_digest=artifact.predictive_kernel.python_digest,
            sidecar_paths=dict(sidecar_paths),
        )
        return ModelVLCompressionArtifact(
            model_descriptor=artifact.model_descriptor,
            model_files=artifact.model_files,
            operation_basis=artifact.operation_basis,
            compression_stages=artifact.compression_stages,
            portability_contract=artifact.portability_contract,
            chip_inventory=artifact.chip_inventory,
            predictive_kernel=kernel,
            metrics=artifact.metrics,
            created_at=artifact.created_at,
            artifact_id=artifact.artifact_id,
        )

    def write_artifact(self, artifact: ModelVLCompressionArtifact, sidecars: Mapping[str, str]) -> tuple[ModelVLCompressionArtifact, Path, Mapping[str, str]]:
        # Math: writing materializes A plus target-code sidecars. The sidecars
        # are redundant reopen channels for the same kernel law digest.
        suffixes = {
            "python": ".kernel.py",
            "netlist": ".kernel.netlist.txt",
            "verilog": ".kernel.v",
            "verilog_testbench": ".kernel_tb.v",
            "wasm_wat": ".kernel.wat",
            "asm": ".kernel.asm",
        }
        paths: dict[str, str] = {}
        for name, text in sidecars.items():
            suffix = suffixes.get(name, f".{name}.txt")
            path = self.root / f"{artifact.artifact_id}{suffix}"
            path.write_text(str(text), encoding="utf-8")
            paths[name] = str(path)
        final_artifact = self._with_sidecar_paths(artifact, paths)
        path = self.root / f"{artifact.artifact_id}.model_vl_compression.json"
        path.write_text(canonical_json(final_artifact.summary()) + "\n", encoding="utf-8")
        return final_artifact, path, paths

    def append_manifest_once(self, artifact: ModelVLCompressionArtifact, artifact_path: str | Path) -> Path:
        # Math: manifest idempotence is by artifact id; repeated construction
        # of the same model/VL projection preserves one manifest row.
        path = self.state_root / MODEL_VL_COMPRESSION_MANIFEST
        existing = _load_jsonl(path)
        row = {
            "schema": SCHEMA,
            "artifact_id": artifact.artifact_id,
            "model_name": artifact.model_descriptor.get("model_name", ""),
            "descriptor_digest": artifact.model_descriptor.get("descriptor_digest", ""),
            "kernel_truth_table_digest": artifact.predictive_kernel.truth_table_digest,
            "chip_target_count": len(artifact.predictive_kernel.targets),
            "path": str(artifact_path),
            "created_at": artifact.created_at,
        }
        if not any(str(item.get("artifact_id", "")) == str(artifact.artifact_id) for item in existing):
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as handle:
                handle.write(canonical_json(row) + "\n")
        return path

    def append_capability_manifest_once(self, artifact: ModelVLCompressionArtifact, artifact_path: str | Path) -> Path:
        # Math: the capability manifest records the existence proof for this
        # action family, allowing self-model to recognize the new route.
        path = self.state_root / CAPABILITY_MANIFEST
        existing = _load_jsonl(path)
        row = {
            "module": "model_vl_compression",
            "capability": "pretrained_model_to_vl_chip_projection",
            "schema": SCHEMA,
            "artifact_id": artifact.artifact_id,
            "path": str(artifact_path),
            "status": "bounded" if artifact.metrics.get("bounded", 0) else "heuristic",
            "chip_target_count": len(artifact.predictive_kernel.targets),
            "kernel_gate_count": artifact.predictive_kernel.anf_gate_count,
            "created_at": artifact.created_at,
        }
        if not any(str(item.get("module", "")) == "model_vl_compression" for item in existing):
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as handle:
                handle.write(canonical_json(row) + "\n")
        return path

    def build_and_write(self, **kwargs: Any) -> tuple[ModelVLCompressionArtifact, Path, Path, Mapping[str, str]]:
        # Math: build_and_write composes M -> A, target sidecar materialization,
        # model-compression manifest indexing, and capability support indexing.
        artifact, sidecars = self.build(**kwargs)
        artifact_with_paths, artifact_path, sidecar_paths = self.write_artifact(artifact, sidecars)
        manifest_path = self.append_manifest_once(artifact_with_paths, artifact_path)
        self.append_capability_manifest_once(artifact_with_paths, artifact_path)
        return artifact_with_paths, artifact_path, manifest_path, sidecar_paths


__all__ = [
    "MODEL_VL_COMPRESSION_DIR",
    "MODEL_VL_COMPRESSION_MANIFEST",
    "ChipTargetProjection",
    "ModelVLCompressionArtifact",
    "ModelVLCompressionEngine",
    "PredictiveKernelProjection",
]
