"""Agent handoff packets derived from recursive continuity state.

This module writes the thing I would want before taking over RAI work: a compact,
digest-bound summary of the current coordinate, exact proof state, and the next
mathematical frontiers. It is both JSON for machines and Markdown for humans.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from rai.continuity_daemon import continuity_state_path
from rai.coordinate_memory import store_coordinate_artifact
from rai.ground_transform_receipt import digest_payload, jsonable


SCHEMA = "rai.agent_handoff.v1"


def handoff_json_path(state_root: Path) -> Path:
    """Return the machine-readable handoff path."""
    # Math: the handoff h is a projection pi(C_i) of the latest continuity
    # coordinate into the subspace useful for agent action.
    return Path(state_root).resolve() / "recursive_continuity" / "agent_handoff.json"


def handoff_markdown_path(state_root: Path) -> Path:
    """Return the human-readable handoff path."""
    # Math: Markdown is a presentation morphism from the handoff coordinate h
    # to ordered text; h remains the content-addressed source.
    return Path(state_root).resolve() / "recursive_continuity" / "agent_handoff.md"


def _read_json(path: Path) -> dict[str, Any] | None:
    """Read a JSON object from disk when available."""
    # Math: bytes -> JSON is a partial function; failed parses remain absent
    # evidence instead of invented state.
    if not path.is_file():
        return None
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    return value if isinstance(value, dict) else None


def _without_handoff_digest(handoff: Mapping[str, Any]) -> dict[str, Any]:
    """Remove the self-reference before digesting a handoff packet."""
    # Math: H(h without H(h)) gives a stable content address without requiring
    # a hash fixed point.
    return {str(key): value for key, value in handoff.items() if str(key) != "handoff_digest"}


def _frontier_rank(item: Mapping[str, Any]) -> tuple[int, str]:
    """Rank frontier items by priority then id."""
    # Math: priority is an order-preserving map p:T->{0,1,2}; sorting turns the
    # unordered frontier set into a deterministic action sequence.
    priority = str(item.get("priority", "medium"))
    rank = {"high": 0, "medium": 1, "low": 2}.get(priority, 1)
    return rank, str(item.get("id", ""))


def _frontier_work_orders(continuity: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Turn continuity frontier items into concrete work orders."""
    # Math: work_orders = phi(frontier), where phi attaches test surfaces and
    # implementation loci to each unsatisfied proof predicate.
    raw = continuity.get("frontier") if isinstance(continuity.get("frontier"), list) else []
    orders: list[dict[str, Any]] = []
    for item in sorted((x for x in raw if isinstance(x, Mapping)), key=_frontier_rank):
        fid = str(item.get("id", ""))
        order: dict[str, Any] = {
            "id": fid,
            "priority": item.get("priority", "medium"),
            "trigger": item.get("trigger", ""),
            "math": item.get("math", ""),
            "definition_of_done": [
                "new code path includes governing formula comments",
                "checkpoint or focused test exposes the proof predicate",
                "failure modes are reported instead of suppressed",
            ],
        }
        if fid == "derive_arx_or_gf2_carry_laws_for_unresolved_lanes":
            order.update(
                {
                    "suggested_files": [
                        "RAI/rai/chaotic_arx_basis.py",
                        "RAI/tests/test_chaotic_arx_basis.py",
                        "RAI/rai/checkpoints.py",
                    ],
                    "next_math": [
                        "Sigma0/1 rotations and XOR over GF(2)^32",
                        "Ch(E,F,G) and Maj(A,B,C) Boolean polynomials",
                        "addition modulo 2^32 with explicit carry-state features",
                    ],
                }
            )
        elif fid == "expand_gf2_coordinate_curriculum":
            order.update(
                {
                    "suggested_files": ["RAI/rai/vl_curriculum.py", "RAI/rai/recursive_policy.py"],
                    "next_math": [
                        "widen schedule S={(t,delta)}",
                        "certify s_(t+delta)=A^delta*s_t under larger timestamp spans",
                    ],
                }
            )
        elif fid == "promote_cross_lane_copy_laws":
            order.update(
                {
                    "suggested_files": ["RAI/rai/chaotic_basis_search.py"],
                    "next_math": [
                        "promote x_target(t+1)=x_source(t) into reusable coordinate lanes",
                        "separate representation failure from unresolved operation law",
                    ],
                }
            )
        elif fid == "promote_arx_round_laws_to_navigable_coordinate":
            order.update(
                {
                    "suggested_files": [
                        "RAI/rai/chaotic_arx_basis.py",
                        "RAI/rai/chaotic_cpu_coordinate.py",
                        "RAI/rai/checkpoints.py",
                    ],
                    "next_math": [
                        "treat F_ARX,t as timestamped operation law",
                        "add W/K schedule coordinates",
                        "lift observed proof into navigation beyond stored transitions",
                    ],
                }
            )
        elif fid == "expand_arx_coordinate_schedule_or_compose_round_maps":
            order.update(
                {
                    "suggested_files": [
                        "RAI/rai/chaotic_arx_basis.py",
                        "RAI/rai/checkpoints.py",
                        "RAI/rai/recursive_policy.py",
                    ],
                    "next_math": [
                        "extend the W/K schedule coordinate beyond the current bounded trace",
                        "compose adjacent F_ARX,t maps into chunked navigation operators",
                        "keep inverse maps verified for recovery from later timestamps",
                    ],
                }
            )
        elif fid == "extend_arx_chunk_map_schedule_and_chunk_size":
            order.update(
                {
                    "suggested_files": [
                        "RAI/rai/chaotic_arx_chunk_map.py",
                        "RAI/rai/chaotic_arx_basis.py",
                        "RAI/rai/recursive_policy.py",
                    ],
                    "next_math": [
                        "increase the W/K schedule domain",
                        "tune anchor spacing against replay cost",
                        "prove each composed block B_(a,b) has inverse B_(b,a)",
                    ],
                }
            )
        elif fid == "promote_emulation_offload_edges_to_runtime_scheduler":
            order.update(
                {
                    "suggested_files": [
                        "RAI/rai/emulation_offload.py",
                        "RAI/rai/emulation_offload_runtime.py",
                        "RAI/rai/checkpoints.py",
                        "RAI/rai/recursive_policy.py",
                    ],
                    "next_math": [
                        "treat offload as E subset Tasks x Backends",
                        "dispatch only when edge.ready and returned receipt digest verifies",
                        "preserve byte equality between task payload, backend output, and consumed result",
                    ],
                }
            )
        elif fid == "promote_offload_runtime_receipts_to_external_backend_execution":
            order.update(
                {
                    "suggested_files": [
                        "RAI/rai/emulation_offload_runtime.py",
                        "A_Infra/agent_machine_api.py",
                        "Byte Channel/reservoir_daemon_integration.py",
                    ],
                    "next_math": [
                        "preserve receipt identity r=H(edge,input,output,proof)",
                        "replace local adapter with backend adapter only when H(output) and predicate P remain equal",
                        "treat failed backend calls as explicit receipt failures",
                    ],
                }
            )
        elif fid == "promote_backend_module_calls_to_process_isolated_fabric_execution":
            order.update(
                {
                    "suggested_files": [
                        "RAI/rai/emulation_offload_runtime.py",
                        "A_Infra/byte_task_runtime.py",
                        "Byte Channel/reservoir_byte_interpreter.py",
                        "Chaotic CPU/chaotic_cpu_emulator.py",
                        "RAI/tests/test_emulation_offload.py",
                    ],
                    "next_math": [
                        "preserve backend execution digest b=H(module,input,output,predicate)",
                        "move module calls behind process boundaries only when receipt H(output) is invariant",
                        "treat timeout, import failure, and predicate failure as explicit verified=false executions",
                    ],
                }
            )
        elif fid == "promote_process_isolated_backends_to_parallel_fabric_scheduler":
            order.update(
                {
                    "suggested_files": [
                        "RAI/rai/emulation_offload_runtime.py",
                        "RAI/rai/emulation_offload.py",
                        "RAI/tests/test_emulation_offload.py",
                        "RAI/tests/test_continuity_daemon.py",
                    ],
                    "next_math": [
                        "lift isolated calls into a finite scheduler S:E_ready->process slots",
                        "prove parallel execution preserves receipt multiset digest independent of completion order",
                        "promote child-process adapters toward CPU/GPU/FPGA endpoints only when H(input), H(output), and predicates are invariant",
                    ],
                }
            )
        elif fid == "open_receipted_external_observation_aperture":
            order.update(
                {
                    "suggested_files": [
                        "RAI/rai/external_channel.py",
                        "RAI/rai/external_grounding.py",
                        "RAI/rai/recursive_loop.py",
                        "RAI/tests/test_external_grounding.py",
                    ],
                    "next_math": [
                        "admit observations as o=(source,b,H(b),|b|)",
                        "separate byte integrity from freshness and semantic truth",
                        "make every external fetch an explicit coordinate-memory artifact",
                    ],
                }
            )
        elif fid == "distill_external_observations_into_cp7_corpus":
            order.update(
                {
                    "suggested_files": [
                        "RAI/rai/distill_external.py",
                        "RAI/rai/cp7_translation.py",
                        "RAI/rai/external_grounding.py",
                        "RAI/tests/test_cp7_translation.py",
                    ],
                    "next_math": [
                        "translate verified byte spans into lane rows while preserving observation_digest",
                        "prove codec(row_source)=external bytes under declared transforms",
                        "carry source observation digests into CP7 attestations",
                    ],
                }
            )
        elif fid == "execute_selected_learning_impulse":
            order.update(
                {
                    "suggested_files": [
                        "RAI/rai/impulse_engine.py",
                        "RAI/rai/recursive_policy.py",
                        "RAI/rai/continuity_daemon.py",
                        "RAI/tests/test_impulse_engine.py",
                    ],
                    "next_math": [
                        "treat a*=argmax_a J(a) as the next learning frontier",
                        "keep J decomposed into prediction error, compression, reachability, continuity, grounding, and risk",
                        "convert the selected impulse into a checkpointed experiment before accepting capability gain",
                    ],
                }
            )
        elif fid == "promote_virtual_substrate_scaffold_to_adapter_contracts":
            order.update(
                {
                    "suggested_files": [
                        "RAI/rai/virtual_substrate_scaffold.py",
                        "RAI/rai/emulation_offload_runtime.py",
                        "BitMine/pow_algorithm_interface.py",
                        "x402/x402_gateway.py",
                        "RAI/tests/test_virtual_substrate_scaffold.py",
                    ],
                    "next_math": [
                        "treat each row as c=(S,I,F,E,P)",
                        "promote only rows with executable F and proof predicate P into adapters",
                        "keep BitMine/x402 as future links until receipt-bound operation is proven",
                    ],
                }
            )
        elif fid == "promote_world_model_aperture_to_multimodal_observation_coordinate":
            order.update(
                {
                    "suggested_files": [
                        "RAI/rai/world_model_aperture.py",
                        "RAI/rai/external_grounding.py",
                        "RAI/rai/virtual_substrate_scaffold.py",
                        "A_Infra/VL_Perception/VL_Perception_V0_1_0.py",
                        "A_Infra/task_translation_layer.py",
                        "RAI/tests/test_world_model_aperture.py",
                    ],
                    "next_math": [
                        "represent external state as belief b_t over latent X_world",
                        "type observations as o=(source, modality, bytes, H(bytes), time, claims, uncertainty)",
                        "reduce proof debt by implementing semantic, freshness, authority, causality, permission, and receipt gates",
                    ],
                }
            )
        elif fid == "open_grounded_world_observation_aperture":
            order.update(
                {
                    "suggested_files": [
                        "RAI/rai/external_channel.py",
                        "RAI/rai/external_grounding.py",
                        "RAI/rai/world_model_aperture.py",
                        "RAI/tests/test_world_model_aperture.py",
                    ],
                    "next_math": [
                        "admit observations as typed multimodal coordinates",
                        "update belief by b_(t+1)=eta O(o|x') sum_x T(x'|x,a)b_t(x)",
                        "keep empty aperture consistent but ungrounded",
                    ],
                }
            )
        elif fid == "formalize_existing_coordinate_theorem_classes":
            order.update(
                {
                    "suggested_files": [
                        "RAI/rai/formal_discovery.py",
                        "RAI/rai/formal_discovery_receipt.py",
                        "Math Exploration/formal_discovery_theorem_classes.json",
                        "RAI/tests/test_formal_discovery.py",
                    ],
                    "next_math": [
                        "verify confirmed(G)=statement_equivalent(S_NL,S_F) AND executable_verifier(S_F,P) AND verified(R)",
                        "prove GF(2) coordinate law A^(t-g)s_g=A^t*s0",
                        "accept conjugacy only when Phi(L_A(x))=L_B(Phi(x)) replays",
                    ],
                }
            )
        elif fid == "execute_selected_error_correction_repair_route":
            order.update(
                {
                    "suggested_files": [
                        "RAI/rai/error_correction_accelerator.py",
                        "RAI/rai/world_model_aperture.py",
                        "RAI/rai/continuity_daemon.py",
                        "RAI/tests/test_error_correction_accelerator.py",
                    ],
                    "next_math": [
                        "treat proof predicates as p_i and active failures as e_i=1-p_i",
                        "compute syndrome sigma=H_ecc*e mod 2 while retaining the full error vector",
                        "execute selected route r*=argmax_r A(r|e) without deleting failure evidence",
                    ],
                }
            )
        elif fid == "implement_remaining_offload_receipt_adapters":
            order.update(
                {
                    "suggested_files": [
                        "RAI/rai/emulation_offload_runtime.py",
                        "RAI/tests/test_emulation_offload.py",
                    ],
                    "next_math": [
                        "for every ready edge e in E_ready, define adapter A_e",
                        "prove P_e(input,output) or return a failed receipt",
                    ],
                }
            )
        elif fid == "repair_coordinate_memory_index":
            order.update(
                {
                    "suggested_files": ["RAI/rai/coordinate_memory.py"],
                    "next_math": ["verify H(index_without_digest) and artifact digest equality"],
                }
            )
        orders.append(order)
    return orders


def _recommended_commands(state_root: Path) -> list[str]:
    """Return commands that re-enter the current state safely."""
    # Math: commands are replay maps over the same state root; they preserve
    # observability by re-running proofs before accepting recursive changes.
    root = str(Path(state_root).resolve())
    return [
        f"python -m rai.cli policy --state \"{root}\"",
        f"python -m rai.cli evolve --state \"{root}\" --samples 400 --seed 1",
        "python -m pytest RAI\\tests",
    ]


def build_agent_handoff(state_root: Path, *, agent_id: str = "frontier_agent") -> dict[str, Any]:
    """Build a digest-bound handoff packet from latest continuity."""
    # Math: h=psi(C_i) compresses continuity C_i to an actionable packet while
    # retaining the digest of C_i as the entry coordinate.
    root = Path(state_root).resolve()
    continuity = _read_json(continuity_state_path(root)) or {}
    axes = continuity.get("continuity_axes") if isinstance(continuity.get("continuity_axes"), Mapping) else {}
    proof = continuity.get("proof") if isinstance(continuity.get("proof"), Mapping) else {}
    orders = _frontier_work_orders(continuity)
    handoff: dict[str, Any] = {
        "schema": SCHEMA,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "agent_id": str(agent_id),
        "state_root": str(root),
        "entry_coordinate": {
            "continuity_digest": continuity.get("continuity_digest", ""),
            "continuity_score": continuity.get("continuity_score", 0.0),
            "latest_suite": continuity.get("latest_suite", {}),
            "proof_proven": bool(proof.get("proven", False)),
        },
        "substrate_model": {
            "byte_channel": "persistent byte substrate",
            "rai": "recursive policy/checkpoint/evolution loop",
            "virtual_layer": "confirmed grounds plus navigable transform spaces",
            "intelligent_emulation": "engine family for procedural state, synthetic data, and emulator coordinates",
            "virtual_substrate": "general c=(S,I,F,E,P) scaffold for task, protocol, hardware, and information dynamics",
            "world_model": "latent X_world with belief b_t, typed observations, action gates, receipts, and repair",
            "error_correction": "syndrome-driven repair: e=1-p, sigma=H_ecc*e mod 2, r*=argmax_r A(r|e)",
        },
        "known_exact_structure": {
            "byte_channel_substrate": axes.get("byte_channel_substrate", {}),
            "generated_gf2_curriculum": axes.get("generated_gf2_curriculum", {}),
            "chaotic_basis_refinement": axes.get("chaotic_basis_refinement", {}),
            "chaotic_arx_basis": axes.get("chaotic_arx_basis", {}),
            "chaotic_arx_coordinate": axes.get("chaotic_arx_coordinate", {}),
            "chaotic_arx_chunk_map": axes.get("chaotic_arx_chunk_map", {}),
            "emulation_offload_topology": axes.get("emulation_offload_topology", {}),
            "emulation_offload_runtime": axes.get("emulation_offload_runtime", {}),
            "external_observation_grounding": axes.get("external_observation_grounding", {}),
            "learning_impulse": axes.get("learning_impulse", {}),
            "virtual_substrate_scaffold": axes.get("virtual_substrate_scaffold", {}),
            "world_model_aperture": axes.get("world_model_aperture", {}),
            "formal_discovery": axes.get("formal_discovery", {}),
            "error_correction_accelerator": axes.get("error_correction_accelerator", {}),
        },
        "open_limitations": continuity.get("limitations", []),
        "work_orders": orders,
        "recommended_commands": _recommended_commands(root),
        "agent_protocol": [
            "read the continuity digest before changing code",
            "prefer new proof predicates over silent assumptions",
            "turn every resolved frontier into a checkpoint or coordinate-memory artifact",
            "keep unresolved chaotic structure explicit until the law is proven",
        ],
    }
    handoff["handoff_digest"] = digest_payload(_without_handoff_digest(handoff), size=32)
    return jsonable(handoff)


def render_agent_handoff_markdown(handoff: Mapping[str, Any]) -> str:
    """Render a handoff packet as concise Markdown."""
    # Math: rendering preserves the order of work_orders and source digests so
    # the text remains a faithful projection of h.
    entry = handoff.get("entry_coordinate") if isinstance(handoff.get("entry_coordinate"), Mapping) else {}
    known = handoff.get("known_exact_structure") if isinstance(handoff.get("known_exact_structure"), Mapping) else {}
    orders = handoff.get("work_orders") if isinstance(handoff.get("work_orders"), list) else []
    limitations = handoff.get("open_limitations") if isinstance(handoff.get("open_limitations"), list) else []
    commands = handoff.get("recommended_commands") if isinstance(handoff.get("recommended_commands"), list) else []

    lines = [
        "# RAI Agent Handoff",
        "",
        f"- Schema: `{handoff.get('schema', '')}`",
        f"- Handoff digest: `{handoff.get('handoff_digest', '')}`",
        f"- Continuity digest: `{entry.get('continuity_digest', '')}`",
        f"- Continuity score: `{entry.get('continuity_score', 0.0)}`",
        f"- Proof proven: `{entry.get('proof_proven', False)}`",
        "",
        "## Exact Structure",
    ]
    for key in (
        "byte_channel_substrate",
        "generated_gf2_curriculum",
        "chaotic_basis_refinement",
        "chaotic_arx_basis",
        "chaotic_arx_coordinate",
        "chaotic_arx_chunk_map",
        "emulation_offload_topology",
        "emulation_offload_runtime",
        "external_observation_grounding",
        "learning_impulse",
        "virtual_substrate_scaffold",
        "world_model_aperture",
        "formal_discovery",
        "error_correction_accelerator",
    ):
        value = known.get(key, {}) if isinstance(known.get(key), Mapping) else {}
        lines.append(f"- `{key}`: `{json.dumps(jsonable(value), sort_keys=True)}`")
    lines.extend(["", "## Work Orders"])
    if not orders:
        lines.append("- No current work orders found. Re-run the checkpoint suite to refresh continuity.")
    for order in orders:
        if not isinstance(order, Mapping):
            continue
        lines.append(f"- `{order.get('id', '')}` ({order.get('priority', 'medium')}): {order.get('math', '')}")
        suggested = order.get("suggested_files") if isinstance(order.get("suggested_files"), list) else []
        if suggested:
            lines.append(f"  - Files: {', '.join(str(item) for item in suggested)}")
        next_math = order.get("next_math") if isinstance(order.get("next_math"), list) else []
        if next_math:
            lines.append(f"  - Next math: {', '.join(str(item) for item in next_math)}")
    lines.extend(["", "## Limitations"])
    for item in limitations:
        lines.append(f"- {item}")
    lines.extend(["", "## Commands"])
    for command in commands:
        lines.append(f"- `{command}`")
    lines.append("")
    return "\n".join(lines)


def write_agent_handoff(state_root: Path, *, agent_id: str = "frontier_agent") -> dict[str, Any]:
    """Persist JSON and Markdown handoff packets, then index the JSON packet."""
    # Math: persisting h writes both h and render(h), then indexes h by
    # handoff_digest so future agents can verify the same entry coordinate.
    handoff = build_agent_handoff(state_root, agent_id=agent_id)
    json_path = handoff_json_path(state_root)
    md_path = handoff_markdown_path(state_root)
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(handoff, indent=2, sort_keys=True), encoding="utf-8")
    md_path.write_text(render_agent_handoff_markdown(handoff), encoding="utf-8")
    store_coordinate_artifact(
        state_root,
        handoff,
        family="agent_handoff",
        source="rai.agent_handoff.write_agent_handoff",
        verified=bool(handoff.get("entry_coordinate", {}).get("proof_proven")),
    )
    return handoff


__all__ = [
    "SCHEMA",
    "build_agent_handoff",
    "handoff_json_path",
    "handoff_markdown_path",
    "render_agent_handoff_markdown",
    "write_agent_handoff",
]
