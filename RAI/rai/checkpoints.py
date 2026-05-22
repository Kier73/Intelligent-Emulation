"""Key checkpoints for Recursive Artificial Intelligence (RAI) evolution."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

from rai.chaotic_arx_basis import write_chaotic_cpu_arx_basis, write_chaotic_cpu_arx_coordinate
from rai.chaotic_arx_chunk_map import write_chaotic_cpu_arx_chunk_map
from rai.byte_channel_bridge import run_byte_channel_lfsr_coordinate_probe
from rai.chaotic_basis_search import write_chaotic_cpu_basis_search
from rai.chaotic_boundary_curriculum import write_chaotic_cpu_boundary_curriculum
from rai.context_table import ContextTable
from rai.cp7_translation import cp7_should_block_suite, run_cp7_internet_translation_gate
from rai.datacenter_honest import run_honest_datacenter_fabric_probe
from rai.emulation_offload import write_emulation_offload_topology
from rai.emulation_offload_runtime import write_emulation_offload_runtime
from rai.error_correction_accelerator import write_error_correction_accelerator
from rai.external_grounding import write_external_observation_index
from rai.formal_discovery import run_formal_discovery_gate
from rai.impulse_engine import write_impulse_engine_state
from rai.navigation_confidence import navigation_confidence
from rai.post_ground_bridge import try_post_ground_navigation
from rai.registry_state import load_registry_for_evolution
from rai.scarce_registry import verify_registry_laws
from rai.synthetic_factory import load_shard_rows, write_shard
from rai.trainer import run_training, split_train_val
from rai.vl_curriculum import write_gf2_coordinate_curriculum
from rai.virtual_substrate_scaffold import write_virtual_substrate_scaffold
from rai.world_model_aperture import write_world_model_aperture


def run_checkpoint_suite(
    state_root: Path,
    *,
    samples_per_op: int = 500,
    seed: int = 20260515,
    honest_datacenter: bool = False,
    cp7_experimental: bool | None = None,
    ops_filter: tuple[str, ...] | None = None,
    oof_second_shard: bool = False,
    min_cert_rate: float = 0.99,
    curriculum_samples: int = 64,
    curriculum_max_delta: int = 8,
    curriculum_include_antipodal: bool = True,
    chaotic_boundary_rounds: int = 10,
    arx_chunk_size: int = 2,
) -> dict[str, Any]:
    """
    Execute ordered checkpoints (registry → synthetic → train → VL ground operations → optional VL GPU fabric proof → navigation confidence → optional CP7).

    Aligns with VL compressed theory: **grounds** open navigable space; the bottleneck
    is **navigation confidence** (measured, not asserted).
    """
    state_root = Path(state_root).resolve()
    state_root.mkdir(parents=True, exist_ok=True)
    reg = load_registry_for_evolution(state_root)
    out: dict[str, Any] = {"schema": "rai.checkpoint_suite.v1", "state_root": str(state_root)}

    out["cp0_registry_laws"] = verify_registry_laws(reg)
    if not out["cp0_registry_laws"]["passed"]:
        out["status"] = "blocked_at_cp0"
        return out

    shard_dir = state_root / "synthetic_shards"
    shard_dir.mkdir(parents=True, exist_ok=True)
    p0 = shard_dir / "shard_0.bin"
    p1 = shard_dir / "shard_1.bin"
    fam1 = "oof_b" if oof_second_shard else "default"
    m0 = write_shard(
        p0, reg, seed=seed, samples_per_op=samples_per_op, shard_id=0, ops_filter=ops_filter, synthetic_family="default"
    )
    m1 = write_shard(
        p1, reg, seed=seed, samples_per_op=samples_per_op, shard_id=1, ops_filter=ops_filter, synthetic_family=fam1
    )
    rows = load_shard_rows(p0) + load_shard_rows(p1)
    n_ops = len(ops_filter) if ops_filter else len(reg.op_ids())
    out["cp1_synthetic_shards"] = {
        "passed": len(rows) == samples_per_op * n_ops * 2,
        "manifests": [m0, m1],
        "row_count": len(rows),
        "oof_second_shard": oof_second_shard,
    }
    if not out["cp1_synthetic_shards"]["passed"]:
        out["status"] = "blocked_at_cp1"
        return out

    train_dir = state_root / "rai_train"
    train_summary = run_training(
        train_dir,
        registry=reg,
        samples_per_op=samples_per_op,
        seed=seed,
        min_cert_rate=min_cert_rate,
        ops_filter=ops_filter,
        shard0_family="default",
        shard1_family=fam1,
    )
    out["cp2_train_certify"] = {
        "passed": bool(train_summary["certification"]["aggregate_passed"]),
        "summary_path": str(train_dir / "summary.json"),
        "certification": train_summary["certification"],
    }
    if not out["cp2_train_certify"]["passed"]:
        out["status"] = "blocked_at_cp2"
        return out

    out["cp3_post_ground_navigation"] = try_post_ground_navigation(state_root=state_root)
    # Post-ground is advisory for suite pass: failure does not block RAI byte loop.
    out["cp3_advisory_only"] = True

    fabric_proof = honest_datacenter or str(os.environ.get("RAI_FABRIC_PROOF", "")).strip() == "1" or str(
        os.environ.get("RAI_RUN_HONEST_DATACENTER", "")
    ).strip() == "1"
    if fabric_proof:
        out["cp4_datacenter_honest"] = run_honest_datacenter_fabric_probe(state_root=state_root)
    else:
        out["cp4_datacenter_honest"] = {
            "schema": "rai.datacenter_honest.v1",
            "status": "skipped",
            "reason": "pass --fabric-proof, set RAI_FABRIC_PROOF=1, or legacy RAI_RUN_HONEST_DATACENTER=1",
        }

    _, val_rows = split_train_val(rows)
    table = ContextTable(context_width=20)
    table.train(rows)
    rates = [float(r["exact_match_rate"]) for r in train_summary["certification"].get("per_op", []) if r.get("total")]
    out["cp5_navigation_confidence"] = navigation_confidence(
        cert_aggregate_passed=bool(train_summary["certification"]["aggregate_passed"]),
        per_op_rates=rates,
        table=table,
        val_rows=val_rows,
    )

    # Math: CP6 persists the Byte Channel coordinate s_g=A^g*s_0 as reusable
    # procedural memory, then proves A^(t-g)s_g=A^t*s_0 against physical steps.
    out["cp6_byte_channel_coordinate_memory"] = run_byte_channel_lfsr_coordinate_probe(state_root=state_root)
    if not out["cp6_byte_channel_coordinate_memory"]["passed"]:
        out["status"] = "blocked_at_cp6"
        (state_root / "latest_checkpoint_suite.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
        return out

    # Math: CP6b turns the proven coordinate law into generated rows
    # (s_t,delta)->s_(t+delta), plus the antipodal conjugate CTC^-1.
    out["cp6b_vl_coordinate_curriculum"] = write_gf2_coordinate_curriculum(
        state_root,
        coordinate_path=Path(out["cp6_byte_channel_coordinate_memory"]["coordinate_path"]),
        samples=int(curriculum_samples),
        max_delta=int(curriculum_max_delta),
        include_antipodal=bool(curriculum_include_antipodal),
    )
    if not out["cp6b_vl_coordinate_curriculum"]["passed"]:
        out["status"] = "blocked_at_cp6b"
        (state_root / "latest_checkpoint_suite.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
        return out

    # Math: CP6c stores observed fallback transitions as boundary curriculum:
    # x_t -> x_(t+1) is certifiable, but forward law proof remains false.
    out["cp6c_chaotic_cpu_boundary_curriculum"] = write_chaotic_cpu_boundary_curriculum(
        state_root,
        rounds=int(chaotic_boundary_rounds),
    )
    if not out["cp6c_chaotic_cpu_boundary_curriculum"]["passed"]:
        out["status"] = "blocked_at_cp6c"
        (state_root / "latest_checkpoint_suite.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
        return out

    # Math: CP6d lifts fallback evidence into a richer basis by searching
    # exact cross-lane equalities x_target(t+1)=x_source(t).
    out["cp6d_chaotic_cpu_basis_search"] = write_chaotic_cpu_basis_search(
        state_root,
        rounds=int(chaotic_boundary_rounds),
    )
    if not out["cp6d_chaotic_cpu_basis_search"]["passed"]:
        out["status"] = "blocked_at_cp6d"
        (state_root / "latest_checkpoint_suite.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
        return out

    # Math: CP6e resolves the remaining SHA-style A/E fallback lanes by
    # lifting the basis to ARX plus explicit carry traces.
    out["cp6e_chaotic_cpu_arx_basis"] = write_chaotic_cpu_arx_basis(
        state_root,
        rounds=int(chaotic_boundary_rounds),
    )
    if not out["cp6e_chaotic_cpu_arx_basis"]["passed"]:
        out["status"] = "blocked_at_cp6e"
        (state_root / "latest_checkpoint_suite.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
        return out

    # Math: CP6f promotes F_ARX,t into a navigable timestamp coordinate
    # (g,s_g,{K_t,W_t}) with forward and inverse round maps.
    out["cp6f_chaotic_cpu_arx_coordinate"] = write_chaotic_cpu_arx_coordinate(
        state_root,
        rounds=int(chaotic_boundary_rounds),
        ground_cycle=min(4, int(chaotic_boundary_rounds)),
        source_arx_basis_digest=str(out["cp6e_chaotic_cpu_arx_basis"].get("arx_basis_digest", "")),
    )
    if not out["cp6f_chaotic_cpu_arx_coordinate"]["passed"]:
        out["status"] = "blocked_at_cp6f"
        (state_root / "latest_checkpoint_suite.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
        return out

    # Math: CP6g partitions the ARX schedule into verified local grounds and
    # composed forward/inverse blocks, reducing nearest-anchor replay distance.
    out["cp6g_chaotic_cpu_arx_chunk_map"] = write_chaotic_cpu_arx_chunk_map(
        state_root,
        rounds=int(chaotic_boundary_rounds),
        ground_cycle=min(4, int(chaotic_boundary_rounds)),
        chunk_size=int(arx_chunk_size),
        source_arx_basis_digest=str(out["cp6e_chaotic_cpu_arx_basis"].get("arx_basis_digest", "")),
    )
    if not out["cp6g_chaotic_cpu_arx_chunk_map"]["passed"]:
        out["status"] = "blocked_at_cp6g"
        (state_root / "latest_checkpoint_suite.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
        return out

    # Math: CP6h records a bipartite offload topology E subset Tasks x
    # Backends, but gates execution on returned receipt equality.
    out["cp6h_emulation_offload_topology"] = write_emulation_offload_topology(
        state_root,
        suite=out,
    )
    out["cp6h_advisory_only"] = True

    # Math: CP6i executes the ready topology edges through local receipt
    # adapters R={(input, process, backend, output, proof)} and accepts only
    # verified process-isolated backend receipts.
    out["cp6i_emulation_offload_runtime"] = write_emulation_offload_runtime(
        state_root,
        topology=out["cp6h_emulation_offload_topology"],
    )
    out["cp6i_advisory_only"] = True

    # Math: CP6j turns admitted external bytes into a world-contact coordinate
    # O={o_i}; empty O is consistent but not grounded, and contradictions are
    # explicit failed observations.
    out["cp6j_external_observation_grounding"] = write_external_observation_index(state_root)
    out["cp6j_advisory_only"] = True

    # Math: CP6k selects lawful next learnings by maximizing
    # J=prediction_error+compression+reachability+continuity+grounding-risk
    # over the current verified coordinate evidence.
    out["cp6k_impulse_engine"] = write_impulse_engine_state(state_root, suite=out)
    out["cp6k_advisory_only"] = True

    # Math: CP6l names the atlas V={c_i} of byte-encoded substrate charts
    # c=(S,I,F,E,P), including loose BitMine/x402 future links without claiming
    # they are operational adapters.
    out["cp6l_virtual_substrate_scaffold"] = write_virtual_substrate_scaffold(state_root)
    out["cp6l_advisory_only"] = True

    # Math: CP6m treats external-world state X as latent and records the
    # POMDP-style belief scaffold b_(t+1)(x')=eta O(o|x') sum_x T(x'|x,a)b_t(x)
    # plus modality/action gates before any external action autonomy expands.
    out["cp6m_world_model_aperture"] = write_world_model_aperture(state_root, suite=out)
    out["cp6m_advisory_only"] = True

    # Math: CP6n turns verified coordinate laws into executable discovery
    # receipts R, accepting theorem classes only when their verifier predicate
    # and receipt digest replay.
    out["cp6n_formal_discovery"] = run_formal_discovery_gate(state_root, suite=out)
    out["cp6n_advisory_only"] = True

    out["cp7_internet_translation"] = run_cp7_internet_translation_gate(
        state_root,
        registry=reg,
        context_table=table,
        experimental=cp7_experimental,
    )

    # Math: CP6o converts open proof predicates into an error vector
    # e=1-p, syndrome sigma=H_ecc*e mod 2, and selected repair route
    # r*=argmax_r A(r|e).  Active failures accelerate repair but remain
    # explicit evidence.
    out["cp6o_error_correction_accelerator"] = write_error_correction_accelerator(state_root, suite=out)
    out["cp6o_advisory_only"] = True

    pending_status = "blocked_at_cp7" if cp7_should_block_suite(out["cp7_internet_translation"]) else "passed"

    blob = json.dumps(out, sort_keys=True, separators=(",", ":")).encode("utf-8")
    out["suite_digest"] = hashlib.blake2b(blob, digest_size=24).hexdigest()
    out["status"] = pending_status
    (state_root / "latest_checkpoint_suite.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    return out
