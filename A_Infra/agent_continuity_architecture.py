from __future__ import annotations

"""Public-safe architecture graph for continuous Intelligent Emulation agents.

The graph does not claim that the system is already autonomous or economically
closed. It publishes the smallest machine-readable architecture in which RAI,
the Living Atlas, ByteModel/runtime surfaces, procedural model generation,
Cell-0, and x402 can act as one digest-bound loop.
"""

import argparse
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from system_capability_atlas import digest_payload, file_digest, jsonable, project_root_from_workspace, utc_now, write_json


SCHEMA = "intelligent_emulation.agent_continuity_architecture.v1"
DEFAULT_OUTPUT = Path("A_Infra") / "distribution" / "cell_surface" / "public" / "system" / "agent_continuity_architecture.json"


def _relpath(path: Path, root: Path) -> str:
    # Math: pi_rel maps an absolute file coordinate into the public quotient
    # workspace/root; coordinates outside root map to the empty element.
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return ""


def _source(root: Path, source_ref: str, *, role: str = "") -> dict[str, Any]:
    # Math: a source descriptor is s=(ref, present, H(bytes)); H is omitted only
    # when the coordinate is absent, making missing evidence explicit.
    path = root / source_ref
    present = path.exists() and path.is_file()
    return {
        "source_ref": source_ref.replace("\\", "/"),
        "role": role,
        "present": present,
        "file_digest": file_digest(path, size=16) if present else "",
        "byte_length": path.stat().st_size if present else 0,
    }


def _node(
    *,
    node_id: str,
    layer: str,
    role: str,
    governing_math: str,
    proof_gate: str,
    source_refs: Sequence[Mapping[str, Any]],
    claim_class: str = "architecture_coordinate",
) -> dict[str, Any]:
    # Math: each node is a typed coordinate in the agent product space; its
    # node_digest binds role, law, proof gate, and source coordinates.
    payload = {
        "node_id": node_id,
        "layer": layer,
        "role": role,
        "governing_math": governing_math,
        "proof_gate": proof_gate,
        "claim_class": claim_class,
        "source_refs": list(jsonable(source_refs)),
    }
    return {**payload, "node_digest": digest_payload(payload, size=16)}


def _edge(
    source: str,
    target: str,
    *,
    relation: str,
    governing_math: str,
    proof_gate: str,
    claim_class: str = "planned_or_supported_transform",
) -> dict[str, Any]:
    # Math: graph edges are proof-bearing transform candidates X --F,P--> Y;
    # composition is allowed only when schemas and proof gates match.
    payload = {
        "from": source,
        "to": target,
        "relation": relation,
        "governing_math": governing_math,
        "proof_gate": proof_gate,
        "claim_class": claim_class,
    }
    return {**payload, "edge_digest": digest_payload(payload, size=16)}


def _source_summary(nodes: Sequence[Mapping[str, Any]]) -> dict[str, int]:
    # Math: source mass is the finite count measure over present/missing source
    # coordinates across all node supports.
    present = 0
    missing = 0
    for node in nodes:
        for source in node.get("source_refs", ()):
            if isinstance(source, Mapping) and source.get("present"):
                present += 1
            else:
                missing += 1
    return {"present_source_count": present, "missing_source_count": missing}


def build_agent_continuity_architecture(workspace: str | Path) -> dict[str, Any]:
    # Math: A = pi_public(Sources, VL_D, Economics) emits a finite architecture
    # graph whose digest is stable for one generated observation time.
    root = project_root_from_workspace(workspace)
    generated_at = utc_now()

    sources = {
        "vl_d": [_source(root, "VL_Continuity/VL_D.md", role="daemon law, tower depth, and BLM_D specification")],
        "rai_continuity": [
            _source(root, "RAI/rai/continuity_daemon.py", role="digest-bound recursive continuity coordinate"),
            _source(root, "RAI/rai/agent_handoff.py", role="continuity-to-work-order projection"),
            _source(root, "RAI/README.md", role="RAI package role map"),
        ],
        "rai_synthetic": [
            _source(root, "RAI/rai/synthetic_factory.py", role="deterministic synthetic byte-row factory"),
            _source(root, "RAI/rai/verifier.py", role="held-out certification gate"),
        ],
        "living_atlas": [
            _source(root, "General Bit Predict/living_atlas.py", role="S3 geodesic index of confirmed laws"),
            _source(root, "General Bit Predict/atlas_compiler.py", role="universal emulator execution bridge"),
        ],
        "byte_runtime": [
            _source(root, "A_Infra/byte_task_runtime.py", role="byte-canvas runtime and frontier assessment"),
            _source(root, "A_Infra/bit_predict_expansion.py", role="byte trace recurrence/cycle executor"),
        ],
        "procedural": [
            _source(root, "A_Infra/procedural_blueprint.py", role="procedural architecture receipt generator"),
            _source(root, "Procedural Architecture Generation/models/procedural_blt.py", role="byte latent transformer scaffold"),
            _source(root, "Procedural Architecture Generation/models/codon_io.py", role="codonic byte IO scaffold"),
            _source(root, "Procedural Architecture Generation/utils/hardware_math.py", role="systolic, bit-serial, and Chern proxies"),
        ],
        "cell0": [
            _source(root, "A_Infra/cell_surface.py", role="public-safe Cell-0 descriptor generator"),
            _source(root, "A_Infra/cell0_exact_route_pulse.py", role="fresh exact route pulse receipts"),
            _source(root, "x402/x402_gateway.py", role="HTTP 402 value membrane"),
        ],
        "economics": [
            _source(root, "Autonomous Agent Economics and Stigmergy.md", role="observe-transform-prove-expose-exchange-memory loop"),
            _source(root, "A_Infra/organism_loop.py", role="dry autonomous organism cycle"),
            _source(root, "A_Infra/funding_operations.py", role="funding operation packet generator"),
            _source(root, "A_Infra/autonomous_revenue_router.py", role="revenue route selector"),
        ],
    }

    nodes = [
        _node(
            node_id="vl.daemon_law_space",
            layer="law_memory",
            role="Represent any byte-encoded state transition as an orbit, daemon, or tower-depth coordinate.",
            governing_math="D=(lambda,mu,A,B), sig(a)=(c1,c2), K^(l+1)=Sigma(K^l), tau=min l where K^l is constant",
            proof_gate="four-term resurrection or explicit fallback to matrix exponentiation over byte rings",
            source_refs=sources["vl_d"],
        ),
        _node(
            node_id="rai.recursive_continuity",
            layer="self_improvement",
            role="Preserve engineering continuity as a digest-bound state and convert frontier gaps into work orders.",
            governing_math="continuity_digest = H(continuity_state without continuity_digest)",
            proof_gate="coordinate index verifies and frontier items are triggered by unsatisfied proof predicates",
            source_refs=sources["rai_continuity"],
        ),
        _node(
            node_id="rai.synthetic_byte_rows",
            layer="synthetic_data",
            role="Generate deterministic byte rows from registered reference operations and certify held-out equality.",
            governing_math="row = op_u16 || sample_u16 || input_16 || Ref_op(input)_16",
            proof_gate="every generated row must pass operation invariants before entering a shard",
            source_refs=sources["rai_synthetic"],
        ),
        _node(
            node_id="gbp.living_atlas",
            layer="law_memory",
            role="Index confirmed structural laws by S3 geodesic coordinates for cross-architecture reuse.",
            governing_math="d(q1,q2)=acos(abs(q1 dot q2)); match iff d < epsilon",
            proof_gate="confirmed grounds require source trace evidence and near-duplicate updates instead of duplicated claims",
            source_refs=sources["living_atlas"],
        ),
        _node(
            node_id="byte.runtime_frontier",
            layer="byte_model",
            role="Turn arbitrary finite tasks into byte canvases and route recurrence/cycle cases to executable proofs.",
            governing_math="finite carrier x -> canonical bytes b(x); runtime_digest=H(byte_profile, frontier, subproofs)",
            proof_gate="receipt proof requires digest_match and byte_representable; speedup only when frontier is executable",
            source_refs=sources["byte_runtime"],
        ),
        _node(
            node_id="procedural.agent_model_factory",
            layer="agent_production",
            role="Generate procedural ByteModel/agent architecture blueprints from MathByte and local source references.",
            governing_math="G(objective,constraints,corpus)->architecture vector; blueprint_digest=H(G)",
            proof_gate="blueprint references are content-addressed; no trained-weight claim is made by a receipt-only blueprint",
            source_refs=sources["procedural"],
        ),
        _node(
            node_id="cell0.public_membrane",
            layer="publication",
            role="Expose proofs, artifacts, route pulses, and architecture descriptors as public-safe static JSON.",
            governing_math="S_public = pi_public(local_evidence); descriptor_digest=H(S_public)",
            proof_gate="no private paths/secrets; every public claim carries claim_class and digest evidence",
            source_refs=sources["cell0"],
        ),
        _node(
            node_id="economics.stigmergic_selection",
            layer="funding",
            role="Select blocked intents, publish proof-bearing artifacts, and mutate future target choice from external signals.",
            governing_math="a*=argmax_a E(value|a)+proof_gain+reuse_gain-risk-compute_cost-proof_debt",
            proof_gate="Level 5 metabolism only after external value receipt changes future policy",
            source_refs=sources["economics"],
            claim_class="not_yet_economic_closure",
        ),
    ]

    edges = [
        _edge(
            "economics.stigmergic_selection",
            "byte.runtime_frontier",
            relation="observe_blocked_intent_as_byte_task",
            governing_math="O(public surface)->intent x; encode x as canonical byte carrier b(x)",
            proof_gate="reject private/account-gated/unsafe targets before byte encoding",
        ),
        _edge(
            "byte.runtime_frontier",
            "vl.daemon_law_space",
            relation="classify_compressible_law",
            governing_math="Sigma(b)(t)->(c1(t),c2(t)); tau estimates compressibility",
            proof_gate="claim speedup only when held-out byte projection equals exact projection",
        ),
        _edge(
            "vl.daemon_law_space",
            "gbp.living_atlas",
            relation="store_or_query_confirmed_law",
            governing_math="orbit key -> Hopf-like S3 quaternion -> nearest geodesic law",
            proof_gate="query result is advisory until the target task produces its own receipt",
        ),
        _edge(
            "gbp.living_atlas",
            "procedural.agent_model_factory",
            relation="supply_law_memory_to_model_factory",
            governing_math="confirmed law coordinates become architecture priors, not unverified labels",
            proof_gate="procedural blueprint must cite digest-bound source references",
        ),
        _edge(
            "rai.synthetic_byte_rows",
            "procedural.agent_model_factory",
            relation="feed_certified_synthetic_curriculum",
            governing_math="certified rows define supervised byte-coordinate constraints for generated agents",
            proof_gate="training rows require reference operation and invariant checks",
        ),
        _edge(
            "procedural.agent_model_factory",
            "rai.recursive_continuity",
            relation="return_agent_blueprint_as_frontier_state",
            governing_math="new agent proposal becomes C_(t+1) input through proof residuals and work orders",
            proof_gate="failed or heuristic proposals remain frontier debt, not success claims",
        ),
        _edge(
            "rai.recursive_continuity",
            "cell0.public_membrane",
            relation="publish_next_verified_coordinate",
            governing_math="pi_public(C_t, receipts)->descriptor rows with claim_class",
            proof_gate="only digest-bound, public-safe rows enter Cell-0",
            claim_class="implemented_projection",
        ),
        _edge(
            "cell0.public_membrane",
            "economics.stigmergic_selection",
            relation="expose_artifact_for_external_selection",
            governing_math="external_signal updates selection distribution over artifact classes",
            proof_gate="payments, reuse, forks, or calls must be observed before policy mutation is claimed",
        ),
    ]

    source_summary = _source_summary(nodes)
    loop = {
        "state": "S_t=(proofs, artifacts, atlas, continuity, synthetic_rows, route_pulses, value_signals)",
        "transition": "S_(t+1)=mutate(remember(exchange(expose(prove(synthesize(navigate(encode(observe(S_t)))))))))",
        "invariant": "Every promoted state delta has a digest-bound proof or an explicit blocker/non-claim.",
        "agent_production_rule": "agent_candidate = procedural_blueprint(frontier, law_memory, certified_rows); accept only after receipt proof.",
    }
    payload = {
        "schema": SCHEMA,
        "generated_at": generated_at,
        "public_safe": True,
        "architecture_kind": "continuous_agent_and_agent_production_graph",
        "loop": loop,
        "nodes": nodes,
        "edges": edges,
        "source_summary": source_summary,
        "node_count": len(nodes),
        "edge_count": len(edges),
        "success_ladder": {
            "current_floor": "Level 0/1 public proof-bearing descriptors and route pulses",
            "next_gate": "external non-owner call/reuse/payment evidence",
            "metabolic_closure_predicate": "exists e: e.kind=external_value_received and policy_after(e) != policy_before(e)",
        },
        "limitations": [
            "This descriptor is an architecture bridge, not proof that external economic closure has occurred.",
            "Procedural blueprints are receipt-first architecture coordinates, not trained dense checkpoints.",
            "Living Atlas matches are priors until target-route receipts prove equality on the new task.",
        ],
    }
    return {**payload, "architecture_digest": digest_payload(payload, size=32)}


def write_agent_continuity_architecture(
    workspace: str | Path,
    *,
    output_path: str | Path | None = None,
) -> dict[str, Any]:
    # Math: write materializes A so Cell-0 can bind the architecture graph by
    # digest and static public path.
    project_root = project_root_from_workspace(workspace)
    target = Path(output_path) if output_path else project_root / DEFAULT_OUTPUT
    architecture = build_agent_continuity_architecture(project_root)
    write_json(target, architecture)
    return architecture


def main(argv: Sequence[str] | None = None) -> int:
    # Math: CLI is the transition from argv coordinates to one written
    # architecture descriptor and a digest observation.
    parser = argparse.ArgumentParser(description="Generate the Cell-0 agent continuity architecture descriptor.")
    parser.add_argument("--workspace", default=".", help="Project root or A_Infra directory.")
    parser.add_argument("--output", default="", help="Optional output JSON path.")
    args = parser.parse_args(argv)
    architecture = write_agent_continuity_architecture(args.workspace, output_path=args.output or None)
    print(json.dumps({"architecture_digest": architecture["architecture_digest"], "node_count": architecture["node_count"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
