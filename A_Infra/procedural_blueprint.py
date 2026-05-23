from __future__ import annotations

"""Deterministic procedural model and agent blueprints.

This module turns the MathByte corpus plus local architecture experiments into a
machine-readable blueprint. It deliberately produces structure, contracts, and
proof coordinates, not heavyweight trained weights.
"""

from pathlib import Path
from typing import Any, Mapping

from mathbyte_registry import digest_bytes, digest_payload, search_mathbyte_docs, tokens_from_text, workspace_root_from


SCHEMA = "intelligent_emulation.procedural_blueprint.v1"

DEFAULT_DIMENSIONS = {
    "d_model": 768,
    "n_layers": 12,
    "n_heads": 12,
    "patch_size": 4112,
    "context_bytes": 32768,
}

PROCEDURAL_REFERENCES = (
    {
        "source_id": "procedural_blt",
        "path": "Procedural Architecture Generation/models/procedural_blt.py",
        "adapts": ["byte_latent_transformer", "codonic_attention", "systolic_linear_projection"],
    },
    {
        "source_id": "codon_io",
        "path": "Procedural Architecture Generation/models/codon_io.py",
        "adapts": ["codonic_encoder", "entropy_boundary_patching", "byte_space_decoder"],
    },
    {
        "source_id": "hardware_math",
        "path": "Procedural Architecture Generation/utils/hardware_math.py",
        "adapts": ["systolic_tile", "bit_serial_logic", "chern_density", "codonic_hash"],
    },
    {
        "source_id": "vl_simchip_bgpt",
        "path": "Intelligent Emulator/vl_simchip_bgpt.py",
        "adapts": ["byte_model_backend", "anf_exact_algebra", "attention_geodesic"],
    },
)

INDUSTRY_REFERENCES = (
    {
        "source_id": "byte_language_models",
        "path": "Industry Forms and Approaches/05_Byte_Language_Models.md",
        "adapts": ["raw_byte_modeling", "tokenizer_free_execution_surface"],
    },
    {
        "source_id": "unicorn_engine",
        "path": "Industry Forms and Approaches/04_Unicorn_Engine.md",
        "adapts": ["isolated_cpu_emulation", "register_memory_state_boundary"],
    },
    {
        "source_id": "libafl_qemu",
        "path": "Industry Forms and Approaches/01_libAFL_QEMU.md",
        "adapts": ["emulator_state_control", "snapshot_replay", "coverage_guided_task_mutation"],
    },
)


def _constraint_int(constraints: Mapping[str, Any], names: tuple[str, ...], *, default: int, lower: int, upper: int) -> int:
    # Math: integer constraints are clamped into a closed interval [lower,upper]
    # so generated blueprints remain finite and locally inspectable.
    value: Any = default
    for name in names:
        if name in constraints:
            value = constraints[name]
            break
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        parsed = default
    return max(lower, min(upper, parsed))


def _normalized_constraints(constraints: Mapping[str, Any] | None) -> dict[str, Any]:
    # Math: heterogeneous caller constraints are projected into one canonical
    # architecture vector before scoring or digesting.
    raw = dict(constraints or {})
    d_model = _constraint_int(raw, ("d_model", "hidden_size"), default=DEFAULT_DIMENSIONS["d_model"], lower=64, upper=4096)
    n_heads = _constraint_int(raw, ("n_heads", "heads"), default=DEFAULT_DIMENSIONS["n_heads"], lower=1, upper=64)
    if d_model % n_heads:
        n_heads = max(1, min(n_heads, d_model))
        while d_model % n_heads and n_heads > 1:
            n_heads -= 1
    n_layers = _constraint_int(raw, ("n_layers", "layers", "depth"), default=DEFAULT_DIMENSIONS["n_layers"], lower=1, upper=96)
    patch_size = _constraint_int(raw, ("patch_size", "patch_bytes"), default=DEFAULT_DIMENSIONS["patch_size"], lower=1, upper=65536)
    context_bytes = _constraint_int(raw, ("context_bytes", "context_window"), default=DEFAULT_DIMENSIONS["context_bytes"], lower=256, upper=16_777_216)
    return {
        "d_model": d_model,
        "n_layers": n_layers,
        "n_heads": n_heads,
        "patch_size": patch_size,
        "context_bytes": context_bytes,
        "budget_mode": str(raw.get("budget_mode", raw.get("budget", "zero_upfront"))),
        "target_runtime": str(raw.get("target_runtime", "local_agent_node")),
        "artifact_mode": str(raw.get("artifact_mode", "blueprint_receipt_first")),
    }


def _infer_model_family(objective: str, constraints: Mapping[str, Any]) -> str:
    # Math: objective tokens vote over a small finite family set; the largest
    # vote selects the procedural blueprint basis.
    tokens = tokens_from_text({"objective": objective, "constraints": constraints})
    families = {
        "mathbyte_emulation_model": {"emulate", "emulation", "cpu", "hardware", "hypervisor", "register", "vm", "instruction"},
        "mathbyte_agent_operator": {"agent", "task", "planner", "tool", "operation", "receipt", "graph"},
        "mathbyte_blt_language_model": {"byte", "language", "model", "gpt", "blt", "transformer", "interpreter"},
        "virtual_layer_dynamics_model": {"virtual", "layer", "dynamics", "shape", "geodesic", "manifold", "navigation"},
    }
    scored = []
    for family, family_tokens in families.items():
        overlap = tokens & family_tokens
        scored.append((len(overlap), family, sorted(overlap)))
    scored.sort(key=lambda item: (-item[0], item[1]))
    if scored and scored[0][0] > 0:
        return scored[0][1]
    return "mathbyte_general_agent_model"


def _estimate_parameters(dimensions: Mapping[str, int]) -> int:
    # Math: approximate params = byte_embedding + decoder + layers*(attention
    # projections 4d^2 + FFN 8d^2 + layernorm 4d), matching the local BLT
    # scaffold without instantiating tensors.
    d_model = int(dimensions["d_model"])
    n_layers = int(dimensions["n_layers"])
    byte_embedding = 257 * d_model
    byte_decoder = d_model * 256 + 256
    per_layer = (12 * d_model * d_model) + (4 * d_model)
    return int(byte_embedding + byte_decoder + (n_layers * per_layer))


def _file_reference(workspace_root: Path, reference: Mapping[str, Any]) -> dict[str, Any]:
    # Math: source references are content-addressed when present, so generated
    # blueprints can cite local evidence without embedding source code.
    relative_path = str(reference.get("path", ""))
    path = workspace_root / relative_path
    digest = digest_bytes(path.read_bytes(), size=12) if path.exists() else ""
    return {
        "source_id": reference.get("source_id", ""),
        "path": relative_path,
        "present": path.exists(),
        "digest": digest,
        "adapts": list(reference.get("adapts", ())),
    }


def _selected_mathbyte_sources(root: Path, objective: str) -> list[dict[str, Any]]:
    # Math: source selection unions objective search with fixed architectural
    # anchors, then de-duplicates by document id while preserving rank order.
    queries = (
        objective,
        "attention mechanism mathbyte",
        "mathbyte weight structure",
        "goal geodesic encoding",
        "byte model interpreter emulation",
    )
    selected: dict[str, dict[str, Any]] = {}
    for query in queries:
        results = search_mathbyte_docs(root, query=query, limit=5).get("results", [])
        for result in results:
            doc_id = str(result.get("doc_id", ""))
            if doc_id and doc_id not in selected:
                selected[doc_id] = result
    return list(selected.values())[:12]


def _codon_chains_from_sources(sources: list[Mapping[str, Any]]) -> list[dict[str, Any]]:
    # Math: codon chains are folded into a unique ordered basis keyed by their
    # atom path, exposing k-step navigation candidates for agents.
    chains: dict[str, dict[str, Any]] = {}
    for source in sources:
        for chain in source.get("codonic_chains", ()):
            if not isinstance(chain, Mapping):
                continue
            key = str(chain.get("chain", ""))
            if not key:
                continue
            chains[key] = {
                "chain": key,
                "atoms": list(chain.get("atoms", ())),
                "k": int(chain.get("k", 0)),
                "source_doc_id": source.get("doc_id", ""),
            }
    return [chains[key] for key in sorted(chains, key=lambda value: (chains[value]["k"], value))][:16]


def _operation_stages(model_family: str, codon_chains: list[Mapping[str, Any]]) -> list[dict[str, Any]]:
    # Math: stages form a DAG-like model construction path where each stage
    # maps prior byte/state coordinates into the next latent coordinate.
    primary_chain = codon_chains[0]["chain"] if codon_chains else "shape · pattern · connection · optimization"
    return [
        {
            "stage_id": "io.codonic_patch_encoder",
            "operator": "CodonicEncoder",
            "input": "raw_bytes",
            "output": "latent_patches",
            "math": "partition bytes by entropy/shape boundaries; embed each byte coordinate into R^d",
            "source_refs": ["codon_io", "byte_language_models"],
        },
        {
            "stage_id": "core.mathbyte_interpreter",
            "operator": model_family,
            "input": "latent_patches + task_state",
            "output": "next_state_logits + executable_state_delta",
            "math": f"apply selected codon chain basis {primary_chain} as k-step state navigation",
            "source_refs": ["procedural_blt", "mathbyte_docs"],
        },
        {
            "stage_id": "vl.emulation_adapter",
            "operator": "receipt_backed_exact_shadow",
            "input": "state_delta + capability_contract",
            "output": "proof_receipt + navigated_projection",
            "math": "compare exact projection digest against navigated projection digest",
            "source_refs": ["unicorn_engine", "libafl_qemu", "vl_simchip_bgpt"],
        },
        {
            "stage_id": "agent.operator_surface",
            "operator": "machine_json_contract",
            "input": "objective + receipts + failures",
            "output": "next_operation_graph",
            "math": "treat failure residuals as gradient-like task refinement signals",
            "source_refs": ["agent_protocol", "operation_graph"],
        },
    ]


def generate_procedural_blueprint(
    root: str | Path | None = None,
    *,
    objective: str,
    constraints: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    # Math: blueprint generation is a deterministic map
    # G(objective,constraints,corpus)->architecture vector plus digest.
    workspace_root = workspace_root_from(root)
    normalized = _normalized_constraints(constraints)
    model_family = _infer_model_family(objective, normalized)
    mathbyte_sources = _selected_mathbyte_sources(workspace_root, objective)
    codon_chains = _codon_chains_from_sources(mathbyte_sources)
    dimensions = {
        "d_model": int(normalized["d_model"]),
        "n_layers": int(normalized["n_layers"]),
        "n_heads": int(normalized["n_heads"]),
        "patch_size": int(normalized["patch_size"]),
        "context_bytes": int(normalized["context_bytes"]),
        "approx_parameters": _estimate_parameters(normalized),
    }
    blueprint = {
        "schema": SCHEMA,
        "kind": "procedural_ai_model_agent_blueprint",
        "status": "modeled",
        "objective": objective,
        "model_family": model_family,
        "constraints": normalized,
        "dimensions": dimensions,
        "mathbyte_sources": mathbyte_sources,
        "codon_chain_basis": codon_chains,
        "source_references": {
            "procedural_architecture": [_file_reference(workspace_root, reference) for reference in PROCEDURAL_REFERENCES],
            "industry": [_file_reference(workspace_root, reference) for reference in INDUSTRY_REFERENCES],
        },
        "operation_stages": _operation_stages(model_family, codon_chains),
        "agent_contract": {
            "input": {"objective": "string", "task_state": "json", "receipts": "list[digest]"},
            "output": {"operation_graph": "json DAG", "model_state_delta": "bytes/json", "proof_policy": "receipt required"},
            "failure_use": "residuals become route-refinement and architecture-mutation signals",
        },
        "navigation_policy": {
            "target_complexity": "O(k) over selected codon chain length",
            "k_candidates": [chain.get("k", 0) for chain in codon_chains],
            "state_basis": ["context_bytes", "receipt_digest", "codon_chain", "task_graph_node"],
        },
        "build_modes": [
            "receipt_only_blueprint",
            "local_torch_scaffold",
            "agent_api_capability",
            "future_weight_generation",
        ],
    }
    blueprint["blueprint_digest"] = digest_payload(blueprint, size=24)
    return blueprint
