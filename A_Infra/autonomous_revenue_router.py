from __future__ import annotations

"""Autonomous funding router for first-dollar execution capacity.

The router models the transition from navigational capital to financial
feedback. It never moves funds; it verifies payment evidence coordinates,
allocates received USDC on paper, and ranks legitimate execution providers that
can turn revenue into gas or relay capacity.
"""

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

from agent_market_proof_campaign import discover_receive_address, validate_pay_to_address


SCHEMA = "intelligent_emulation.autonomous_revenue_router.v1"
USDC_DECIMALS = 6
BASE_NETWORK = "eip155:8453"
DEFAULT_ALLOCATION_WEIGHTS: dict[str, float] = {
    "gas_reserve": 0.40,
    "execution_relay_reserve": 0.25,
    "proof_expansion": 0.25,
    "retained_surplus": 0.10,
}


def jsonable(value: Any) -> Any:
    """Project x into JSON coordinates J(x), preserving finite proof shape."""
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
    """Compute C(x)=canonical JSON(J(x)); C is the hash basis."""
    return json.dumps(jsonable(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=repr)


def digest_payload(value: Any, *, size: int = 16) -> str:
    """Compute d(x)=BLAKE2b(C(x)); d addresses revenue/evidence state."""
    return hashlib.blake2b(canonical_json(value).encode("utf-8"), digest_size=size).hexdigest()


def utc_now() -> str:
    """Return UTC time label; deterministic identity stays content-based."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def project_root_from_workspace(workspace: str | Path) -> Path:
    """Map A_Infra coordinate to project root by parent projection."""
    root = Path(workspace).resolve()
    return root.parent if root.name == "A_Infra" else root


def parse_atomic_usdc(value: Any) -> int:
    """Project dollars or token atoms to atomic USDC a in Z, decimals=6."""
    if isinstance(value, int):
        return max(0, value)
    if isinstance(value, float):
        return max(0, int(round(value * (10**USDC_DECIMALS))))
    text = str(value or "").strip().lower().replace("usdc", "").replace("usd", "")
    if text.startswith("$"):
        text = text[1:]
    if not text:
        return 0
    if "." in text:
        return max(0, int(round(float(text) * (10**USDC_DECIMALS))))
    return max(0, int(text))


def atomic_to_usdc(amount_atomic: int) -> float:
    """Convert atomic USDC a to scalar a/10^6 for summaries."""
    return round(max(0, int(amount_atomic)) / float(10**USDC_DECIMALS), 6)


def read_json(path: str | Path) -> dict[str, Any] | None:
    """Read optional JSON object; parse failure maps to None evidence."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return None
    return dict(data) if isinstance(data, Mapping) else None


def write_json(path: str | Path, payload: Mapping[str, Any]) -> Path:
    """Persist p with exact canonical coordinates for later digest replay."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(jsonable(payload), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return target


def read_usage_payment_events(path: str | Path, *, max_rows: int = 1000) -> list[dict[str, Any]]:
    """Lift x402 usage rows into candidate payment events."""
    target = Path(path)
    if not target.exists():
        return []
    rows: list[dict[str, Any]] = []
    for line in target.read_text(encoding="utf-8").splitlines()[-max(1, int(max_rows)):]:
        try:
            row = json.loads(line)
        except Exception:
            continue
        if not isinstance(row, Mapping):
            continue
        if not str(row.get("route") or "").startswith("/v1/x402/call/"):
            continue
        rows.append(
            {
                "source": "usage_ledger",
                "valid": True,
                "settled": bool(row.get("settled", True)),
                "asset": "USDC",
                "network": BASE_NETWORK,
                "amount_atomic": parse_atomic_usdc(row.get("estimated_price_usd") or 0.0),
                "capability_id": str(row.get("capability_id") or ""),
                "request_id": str(row.get("request_id") or ""),
                "event_digest": digest_payload(row, size=16),
            }
        )
    return rows


def normalize_payment_event(event: Mapping[str, Any]) -> dict[str, Any]:
    """Normalize payment event p to vector (valid,settled,asset,network,amount)."""
    asset = str(event.get("asset") or "USDC").upper()
    network = str(event.get("network") or BASE_NETWORK)
    amount = (
        event.get("amount_atomic")
        if event.get("amount_atomic") is not None
        else event.get("amount")
        if event.get("amount") is not None
        else event.get("amount_usdc")
    )
    normalized = {
        "source": str(event.get("source") or "payload"),
        "valid": bool(event.get("valid", event.get("settled", True))),
        "settled": bool(event.get("settled", event.get("valid", True))),
        "asset": asset,
        "network": network,
        "amount_atomic": parse_atomic_usdc(amount),
        "capability_id": str(event.get("capability_id") or ""),
        "request_id": str(event.get("request_id") or ""),
    }
    normalized["event_digest"] = str(event.get("event_digest") or digest_payload(normalized, size=16))
    return normalized


def sum_settled_usdc(events: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Compute total T=sum(amount_i) over valid settled Base USDC events."""
    normalized = [normalize_payment_event(item) for item in events]
    eligible = [
        item
        for item in normalized
        if item["valid"] and item["settled"] and item["asset"] == "USDC" and item["network"] in {BASE_NETWORK, "base", "base-mainnet"}
    ]
    total = sum(int(item["amount_atomic"]) for item in eligible)
    return {
        "event_count": len(normalized),
        "eligible_event_count": len(eligible),
        "total_usdc_atomic": total,
        "total_usdc": atomic_to_usdc(total),
        "eligible_event_digests": [item["event_digest"] for item in eligible],
        "ignored_event_digests": [item["event_digest"] for item in normalized if item not in eligible],
    }


def normalize_weights(weights: Mapping[str, Any] | None = None) -> dict[str, float]:
    """Normalize allocation weights w so sum(w_i)=1 over positive entries."""
    raw = dict(DEFAULT_ALLOCATION_WEIGHTS)
    if isinstance(weights, Mapping):
        raw.update({str(key): max(0.0, float(value)) for key, value in weights.items()})
    total = sum(value for value in raw.values() if value > 0.0)
    if total <= 0.0:
        return dict(DEFAULT_ALLOCATION_WEIGHTS)
    return {key: round(max(0.0, float(value)) / total, 6) for key, value in raw.items()}


def allocate_revenue(total_usdc_atomic: int, weights: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Allocate integer revenue by a_i=floor(T*w_i), surplus to retained."""
    active_weights = normalize_weights(weights)
    total = max(0, int(total_usdc_atomic))
    allocations: dict[str, int] = {}
    running = 0
    for key, weight in active_weights.items():
        amount = int(total * float(weight))
        allocations[key] = amount
        running += amount
    allocations["retained_surplus"] = allocations.get("retained_surplus", 0) + max(0, total - running)
    return {
        "total_usdc_atomic": total,
        "total_usdc": atomic_to_usdc(total),
        "weights": active_weights,
        "allocations_atomic": allocations,
        "allocations_usdc": {key: atomic_to_usdc(value) for key, value in allocations.items()},
        "allocation_formula": "a_i=floor(total_usdc_atomic*w_i); rounding_surplus -> retained_surplus",
    }


def load_paymaster_readiness(project_root: Path, *, config_path: str | Path | None = None, evidence_path: str | Path | None = None) -> dict[str, Any]:
    """Evaluate CDP readiness without reading secrets or revealing URL text."""
    coinbase_root = project_root / "Coinbase"
    if str(coinbase_root) not in sys.path:
        sys.path.insert(0, str(coinbase_root))
    try:
        from paymaster_readiness import evaluate_config_path
    except Exception as exc:
        return {"status": "unavailable", "blockers": [f"paymaster_readiness_import_failed:{type(exc).__name__}"]}
    target_config = Path(config_path) if config_path else coinbase_root / "extraction_config.json"
    if not target_config.exists():
        return {"status": "unavailable", "blockers": ["missing_extraction_config"]}
    try:
        return evaluate_config_path(target_config, evidence_path=evidence_path, for_deployment=True)
    except Exception as exc:
        return {"status": "unavailable", "blockers": [f"paymaster_readiness_failed:{type(exc).__name__}"]}


def latest_quorum_signal(project_root: Path, explicit_path: str | Path | None = None) -> dict[str, Any]:
    """Read latest public RPC quorum artifact into a compact signal vector."""
    candidates = []
    if explicit_path:
        candidates.append(Path(explicit_path))
    candidates.extend(
        [
            project_root / ".benchmarks" / "public_rpc_quorum" / "latest_summary.json",
            project_root / ".benchmarks" / "navigational_capital_live" / "navigational_capital_summary.json",
        ]
    )
    for candidate in candidates:
        data = read_json(candidate)
        if data is None:
            continue
        nce = data.get("navigational_capital", data) if isinstance(data, Mapping) else {}
        return {
            "present": True,
            "path": str(candidate),
            "status": str(data.get("status") or nce.get("status") or ""),
            "confirmed_ground_count": int(data.get("confirmed_ground_count") or nce.get("confirmed_ground_count") or 0),
            "target_block": data.get("target_block", ""),
            "evidence_digest": str(data.get("evidence_digest") or nce.get("evidence_digest") or ""),
            "file_digest": digest_payload(data, size=24),
        }
    return {"present": False, "confirmed_ground_count": 0, "blockers": ["missing_public_rpc_quorum_artifact"]}


def provider_matrix(
    *,
    receive_address: Mapping[str, Any],
    payment_totals: Mapping[str, Any],
    allocations: Mapping[str, Any],
    paymaster_readiness: Mapping[str, Any],
    quorum_signal: Mapping[str, Any],
    public_origin_present: bool,
) -> list[dict[str, Any]]:
    """Rank providers by reachability under legitimate no-bypass constraints."""
    total = int(payment_totals.get("total_usdc_atomic") or 0)
    gas_reserve = int((allocations.get("allocations_atomic") or {}).get("gas_reserve") or 0)
    receive_valid = validate_pay_to_address(str(receive_address.get("address") or ""), str(receive_address.get("x402_network") or receive_address.get("network") or BASE_NETWORK))
    cdp_ready = bool(paymaster_readiness.get("deployment_submit_allowed"))
    quorum_ready = int(quorum_signal.get("confirmed_ground_count") or 0) > 0
    providers = [
        {
            "provider_id": "public_rpc_quorum",
            "kind": "navigational_capital",
            "status": "ready" if quorum_ready else "needs_confirmed_ground",
            "human_gate": False,
            "cash_required_usd": 0.0,
            "unlocks": ["saleable_onchain_ground", "buyer_agent_trust_signal"],
            "blockers": [] if quorum_ready else ["missing_confirmed_public_rpc_ground"],
            "score": 0.95 if quorum_ready else 0.45,
        },
        {
            "provider_id": "x402_ground_seller",
            "kind": "first_dollar_revenue",
            "status": "ready_for_public_origin" if receive_valid.get("valid") and quorum_ready and public_origin_present else "needs_receive_ground_or_origin",
            "human_gate": False,
            "cash_required_usd": 0.0,
            "unlocks": ["settled_usdc_receipts", "bazaar_discovery_after_settlement"],
            "blockers": [
                blocker
                for blocker, active in (
                    ("invalid_receive_address", not receive_valid.get("valid")),
                    ("missing_confirmed_ground", not quorum_ready),
                    ("missing_public_https_origin", not public_origin_present),
                )
                if active
            ],
            "score": 0.90 if receive_valid.get("valid") and quorum_ready else 0.55,
        },
        {
            "provider_id": "circle_usdc_paymaster",
            "kind": "native_gas_bypass_after_usdc",
            "status": "ready_after_first_usdc" if gas_reserve > 0 else "blocked_until_usdc_revenue",
            "human_gate": False,
            "cash_required_usd": atomic_to_usdc(max(1, gas_reserve)) if gas_reserve > 0 else 0.000001,
            "unlocks": ["erc4337_userops_paid_in_usdc", "smart_account_deployment_without_native_token"],
            "blockers": [] if gas_reserve > 0 else ["no_usdc_gas_reserve"],
            "score": 0.82 if gas_reserve > 0 else 0.60,
        },
        {
            "provider_id": "gelato_sync_fee_relay",
            "kind": "output_funded_relay",
            "status": "ready_for_contract_integration" if total > 0 else "requires_fee_paying_target_contract",
            "human_gate": False,
            "cash_required_usd": 0.0,
            "unlocks": ["relay_fee_from_execution_output", "flash_loan_receiver_calls_without_native_prefund"],
            "blockers": [] if total > 0 else ["no_target_contract_with_sync_fee_logic", "no_revenue_or_output_token_yet"],
            "score": 0.72 if total > 0 else 0.50,
        },
        {
            "provider_id": "cdp_paymaster",
            "kind": "sponsored_smart_account_gas",
            "status": "ready" if cdp_ready else "blocked_by_cdp_policy_or_cost_evidence",
            "human_gate": True,
            "cash_required_usd": 0.0,
            "unlocks": ["base_smart_account_deployment", "aave_receiver_deployment"],
            "blockers": list(paymaster_readiness.get("blockers", [])) if not cdp_ready else [],
            "score": 0.85 if cdp_ready else 0.35,
        },
        {
            "provider_id": "cloudflare_quick_tunnel",
            "kind": "temporary_public_https",
            "status": "proof_only_not_durable",
            "human_gate": False,
            "cash_required_usd": 0.0,
            "unlocks": ["temporary_x402_requirement_probe"],
            "blockers": ["not_durable", "testing_development_only"],
            "score": 0.40,
        },
    ]
    return sorted(providers, key=lambda item: (-float(item.get("score", 0.0)), str(item.get("provider_id") or "")))


def derive_next_actions(matrix: Sequence[Mapping[str, Any]], payment_totals: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Choose actions by frontier rule: clear highest-score active blockers."""
    total = int(payment_totals.get("total_usdc_atomic") or 0)
    actions: list[dict[str, Any]] = []
    if total <= 0:
        actions.append(
            {
                "action_id": "sell_first_confirmed_ground",
                "objective": "Expose capital.confirmed_ground_catalog through x402 and obtain one funded USDC settlement.",
                "acceptance_predicate": "eligible_event_count >= 1 and total_usdc_atomic > 0",
                "spend_trade_or_key_export_attempted": False,
            }
        )
    else:
        actions.append(
            {
                "action_id": "convert_receipts_to_usdc_gas_reserve",
                "objective": "Use settled x402 USDC as the gas-reserve coordinate for Circle Paymaster or relay fees.",
                "acceptance_predicate": "gas_reserve > 0 and no native token required",
                "spend_trade_or_key_export_attempted": False,
            }
        )
    for provider in matrix[:3]:
        blockers = list(provider.get("blockers", [])) if isinstance(provider.get("blockers"), list) else []
        if blockers:
            actions.append(
                {
                    "action_id": f"clear_{provider.get('provider_id')}_blockers",
                    "objective": f"Clear blockers for {provider.get('provider_id')}: {', '.join(str(item) for item in blockers[:3])}",
                    "acceptance_predicate": "provider.status in {'ready','ready_after_first_usdc','ready_for_public_origin'}",
                    "spend_trade_or_key_export_attempted": False,
                }
            )
    return actions


def build_autonomous_revenue_router(payload: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Build router R=(payments,allocations,providers,next_actions)."""
    active = dict(payload or {})
    root = project_root_from_workspace(active.get("workspace") or Path(__file__).resolve().parents[1])
    receive_address = discover_receive_address(root)
    explicit_events = [dict(item) for item in active.get("payment_events", []) if isinstance(item, Mapping)]
    usage_path = active.get("usage_ledger_path") or root / "A_Infra" / "agent_machine_state" / "usage" / "usage_ledger.jsonl"
    ledger_events = read_usage_payment_events(usage_path) if bool(active.get("include_usage_ledger", False)) else []
    payment_events = explicit_events + ledger_events
    payment_totals = sum_settled_usdc(payment_events)
    allocations = allocate_revenue(payment_totals["total_usdc_atomic"], active.get("allocation_weights", {}))
    paymaster = load_paymaster_readiness(
        root,
        config_path=active.get("paymaster_config_path"),
        evidence_path=active.get("paymaster_evidence_path"),
    )
    quorum = latest_quorum_signal(root, active.get("quorum_summary_path"))
    public_origin_present = bool(active.get("public_origin_present", False) or active.get("public_base_url"))
    matrix = provider_matrix(
        receive_address=receive_address,
        payment_totals=payment_totals,
        allocations=allocations,
        paymaster_readiness=paymaster,
        quorum_signal=quorum,
        public_origin_present=public_origin_present,
    )
    next_actions = derive_next_actions(matrix, payment_totals)
    blockers = sorted({str(blocker) for provider in matrix for blocker in provider.get("blockers", []) if blocker})
    proof_basis = {
        "receive_address_digest": receive_address.get("address_digest") or digest_payload(str(receive_address.get("address") or "").lower(), size=12),
        "payment_totals": payment_totals,
        "allocations": allocations,
        "paymaster_readiness_digest": paymaster.get("readiness_digest", ""),
        "quorum": quorum,
        "provider_statuses": [(item.get("provider_id"), item.get("status")) for item in matrix],
        "actions": [item["action_id"] for item in next_actions],
    }
    summary = {
        "schema": SCHEMA,
        "created_at": utc_now(),
        "workspace": str(root),
        "status": "revenue_ready" if int(payment_totals["total_usdc_atomic"]) > 0 else "awaiting_first_settlement",
        "receive_address": receive_address,
        "payment_events": [normalize_payment_event(item) for item in payment_events],
        "payment_totals": payment_totals,
        "allocations": allocations,
        "paymaster_readiness": paymaster,
        "public_rpc_quorum": quorum,
        "provider_matrix": matrix,
        "next_actions": next_actions,
        "blockers": blockers,
        "non_claims": [
            "This router does not transfer funds or submit transactions.",
            "Local usage rows are accounting signals; live settlement evidence is required before treating revenue as spendable.",
            "Provider account or billing gates are reported as blockers, never bypassed.",
        ],
        "no_human_loop_policy": {
            "spend_trade_or_key_export_attempted": False,
            "account_creation_attempted": False,
            "external_outreach_attempted": False,
        },
        "evidence_digest": digest_payload(proof_basis, size=32),
    }
    output_root = active.get("output_root")
    if output_root:
        out = Path(str(output_root))
        out.mkdir(parents=True, exist_ok=True)
        write_json(out / "autonomous_revenue_router_summary.json", summary)
        write_json(out / "latest_summary.json", summary)
    return summary


def main(argv: Sequence[str] | None = None) -> int:
    """CLI: model autonomous revenue routing and emit JSON summary."""
    parser = argparse.ArgumentParser(description="Build autonomous revenue routing plan")
    parser.add_argument("--workspace", default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument("--output-root", default="")
    parser.add_argument("--payment-event", action="append", default=[], help="JSON object with amount/asset/network/settled")
    parser.add_argument("--include-usage-ledger", action="store_true")
    parser.add_argument("--public-base-url", default="")
    parser.add_argument("--quorum-summary-path", default="")
    args = parser.parse_args(argv)
    events = []
    for raw in args.payment_event:
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            parsed = {}
        if isinstance(parsed, Mapping):
            events.append(dict(parsed))
    payload = {
        "workspace": args.workspace,
        "output_root": args.output_root,
        "payment_events": events,
        "include_usage_ledger": args.include_usage_ledger,
        "public_base_url": args.public_base_url,
        "public_origin_present": bool(args.public_base_url),
    }
    if args.quorum_summary_path:
        payload["quorum_summary_path"] = args.quorum_summary_path
    summary = build_autonomous_revenue_router(payload)
    print(json.dumps(jsonable(summary), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
