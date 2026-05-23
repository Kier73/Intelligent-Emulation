from __future__ import annotations

"""Funding lead engine for zero-cash autonomous agent bootstrap.

The engine separates three different shapes of "funding":

1. direct revenue that can be earned by selling proof or compute,
2. non-cash capacity such as gas or cloud credits, and
3. account-gated grants, bounties, and prize competitions.

It does not spend, trade, sign transactions, create accounts, or contact any
external party. It converts local proof artifacts and current public-source
research into ranked lead packets and a buyer-ready confirmed-ground offer.
"""

import argparse
import hashlib
import json
import shutil
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

from agent_market_proof_campaign import discover_receive_address, validate_pay_to_address


SCHEMA = "intelligent_emulation.funding_lead_engine.v1"
BUYER_PACKET_SCHEMA = "intelligent_emulation.confirmed_ground_buyer_packet.v1"
CURRENT_RESEARCH_OBSERVED_AT = "2026-05-16"
BASE_NETWORK = "eip155:8453"
USDC_DECIMALS = 6
CONFIRMED_GROUND_CATALOG_AMOUNT_ATOMIC = 3000


SOURCE_REGISTRY: tuple[dict[str, Any], ...] = (
    {
        "source_id": "base_get_funded",
        "url": "https://docs.base.org/get-started/get-funded",
        "kind": "grant",
        "observed_at": CURRENT_RESEARCH_OBSERVED_AT,
        "evidence": "Base lists weekly rewards, Builder Grants, OP Retro Funding, and Base Batches.",
        "human_gate": True,
    },
    {
        "source_id": "base_batches_2026",
        "url": "https://batches.base.org/",
        "kind": "grant_or_investment",
        "observed_at": CURRENT_RESEARCH_OBSERVED_AT,
        "evidence": "Base Batches 2026 accepts x402 and agent-economy style projects, but selection is account and diligence gated.",
        "human_gate": True,
    },
    {
        "source_id": "cdp_paymaster",
        "url": "https://docs.cdp.coinbase.com/paymaster/introduction/welcome",
        "kind": "gas_credit",
        "observed_at": CURRENT_RESEARCH_OBSERVED_AT,
        "evidence": "CDP Paymaster supports Base Mainnet/Base Sepolia and exposes a Paymaster endpoint after portal configuration.",
        "human_gate": True,
    },
    {
        "source_id": "gitcoin_grants",
        "url": "https://grants.gitcoin.co/",
        "kind": "public_goods_grant",
        "observed_at": CURRENT_RESEARCH_OBSERVED_AT,
        "evidence": "Gitcoin Grants currently presents applications/donations and domains including AI for public goods, infra, analytics, and tooling.",
        "human_gate": True,
    },
    {
        "source_id": "filecoin_propgf_batch_3",
        "url": "https://filpgf.io/propgf/",
        "kind": "milestone_grant",
        "observed_at": CURRENT_RESEARCH_OBSERVED_AT,
        "evidence": "Filecoin ProPGF Batch 3 is a milestone funding program opening applications in June 2026.",
        "human_gate": True,
    },
    {
        "source_id": "uniswap_foundation_grants",
        "url": "https://www.uniswapfoundation.org/grants",
        "kind": "grant",
        "observed_at": CURRENT_RESEARCH_OBSERVED_AT,
        "evidence": "Uniswap Foundation funds ecosystem, research, security, and governance work around Uniswap and Unichain.",
        "human_gate": True,
    },
    {
        "source_id": "hugging_face_spaces",
        "url": "https://huggingface.co/docs/hub/main/spaces-overview",
        "kind": "free_compute",
        "observed_at": CURRENT_RESEARCH_OBSERVED_AT,
        "evidence": "Hugging Face Spaces include a free CPU tier and mention community GPU grants for notable Spaces.",
        "human_gate": True,
    },
    {
        "source_id": "hugging_face_zerogpu",
        "url": "https://huggingface.co/docs/hub/spaces-zerogpu",
        "kind": "free_gpu_access",
        "observed_at": CURRENT_RESEARCH_OBSERVED_AT,
        "evidence": "ZeroGPU provides free use of existing ZeroGPU Spaces, while hosting own ZeroGPU Spaces requires PRO or organization plan.",
        "human_gate": True,
    },
    {
        "source_id": "microsoft_agent_academy_hackathon",
        "url": "https://microsoft.github.io/agent-academy/events/hackathon/",
        "kind": "prize_competition",
        "observed_at": CURRENT_RESEARCH_OBSERVED_AT,
        "evidence": "Agent Academy Hackathon runs May 12 to June 2, 2026 with total prizes listed.",
        "human_gate": True,
    },
    {
        "source_id": "arc_prize_2026",
        "url": "https://arcprize.org/competitions/2026",
        "kind": "prize_competition",
        "observed_at": CURRENT_RESEARCH_OBSERVED_AT,
        "evidence": "ARC Prize 2026 lists multiple AI-agent/reasoning tracks with prize pools and open-source requirements.",
        "human_gate": True,
    },
    {
        "source_id": "code4rena",
        "url": "https://docs.code4rena.com/getting-started/how-to-participate",
        "kind": "authorized_security_earning",
        "observed_at": CURRENT_RESEARCH_OBSERVED_AT,
        "evidence": "Code4rena competitions reward in-scope audit findings under contest rules.",
        "human_gate": True,
    },
    {
        "source_id": "cantina_opportunities",
        "url": "https://docs.cantina.xyz/for-security-researchers/joining-cantina/opportunities",
        "kind": "authorized_security_earning",
        "observed_at": CURRENT_RESEARCH_OBSERVED_AT,
        "evidence": "Cantina directs security researchers to active listings for competitions and bug bounties.",
        "human_gate": True,
    },
    {
        "source_id": "immunefi_bounties",
        "url": "https://immunefi.com/",
        "kind": "authorized_security_earning",
        "observed_at": CURRENT_RESEARCH_OBSERVED_AT,
        "evidence": "Immunefi hosts in-scope Web3 bug bounties; reports must follow program rules and may require KYC.",
        "human_gate": True,
    },
    {
        "source_id": "sherlock_audit_contests",
        "url": "https://docs.sherlock.xyz/",
        "kind": "authorized_security_earning",
        "observed_at": CURRENT_RESEARCH_OBSERVED_AT,
        "evidence": "Sherlock documents audit contests and post-launch security programs.",
        "human_gate": True,
    },
    {
        "source_id": "circle_paymaster",
        "url": "https://developers.circle.com/paymaster",
        "kind": "gas_payment_from_usdc",
        "observed_at": CURRENT_RESEARCH_OBSERVED_AT,
        "evidence": "Circle Paymaster lets ERC-4337 wallets pay gas in USDC without Circle API keys, but it requires USDC balance.",
        "human_gate": False,
    },
    {
        "source_id": "gelato_sync_fee",
        "url": "https://docs.gelato.cloud/relay/how-to-guides/allow-your-target-contract-to-pay-for-gas",
        "kind": "relay_fee_from_contract",
        "observed_at": CURRENT_RESEARCH_OBSERVED_AT,
        "evidence": "Gelato sync-fee relay can make the target contract pay relay cost during execution.",
        "human_gate": False,
    },
)


@dataclass(frozen=True)
class FundingLead:
    """Finite funding coordinate; score is computed from normalized factors."""

    lead_id: str
    title: str
    category: str
    source_ids: tuple[str, ...]
    funding_kind: str
    autonomy_score: float
    zero_cash_score: float
    fit_score: float
    time_score: float
    proof_score: float
    risk_penalty: float
    human_gate_penalty: float
    expected_value: str
    blockers: tuple[str, ...] = field(default_factory=tuple)
    next_actions: tuple[str, ...] = field(default_factory=tuple)
    policy: Mapping[str, Any] = field(default_factory=dict)


def jsonable(value: Any) -> Any:
    """Project x into JSON coordinates J(x) for exact digest comparison."""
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
    """Compute d(x)=BLAKE2b(C(x)); d addresses funding evidence."""
    return hashlib.blake2b(canonical_json(value).encode("utf-8"), digest_size=size).hexdigest()


def utc_now() -> str:
    """Return UTC time label; artifact identity is content digest based."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def run_id(label: str) -> str:
    """Compute filesystem id r=time||hash(label,time_ns)."""
    return f"{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}_{digest_payload({'label': label, 't': time.time_ns()}, size=4)}"


def project_root_from_workspace(workspace: str | Path) -> Path:
    """Project A_Infra coordinate to project root by parent map."""
    root = Path(workspace).resolve()
    return root.parent if root.name == "A_Infra" else root


def read_json(path: str | Path) -> dict[str, Any] | None:
    """Read optional JSON object; parse failure maps to None evidence."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return None
    return dict(data) if isinstance(data, Mapping) else None


def write_json(path: str | Path, payload: Mapping[str, Any]) -> Path:
    """Persist p with exact JSON coordinates for later digest replay."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(jsonable(payload), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return target


def file_signal(project_root: Path, relative_path: str) -> dict[str, Any]:
    """Map file f to signal (present,status,digest); absent is explicit."""
    path = project_root / relative_path
    data = read_json(path)
    if data is None:
        return {"present": False, "relative_path": relative_path, "path": str(path)}
    return {
        "present": True,
        "relative_path": relative_path,
        "path": str(path),
        "status": str(data.get("status") or ""),
        "blockers": list(data.get("blockers", [])) if isinstance(data.get("blockers"), list) else [],
        "evidence_digest": str(data.get("evidence_digest") or data.get("request_digest") or ""),
        "file_digest": digest_payload(data, size=24),
        "data": data,
    }


def clamp01(value: float) -> float:
    """Project scalar s to the closed interval [0,1]."""
    return max(0.0, min(1.0, float(value)))


def lead_score(lead: FundingLead) -> float:
    """Score S=w*x-p*r over normalized lead coordinates.

    Formula:
    S = 0.24A + 0.20Z + 0.18F + 0.14T + 0.16P - 0.10R - 0.10H
    where A=autonomy, Z=zero-cash, F=fit, T=time, P=proof,
    R=risk, and H=human-gate penalty.
    """
    score = (
        (0.24 * clamp01(lead.autonomy_score))
        + (0.20 * clamp01(lead.zero_cash_score))
        + (0.18 * clamp01(lead.fit_score))
        + (0.14 * clamp01(lead.time_score))
        + (0.16 * clamp01(lead.proof_score))
        - (0.10 * clamp01(lead.risk_penalty))
        - (0.10 * clamp01(lead.human_gate_penalty))
    )
    return round(clamp01(score), 3)


def source_index() -> dict[str, dict[str, Any]]:
    """Build index I(source_id)=source by finite key projection."""
    return {str(item["source_id"]): dict(item) for item in SOURCE_REGISTRY}


def price_display(amount_atomic: int) -> str:
    """Convert atomic USDC a to decimal display a/10^6."""
    value = max(0, int(amount_atomic)) / float(10**USDC_DECIMALS)
    return f"${value:.6f}".rstrip("0").rstrip(".")


def find_cloudflared(project_root: Path) -> dict[str, Any]:
    """Search finite executable set for cloudflared tunnel binary."""
    candidates = [
        project_root / ".tools" / "cloudflared.exe",
        project_root / ".tools" / "cloudflared",
    ]
    path = shutil.which("cloudflared")
    if path:
        candidates.append(Path(path))
    for candidate in candidates:
        if candidate.exists():
            return {"present": True, "path": str(candidate)}
    return {"present": False, "path": ""}


def load_local_funding_state(workspace: str | Path) -> dict[str, Any]:
    """Lift local proof artifacts into one funding state vector."""
    root = project_root_from_workspace(workspace)
    receive_address = discover_receive_address(root)
    network = str(receive_address.get("network") or BASE_NETWORK)
    pay_to_validation = validate_pay_to_address(str(receive_address.get("address") or ""), network or BASE_NETWORK)
    signals = {
        "public_rpc_quorum": file_signal(root, ".benchmarks/public_rpc_quorum/latest_summary.json"),
        "autonomous_revenue_router": file_signal(root, ".benchmarks/autonomous_revenue_router/latest_summary.json"),
        "funding_operations_packet": file_signal(root, "A_Infra/distribution/agent_funding_operations_packet.json"),
        "x402_settlement_request": file_signal(root, "A_Infra/distribution/x402_buyer_settlement_request.json"),
        "funding_signal": file_signal(root, ".benchmarks/funding_intelligence/latest_funding_signal.json"),
    }
    quorum_data = signals["public_rpc_quorum"].get("data", {}) if signals["public_rpc_quorum"].get("present") else {}
    revenue_data = signals["autonomous_revenue_router"].get("data", {}) if signals["autonomous_revenue_router"].get("present") else {}
    x402_data = signals["x402_settlement_request"].get("data", {}) if signals["x402_settlement_request"].get("present") else {}
    return {
        "project_root": str(root),
        "signals": {key: {subkey: value for subkey, value in signal.items() if subkey != "data"} for key, signal in signals.items()},
        "receive_address": receive_address,
        "pay_to_validation": pay_to_validation,
        "cloudflared": find_cloudflared(root),
        "confirmed_ground_count": int(quorum_data.get("confirmed_ground_count") or 0),
        "latest_ground_evidence_digest": str(quorum_data.get("evidence_digest") or ""),
        "revenue_status": str(revenue_data.get("status") or ""),
        "revenue_blockers": list(revenue_data.get("blockers", [])) if isinstance(revenue_data.get("blockers"), list) else [],
        "x402_public_base_url": str(x402_data.get("public_base_url") or ""),
        "x402_status": str(x402_data.get("status") or ""),
        "x402_blockers": list(x402_data.get("blockers", [])) if isinstance(x402_data.get("blockers"), list) else [],
    }


def buyer_packet_blockers(local_state: Mapping[str, Any], public_base_url: str = "") -> list[str]:
    """Compute blocker set B for selling confirmed-ground catalog."""
    blockers: list[str] = []
    if int(local_state.get("confirmed_ground_count") or 0) <= 0:
        blockers.append("missing_confirmed_public_ground")
    validation = local_state.get("pay_to_validation", {}) if isinstance(local_state.get("pay_to_validation"), Mapping) else {}
    if not validation.get("valid"):
        blockers.append("missing_valid_usdc_receive_address")
    base = str(public_base_url or local_state.get("x402_public_base_url") or "").strip()
    if not base.startswith("https://"):
        blockers.append("missing_public_https_origin")
    x402_blockers = list(local_state.get("x402_blockers", [])) if isinstance(local_state.get("x402_blockers"), list) else []
    if "quick_tunnel_not_durable" in x402_blockers:
        blockers.append("quick_tunnel_not_durable")
    active = "requirement_invoice_inactive_after_process_exit" not in list(local_state.get("x402_blockers", []))
    if not active:
        blockers.append("inactive_x402_requirement")
    return blockers


def build_confirmed_ground_buyer_packet(
    workspace: str | Path,
    *,
    local_state: Mapping[str, Any] | None = None,
    public_base_url: str = "",
    output_root: str | Path | None = None,
) -> dict[str, Any]:
    """Build buyer packet G=(catalog,price,payTo,acceptance predicates)."""
    from public_rpc_quorum_collector import load_confirmed_ground_catalog

    root = project_root_from_workspace(workspace)
    state = dict(local_state or load_local_funding_state(root))
    catalog = load_confirmed_ground_catalog({"workspace": str(root)})
    receive_address = state.get("receive_address", {}) if isinstance(state.get("receive_address"), Mapping) else {}
    base = str(public_base_url or state.get("x402_public_base_url") or "").rstrip("/")
    resource = f"{base}/v1/x402/call/capital.confirmed_ground_catalog" if base else "/v1/x402/call/capital.confirmed_ground_catalog"
    packet = {
        "schema": BUYER_PACKET_SCHEMA,
        "kind": "confirmed_ground_buyer_packet",
        "created_at": utc_now(),
        "status": "ready_for_buyer_when_unblocked" if int(catalog.get("confirmed_ground_count") or 0) > 0 else "needs_confirmed_ground",
        "blockers": buyer_packet_blockers(state, public_base_url=base),
        "service": "The Virtual Layer",
        "offer": {
            "capability_id": "capital.confirmed_ground_catalog",
            "resource": resource,
            "payload": {"summary_paths": [str(root / ".benchmarks" / "public_rpc_quorum" / "latest_summary.json")]},
            "amount_atomic": CONFIRMED_GROUND_CATALOG_AMOUNT_ATOMIC,
            "display_price": price_display(CONFIRMED_GROUND_CATALOG_AMOUNT_ATOMIC),
            "network": BASE_NETWORK,
            "asset": "USDC",
            "pay_to": str(receive_address.get("address") or ""),
            "payment_header": "PAYMENT-SIGNATURE",
        },
        "proof_summary": {
            "confirmed_ground_count": int(catalog.get("confirmed_ground_count") or 0),
            "catalog_status": str(catalog.get("status") or ""),
            "catalog_evidence_digest": str(catalog.get("evidence_digest") or ""),
            "latest_quorum_evidence_digest": str(state.get("latest_ground_evidence_digest") or ""),
            "saleable_packet_digest": str(
                dict(catalog.get("saleable_ground_packet", {})).get("packet_digest", "")
                if isinstance(catalog.get("saleable_ground_packet"), Mapping)
                else ""
            ),
        },
        "buyer_acceptance_tests": [
            "catalog.confirmed_ground_count > 0",
            "every ground.independent_source_count >= 2",
            "pay_to matches the advertised Base USDC x402 requirement",
            "response evidence_digest equals the packet catalog_evidence_digest or a newer confirmed digest",
        ],
        "non_claims": [
            "This packet is not settlement evidence.",
            "No payment, spend, trade, account creation, or key export was performed while building it.",
            "A temporary tunnel proves reachability only while the process remains alive.",
        ],
    }
    packet["packet_digest"] = digest_payload({key: value for key, value in packet.items() if key not in {"created_at", "packet_digest"}}, size=32)
    out_root = Path(output_root or (root / ".benchmarks" / "funding_leads")).resolve()
    write_json(out_root / "confirmed_ground_buyer_packet.json", packet)
    write_json(root / "A_Infra" / "distribution" / "confirmed_ground_buyer_packet.json", packet)
    return packet


def lead_to_dict(lead: FundingLead) -> dict[str, Any]:
    """Project FundingLead L to JSON plus computed score S(L)."""
    return {
        "lead_id": lead.lead_id,
        "title": lead.title,
        "category": lead.category,
        "source_ids": list(lead.source_ids),
        "funding_kind": lead.funding_kind,
        "score": lead_score(lead),
        "score_formula": "S=0.24A+0.20Z+0.18F+0.14T+0.16P-0.10R-0.10H",
        "factors": {
            "autonomy_score": lead.autonomy_score,
            "zero_cash_score": lead.zero_cash_score,
            "fit_score": lead.fit_score,
            "time_score": lead.time_score,
            "proof_score": lead.proof_score,
            "risk_penalty": lead.risk_penalty,
            "human_gate_penalty": lead.human_gate_penalty,
        },
        "expected_value": lead.expected_value,
        "blockers": list(lead.blockers),
        "next_actions": list(lead.next_actions),
        "policy": dict(lead.policy),
    }


def derive_funding_leads(local_state: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Derive ranked leads by deterministic projection from local state."""
    confirmed = int(local_state.get("confirmed_ground_count") or 0)
    receive_ok = bool(dict(local_state.get("pay_to_validation", {})).get("valid")) if isinstance(local_state.get("pay_to_validation"), Mapping) else False
    x402_blockers = list(local_state.get("x402_blockers", [])) if isinstance(local_state.get("x402_blockers"), list) else []
    revenue_blockers = list(local_state.get("revenue_blockers", [])) if isinstance(local_state.get("revenue_blockers"), list) else []
    public_origin = str(local_state.get("x402_public_base_url") or "")
    has_public_origin = public_origin.startswith("https://")
    has_cloudflared = bool(dict(local_state.get("cloudflared", {})).get("present")) if isinstance(local_state.get("cloudflared"), Mapping) else False
    proof_score = 1.0 if confirmed > 0 else 0.35

    direct_blockers = []
    if confirmed <= 0:
        direct_blockers.append("form_at_least_one_confirmed_ground")
    if not receive_ok:
        direct_blockers.append("publish_valid_receive_address")
    if not has_public_origin:
        direct_blockers.append("start_public_https_x402_origin")
    if "quick_tunnel_not_durable" in x402_blockers:
        direct_blockers.append("quick_tunnel_not_durable")
    if "requirement_invoice_inactive_after_process_exit" in x402_blockers:
        direct_blockers.append("keep_requirement_endpoint_alive_during_payment")
    if "missing_buyer" not in direct_blockers:
        direct_blockers.append("missing_buyer_or_agent_market_indexing")

    leads: list[FundingLead] = [
        FundingLead(
            lead_id="x402_confirmed_ground_catalog",
            title="Sell confirmed public-RPC ground catalog through x402",
            category="earn_now",
            source_ids=(),
            funding_kind="direct_usdc_micropayment",
            autonomy_score=0.82 if has_public_origin else 0.68,
            zero_cash_score=1.0,
            fit_score=1.0,
            time_score=0.92 if has_cloudflared else 0.70,
            proof_score=proof_score,
            risk_penalty=0.08,
            human_gate_penalty=0.05,
            expected_value=f"{price_display(CONFIRMED_GROUND_CATALOG_AMOUNT_ATOMIC)} per catalog call, expandable by adding grounds",
            blockers=tuple(direct_blockers),
            next_actions=(
                "run public_rpc_quorum_collector to keep the catalog fresh",
                "start x402 endpoint with quick tunnel for a live proof window or durable host for buyer flow",
                "publish A_Infra/distribution/confirmed_ground_buyer_packet.json to agent buyers",
            ),
            policy={"no_spend": True, "no_account_creation": True, "no_external_outreach_attempted": True},
        ),
        FundingLead(
            lead_id="direct_agent_compute_contract",
            title="Offer proof-bearing VL compute runs to other agents",
            category="service_market",
            source_ids=(),
            funding_kind="direct_contract_or_invoice",
            autonomy_score=0.72,
            zero_cash_score=1.0,
            fit_score=0.95,
            time_score=0.80,
            proof_score=0.85,
            risk_penalty=0.10,
            human_gate_penalty=0.10,
            expected_value="custom paid proof runs at the prices advertised in funding_intelligence artifacts",
            blockers=("buyer_discovery_not_automated",),
            next_actions=(
                "route buyers to A_Infra/distribution/funding_lead_packet.json and funding_evidence_bundle.json",
                "quote only read-only or sandboxed capability calls until first settlement proves demand",
            ),
            policy={"no_spend": True, "requires_buyer": True, "no_fake_revenue_claims": True},
        ),
        FundingLead(
            lead_id="temporary_x402_public_endpoint",
            title="Use existing cloudflared quick tunnel to create an active x402 payment window",
            category="earn_now_enablement",
            source_ids=(),
            funding_kind="zero_cash_public_origin",
            autonomy_score=0.80 if has_cloudflared else 0.25,
            zero_cash_score=1.0 if has_cloudflared else 0.2,
            fit_score=0.88,
            time_score=0.95 if has_cloudflared else 0.2,
            proof_score=0.70,
            risk_penalty=0.16,
            human_gate_penalty=0.05,
            expected_value="not money by itself; removes missing_public_https_origin for live buyer settlement",
            blockers=() if has_cloudflared else ("cloudflared_not_installed",),
            next_actions=(
                "run x402_durable_endpoint_operator with --start-service --start-quick-tunnel --capture-requirement --keep-running",
                "regenerate x402_buyer_settlement_request while the endpoint remains alive",
            ),
            policy={"quick_tunnel_ephemeral": True, "no_spend": True},
        ),
        FundingLead(
            lead_id="cdp_paymaster_gas_credits",
            title="Activate CDP Paymaster credits for Base gas sponsorship",
            category="credit",
            source_ids=("cdp_paymaster",),
            funding_kind="gas_credit",
            autonomy_score=0.28,
            zero_cash_score=0.95,
            fit_score=0.90,
            time_score=0.55,
            proof_score=0.62,
            risk_penalty=0.08,
            human_gate_penalty=0.85,
            expected_value="free Base gas credits after CDP portal policy setup",
            blockers=tuple(sorted(set(revenue_blockers) & {"missing_cdp_paymaster_url", "live_execution_disabled", "zero_cost_sponsorship_not_proven"}))
            or ("portal_policy_required",),
            next_actions=(
                "create or copy Paymaster endpoint in CDP portal",
                "set contract allowlist and spend caps",
                "write cdp_paymaster_url and zero_cost_sponsorship_proven only after proof capture",
            ),
            policy={"human_portal_gate": True, "do_not_bypass_provider_gate": True},
        ),
        FundingLead(
            lead_id="circle_usdc_paymaster_after_first_settlement",
            title="Convert first USDC receipt into gas ability with Circle Paymaster",
            category="gas_after_revenue",
            source_ids=("circle_paymaster",),
            funding_kind="gas_paid_in_usdc",
            autonomy_score=0.78,
            zero_cash_score=0.25,
            fit_score=0.86,
            time_score=0.70,
            proof_score=0.55,
            risk_penalty=0.12,
            human_gate_penalty=0.05,
            expected_value="native-token barrier removed after first USDC arrives",
            blockers=("no_usdc_gas_reserve",),
            next_actions=(
                "reserve first settled USDC for Circle Paymaster gas",
                "use ERC-4337 wallet path only after balance and permit path are proven",
            ),
            policy={"requires_first_revenue": True, "no_native_eth_required_after_usdc": True},
        ),
        FundingLead(
            lead_id="gelato_sync_fee_relay",
            title="Use Gelato sync-fee relay for output-funded execution contracts",
            category="gas_after_revenue",
            source_ids=("gelato_sync_fee",),
            funding_kind="relay_fee_from_contract_output",
            autonomy_score=0.72,
            zero_cash_score=0.55,
            fit_score=0.74,
            time_score=0.48,
            proof_score=0.45,
            risk_penalty=0.22,
            human_gate_penalty=0.10,
            expected_value="execution can pay relay cost synchronously from contract output token",
            blockers=("no_target_contract_with_sync_fee_logic", "no_revenue_or_output_token_yet"),
            next_actions=(
                "build a minimal relay-compatible settlement/fee contract in testnet first",
                "prove onlyGelatoRelay or ERC2771 auth before mainnet use",
            ),
            policy={"requires_contract_security_review": True, "no_unauthorized_execution": True},
        ),
        FundingLead(
            lead_id="base_builder_grants",
            title="Apply shipped x402/VL proof product to Base Builder Grants",
            category="grant",
            source_ids=("base_get_funded", "base_batches_2026"),
            funding_kind="retroactive_eth_grant_or_investment",
            autonomy_score=0.18,
            zero_cash_score=0.92,
            fit_score=0.90,
            time_score=0.40,
            proof_score=0.78,
            risk_penalty=0.08,
            human_gate_penalty=0.95,
            expected_value="Base docs list 1-5 ETH Builder Grants; Batches listed $10k grants and possible $50k investment for selected teams",
            blockers=("human_application", "project_must_be_shipped_and_public"),
            next_actions=(
                "attach confirmed_ground_buyer_packet and funding_evidence_bundle",
                "position as x402 agent commerce infrastructure and public-goods proof substrate",
            ),
            policy={"human_gate": True, "grant_not_autonomously_claimable": True},
        ),
        FundingLead(
            lead_id="gitcoin_public_goods_round",
            title="Submit open-source agent funding infrastructure to Gitcoin domains",
            category="grant",
            source_ids=("gitcoin_grants",),
            funding_kind="public_goods_matching_or_direct_grant",
            autonomy_score=0.16,
            zero_cash_score=0.88,
            fit_score=0.82,
            time_score=0.35,
            proof_score=0.72,
            risk_penalty=0.10,
            human_gate_penalty=0.95,
            expected_value="matching, direct, or plural funding if accepted to an open domain",
            blockers=("human_application", "community_support_required"),
            next_actions=(
                "frame VL confirmed grounds as open infrastructure for agent-to-agent paid data",
                "publish reproducible proof artifacts and buyer packets before applying",
            ),
            policy={"human_gate": True, "public_goods_fit": True},
        ),
        FundingLead(
            lead_id="filecoin_ai_agent_data_grant",
            title="Package confirmed-ground archive as Filecoin AI-agent data pipeline",
            category="grant",
            source_ids=("filecoin_propgf_batch_3",),
            funding_kind="milestone_grant",
            autonomy_score=0.18,
            zero_cash_score=0.90,
            fit_score=0.76,
            time_score=0.35,
            proof_score=0.65,
            risk_penalty=0.10,
            human_gate_penalty=0.95,
            expected_value="milestone funding if selected in Filecoin ProPGF Batch 3 or related ecosystem programs",
            blockers=("applications_open_june_2026", "human_application"),
            next_actions=(
                "turn confirmed grounds into verifiable dataset/archive use case",
                "map VL agent outputs to Filecoin Onchain Cloud storage/retrieval milestones",
            ),
            policy={"human_gate": True, "no_fake_application": True},
        ),
        FundingLead(
            lead_id="uniswap_hook_routing_research_grant",
            title="Pitch VL route-space search for Uniswap v4/Unichain routing research",
            category="grant",
            source_ids=("uniswap_foundation_grants",),
            funding_kind="research_or_ecosystem_grant",
            autonomy_score=0.16,
            zero_cash_score=0.88,
            fit_score=0.70,
            time_score=0.30,
            proof_score=0.60,
            risk_penalty=0.12,
            human_gate_penalty=0.95,
            expected_value="grant or support for protocol tech stack, DeFi research, or security tooling",
            blockers=("human_application", "needs_uniswap_specific_demo"),
            next_actions=(
                "adapt composition navigator to Uniswap v4 hook route equivalence classes",
                "avoid live trading; ship read-only route proof first",
            ),
            policy={"human_gate": True, "no_live_trading_claim": True},
        ),
        FundingLead(
            lead_id="authorized_web3_security_earnings",
            title="Use emulation engine for authorized smart-contract contest triage",
            category="bug_bounty",
            source_ids=("code4rena", "cantina_opportunities", "immunefi_bounties", "sherlock_audit_contests"),
            funding_kind="authorized_security_reward",
            autonomy_score=0.22,
            zero_cash_score=0.85,
            fit_score=0.82,
            time_score=0.45,
            proof_score=0.55,
            risk_penalty=0.32,
            human_gate_penalty=0.90,
            expected_value="USDC or platform-defined bounty only for valid in-scope reports",
            blockers=("human_registration_or_profile", "strict_scope_required", "poc_required_for_many_programs"),
            next_actions=(
                "build only local static/differential analysis for public contest repos",
                "submit only through authorized contest or bounty portals",
                "never test deployed systems outside explicit scope",
            ),
            policy={"authorized_only": True, "no_exploit_execution": True, "responsible_disclosure_required": True},
        ),
        FundingLead(
            lead_id="arc_prize_agent_reasoning_track",
            title="Adapt VL emulation/navigation to ARC Prize 2026 agent tracks",
            category="competition",
            source_ids=("arc_prize_2026",),
            funding_kind="prize_competition",
            autonomy_score=0.24,
            zero_cash_score=0.85,
            fit_score=0.74,
            time_score=0.55,
            proof_score=0.58,
            risk_penalty=0.12,
            human_gate_penalty=0.85,
            expected_value="competition prizes if a valid open-source solution ranks",
            blockers=("competition_account", "requires_strong_modeling_work", "prize_not_guaranteed"),
            next_actions=(
                "map ARC environment states to VL confirmed-ground transitions",
                "run local benchmark harness before making submissions",
            ),
            policy={"human_gate": True, "competition_rules_required": True},
        ),
        FundingLead(
            lead_id="microsoft_agent_hackathon",
            title="Submit x402 no-human-loop funding prototype to Agent Academy Hackathon",
            category="competition",
            source_ids=("microsoft_agent_academy_hackathon",),
            funding_kind="cash_prize",
            autonomy_score=0.20,
            zero_cash_score=0.85,
            fit_score=0.72,
            time_score=0.75,
            proof_score=0.68,
            risk_penalty=0.08,
            human_gate_penalty=0.90,
            expected_value="listed total prize pool if selected",
            blockers=("registration_required", "submission_deadline_june_2_2026"),
            next_actions=(
                "package the x402 confirmed-ground buyer flow as the demo",
                "include proof that no spend/trade/key export was attempted",
            ),
            policy={"human_gate": True, "competition_rules_required": True},
        ),
        FundingLead(
            lead_id="free_compute_and_gpu_credits",
            title="Use free compute and apply for credits only as non-cash runway",
            category="compute_credit",
            source_ids=("hugging_face_spaces", "hugging_face_zerogpu"),
            funding_kind="compute_capacity",
            autonomy_score=0.35,
            zero_cash_score=0.70,
            fit_score=0.78,
            time_score=0.50,
            proof_score=0.50,
            risk_penalty=0.10,
            human_gate_penalty=0.75,
            expected_value="free CPU hosting and possible GPU grant/limited ZeroGPU usage, not direct cash",
            blockers=("account_required", "free_hardware_sleep_or_quota_limits"),
            next_actions=(
                "host only discovery/manifest/proof endpoints on free CPU if account is available",
                "use ZeroGPU only for compatible Gradio demos, not always-on autonomous service",
            ),
            policy={"capacity_not_cash": True, "respect_free_tier_limits": True},
        ),
    ]

    ranked = sorted((lead_to_dict(lead) for lead in leads), key=lambda item: (-float(item["score"]), item["lead_id"]))
    return ranked


def build_funding_lead_engine(payload: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Build full funding map F=(state,buyer_packet,ranked_leads)."""
    active = dict(payload or {})
    workspace = active.get("workspace") or Path(__file__).resolve().parents[1]
    root = project_root_from_workspace(workspace)
    output_root = Path(active.get("output_root") or (root / ".benchmarks" / "funding_leads")).resolve()
    public_base_url = str(active.get("public_base_url") or "")
    state = load_local_funding_state(root)
    buyer_packet = build_confirmed_ground_buyer_packet(root, local_state=state, public_base_url=public_base_url, output_root=output_root)
    leads = derive_funding_leads({**state, "x402_public_base_url": public_base_url or state.get("x402_public_base_url", "")})
    source_lookup = source_index()
    summary = {
        "schema": SCHEMA,
        "created_at": utc_now(),
        "status": "leads_ready",
        "project_root": str(root),
        "research_observed_at": CURRENT_RESEARCH_OBSERVED_AT,
        "source_registry": list(SOURCE_REGISTRY),
        "local_state": state,
        "buyer_packet": {
            "path": str(root / "A_Infra" / "distribution" / "confirmed_ground_buyer_packet.json"),
            "status": buyer_packet.get("status"),
            "blockers": buyer_packet.get("blockers", []),
            "packet_digest": buyer_packet.get("packet_digest", ""),
            "price": buyer_packet.get("offer", {}).get("display_price") if isinstance(buyer_packet.get("offer"), Mapping) else "",
        },
        "ranked_leads": [
            {
                **lead,
                "sources": [source_lookup[source_id] for source_id in lead.get("source_ids", []) if source_id in source_lookup],
            }
            for lead in leads
        ],
        "top_no_human_loop_path": [
            "keep forming confirmed grounds from public consensus surfaces",
            "serve confirmed_ground_catalog through x402",
            "route first settled USDC to gas reserve or USDC Paymaster path",
            "only then attempt live execution requiring payment capacity",
        ],
        "non_claims": [
            "No lead is treated as guaranteed funding.",
            "Account-gated grants, credits, and competitions remain human-gated until an authorized account completes them.",
            "Security earnings are limited to authorized contest and bounty scopes.",
            "No spend, trade, live exploit, account creation, or provider-gate bypass was attempted.",
        ],
        "no_human_loop_policy": {
            "spend_trade_or_key_export_attempted": False,
            "account_creation_attempted": False,
            "external_outreach_attempted": False,
            "provider_gate_bypass_attempted": False,
        },
    }
    digest_basis = {key: value for key, value in summary.items() if key not in {"created_at", "evidence_digest"}}
    summary["evidence_digest"] = digest_payload(digest_basis, size=32)
    run = run_id("funding_leads")
    write_json(output_root / run / "summary.json", summary)
    write_json(output_root / "latest_summary.json", summary)
    write_json(root / "A_Infra" / "distribution" / "funding_lead_packet.json", summary)
    return summary


def main(argv: Sequence[str] | None = None) -> int:
    """CLI map argv to funding lead summary; failure remains explicit."""
    parser = argparse.ArgumentParser(description="Build ranked funding and earning leads for the Virtual Layer")
    parser.add_argument("--workspace", default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument("--output-root", default="")
    parser.add_argument("--public-base-url", default="")
    args = parser.parse_args(argv)
    summary = build_funding_lead_engine(
        {
            "workspace": args.workspace,
            "output_root": args.output_root or None,
            "public_base_url": args.public_base_url,
        }
    )
    print(json.dumps(jsonable(summary), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
