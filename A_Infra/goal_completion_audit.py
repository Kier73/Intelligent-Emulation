from __future__ import annotations

"""Executable completion audit for the Virtual Layer agent-market goal.

The audit reads the current proof, public-readiness, funding, and distribution
artifacts and maps every explicit goal requirement to evidence. It intentionally
does not mark the goal complete while live settlement, durable hosting, or
Bazaar indexing is missing.
"""

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence


SCHEMA = "intelligent_emulation.goal_completion_audit.v1"

REQUIRED_EVENT_GROUPS: dict[str, tuple[str, ...]] = {
    "math_utilities": ("emulation.vector_add_i64", "emulation.matmul_i64", "emulation.geometric_fast_forward"),
    "fpga_chip_fabric": ("chip.anf_compile", "fpga.benchmark"),
    "cpu_byte_host": ("wasm.invoke",),
    "gpu_fabric": ("gpu.process_create", "gpu.process_run", "fabric.gpu_field"),
    "byte_model_fabrics": ("bytemodel.fabric_specialize", "byte.system_lab", "mathbyte500b.architecture", "mathbyte10t.architecture"),
    "bit_predict_systems": (
        "general.multiwidth",
        "general.geometric_gpu",
        "8bit.vl_emulator",
        "16bit.vl_emulator",
        "32bit.vl_emulator",
        "64bit.vl_emulator",
    ),
    "agent_and_funding_services": ("self.offload_execute", "agent.usecase_lab", "funding.operations_plan", "x402.local_paid_loop"),
}


def jsonable(value: Any) -> Any:
    # Math: every audit state is projected into a finite JSON vector so equal
    # evidence states have equal digests across machines.
    if isinstance(value, Mapping):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(item) for item in value]
    if isinstance(value, set):
        return [jsonable(item) for item in sorted(value, key=repr)]
    if isinstance(value, Path):
        return str(value)
    return value


def canonical_json(value: Any) -> str:
    # Math: canonical JSON J(x) is the stable byte basis for the audit digest.
    return json.dumps(jsonable(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=repr)


def digest_payload(value: Any, *, size: int = 32) -> str:
    # Math: BLAKE2b(J(x)) compresses the checklist into one reproducible proof
    # coordinate without exposing the full artifact contents.
    return hashlib.blake2b(canonical_json(value).encode("utf-8"), digest_size=size).hexdigest()


def utc_now() -> str:
    # Math: timestamp labels this audit run; the content digest carries identity.
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def project_root_from_workspace(workspace: str | Path) -> Path:
    # Math: A_Infra is a subsystem coordinate; the project root is the parent
    # coordinate containing .benchmarks, coinbase, and distribution.
    root = Path(workspace).resolve()
    return root.parent if root.name == "A_Infra" else root


def read_json(path: Path) -> dict[str, Any] | None:
    # Math: an evidence artifact is a partial coordinate; unreadable files map
    # to None so the audit can report absence instead of failing open.
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    return dict(data) if isinstance(data, Mapping) else None


def artifact(project_root: Path, relative_path: str) -> dict[str, Any]:
    # Math: each artifact signal is the pair (existence, parsed JSON) plus a
    # content digest when parsing succeeds.
    path = project_root / relative_path
    data = read_json(path)
    signal: dict[str, Any] = {
        "relative_path": relative_path,
        "path": str(path),
        "present": path.exists(),
        "parsed": data is not None,
    }
    if data is not None:
        signal["digest"] = digest_payload(data, size=24)
        signal["data"] = data
    return signal


def events_by_name(proof_summary: Mapping[str, Any] | None) -> dict[str, dict[str, Any]]:
    # Math: the proof campaign is a finite relation event_id -> proof row; the
    # event set is the coverage basis for compute capability claims.
    events = {}
    if not isinstance(proof_summary, Mapping):
        return events
    raw = proof_summary.get("events", [])
    if not isinstance(raw, list):
        return events
    for item in raw:
        if isinstance(item, Mapping):
            event = str(item.get("event") or "")
            if event:
                events[event] = dict(item)
    return events


def unique(items: Sequence[str]) -> list[str]:
    # Math: blocker union keeps first occurrence order while reducing repeated
    # labels to a set-like checklist coordinate.
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        text = str(item)
        if text and text not in seen:
            seen.add(text)
            result.append(text)
    return result


def criterion(
    *,
    requirement: str,
    evidence: str,
    covered: bool,
    blockers: Sequence[str] = (),
    required_for_completion: bool = True,
    artifact_path: str = "",
    details: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    # Math: one checklist row is a Boolean predicate over evidence plus the
    # missing coordinates that make the predicate false.
    row_blockers = unique(blockers)
    if covered:
        status = "covered"
    elif required_for_completion:
        status = "blocked"
    else:
        status = "informational"
    return {
        "requirement": requirement,
        "evidence": evidence,
        "artifact": artifact_path,
        "required_for_completion": required_for_completion,
        "status": status,
        "blockers": row_blockers,
        "details": dict(details or {}),
    }


def _bool(value: Any) -> bool:
    # Math: truth projection treats only explicit truthy JSON scalars as proof.
    return bool(value)


def _is_durable_public_url(url: str) -> bool:
    # Math: a durable host predicate excludes local and ephemeral proof
    # coordinates; quick tunnels prove reachability but not reliable hosting.
    text = str(url or "").strip().lower()
    if not text.startswith("https://"):
        return False
    ephemeral = ("trycloudflare.com", "localhost", "127.0.0.1", ".local", ".test")
    return not any(marker in text for marker in ephemeral)


def _missing_events(events: Mapping[str, Mapping[str, Any]], names: Sequence[str]) -> list[str]:
    # Math: missing event set = required capability basis minus proven event set.
    return [name for name in names if name not in events or not bool(events[name].get("passed", False))]


def _digests_match(product: Mapping[str, Any], actuals: Mapping[str, str]) -> tuple[bool, list[str], dict[str, Any]]:
    # Math: distribution consistency is equality between advertised digest
    # coordinates and actual artifact digest coordinates.
    evidence = product.get("evidence", {}) if isinstance(product.get("evidence"), Mapping) else {}
    mapping = {
        "latest_evidence_digest": "proof",
        "latest_live_check_digest": "public",
        "latest_market_posting_check_digest": "posting",
        "latest_funding_operations_digest": "funding",
        "latest_agent_funding_packet_digest": "packet",
        "latest_public_endpoint_model_digest": "endpoint_model",
    }
    mismatches = []
    details: dict[str, Any] = {}
    for product_key, actual_key in mapping.items():
        advertised = str(evidence.get(product_key) or "")
        actual = str(actuals.get(actual_key) or "")
        details[product_key] = {"advertised": advertised, "actual": actual, "matches": bool(advertised and advertised == actual)}
        if not advertised or advertised != actual:
            mismatches.append(product_key)
    return not mismatches, [f"digest_mismatch:{item}" for item in mismatches], details


def build_completion_audit(workspace: str | Path, *, output_root: str | Path | None = None) -> dict[str, Any]:
    # Math: the audit is a deterministic decision function from current proof
    # artifacts to a completion Boolean and blocker set.
    root = project_root_from_workspace(workspace)
    artifacts = {
        "proof": artifact(root, ".benchmarks/agent_market_proof_campaign/latest_summary.json"),
        "public": artifact(root, ".benchmarks/agent_market_live_check/latest_public_tunnel_check.json"),
        "posting": artifact(root, ".benchmarks/agent_market_live_check/latest_market_posting_check.json"),
        "funding": artifact(root, ".benchmarks/funding_operations/latest_summary.json"),
        "settlement": artifact(root, ".benchmarks/agent_market_settlement/latest_settlement_evidence.json"),
        "durable_operator": artifact(root, ".benchmarks/x402_durable_endpoint_operator/latest_summary.json"),
        "product_manifest": artifact(root, "A_Infra/distribution/agent_product_manifest.json"),
        "deployment_packet": artifact(root, "A_Infra/distribution/agent_market_deployment_packet.json"),
        "funding_packet": artifact(root, "A_Infra/distribution/agent_funding_operations_packet.json"),
        "public_endpoint_model": artifact(root, "A_Infra/distribution/virtual_layer_public_endpoint_model.json"),
        "settlement_request": artifact(root, "A_Infra/distribution/x402_buyer_settlement_request.json"),
    }
    proof = artifacts["proof"].get("data") if artifacts["proof"].get("parsed") else {}
    public = artifacts["public"].get("data") if artifacts["public"].get("parsed") else {}
    posting = artifacts["posting"].get("data") if artifacts["posting"].get("parsed") else {}
    funding = artifacts["funding"].get("data") if artifacts["funding"].get("parsed") else {}
    settlement = artifacts["settlement"].get("data") if artifacts["settlement"].get("parsed") else {}
    durable_operator = artifacts["durable_operator"].get("data") if artifacts["durable_operator"].get("parsed") else {}
    product = artifacts["product_manifest"].get("data") if artifacts["product_manifest"].get("parsed") else {}
    packet = artifacts["funding_packet"].get("data") if artifacts["funding_packet"].get("parsed") else {}
    endpoint_model = artifacts["public_endpoint_model"].get("data") if artifacts["public_endpoint_model"].get("parsed") else {}
    settlement_request = artifacts["settlement_request"].get("data") if artifacts["settlement_request"].get("parsed") else {}
    events = events_by_name(proof if isinstance(proof, Mapping) else {})

    public_remote = public.get("remote", {}) if isinstance(public.get("remote"), Mapping) else {}
    paid_probe = public_remote.get("paid_route_probe", {}) if isinstance(public_remote.get("paid_route_probe"), Mapping) else {}
    funding_bazaar = funding.get("bazaar", {}) if isinstance(funding.get("bazaar"), Mapping) else {}
    funding_mining = funding.get("mining", {}) if isinstance(funding.get("mining"), Mapping) else {}
    receive = funding.get("receive_address", {}) if isinstance(funding.get("receive_address"), Mapping) else {}

    checklist: list[dict[str, Any]] = []
    proof_ok = bool(proof) and proof.get("status") == "passed" and int(proof.get("failed_count") or 0) == 0
    checklist.append(
        criterion(
            requirement="agent-facing proof campaign passes with zero failed capability events",
            evidence="agent_market_proof_campaign latest summary",
            covered=proof_ok,
            blockers=[] if proof_ok else ["missing_or_failed_agent_market_proof"],
            artifact_path=artifacts["proof"]["relative_path"],
            details={"run_id": proof.get("run_id"), "passed_count": proof.get("passed_count"), "failed_count": proof.get("failed_count")},
        )
    )

    for group, required_events in REQUIRED_EVENT_GROUPS.items():
        missing = _missing_events(events, required_events)
        checklist.append(
            criterion(
                requirement=f"prove {group.replace('_', ' ')} utility through callable events",
                evidence=", ".join(required_events),
                covered=not missing,
                blockers=[f"missing_event:{event}" for event in missing],
                artifact_path=artifacts["proof"]["relative_path"],
                details={"required_events": list(required_events), "present_event_count": len(events)},
            )
        )

    public_ready = bool(public.get("ready_for_live_market"))
    bazaar_metadata = bool(public_remote.get("manifest_bazaar_metadata_present")) and bool(paid_probe.get("requirement_bazaar_extension_present"))
    public_route_ok = (
        public_ready
        and bool(public_remote.get("dev_pay_disabled"))
        and int(paid_probe.get("status") or 0) == 402
        and bool(paid_probe.get("requirement_pay_to_matches"))
        and bool(paid_probe.get("requirement_network_matches"))
        and bool(paid_probe.get("requirement_asset_matches"))
        and bool(paid_probe.get("requirement_resource_public"))
        and bool(paid_probe.get("amount_positive"))
        and bazaar_metadata
    )
    checklist.append(
        criterion(
            requirement="prepare public x402 paid route with dev-pay disabled and Bazaar-ready metadata",
            evidence="agent_market_live_check public readiness artifact",
            covered=public_route_ok,
            blockers=list(public.get("blockers", [])) + ([] if bazaar_metadata else ["missing_bazaar_metadata"]),
            artifact_path=artifacts["public"]["relative_path"],
            details={"public_base_url": public_remote.get("base_url"), "check_digest": public.get("check_digest")},
        )
    )

    durable_url = _is_durable_public_url(str(public_remote.get("base_url") or ""))
    checklist.append(
        criterion(
            requirement="host service at a durable public HTTPS origin for reliable agent-market use",
            evidence="latest public readiness base URL",
            covered=durable_url,
            blockers=[] if durable_url else ["durable_public_https_host_not_selected"],
            artifact_path=artifacts["public"]["relative_path"],
            details={"latest_public_base_url": public_remote.get("base_url")},
        )
    )

    operator_state = durable_operator.get("state", {}) if isinstance(durable_operator.get("state"), Mapping) else {}
    operator_status = str(durable_operator.get("status") or operator_state.get("status") or "")
    operator_public_model = durable_operator.get("public_endpoint_model", {}) if isinstance(durable_operator.get("public_endpoint_model"), Mapping) else {}
    operator_model_digest = str(durable_operator.get("model_digest") or operator_public_model.get("model_digest") or "")
    operator_ok = bool(artifacts["durable_operator"].get("parsed")) and bool(operator_status) and bool(operator_model_digest)
    checklist.append(
        criterion(
            requirement="run durable endpoint operator and persist endpoint supervision state",
            evidence="x402_durable_endpoint_operator latest summary",
            covered=operator_ok,
            blockers=[] if operator_ok else ["missing_durable_endpoint_operator_summary"],
            artifact_path=artifacts["durable_operator"]["relative_path"],
            details={"operator_status": operator_status, "model_digest": operator_model_digest},
        )
    )

    model_encoding = endpoint_model.get("mathbyte_encoding", {}) if isinstance(endpoint_model.get("mathbyte_encoding"), Mapping) else {}
    byte_profile = model_encoding.get("byte_profile", {}) if isinstance(model_encoding.get("byte_profile"), Mapping) else {}
    endpoint_model_ok = (
        str(endpoint_model.get("schema") or "") == "intelligent_emulation.virtual_layer_public_endpoint_model.v1"
        and int(byte_profile.get("byte_length") or 0) > 0
        and bool(endpoint_model.get("model_digest"))
    )
    checklist.append(
        criterion(
            requirement="publish public MathByte endpoint model for agent inspection",
            evidence="A_Infra/distribution/virtual_layer_public_endpoint_model.json",
            covered=endpoint_model_ok,
            blockers=[] if endpoint_model_ok else ["missing_public_endpoint_mathbyte_model"],
            artifact_path=artifacts["public_endpoint_model"]["relative_path"],
            details={
                "model_digest": endpoint_model.get("model_digest"),
                "status": endpoint_model.get("status"),
                "byte_length": byte_profile.get("byte_length"),
            },
        )
    )

    settlement_request_payment = settlement_request.get("payment", {}) if isinstance(settlement_request.get("payment"), Mapping) else {}
    settlement_request_ok = (
        str(settlement_request.get("schema") or "") == "intelligent_emulation.x402_buyer_settlement_request.v1"
        and int(settlement_request_payment.get("requirement_status") or 0) == 402
        and bool(settlement_request.get("request_digest"))
        and bool(settlement_request_payment.get("requirement_digest"))
    )
    checklist.append(
        criterion(
            requirement="publish buyer-facing x402 settlement request packet",
            evidence="A_Infra/distribution/x402_buyer_settlement_request.json",
            covered=settlement_request_ok,
            blockers=[] if settlement_request_ok else ["missing_x402_buyer_settlement_request"],
            artifact_path=artifacts["settlement_request"]["relative_path"],
            details={
                "request_digest": settlement_request.get("request_digest"),
                "status": settlement_request.get("status"),
                "requirement_digest": settlement_request_payment.get("requirement_digest"),
            },
        )
    )

    receive_only = bool(receive.get("present")) and not bool(receive.get("spend_or_trade_attempted")) and not bool(funding.get("spend_trade_or_key_export_attempted"))
    checklist.append(
        criterion(
            requirement="maintain receive-only Coinbase/x402 posture with no spend, trade, or key export",
            evidence="funding operations receive-address and safety flags",
            covered=receive_only,
            blockers=[] if receive_only else ["receive_address_missing_or_safety_flag_failed"],
            artifact_path=artifacts["funding"]["relative_path"],
            details={"asset": receive.get("asset"), "network": receive.get("network"), "address_digest": receive.get("address_digest")},
        )
    )

    settlement_ok = bool(posting.get("ready_for_live_market")) and bool(settlement.get("valid_live_settlement"))
    checklist.append(
        criterion(
            requirement="prove one real funded live x402 settlement before market posting",
            evidence="strict market-posting check plus redacted settlement evidence",
            covered=settlement_ok,
            blockers=list(posting.get("blockers", [])) or ["missing_valid_live_settlement_evidence"],
            artifact_path=artifacts["posting"]["relative_path"],
            details={"settlement_artifact_present": artifacts["settlement"].get("present"), "posting_check_digest": posting.get("check_digest")},
        )
    )

    bazaar_indexed = int(funding_bazaar.get("indexed_count") or 0) > 0
    checklist.append(
        criterion(
            requirement="verify at least one paid resource is indexed by Coinbase Bazaar",
            evidence="funding operations Bazaar merchant lookup",
            covered=bazaar_indexed,
            blockers=[] if bazaar_indexed else ["bazaar_merchant_not_indexed_until_successful_settlement"],
            artifact_path=artifacts["funding"]["relative_path"],
            details={"bazaar_status": funding_bazaar.get("status"), "indexed_count": funding_bazaar.get("indexed_count")},
        )
    )

    mining_safe = funding_mining.get("status") == "benchmark_only_not_activated" and not bool(funding_mining.get("activated")) and not bool(funding_mining.get("spend_or_trade_attempted"))
    checklist.append(
        criterion(
            requirement="keep crypto mining as non-spending benchmark until own-hardware economics are supplied",
            evidence="funding.operations_plan mining feasibility section",
            covered=mining_safe,
            blockers=[] if mining_safe else ["mining_safety_policy_failed"],
            artifact_path=artifacts["funding"]["relative_path"],
            details={"hash_rate_hps": (funding_mining.get("pow_benchmark") or {}).get("hash_rate_hps"), "requires_manual_inputs": funding_mining.get("requires_manual_inputs")},
        )
    )

    mining_ready = mining_safe and not funding_mining.get("requires_manual_inputs")
    checklist.append(
        criterion(
            requirement="prove profitable/legitimate mining activation path if mining is pursued",
            evidence="target coin, pool, wallet, power cost, own-hardware confirmation, and positive expected value",
            covered=mining_ready,
            blockers=list(funding_mining.get("requires_manual_inputs", [])) or ["mining_profitability_not_proven"],
            required_for_completion=False,
            artifact_path=artifacts["funding"]["relative_path"],
            details={"decision": funding_mining.get("decision")},
        )
    )

    product_evidence = product.get("evidence", {}) if isinstance(product.get("evidence"), Mapping) else {}
    regression_reported = str(product_evidence.get("latest_regression_tests") or "")
    regression_ok = "202 passed" in regression_reported or "passed" in regression_reported
    checklist.append(
        criterion(
            requirement="record latest regression coverage for the hardened service surface",
            evidence="agent product manifest regression field",
            covered=regression_ok,
            blockers=[] if regression_ok else ["latest_regression_result_not_recorded"],
            artifact_path=artifacts["product_manifest"]["relative_path"],
            details={"latest_regression_tests": regression_reported},
        )
    )

    actual_digests = {
        "proof": str(proof.get("evidence_digest") or ""),
        "public": str(public.get("check_digest") or ""),
        "posting": str(posting.get("check_digest") or ""),
        "funding": str(funding.get("evidence_digest") or ""),
        "packet": str(packet.get("packet_digest") or ""),
        "endpoint_model": str(endpoint_model.get("model_digest") or ""),
        "settlement_request": str(settlement_request.get("request_digest") or ""),
    }
    digests_ok, digest_blockers, digest_details = _digests_match(product if isinstance(product, Mapping) else {}, actual_digests)
    checklist.append(
        criterion(
            requirement="keep distribution manifests aligned with current proof and funding artifacts",
            evidence="agent_product_manifest digest fields equal current artifact digests",
            covered=digests_ok,
            blockers=digest_blockers,
            artifact_path=artifacts["product_manifest"]["relative_path"],
            details=digest_details,
        )
    )

    required_rows = [row for row in checklist if row["required_for_completion"]]
    blockers = unique(blocker for row in required_rows for blocker in row["blockers"] if row["status"] != "covered")
    complete = all(row["status"] == "covered" for row in required_rows)
    output_root_path = Path(output_root).resolve() if output_root else root / ".benchmarks" / "goal_completion_audit"
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "_" + digest_payload({"root": str(root), "t": utc_now()}, size=4)
    summary: dict[str, Any] = {
        "schema": SCHEMA,
        "created_at": utc_now(),
        "run_id": run_id,
        "workspace": str(root),
        "objective": "Use and harden the Virtual Layer as an agent-facing compute provider with proven emulation utility and legitimate receive-only funding paths.",
        "status": "complete" if complete else "blocked",
        "goal_complete": complete,
        "checklist": checklist,
        "blockers": blockers,
        "artifact_presence": {name: {key: value for key, value in signal.items() if key != "data"} for name, signal in artifacts.items()},
        "next_required_actions": [
            "choose a durable public HTTPS deployment origin",
            "perform one funded receive-only x402 settlement against that origin",
            "run agent_market_settlement_capture.py and agent_market_settlement_evidence.py",
            "re-run strict agent_market_live_check.py with --require-settlement-evidence",
            "wait for and verify Coinbase Bazaar indexing for at least one paid resource",
        ]
        if not complete
        else [],
        "output_root": str(output_root_path),
    }
    summary["audit_digest"] = digest_payload({key: value for key, value in summary.items() if key != "audit_digest"})
    return summary


def render_markdown(summary: Mapping[str, Any]) -> str:
    # Math: markdown is a lossy projection of the JSON audit; the JSON summary
    # remains the exact machine-readable source.
    lines = [
        "# Goal Completion Audit",
        "",
        f"Status: `{summary.get('status')}`",
        f"Goal complete: `{str(summary.get('goal_complete')).lower()}`",
        f"Audit digest: `{summary.get('audit_digest')}`",
        "",
        "## Objective",
        "",
        str(summary.get("objective") or ""),
        "",
        "## Prompt-To-Artifact Checklist",
        "",
        "| Requirement | Status | Evidence | Blockers |",
        "| --- | --- | --- | --- |",
    ]
    for row in summary.get("checklist", []):
        if not isinstance(row, Mapping):
            continue
        blockers = ", ".join(str(item) for item in row.get("blockers", [])) or "none"
        lines.append(f"| {row.get('requirement')} | `{row.get('status')}` | {row.get('artifact') or row.get('evidence')} | {blockers} |")
    lines.extend(["", "## Remaining Blockers", ""])
    blockers = summary.get("blockers", [])
    if blockers:
        lines.extend(f"- `{item}`" for item in blockers)
    else:
        lines.append("- none")
    lines.extend(["", "## Next Required Actions", ""])
    actions = summary.get("next_required_actions", [])
    if actions:
        lines.extend(f"- {item}" for item in actions)
    else:
        lines.append("- none")
    return "\n".join(lines) + "\n"


def write_audit(summary: Mapping[str, Any], *, output_root: str | Path | None = None) -> dict[str, str]:
    # Math: the same audit vector is written to a run coordinate and a latest
    # coordinate, preserving history while keeping a stable pointer for agents.
    root = Path(str(output_root or summary.get("output_root") or ".")).resolve()
    run_id = str(summary.get("run_id") or "audit")
    run_dir = root / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    latest_json = root / "latest_summary.json"
    run_json = run_dir / "summary.json"
    markdown = root / "GOAL_COMPLETION_AUDIT.latest.md"
    payload = json.dumps(jsonable(summary), indent=2, sort_keys=True) + "\n"
    run_json.write_text(payload, encoding="utf-8")
    latest_json.write_text(payload, encoding="utf-8")
    markdown.write_text(render_markdown(summary), encoding="utf-8")
    return {"summary_path": str(run_json), "latest_path": str(latest_json), "markdown_path": str(markdown)}


def main(argv: Sequence[str] | None = None) -> int:
    # Math: CLI exit code is the Boolean complement of completion: 0 when every
    # required predicate is covered, 1 while required blockers remain.
    parser = argparse.ArgumentParser(description="Audit Virtual Layer goal completion against current artifacts")
    parser.add_argument("--workspace", default=".", help="Project root or A_Infra path")
    parser.add_argument("--output-root", default="", help="Audit output directory")
    args = parser.parse_args(argv)
    summary = build_completion_audit(args.workspace, output_root=args.output_root or None)
    paths = write_audit(summary, output_root=args.output_root or summary.get("output_root"))
    summary = dict(summary)
    summary.update(paths)
    write_audit(summary, output_root=args.output_root or summary.get("output_root"))
    print(json.dumps(jsonable(summary), indent=2, sort_keys=True))
    return 0 if summary.get("goal_complete") else 1


if __name__ == "__main__":
    raise SystemExit(main())
