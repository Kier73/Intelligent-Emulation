from __future__ import annotations

"""Receive-only funding operations planner for the Virtual Layer.

The planner turns current proof artifacts, x402 receive configuration, Bazaar
discovery state, and a local proof-of-work microbenchmark into an agent-readable
operations packet. It never spends, trades, exports keys, or creates external
accounts; any such step is logged as a manual action.
"""

import argparse
import hashlib
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

from agent_market_proof_campaign import digest_payload as proof_digest_payload
from agent_market_proof_campaign import discover_receive_address, validate_pay_to_address


SCHEMA = "intelligent_emulation.funding_operations.v1"
BAZAAR_MERCHANT_URL = "https://api.cdp.coinbase.com/platform/v2/x402/discovery/merchant"


def jsonable(value: Any) -> Any:
    # Math: every runtime object is projected into a finite JSON coordinate so
    # equal funding states hash to equal digests.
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
    # Math: canonical JSON J(x) is the stable byte basis for packet digests.
    return json.dumps(jsonable(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=repr)


def digest_payload(value: Any, *, size: int = 16) -> str:
    # Math: BLAKE2b(J(x)) compresses funding state to one reproducible address.
    return hashlib.blake2b(canonical_json(value).encode("utf-8"), digest_size=size).hexdigest()


def utc_now() -> str:
    # Math: wall time labels the operation; content identity comes from digests.
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def run_id(profile: str) -> str:
    # Math: run id = timestamp plus entropy digest; artifact equality is still
    # determined by evidence digests, not this filesystem coordinate.
    return f"{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}_{digest_payload({'profile': profile, 't': time.time_ns()}, size=4)}"


def project_root_from_workspace(workspace: str | Path) -> Path:
    # Math: A_Infra is a subsystem coordinate; its parent is the project root
    # containing .benchmarks, coinbase, and distribution artifacts.
    root = Path(workspace).resolve()
    return root.parent if root.name == "A_Infra" else root


def _read_json(path: Path) -> dict[str, Any] | None:
    # Math: optional evidence files are partial coordinates; absence maps to
    # None so one missing proof cannot collapse the whole plan.
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    return dict(data) if isinstance(data, Mapping) else None


def _write_json(path: Path, payload: Mapping[str, Any]) -> None:
    # Math: artifact write persists exactly the finite vector whose digest is
    # carried in the summary.
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(jsonable(payload), indent=2, sort_keys=True) + "\n", encoding="utf-8")


def latest_json_signal(project_root: Path, relative: str) -> dict[str, Any]:
    # Math: a latest-json signal is present iff the coordinate exists and parses;
    # its digest binds the file content without needing to inline the full file.
    path = project_root / relative
    data = _read_json(path)
    if data is None:
        return {"present": False, "path": str(path), "relative_path": relative}
    return {
        "present": True,
        "path": str(path),
        "relative_path": relative,
        "status": str(data.get("status") or ""),
        "ready_for_live_market": bool(data.get("ready_for_live_market", False)),
        "valid_live_settlement": bool(data.get("valid_live_settlement", False)),
        "passed_count": int(data.get("passed_count") or data.get("event_count") or 0),
        "failed_count": int(data.get("failed_count") or 0),
        "blockers": list(data.get("blockers", [])) if isinstance(data.get("blockers"), list) else [],
        "evidence_digest": str(data.get("evidence_digest") or data.get("check_digest") or ""),
        "file_digest": proof_digest_payload(data, size=24),
    }


def collect_market_evidence(project_root: str | Path) -> dict[str, Any]:
    # Math: market evidence is a fixed coordinate basis; each basis vector is
    # either a parsed proof signal or an absent marker.
    root = Path(project_root).resolve()
    return {
        "agent_market_proof": latest_json_signal(root, ".benchmarks/agent_market_proof_campaign/latest_summary.json"),
        "public_tunnel_check": latest_json_signal(root, ".benchmarks/agent_market_live_check/latest_public_tunnel_check.json"),
        "market_posting_check": latest_json_signal(root, ".benchmarks/agent_market_live_check/latest_market_posting_check.json"),
        "receive_address_check": latest_json_signal(root, ".benchmarks/agent_market_live_check/latest_receive_address_check.json"),
        "settlement_evidence": latest_json_signal(root, ".benchmarks/agent_market_settlement/latest_settlement_evidence.json"),
    }


def leading_zero_bits(data: bytes) -> int:
    # Math: proof-of-work quality q is the count of zero prefix bits in H(nonce);
    # each full zero byte contributes 8 and the first nonzero byte contributes
    # the position of its highest one bit.
    total = 0
    for byte in data:
        if byte == 0:
            total += 8
            continue
        return total + (8 - byte.bit_length())
    return total


def run_pow_microbenchmark(iterations: int = 4096, *, seed: str = "virtual-layer-funding") -> dict[str, Any]:
    # Math: hash rate h = iterations / elapsed_seconds. This is only a local
    # own-hardware measurement, not a mining activation or revenue claim.
    count = max(1, int(iterations))
    best_zero_bits = -1
    best_digest = b""
    state = hashlib.sha256(seed.encode("utf-8")).digest()
    started = time.perf_counter()
    for nonce in range(count):
        # Math: H(state || nonce) gives a deterministic PoW-like transition
        # chain whose best prefix score estimates scalar hash-search capacity.
        candidate = hashlib.sha256(state + nonce.to_bytes(8, "big", signed=False)).digest()
        score = leading_zero_bits(candidate)
        if score > best_zero_bits:
            best_zero_bits = score
            best_digest = candidate
        state = candidate
    elapsed = max(time.perf_counter() - started, 1e-9)
    return {
        "benchmark_only": True,
        "algorithm": "sha256_prefix_search_microbenchmark",
        "iterations": count,
        "elapsed_seconds": round(elapsed, 9),
        "hash_rate_hps": round(count / elapsed, 3),
        "best_leading_zero_bits": best_zero_bits,
        "best_digest": best_digest.hex(),
        "final_state_digest": state.hex(),
    }


def mining_feasibility(pow_benchmark: Mapping[str, Any], *, watts: float | None = None, electricity_usd_per_kwh: float | None = None) -> dict[str, Any]:
    # Math: daily energy cost C = (watts * 24 / 1000) * usd_per_kwh. Revenue is
    # unknown without a specific coin, pool, network difficulty, and market price.
    daily_energy_cost = None
    if watts is not None and electricity_usd_per_kwh is not None:
        daily_energy_cost = round((float(watts) * 24.0 / 1000.0) * float(electricity_usd_per_kwh), 6)
    return {
        "status": "benchmark_only_not_activated",
        "activated": False,
        "spend_or_trade_attempted": False,
        "requires_manual_inputs": [
            "own-hardware-only policy confirmation",
            "target coin or proof-of-work network",
            "pool or solo-mining endpoint",
            "electricity cost and power draw",
            "wallet/receive address for the selected network",
        ],
        "pow_benchmark": dict(pow_benchmark),
        "daily_energy_cost_usd": daily_energy_cost,
        "profit_formula": "profit_per_day = coin_reward_usd_per_day - ((watts * 24 / 1000) * electricity_usd_per_kwh)",
        "decision": "do_not_mine_until_expected_revenue_exceeds_energy_and_hardware_costs",
        "reason": "local benchmark proves search capacity but does not prove positive mining economics",
    }


def fetch_bazaar_merchant_resources(pay_to: str, *, timeout: float = 10.0) -> dict[str, Any]:
    # Math: Bazaar merchant lookup is a read-only public projection
    # payTo -> indexed payable resources. It requires no key and no payment.
    address = str(pay_to or "").strip()
    if not address:
        return {"checked": False, "reason": "missing_pay_to"}
    url = BAZAAR_MERCHANT_URL + "?" + urllib.parse.urlencode({"payTo": address})
    try:
        request = urllib.request.Request(url, headers={"Accept": "application/json"}, method="GET")
        with urllib.request.urlopen(request, timeout=timeout) as response:
            text = response.read().decode("utf-8")
            body = json.loads(text) if text else {}
            status = int(response.status)
    except urllib.error.HTTPError as exc:
        text = exc.read().decode("utf-8", errors="replace")
        return {
            "checked": True,
            "status": int(exc.code),
            "indexed_count": 0,
            "error_digest": digest_payload(text, size=16),
            "reason": "bazaar_merchant_http_error",
        }
    except Exception as exc:
        return {"checked": True, "status": 0, "indexed_count": 0, "reason": f"{type(exc).__name__}: {exc}"}
    resources_raw = body.get("resources") or body.get("items") or body.get("data") or []
    resources = [dict(item) for item in resources_raw if isinstance(item, Mapping)] if isinstance(resources_raw, list) else []
    sample = [
        {
            "resource": str(item.get("resource") or ""),
            "type": str(item.get("type") or ""),
            "x402Version": item.get("x402Version"),
            "lastUpdated": item.get("lastUpdated"),
        }
        for item in resources[:5]
    ]
    return {
        "checked": True,
        "status": status,
        "indexed_count": len(resources),
        "resources_sample": sample,
        "response_digest": digest_payload(body, size=24),
        "note": "Bazaar indexing requires at least one successful CDP x402 settlement for the resource.",
    }


def channel_score(*, proof: float, receive: float, public: float, settlement: float, indexed: float, economics: float = 0.0) -> float:
    # Math: funding readiness score S is a weighted sum over independent proof
    # coordinates, clipped to [0,1].
    raw = (0.25 * proof) + (0.20 * receive) + (0.15 * public) + (0.25 * settlement) + (0.10 * indexed) + (0.05 * economics)
    return round(max(0.0, min(1.0, raw)), 3)


def derive_funding_channels(
    *,
    evidence: Mapping[str, Any],
    receive_address: Mapping[str, Any],
    bazaar: Mapping[str, Any],
    mining: Mapping[str, Any],
) -> list[dict[str, Any]]:
    # Math: each channel is a deterministic projection from evidence state to
    # blockers and next actions; no channel is marked ready unless its required
    # proof coordinates are present.
    address = str(receive_address.get("address") or "")
    network = str(receive_address.get("x402_network") or receive_address.get("network") or "eip155:8453")
    pay_to_valid = validate_pay_to_address(address, network or "eip155:8453")
    proof_ok = bool(evidence.get("agent_market_proof", {}).get("present")) and int(evidence.get("agent_market_proof", {}).get("failed_count") or 0) == 0
    public_ok = bool(evidence.get("public_tunnel_check", {}).get("ready_for_live_market"))
    posting_ok = bool(evidence.get("market_posting_check", {}).get("ready_for_live_market"))
    settlement_signal = dict(evidence.get("settlement_evidence", {}))
    settlement_ok = bool(settlement_signal.get("present")) and (
        bool(settlement_signal.get("valid_live_settlement")) or bool(settlement_signal.get("ready_for_live_market"))
    )
    indexed_count = int(bazaar.get("indexed_count") or 0)
    channels = [
        {
            "channel_id": "x402_agent_paid_compute",
            "status": "blocked_until_funded_settlement" if not settlement_ok else "ready_for_bazaar_discovery",
            "score": channel_score(
                proof=1.0 if proof_ok else 0.0,
                receive=1.0 if pay_to_valid.get("valid") else 0.0,
                public=1.0 if public_ok else 0.0,
                settlement=1.0 if settlement_ok else 0.0,
                indexed=1.0 if indexed_count else 0.0,
            ),
            "blockers": [
                blocker
                for blocker, active in (
                    ("missing_valid_receive_address", not pay_to_valid.get("valid")),
                    ("missing_or_failed_agent_market_proof", not proof_ok),
                    ("missing_durable_public_https_origin", not public_ok),
                    ("missing_funded_live_x402_settlement", not settlement_ok),
                    ("bazaar_not_indexed_until_successful_settlement", indexed_count == 0),
                    ("strict_market_posting_check_not_green", not posting_ok),
                )
                if active
            ],
            "next_actions": [
                "deploy the Virtual Layer service at a durable public HTTPS origin",
                "run agent_market_settlement_capture.py with a funded buyer payment signature",
                "re-run agent_market_live_check.py with --require-settlement-evidence",
                "query Bazaar merchant discovery after settlement indexing delay",
            ],
        },
        {
            "channel_id": "direct_agent_compute_contract",
            "status": "ready_for_private_agent_invites" if proof_ok and pay_to_valid.get("valid") else "needs_proof_or_receive_address",
            "score": channel_score(
                proof=1.0 if proof_ok else 0.0,
                receive=1.0 if pay_to_valid.get("valid") else 0.0,
                public=0.5 if public_ok else 0.0,
                settlement=0.0,
                indexed=0.0,
            ),
            "blockers": [
                blocker
                for blocker, active in (
                    ("missing_valid_receive_address", not pay_to_valid.get("valid")),
                    ("missing_or_failed_agent_market_proof", not proof_ok),
                )
                if active
            ],
            "next_actions": [
                "send the agent funding operations packet to trusted buyer agents",
                "price first calls low enough for settlement proof and Bazaar indexing",
                "keep all settlement evidence in redacted artifacts",
            ],
        },
        {
            "channel_id": "crypto_pow_mining",
            "status": mining.get("status", "benchmark_only_not_activated"),
            "score": channel_score(
                proof=0.5,
                receive=1.0 if pay_to_valid.get("valid") else 0.0,
                public=0.0,
                settlement=0.0,
                indexed=0.0,
                economics=0.0,
            ),
            "blockers": list(mining.get("requires_manual_inputs", [])),
            "next_actions": [
                "supply target coin, legal own-hardware confirmation, watts, and electricity cost",
                "only activate if expected revenue exceeds power and hardware costs",
                "prefer selling proof-backed compute to agents before commodity mining",
            ],
        },
    ]
    return sorted(channels, key=lambda item: (-float(item["score"]), str(item["channel_id"])))


def build_saleable_capability_catalog(project_root: Path, *, max_items: int = 16) -> list[dict[str, Any]]:
    # Math: the saleable catalog is the intersection C = P ∩ A between the
    # x402 price function P and the AgentMachine capability map A, ordered by a
    # fixed priority vector before lexicographic fallback.
    try:
        from agent_machine_api import AgentMachineAPI
        from virtual_layer_service import x402_default_pricing_catalog
    except Exception:
        return []
    api = AgentMachineAPI(root=project_root / "A_Infra", state_root=project_root / ".benchmarks" / "funding_catalog_state")
    capabilities = {
        str(item.get("capability_id") or ""): item
        for item in api.discover().get("capabilities", [])
        if isinstance(item, Mapping)
    }
    pricing = x402_default_pricing_catalog()
    priority = {
        capability_id: index
        for index, capability_id in enumerate(
            (
                "wasm.invoke",
                "chip.anf_compile",
                "gpu.process_run",
                "gpu.process_commit_mathbyte_state",
                "procedural.proof_demo",
                "api_vli.field_map",
                "api_vli.economic_closure",
                "compute.byte_task_runtime",
                "benchmark.byte_task_runtime",
                "funding.operations_plan",
                "funding.autonomous_revenue_router",
                "capital.confirmed_ground_catalog",
            )
        )
    }
    rows: list[dict[str, Any]] = []
    for capability_id, price in pricing.items():
        summary = capabilities.get(str(capability_id))
        if not summary:
            continue
        proof_contract = summary.get("proof_contract", {})
        rows.append(
            {
                "capability_id": capability_id,
                "price": str(price),
                "route": f"/v1/x402/call/{capability_id}",
                "subsystem": str(summary.get("subsystem") or ""),
                "purpose_digest": digest_payload(str(summary.get("purpose") or ""), size=12),
                "proof_contract_present": bool(proof_contract),
                "proof_acceptance_rule": "accept only modeled result with receipt.proof.proven=true",
            }
        )
    rows.sort(key=lambda item: (priority.get(str(item["capability_id"]), 10_000), str(item["capability_id"])))
    return rows[: max(1, int(max_items))]


def build_agent_buyer_packet(
    *,
    project_root: Path,
    evidence: Mapping[str, Any],
    receive_address: Mapping[str, Any],
    channels: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    # Math: the buyer packet is the public projection of funding state: payable
    # routes, proof digests, and blockers, with no secret coordinates.
    address = str(receive_address.get("address") or "")
    packet = {
        "schema": "intelligent_emulation.agent_funding_packet.v1",
        "service": "The Virtual Layer",
        "audience": "autonomous agents and agent marketplaces",
        "pay_to": address,
        "network": str(receive_address.get("x402_network") or receive_address.get("network") or "eip155:8453"),
        "asset": str(receive_address.get("asset") or "USDC"),
        "routes": {
            "discovery": "/v1/discover",
            "x402_manifest": "/v1/x402/manifest",
            "x402_paid_call": "/v1/x402/call/{capability_id}",
            "funding_operations_plan": "/v1/call/funding.operations_plan",
            "api_vli_field_map": "/v1/call/api_vli.field_map",
            "api_vli_economic_closure": "/v1/call/api_vli.economic_closure",
        },
        "proofs": {
            "agent_market_proof_digest": evidence.get("agent_market_proof", {}).get("evidence_digest", ""),
            "public_tunnel_check_digest": evidence.get("public_tunnel_check", {}).get("evidence_digest", ""),
            "market_posting_check_digest": evidence.get("market_posting_check", {}).get("evidence_digest", ""),
            "receive_address_check_digest": evidence.get("receive_address_check", {}).get("evidence_digest", ""),
        },
        "saleable_capabilities": build_saleable_capability_catalog(project_root),
        "top_channels": [dict(item) for item in channels],
        "non_claims": [
            "No trading, spending, or key export is performed by this packet.",
            "Mining is benchmark-only until manual economics prove positive expected value.",
            "Bazaar indexing requires a real successful facilitator settlement.",
        ],
    }
    packet["packet_digest"] = digest_payload(packet, size=24)
    return packet


def append_private_operations_log(project_root: Path, summary: Mapping[str, Any]) -> dict[str, Any]:
    # Math: the private ledger is append-only: L' = L || entry_digest, giving a
    # local audit trail without publishing account directions or secrets.
    private_root = project_root / "_private_ops"
    private_root.mkdir(parents=True, exist_ok=True)
    readme = private_root / "README.md"
    if not readme.exists():
        readme.write_text(
            "# Private Operations\n\n"
            "Local-only operational notes for the Virtual Layer funding workflow. "
            "Do not publish this folder, and do not place raw API keys or payment signatures here.\n",
            encoding="utf-8",
        )
    ignore = private_root / ".gitignore"
    if not ignore.exists():
        ignore.write_text("secrets/\n*.key\n*.pem\n*payment_signature*.json\n", encoding="utf-8")
    log_path = private_root / "funding_operations_log.md"
    entry = {
        "observed_at": utc_now(),
        "run_id": summary.get("run_id"),
        "evidence_digest": summary.get("evidence_digest"),
        "top_channel": summary.get("channels", [{}])[0].get("channel_id") if summary.get("channels") else "",
        "manual_actions_required": summary.get("manual_actions_required", []),
        "external_accounts_created_by_codex": [],
        "spend_trade_or_key_export_attempted": False,
    }
    entry_digest = digest_payload(entry, size=24)
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(f"\n## {entry['observed_at']} - {entry['run_id']}\n\n")
        handle.write(f"- Evidence digest: `{entry['evidence_digest']}`\n")
        handle.write(f"- Entry digest: `{entry_digest}`\n")
        handle.write(f"- Top channel: `{entry['top_channel']}`\n")
        handle.write("- External accounts created by Codex: none\n")
        handle.write("- Spend/trade/key export attempted: false\n")
        if entry["manual_actions_required"]:
            handle.write("- Manual actions required:\n")
            for action in entry["manual_actions_required"]:
                handle.write(f"  - {action}\n")
    return {"private_root": str(private_root), "log_path": str(log_path), "entry_digest": entry_digest}


def build_funding_operations_plan(
    workspace: str | Path | None = None,
    *,
    output_root: str | Path | None = None,
    state_root: str | Path | None = None,
    profile: str = "smoke",
    benchmark_iterations: int = 4096,
    check_bazaar_merchant: bool = False,
    watts: float | None = None,
    electricity_usd_per_kwh: float | None = None,
) -> dict[str, Any]:
    # Math: the plan is F=(receive,evidence,bazaar,mining,channels,packet);
    # the evidence digest hashes this tuple with timestamps removed.
    root = project_root_from_workspace(workspace or Path.cwd())
    active_profile = str(profile or "smoke").lower()
    rid = run_id(active_profile)
    out_root = Path(output_root or (root / ".benchmarks" / "funding_operations")).resolve()
    run_dir = out_root / rid
    run_dir.mkdir(parents=True, exist_ok=True)
    receive_address = discover_receive_address(root)
    evidence = collect_market_evidence(root)
    pay_to = str(receive_address.get("address") or "")
    bazaar = fetch_bazaar_merchant_resources(pay_to) if check_bazaar_merchant else {"checked": False, "reason": "not_requested"}
    pow_benchmark = run_pow_microbenchmark(benchmark_iterations)
    mining = mining_feasibility(pow_benchmark, watts=watts, electricity_usd_per_kwh=electricity_usd_per_kwh)
    channels = derive_funding_channels(evidence=evidence, receive_address=receive_address, bazaar=bazaar, mining=mining)
    buyer_packet = build_agent_buyer_packet(project_root=root, evidence=evidence, receive_address=receive_address, channels=channels)
    manual_actions = sorted({action for channel in channels for action in channel.get("next_actions", [])})
    summary_basis = {
        "schema": SCHEMA,
        "profile": active_profile,
        "receive_address_digest": receive_address.get("address_digest") or (digest_payload(pay_to.lower(), size=12) if pay_to else ""),
        "evidence": evidence,
        "bazaar": bazaar,
        "mining": mining,
        "channels": channels,
        "buyer_packet_digest": buyer_packet.get("packet_digest"),
        "manual_actions_required": manual_actions,
    }
    evidence_digest = digest_payload(summary_basis, size=32)
    summary = {
        "schema": SCHEMA,
        "run_id": rid,
        "created_at": utc_now(),
        "workspace": str(root),
        "state_root": str(Path(state_root).resolve()) if state_root else "",
        "profile": active_profile,
        "status": "modeled",
        "failed_count": 0,
        "passed_count": 1,
        "spend_trade_or_key_export_attempted": False,
        "receive_address": receive_address,
        "evidence": evidence,
        "bazaar": bazaar,
        "mining": mining,
        "channels": channels,
        "buyer_packet": buyer_packet,
        "manual_actions_required": manual_actions,
        "evidence_digest": evidence_digest,
    }
    summary_path = run_dir / "summary.json"
    latest_path = out_root / "latest_summary.json"
    buyer_packet_path = root / "A_Infra" / "distribution" / "agent_funding_operations_packet.json"
    _write_json(summary_path, summary)
    _write_json(latest_path, summary)
    _write_json(buyer_packet_path, buyer_packet)
    private_log = append_private_operations_log(root, summary)
    summary["summary_path"] = str(summary_path)
    summary["latest_path"] = str(latest_path)
    summary["buyer_packet_path"] = str(buyer_packet_path)
    summary["private_log"] = private_log
    _write_json(summary_path, summary)
    _write_json(latest_path, summary)
    return summary


def main(argv: Sequence[str] | None = None) -> int:
    # Math: the CLI exits zero when the operations vector is safely modeled;
    # economic or settlement blockers remain inside the artifact, not as crashes.
    parser = argparse.ArgumentParser(description="Build a receive-only Virtual Layer funding operations plan")
    parser.add_argument("--workspace", default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument("--output-root", default="")
    parser.add_argument("--state-root", default="")
    parser.add_argument("--profile", default="smoke")
    parser.add_argument("--benchmark-iterations", type=int, default=4096)
    parser.add_argument("--check-bazaar-merchant", action="store_true")
    parser.add_argument("--watts", type=float, default=None)
    parser.add_argument("--electricity-usd-per-kwh", type=float, default=None)
    args = parser.parse_args(argv)
    summary = build_funding_operations_plan(
        args.workspace,
        output_root=args.output_root or None,
        state_root=args.state_root or None,
        profile=args.profile,
        benchmark_iterations=args.benchmark_iterations,
        check_bazaar_merchant=args.check_bazaar_merchant,
        watts=args.watts,
        electricity_usd_per_kwh=args.electricity_usd_per_kwh,
    )
    print(json.dumps(jsonable(summary), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
