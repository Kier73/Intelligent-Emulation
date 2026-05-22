"""CLI for RAI training and factory cycles."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from rai.factory_loop import run_factory_cycles
from rai.trainer import run_training


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="rai",
        description="RAI — Recursive Artificial Intelligence: VL-grounded byte evolution, checkpoints, proof-scale fabric.",
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    t = sub.add_parser("train", help="Generate synthetic shards, train context table, certify")
    t.add_argument("--out", type=Path, required=True)
    t.add_argument("--samples", type=int, default=3000, help="samples per op per shard (two shards)")
    t.add_argument("--seed", type=int, default=20260515)
    t.add_argument("--context-width", type=int, default=20)
    t.add_argument("--min-cert-rate", type=float, default=0.99)

    f = sub.add_parser("factory", help="Run gated multi-cycle training with optional registry growth")
    f.add_argument("--out", type=Path, required=True)
    f.add_argument("--cycles", type=int, default=2)
    f.add_argument("--base-samples", type=int, default=2200)

    ns = sub.add_parser("north-star", help="Fabric probe + RAI train + multi-lane SI-shaped dashboard")
    ns.add_argument("--out", type=Path, required=True)
    ns.add_argument("--samples", type=int, default=400)

    ev = sub.add_parser("evolve", help="Run full checkpoint suite + append evolution journal")
    ev.add_argument("--state", type=Path, required=True, help="Persistent state directory for RAI")
    ev.add_argument("--samples", type=int, default=400)
    ev.add_argument("--seed", type=int, default=1)
    ev.add_argument(
        "--fabric-proof",
        action="store_true",
        help="Run proof-profile VL GPU fabric at scale (may OOM; failures are receipted; optional smoke only with RAI_ALLOW_SMOKE_FALLBACK=1)",
    )
    ev.add_argument(
        "--honest-datacenter",
        action="store_true",
        help=argparse.SUPPRESS,
    )
    ev.add_argument(
        "--cp7-experimental",
        action="store_true",
        help="Enable CP7 internet-translation gate (local manifest + spans under state/cp7/)",
    )
    ev.add_argument(
        "--no-recursive-policy",
        action="store_true",
        help="Skip autonomous policy, external fetch planning, and post-recursion registry apply",
    )

    cmd_ch = sub.add_parser("channel", help="Structured channel plane: human | merge | fetch | proof")
    ch_sub = cmd_ch.add_subparsers(dest="chan", required=True)

    ch_h = ch_sub.add_parser("human", help="Free-text note → guidance channel_notes")
    ch_h.add_argument("--state", type=Path, required=True)
    ch_h.add_argument("--agent-id", type=str, default="agent")
    ch_h.add_argument("--text", type=str, required=True)

    ch_m = ch_sub.add_parser("merge", help="Merge JSON into guidance merge_into_plan")
    ch_m.add_argument("--state", type=Path, required=True)
    ch_m_g = ch_m.add_mutually_exclusive_group(required=True)
    ch_m_g.add_argument("--json", type=str, help="JSON object string for merge_into_plan fragment")
    ch_m_g.add_argument("--json-file", type=Path, help="Path to JSON file")

    ch_f = ch_sub.add_parser("fetch", help="Queue URL fetch for next cycle (requires RAI_ALLOW_EXTERNAL_FETCH=1)")
    ch_f.add_argument("--state", type=Path, required=True)
    ch_f.add_argument("--url", type=str, required=True)
    ch_f.add_argument("--max-bytes", type=int, default=65536)

    ch_p = ch_sub.add_parser("proof", help="Merge proof obligation hints into guidance")
    ch_p.add_argument("--state", type=Path, required=True)
    ch_p.add_argument("--min-cert-rate", type=float, default=None)
    ch_p.add_argument("--fabric", action="store_true", help="Request fabric proof when RAI_ALLOW_POLICY_FABRIC=1")
    ch_p.add_argument("--cp7", action="store_true", help="Request CP7 experimental when RAI_ALLOW_POLICY_CP7=1")
    ch_p.add_argument("--cp7-required", action="store_true", help="Set cp7_required in plan merge")

    chsend = sub.add_parser("channel-send", help="[Deprecated] use: rai channel human --text …")
    chsend.add_argument("--state", type=Path, required=True)
    chsend.add_argument("--agent-id", type=str, default="agent")
    chsend.add_argument("--kind", type=str, default="human_guidance")
    chsend.add_argument("--text", type=str, required=True, help="UTF-8 text payload")

    pol = sub.add_parser("policy", help="Compute next_cycle_plan.json from journal + last suite (no suite run)")
    pol.add_argument("--state", type=Path, required=True)

    dist = sub.add_parser("distill", help="Distill external_bytes receipt → 36-byte rows + certification")
    dist.add_argument("--state", type=Path, required=True)
    dist.add_argument(
        "--receipt",
        type=str,
        required=True,
        help="Receipt filename stem prefix (hex, matches external_bytes/<stem>.receipt.json)",
    )
    dist.add_argument(
        "--codec",
        type=str,
        required=True,
        help="identity_lanes_v1 | xor_rail_lanes_v1 | reverse_lane_lanes_v1 | add_u8_lane_lanes_v1 | ref_op_lanes_v1",
    )
    dist.add_argument("--op-id", type=str, default=None, help="Required for ref_op_lanes_v1")
    dist.add_argument("--min-cert-rate", type=float, default=0.99)

    args = p.parse_args(argv)
    if args.cmd == "train":
        summary = run_training(
            args.out.resolve(),
            samples_per_op=args.samples,
            seed=args.seed,
            context_width=args.context_width,
            min_cert_rate=args.min_cert_rate,
        )
        print(json.dumps({"cert_passed": summary["certification"]["aggregate_passed"], "out": str(args.out)}, indent=2))
        return 0 if summary["certification"]["aggregate_passed"] else 1
    if args.cmd == "factory":
        sums = run_factory_cycles(args.out.resolve(), cycles=args.cycles, base_samples=args.base_samples)
        ok = sums and all(s["certification"]["aggregate_passed"] for s in sums)
        print(json.dumps({"cycles": len(sums), "all_passed": ok}, indent=2))
        return 0 if ok else 1
    if args.cmd == "north-star":
        from rai.north_star import run_north_star

        report = run_north_star(args.out.resolve(), samples_per_op=args.samples)
        print(
            json.dumps(
                {
                    "si_shaped_index": report.get("si_shaped_index"),
                    "fabric_status": report.get("vl_gpu_fabric", {}).get("status"),
                    "report": report.get("report_path"),
                },
                indent=2,
            )
        )
        return 0 if report.get("rai_training", {}).get("certification", {}).get("aggregate_passed") else 1
    if args.cmd == "policy":
        from rai.channel_commands import process_channel_inbox
        from rai.recursive_policy import compute_next_cycle_plan

        root = args.state.resolve()
        process_channel_inbox(root)
        plan = compute_next_cycle_plan(root)
        print(
            json.dumps(
                {
                    "plan_path": str(root / "next_cycle_plan.json"),
                    "rationale": plan.get("rationale"),
                    "coordinate_memory": plan.get("coordinate_memory"),
                    "coordinate_curriculum": plan.get("coordinate_curriculum"),
                    "recursive_continuity": plan.get("recursive_continuity"),
                    "emulation_offload": plan.get("emulation_offload"),
                    "external_observation": plan.get("external_observation"),
                    "learning_impulse": plan.get("learning_impulse"),
                    "virtual_substrate_scaffold": plan.get("virtual_substrate_scaffold"),
                    "world_model_aperture": plan.get("world_model_aperture"),
                    "formal_discovery": plan.get("formal_discovery"),
                    "error_correction_accelerator": plan.get("error_correction_accelerator"),
                },
                indent=2,
            )
        )
        return 0
    if args.cmd == "channel":
        from rai.agent_geometry import append_channel_packet
        from rai.channel_commands import process_channel_inbox

        root = args.state.resolve()
        if args.chan == "human":
            append_channel_packet(root, agent_id=args.agent_id, kind="human_guidance", payload_text=args.text)
        elif args.chan == "merge":
            if args.json_file:
                frag = json.loads(Path(args.json_file).read_text(encoding="utf-8"))
            else:
                frag = json.loads(args.json)
            append_channel_packet(root, agent_id="cli", kind="merge_plan", payload_json=frag)
        elif args.chan == "fetch":
            append_channel_packet(
                root,
                agent_id="cli",
                kind="fetch_request",
                payload_json={"url": args.url, "max_bytes": args.max_bytes},
            )
        elif args.chan == "proof":
            body: dict[str, Any] = {}
            if args.min_cert_rate is not None:
                body["min_cert_rate"] = float(args.min_cert_rate)
            if args.fabric:
                body["fabric_proof"] = True
            if args.cp7:
                body["cp7_experimental"] = True
            if args.cp7_required:
                body["cp7_required"] = True
            if not body:
                print("Nothing to set; use --min-cert-rate and/or --fabric / --cp7 flags", file=sys.stderr)
                return 2
            append_channel_packet(root, agent_id="cli", kind="proof_obligation", payload_json=body)
        else:
            return 2
        r = process_channel_inbox(root)
        print(json.dumps({"processed": r}, indent=2))
        return 0
    if args.cmd == "distill":
        from rai.distill_external import distill_external_receipt

        r = distill_external_receipt(
            args.state.resolve(),
            receipt_prefix=args.receipt,
            codec=args.codec,
            op_id=args.op_id,
            min_cert_rate=args.min_cert_rate,
        )
        print(json.dumps(r, indent=2, default=str))
        if r.get("status") != "ok":
            return 1
        return 0 if r.get("aggregate_passed") else 1
    if args.cmd == "channel-send":
        from rai.agent_geometry import append_channel_packet

        append_channel_packet(
            args.state.resolve(),
            agent_id=args.agent_id,
            kind=args.kind,
            payload_text=args.text,
        )
        print(json.dumps({"inbox": str(args.state.resolve() / "channel_plane" / "inbox.jsonl")}, indent=2))
        return 0
    if args.cmd == "evolve":
        import os

        from rai.recursive_loop import run_evolution_cycle

        honest = (
            bool(args.fabric_proof)
            or bool(args.honest_datacenter)
            or str(os.environ.get("RAI_FABRIC_PROOF", "")).strip() == "1"
            or str(os.environ.get("RAI_RUN_HONEST_DATACENTER", "")).strip() == "1"
        )
        cp7 = True if args.cp7_experimental else None
        suite = run_evolution_cycle(
            args.state.resolve(),
            samples_per_op=args.samples,
            seed=args.seed,
            honest_datacenter=honest,
            cp7_experimental=cp7,
            apply_recursive_policy=not args.no_recursive_policy,
        )
        print(
            json.dumps(
                {
                    "status": suite.get("status"),
                    "suite_digest": suite.get("suite_digest"),
                    "navigation_confidence": suite.get("cp5_navigation_confidence"),
                    "coordinate_memory": {
                        "status": suite.get("cp6_byte_channel_coordinate_memory", {}).get("status"),
                        "coordinate_digest": suite.get("cp6_byte_channel_coordinate_memory", {}).get("coordinate_digest"),
                    },
                    "coordinate_curriculum": {
                        "passed": suite.get("cp6b_vl_coordinate_curriculum", {}).get("passed"),
                        "curriculum_digest": suite.get("cp6b_vl_coordinate_curriculum", {}).get("curriculum_digest"),
                    },
                    "chaotic_boundary_curriculum": {
                        "passed": suite.get("cp6c_chaotic_cpu_boundary_curriculum", {}).get("passed"),
                        "curriculum_digest": suite.get("cp6c_chaotic_cpu_boundary_curriculum", {}).get("curriculum_digest"),
                    },
                    "chaotic_basis_search": {
                        "passed": suite.get("cp6d_chaotic_cpu_basis_search", {}).get("passed"),
                        "cross_lane_law_count": suite.get("cp6d_chaotic_cpu_basis_search", {}).get("cross_lane_law_count"),
                        "unresolved_fallback_lane_count": suite.get("cp6d_chaotic_cpu_basis_search", {}).get(
                            "unresolved_fallback_lane_count"
                        ),
                    },
                    "chaotic_arx_basis": {
                        "passed": suite.get("cp6e_chaotic_cpu_arx_basis", {}).get("passed"),
                        "arx_basis_digest": suite.get("cp6e_chaotic_cpu_arx_basis", {}).get("arx_basis_digest"),
                        "recovered_unresolved_lane_count": suite.get(
                            "cp6e_chaotic_cpu_arx_basis", {}
                        ).get("verification", {}).get("recovered_unresolved_lane_count"),
                    },
                    "chaotic_arx_coordinate": {
                        "passed": suite.get("cp6f_chaotic_cpu_arx_coordinate", {}).get("passed"),
                        "arx_coordinate_digest": suite.get("cp6f_chaotic_cpu_arx_coordinate", {}).get(
                            "arx_coordinate_digest"
                        ),
                        "ground_cycle": suite.get("cp6f_chaotic_cpu_arx_coordinate", {}).get("ground_cycle"),
                    },
                    "chaotic_arx_chunk_map": {
                        "passed": suite.get("cp6g_chaotic_cpu_arx_chunk_map", {}).get("passed"),
                        "chunk_map_digest": suite.get("cp6g_chaotic_cpu_arx_chunk_map", {}).get("chunk_map_digest"),
                        "chunk_size": suite.get("cp6g_chaotic_cpu_arx_chunk_map", {}).get("chunk_size"),
                        "max_local_step_count": suite.get("cp6g_chaotic_cpu_arx_chunk_map", {}).get(
                            "max_local_step_count"
                        ),
                    },
                    "emulation_offload": {
                        "passed": suite.get("cp6h_emulation_offload_topology", {}).get("passed"),
                        "offload_digest": suite.get("cp6h_emulation_offload_topology", {}).get("offload_digest"),
                        "backend_count": suite.get("cp6h_emulation_offload_topology", {}).get("backend_count"),
                        "ready_edge_count": suite.get("cp6h_emulation_offload_topology", {}).get("ready_edge_count"),
                    },
                    "emulation_offload_runtime": {
                        "passed": suite.get("cp6i_emulation_offload_runtime", {}).get("passed"),
                        "runtime_digest": suite.get("cp6i_emulation_offload_runtime", {}).get("runtime_digest"),
                        "implemented_edge_count": suite.get("cp6i_emulation_offload_runtime", {}).get(
                            "implemented_edge_count"
                        ),
                        "verified_receipt_count": suite.get("cp6i_emulation_offload_runtime", {}).get(
                            "verified_receipt_count"
                        ),
                        "backend_execution_count": suite.get("cp6i_emulation_offload_runtime", {}).get(
                            "backend_execution_count"
                        ),
                        "verified_backend_execution_count": suite.get("cp6i_emulation_offload_runtime", {}).get(
                            "verified_backend_execution_count"
                        ),
                        "process_isolated_backend_execution_count": suite.get(
                            "cp6i_emulation_offload_runtime", {}
                        ).get("process_isolated_backend_execution_count"),
                        "verified_process_isolated_backend_execution_count": suite.get(
                            "cp6i_emulation_offload_runtime", {}
                        ).get("verified_process_isolated_backend_execution_count"),
                    },
                    "external_observation_grounding": {
                        "passed": suite.get("cp6j_external_observation_grounding", {}).get("passed"),
                        "grounded": suite.get("cp6j_external_observation_grounding", {}).get("grounded"),
                        "observation_count": suite.get("cp6j_external_observation_grounding", {}).get(
                            "observation_count"
                        ),
                        "verified_observation_count": suite.get("cp6j_external_observation_grounding", {}).get(
                            "verified_observation_count"
                        ),
                    },
                    "learning_impulse": {
                        "passed": suite.get("cp6k_impulse_engine", {}).get("passed"),
                        "selected_impulse_id": suite.get("cp6k_impulse_engine", {}).get("selected_impulse_id"),
                        "candidate_count": suite.get("cp6k_impulse_engine", {}).get("proof", {}).get(
                            "candidate_count"
                        ),
                    },
                    "virtual_substrate_scaffold": {
                        "passed": suite.get("cp6l_virtual_substrate_scaffold", {}).get("passed"),
                        "scaffold_digest": suite.get("cp6l_virtual_substrate_scaffold", {}).get("scaffold_digest"),
                        "candidate_count": suite.get("cp6l_virtual_substrate_scaffold", {}).get("proof", {}).get(
                            "candidate_count"
                        ),
                        "future_scaffold_count": suite.get("cp6l_virtual_substrate_scaffold", {}).get(
                            "proof", {}
                        ).get("future_scaffold_count"),
                    },
                    "world_model_aperture": {
                        "passed": suite.get("cp6m_world_model_aperture", {}).get("passed"),
                        "world_model_digest": suite.get("cp6m_world_model_aperture", {}).get("world_model_digest"),
                        "world_contact_status": suite.get("cp6m_world_model_aperture", {}).get(
                            "belief_state", {}
                        ).get("world_contact_status"),
                        "proof_debt": suite.get("cp6m_world_model_aperture", {}).get("proof", {}).get("proof_debt"),
                        "modality_count": suite.get("cp6m_world_model_aperture", {}).get("proof", {}).get(
                            "modality_count"
                        ),
                    },
                    "formal_discovery": {
                        "passed": suite.get("cp6n_formal_discovery", {}).get("passed"),
                        "status": suite.get("cp6n_formal_discovery", {}).get("status"),
                        "formal_discovery_digest": suite.get("cp6n_formal_discovery", {}).get(
                            "formal_discovery_digest"
                        ),
                        "receipt_count": suite.get("cp6n_formal_discovery", {}).get("receipt_count"),
                        "required_claims_proven": suite.get("cp6n_formal_discovery", {}).get("proof", {}).get(
                            "required_claims_proven"
                        ),
                        "candidate_claim_count": suite.get("cp6n_formal_discovery", {}).get("proof", {}).get(
                            "candidate_claim_count"
                        ),
                    },
                    "error_correction_accelerator": {
                        "passed": suite.get("cp6o_error_correction_accelerator", {}).get("passed"),
                        "status": suite.get("cp6o_error_correction_accelerator", {}).get("status"),
                        "error_correction_digest": suite.get("cp6o_error_correction_accelerator", {}).get(
                            "error_correction_digest"
                        ),
                        "active_syndrome_count": suite.get("cp6o_error_correction_accelerator", {}).get(
                            "active_syndrome_count"
                        ),
                        "selected_repair_route_id": suite.get("cp6o_error_correction_accelerator", {}).get(
                            "selected_repair_route_id"
                        ),
                    },
                    "recursive_continuity": suite.get("recursive_continuity"),
                    "agent_handoff": suite.get("agent_handoff"),
                    "datacenter": suite.get("cp4_datacenter_honest", {}).get("status"),
                    "cp7": suite.get("cp7_internet_translation", {}).get("status"),
                },
                indent=2,
            )
        )
        return 0 if suite.get("status") == "passed" else 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
