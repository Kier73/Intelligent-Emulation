from __future__ import annotations

"""Agent protocol helpers for the Virtual Layer Node.

The protocol layer is intentionally small and machine-readable. It lets agents
inspect routes, ask for candidate capabilities, and plan calls without relying
on human-facing documentation.
"""

import re
from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence

from agent_machine_api import AgentMachineAPI, digest_payload, jsonable


SCHEMA = "intelligent_emulation.agent_protocol.v1"


KEYWORD_TO_CAPABILITIES: tuple[tuple[tuple[str, ...], tuple[str, ...]], ...] = (
    (("vector", "add", "array", "elementwise"), ("emulation.vector_add_i64",)),
    (("matrix", "matmul", "multiply", "linear"), ("emulation.matmul_i64",)),
    (
        ("gpu", "process", "vram", "kernel", "simt", "cuda", "thread", "warp", "emulate"),
        ("gpu.process_create", "gpu.process_run", "gpu.process_read", "gpu.process_commit_mathbyte_state"),
    ),
    (
        ("self", "offload", "recursive", "shard", "scale", "internal", "route", "onto"),
        ("self.offload_plan", "self.offload_execute", "self.offload_trace"),
    ),
    (
        ("translate", "translation", "host", "web", "browser", "kernel", "interoperable", "envelope", "wasm", "wat", "webassembly", "compile"),
        ("translation.plan", "translation.execute", "wasm.compile", "wasm.invoke"),
    ),
    (
        ("chip", "anf", "truth", "table", "verilog", "silicon", "wasm", "assembly", "boolean", "kernel"),
        ("chip.anf_compile",),
    ),
    (
        ("audit", "scaffold", "todo", "stub", "mock", "placeholder", "demo", "toy", "rot", "maintenance"),
        ("scaffold.audit",),
    ),
    (("compile", "source", "python", "lowering"), ("emulation.compile_source",)),
    (("boot", "kernel", "os", "cached"), ("os.boot_proof", "os.demo_report")),
    (("pid", "syscall", "process"), ("os.syscall_getpid",)),
    (("sql", "sum", "aggregate", "scan", "row"), ("os.sql_aggregation",)),
    (("quine", "orbit", "self", "seed"), ("quine.spawn", "quine.navigate", "quine.navigate_sequence")),
    (("fpga", "gate", "lut", "transistor"), ("fpga.benchmark",)),
    (("mathbyte", "codon", "chain", "formula", "registry", "attention", "geodesic"), ("mathbyte.index", "mathbyte.search")),
    (
        ("blueprint", "architecture", "generate", "synthesize", "interact", "emulate", "described", "agent", "model", "blt", "interpreter", "proof"),
        ("procedural.blueprint", "procedural.synthesize_model", "procedural.interact_model", "procedural.proof_demo"),
    ),
    (
        ("500b", "10t", "trillion", "billion", "parameter", "weight", "shard", "page", "projection", "state", "stream", "mathbyte500b", "mathbyte10t", "large"),
        (
            "mathbyte500b.architecture",
            "mathbyte500b.parameter_page",
            "mathbyte500b.prefix_projection",
            "mathbyte10t.architecture",
            "mathbyte10t.tensor_window",
            "mathbyte10t.shard_window",
            "mathbyte10t.parameter_page",
            "mathbyte10t.prefix_projection",
            "mathbyte10t.state_commit",
            "mathbyte10t.state_read",
        ),
    ),
    (("smoke", "status", "identity", "health"), ("emulation.status", "emulation.smoke", "emulation.vm_smoke")),
)


@dataclass(frozen=True)
class RoutePlanRequest:
    """Normalized route-planning request from an agent."""

    objective: str = ""
    payload: Mapping[str, Any] = field(default_factory=dict)
    constraints: Mapping[str, Any] = field(default_factory=dict)
    limit: int = 5


def tokens_from_value(value: Any) -> set[str]:
    # Math: tokenization projects arbitrary request structure into a finite
    # support set T used for route scoring.
    text = repr(jsonable(value)).lower()
    return set(re.findall(r"[a-z0-9_]+", text))


def capability_tokens(capability: Mapping[str, Any]) -> set[str]:
    # Math: each capability becomes a token support set over id, subsystem,
    # purpose, input contract, and proof contract.
    return tokens_from_value(
        {
            "id": capability.get("capability_id", ""),
            "subsystem": capability.get("subsystem", ""),
            "purpose": capability.get("purpose", ""),
            "input": capability.get("input_contract", {}),
            "proof": capability.get("proof_contract", {}),
        }
    )


def payload_template(input_contract: Mapping[str, Any]) -> dict[str, Any]:
    # Math: contract symbols are mapped to zero values so an agent receives a
    # finite payload skeleton without natural-language parsing.
    template: dict[str, Any] = {}
    for key, kind in input_contract.items():
        kind_text = str(kind).lower()
        if "list" in kind_text or "row-major" in kind_text:
            template[str(key)] = []
        elif "int" in kind_text:
            template[str(key)] = 0
        elif "object" in kind_text:
            template[str(key)] = {}
        else:
            template[str(key)] = ""
    return template


def score_capability(capability: Mapping[str, Any], request: RoutePlanRequest) -> tuple[float, tuple[str, ...]]:
    # Math: score = lexical overlap + declared keyword priors + payload-key
    # overlap + proof bias. This deterministic heuristic is a navigable route
    # prior, not a claim of semantic completeness.
    query_tokens = tokens_from_value({"objective": request.objective, "payload": request.payload, "constraints": request.constraints})
    cap_tokens = capability_tokens(capability)
    overlap = query_tokens & cap_tokens
    score = float(len(overlap))
    reasons: list[str] = [f"overlap:{token}" for token in sorted(overlap)[:6]]
    capability_id = str(capability.get("capability_id", ""))
    for keywords, ids in KEYWORD_TO_CAPABILITIES:
        keyword_hits = query_tokens & set(keywords)
        if capability_id in ids and keyword_hits:
            score += 4.0 + float(len(keyword_hits))
            reasons.append(f"keyword_prior:{','.join(sorted(keyword_hits))}")
    input_keys = set(str(key).lower() for key in capability.get("input_contract", {}).keys())
    payload_keys = set(str(key).lower() for key in request.payload.keys())
    shared_keys = input_keys & payload_keys
    if shared_keys:
        score += 2.0 * len(shared_keys)
        reasons.append(f"payload_keys:{','.join(sorted(shared_keys))}")
    proof_text = repr(capability.get("proof_contract", {})).lower()
    if "exact" in proof_text or "digest" in proof_text:
        score += 0.75
        reasons.append("proof_bias:exact_or_digest")
    if str(request.constraints.get("subsystem", "")) == capability.get("subsystem"):
        score += 3.0
        reasons.append("constraint:subsystem")
    return score, tuple(reasons)


def route_plan(api: AgentMachineAPI, request: RoutePlanRequest) -> dict[str, Any]:
    # Math: route planning sorts the finite capability set by score and stable
    # id, producing a deterministic route vector for the agent.
    capabilities = [capability.summary() for capability in api.capabilities()]
    ranked: list[dict[str, Any]] = []
    for capability in capabilities:
        score, reasons = score_capability(capability, request)
        if score <= 0.0 and request.objective:
            continue
        input_contract = capability.get("input_contract", {})
        ranked.append(
            {
                "capability_id": capability["capability_id"],
                "subsystem": capability["subsystem"],
                "score": round(score, 3),
                "reason": list(reasons),
                "payload_template": payload_template(input_contract if isinstance(input_contract, Mapping) else {}),
                "input_contract": jsonable(input_contract),
                "proof_contract": capability.get("proof_contract", {}),
                "call_route": f"/v1/call/{capability['capability_id']}",
            }
        )
    ranked.sort(key=lambda item: (-float(item["score"]), str(item["capability_id"])))
    limit = max(1, int(request.limit))
    selected = ranked[:limit]
    return {
        "schema": SCHEMA,
        "kind": "route_plan",
        "request": {
            "objective": request.objective,
            "payload_digest": digest_payload(request.payload),
            "constraints": jsonable(request.constraints),
            "limit": limit,
        },
        "route_count": len(selected),
        "routes": selected,
        "plan_digest": digest_payload(
            {
                "objective": request.objective,
                "payload": request.payload,
                "constraints": request.constraints,
                "routes": selected,
            }
        ),
    }


def protocol_manifest(api: AgentMachineAPI, service_routes: Mapping[str, Any]) -> dict[str, Any]:
    # Math: manifest = service routes + capability basis + proof policy. Agents
    # can cache its digest and refresh only when the basis changes.
    capabilities = [capability.summary() for capability in api.capabilities()]
    subsystems = sorted({str(capability.get("subsystem", "")) for capability in capabilities})
    examples = {
        "vector_add": {"capability_id": "emulation.vector_add_i64", "payload": {"left": [1, 2], "right": [3, 4]}},
        "matrix_multiply": {"capability_id": "emulation.matmul_i64", "payload": {"size": 2, "left": [1, 0, 0, 1], "right": [2, 3, 4, 5]}},
        "cached_boot": {"capability_id": "os.boot_proof", "payload": {}},
        "sql_sum": {"capability_id": "os.sql_aggregation", "payload": {"row_count": 1000, "column": "salary"}},
        "mathbyte_search": {"capability_id": "mathbyte.search", "payload": {"query": "attention mechanism", "limit": 3}},
        "procedural_blueprint": {
            "capability_id": "procedural.blueprint",
            "payload": {
                "objective": "byte model agent emulation",
                "constraints": {"budget_mode": "zero_upfront", "d_model": 768},
            },
        },
        "interactive_mathbyte_proof": {
            "capability_id": "procedural.proof_demo",
            "payload": {
                "description": "emulate a linear congruential generator",
                "constraints": {"system_kind": "linear_congruential_generator", "a": 5, "c": 1, "m": 16},
                "input": {"seed": 7, "steps": 5},
            },
        },
        "mathbyte_500b_architecture": {
            "capability_id": "mathbyte500b.architecture",
            "payload": {"constraints": {"target_parameters": 500000000000}},
        },
        "mathbyte_10t_architecture": {
            "capability_id": "mathbyte10t.architecture",
            "payload": {"constraints": {}},
        },
        "gpu_process_create": {
            "capability_id": "gpu.process_create",
            "payload": {"description": {"purpose": "agent GPU process"}, "config": {"process_id": "agent_gpu_process"}},
        },
        "gpu_process_run": {
            "capability_id": "gpu.process_run",
            "payload": {"process_id": "agent_gpu_process", "operation": "vector_add_i64", "inputs": {"left": [1, 2], "right": [3, 4]}},
        },
        "self_offload_execute": {
            "capability_id": "self.offload_execute",
            "payload": {
                "objective": "scale vector addition through recursive self-offload",
                "task": {"kind": "compute", "operation": "vector_add", "inputs": {"left": [1, 2, 3, 4], "right": [10, 20, 30, 40]}},
                "constraints": {"max_shard_items": 2},
            },
        },
        "wasm_invoke": {
            "capability_id": "wasm.invoke",
            "payload": {
                "wat": "(module (func $add_mul (export \"add_mul\") (param $a i32) (param $b i32) (result i32) local.get $a local.get $b i32.add i32.const 3 i32.mul))",
                "export": "add_mul",
                "args": [4, 5],
            },
        },
        "translation_browser_wasm": {
            "capability_id": "translation.execute",
            "payload": {
                "origin": "browser",
                "browser_event": {
                    "type": "wasm.invoke",
                    "wat": "(module (func $add_mul (export \"add_mul\") (param $a i32) (param $b i32) (result i32) local.get $a local.get $b i32.add i32.const 3 i32.mul))",
                    "export": "add_mul",
                    "args": [2, 6],
                },
            },
        },
        "chip_anf_compile": {
            "capability_id": "chip.anf_compile",
            "payload": {
                "input_bits": 2,
                "output_bits": 1,
                "truth_table": {"0": 0, "1": 0, "2": 0, "3": 1},
                "module_name": "VL_AND_Cell",
            },
        },
        "scaffold_audit": {
            "capability_id": "scaffold.audit",
            "payload": {"include_vendor": False, "limit": 25, "max_bytes": 1000000},
        },
    }
    manifest = {
        "schema": SCHEMA,
        "kind": "agent_protocol_manifest",
        "node": "Virtual Layer Node",
        "service": "Intelligent Emulation",
        "alias": "The Virtual Layer",
        "orientation": "agent_first",
        "goal_vector": {
            "goal": "Build The Virtual Layer and Intelligent Emulation Framework into its most capable form possible for any agent to use.",
            "layers": ["virtual_layer_dynamics", "mathbyte_model_interpreter", "task_structure", "agent"],
            "scale_target": "reduce dependence on centralized data-center style brute-force iteration through deterministic Virtual Layer navigation",
        },
        "proof_policy": {
            "required_success_fields": ["status", "receipt.proof.proven", "receipt.proof.digest_match"],
            "usable_statuses": ["modeled", "exact"],
            "failure_policy": "treat_failed_calls_as_route_refinement_data",
            "replay_route": "/v1/receipts/{receipt_digest}/replay",
            "compare_route": "/v1/receipts/compare",
        },
        "routes": jsonable(service_routes),
        "subsystems": subsystems,
        "capability_count": len(capabilities),
        "capabilities": capabilities,
        "examples": examples,
        "batch_contract": {
            "route": "/v1/batch",
            "body": {"calls": [{"capability_id": "emulation.vector_add_i64", "payload": {"left": [1], "right": [2]}}]},
        },
        "operation_graph_contract": {
            "route": "/v1/graphs/execute",
            "body": {
                "nodes": [
                    {"id": "add", "capability_id": "emulation.vector_add_i64", "payload": {"left": [1], "right": [2]}},
                    {
                        "id": "replayable_boot",
                        "capability_id": "os.boot_proof",
                        "depends_on": ["add"],
                        "payload": {},
                    },
                ],
                "stop_on_failure": True,
            },
            "reference_form": {"$from": "node_id", "path": "result.result"},
        },
        "mathbyte_contract": {
            "index_route": "/v1/mathbyte/index",
            "search_route": "/v1/mathbyte/search",
            "call_capabilities": ["mathbyte.index", "mathbyte.search"],
        },
        "procedural_blueprint_contract": {
            "route": "/v1/procedural/blueprint",
            "call_capability": "procedural.blueprint",
            "body": {"objective": "string", "constraints": {"d_model": 768, "budget_mode": "zero_upfront"}},
        },
        "interactive_mathbyte_contract": {
            "synthesize_route": "/v1/procedural/synthesize",
            "interact_route": "/v1/procedural/interact",
            "proof_demo_route": "/v1/procedural/proof-demo",
            "call_capabilities": ["procedural.synthesize_model", "procedural.interact_model", "procedural.proof_demo"],
            "graph_pattern": [
                {"id": "synthesize", "capability_id": "procedural.synthesize_model"},
                {"id": "interact", "capability_id": "procedural.interact_model", "depends_on": ["synthesize"]},
            ],
        },
        "mathbyte500b_contract": {
            "architecture_route": "/v1/mathbyte/500b/architecture",
            "parameter_page_route": "/v1/mathbyte/500b/parameter-page",
            "prefix_projection_route": "/v1/mathbyte/500b/prefix-projection",
            "call_capabilities": ["mathbyte500b.architecture", "mathbyte500b.parameter_page", "mathbyte500b.prefix_projection"],
            "claim_scope": "deterministic 500B+ parameter address space with generated-on-demand weights, not a trained dense checkpoint",
        },
        "mathbyte10t_contract": {
            "architecture_route": "/v1/mathbyte/10t/architecture",
            "tensor_window_route": "/v1/mathbyte/10t/tensor-window",
            "shard_window_route": "/v1/mathbyte/10t/shard-window",
            "parameter_page_route": "/v1/mathbyte/10t/parameter-page",
            "prefix_projection_route": "/v1/mathbyte/10t/prefix-projection",
            "state_commit_route": "/v1/mathbyte/10t/state/commit",
            "state_read_route": "/v1/mathbyte/10t/state/{model_id}",
            "stream_generate_route": "/v1/mathbyte/10t/generate",
            "call_capabilities": [
                "mathbyte10t.architecture",
                "mathbyte10t.tensor_window",
                "mathbyte10t.shard_window",
                "mathbyte10t.parameter_page",
                "mathbyte10t.prefix_projection",
                "mathbyte10t.state_commit",
                "mathbyte10t.state_read",
            ],
            "claim_scope": "streaming 10T+ parameter address space with coordinate-stable generated weights, paged ledgers, projected byte generation, and persistent state journals",
        },
        "gpu_process_contract": {
            "create_route": "/v1/gpu/processes",
            "run_route": "/v1/gpu/processes/{process_id}/run",
            "read_route": "/v1/gpu/processes/{process_id}",
            "commit_mathbyte_state_route": "/v1/gpu/processes/{process_id}/commit-mathbyte-state",
            "call_capabilities": [
                "gpu.process_create",
                "gpu.process_run",
                "gpu.process_read",
                "gpu.process_commit_mathbyte_state",
            ],
            "supported_operations": ["vector_add_i64", "matmul_i64"],
            "claim_scope": "persistent VM-backed GPU process coordinates with VRAM-backed exact-shadow kernel proofs and MathByte state handoff",
        },
        "self_offload_contract": {
            "plan_route": "/v1/self/offload-plan",
            "execute_route": "/v1/self/offload",
            "trace_route": "/v1/self/offload-trace",
            "call_capabilities": ["self.offload_plan", "self.offload_execute", "self.offload_trace"],
            "modes": ["direct_capability", "sharded_vector_add", "gpu_process", "operation_graph"],
            "claim_scope": "the node can recursively route computation into its own capability surface, preserve child receipts, shard scalable work, and record a trace chain",
        },
        "wasm_contract": {
            "compile_route": "/v1/wasm/compile",
            "invoke_route": "/v1/wasm/invoke",
            "call_capabilities": ["wasm.compile", "wasm.invoke"],
            "supported_core": ["i32.const", "local.get", "local.set", "local.tee", "i32 arithmetic", "i32 bitwise", "i32 comparisons", "return"],
            "claim_scope": "bounded WebAssembly Text functions compile into MathByte codon chains and execute through deterministic stack-machine proofs",
        },
        "translation_contract": {
            "plan_route": "/v1/translate/plan",
            "execute_route": "/v1/translate/execute",
            "call_capabilities": ["translation.plan", "translation.execute"],
            "accepted_envelopes": ["agent", "host", "web", "browser", "kernel", "wasm", "wat", "source_code"],
            "claim_scope": "agents can send interoperable task envelopes from host, web service, browser event, kernel-style syscall, or WAT source and receive a proof-bearing internal capability response",
        },
        "chip_contract": {
            "compile_route": "/v1/chip/compile",
            "call_capabilities": ["chip.anf_compile"],
            "input_shape": {"input_bits": "0..12", "output_bits": ">=1", "truth_table": "complete finite map"},
            "targets": ["anf", "python", "netlist", "verilog", "wasm_wat", "asm"],
            "claim_scope": "finite Boolean kernels become exact ANF and multi-target executable/compilable code validated over every input coordinate",
        },
        "scaffold_audit_contract": {
            "route": "/v1/scaffold/audit",
            "call_capabilities": ["scaffold.audit"],
            "input_shape": {"include_vendor": "bool", "limit": "ranked item count", "max_bytes": "per-file scan cap"},
            "ranked_kinds": ["not_implemented", "todo", "placeholder", "demo_toy", "pass_statement", "promote_file"],
            "claim_scope": "unfinished or demo-only surfaces become a stable ranked work frontier instead of untracked decay",
        },
        "receipt_tools": {
            "replay": {"route": "/v1/receipts/{receipt_digest}/replay", "method": "POST"},
            "compare": {"route": "/v1/receipts/compare", "method": "POST", "body": {"receipt_digests": []}},
        },
    }
    manifest["manifest_digest"] = digest_payload(manifest)
    return manifest
