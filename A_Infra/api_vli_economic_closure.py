from __future__ import annotations

"""API_VLI byte-model and first-value economic closure map.

This module is intentionally a closure map, not a revenue simulator. It binds
the trained ByteModel code, procedural BLT scaffold, 10T MathByte field,
API_VLI reservoir, bit-predict traces, RAI coordinates, x402, and mining/funding
guards into one digest-backed state so the system can see exactly what remains
between 0 dollars and the first external value event.
"""

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence


SCHEMA = "intelligent_emulation.api_vli_economic_closure.v1"

SOURCE_GROUPS: dict[str, tuple[tuple[str, str], ...]] = {
    "api_vli_reservoir": (
        ("API_VLI/Interstice.py", "ReservoirCore: recurrent byte reservoir over 36-float protocol observations"),
        ("A_Infra/api_vli_bridge.py", "receipt-backed API_VLI field-map and reservoir contract"),
    ),
    "trained_byte_lm": (
        ("A_Infra/vl_fabric_byte_model.py", "trained n-gram ByteModel adapters over emulated fabric packets"),
        ("A_Infra/Tests/test_vl_fabric_byte_model.py", "held-out entropy reduction and 10T MathByte commit tests"),
    ),
    "procedural_transformer": (
        ("Procedural Architecture Generation/models/procedural_blt.py", "Byte Latent Transformer scaffold"),
        ("Procedural Architecture Generation/models/codon_io.py", "MathByte/codonic byte IO scaffold"),
        ("A_Infra/procedural_blueprint.py", "receipt-backed procedural architecture generator"),
    ),
    "mathbyte_10t": (
        ("A_Infra/mathbyte_500b_model.py", "500B and 10T virtual parameter field"),
        ("A_Infra/mathbyte_registry.py", "MathByte registry and codon catalog"),
    ),
    "cpu_bitpredict_rai": (
        ("A_Infra/bit_predict_expansion.py", "byte trace recurrence/cycle predictor"),
        ("RAI/rai/byte_state_coordinate.py", "RAI byte-state coordinate"),
        ("RAI/rai/chaotic_cpu_coordinate.py", "RAI chaotic CPU coordinate"),
        ("RAI/rai/byte_channel_bridge.py", "RAI byte channel bridge"),
    ),
    "x402_value_membrane": (
        ("x402/x402_gateway.py", "HTTP 402 payment gate and marketplace listing"),
        ("x402/x402_receive_address.json", "public receive-only x402 coordinate"),
        ("A_Infra/x402_durable_endpoint_operator.py", "public HTTPS endpoint operator model"),
        ("A_Infra/x402_settlement_request.py", "buyer settlement request packet"),
        ("A_Infra/x402_bazaar_launch.py", "Bazaar readiness and launch packet"),
        ("A_Infra/autonomous_revenue_router.py", "settled payment evidence router"),
        ("A_Infra/funding_operations.py", "agent buyer funding packet"),
    ),
    "owned_compute_mining": (
        ("A_Infra/mining_funding_lab.py", "guarded mining-to-x402 funding lab"),
        ("A_Infra/agent_market_live_check.py", "public x402 readiness and settlement checks"),
    ),
}

LATEST_SIGNALS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (
        "fabric_bytemodel_latest",
        "Latest trained fabric ByteModel proof, if present",
        (".benchmarks/vl_fabric_byte_model/latest_summary.json",),
    ),
    (
        "funding_operations_latest",
        "Latest receive-only funding operations plan",
        (".benchmarks/funding_operations/latest_summary.json",),
    ),
    (
        "mining_signal_latest",
        "Latest guarded mining funding signal",
        (".benchmarks/mining_funding_lab/latest_summary.json", "A_Infra/distribution/mining_funding_lab.json"),
    ),
    (
        "public_endpoint_model",
        "Durable public endpoint model for x402 exposure",
        ("A_Infra/distribution/virtual_layer_public_endpoint_model.json",),
    ),
    (
        "settlement_request",
        "Buyer-facing x402 settlement request",
        ("A_Infra/distribution/x402_buyer_settlement_request.json",),
    ),
)


def jsonable(value: Any) -> Any:
    # Math: J maps runtime carriers into finite JSON coordinates so the closure
    # digest is independent of Python object identity.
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
    # Math: canonical JSON C(J(x)) is the byte normal form for evidence hashes.
    return json.dumps(jsonable(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=repr)


def digest_payload(value: Any, *, size: int = 24) -> str:
    # Math: BLAKE2b(C(J(x))) projects a closure state into a fixed digest lane.
    return hashlib.blake2b(canonical_json(value).encode("utf-8"), digest_size=size).hexdigest()


def utc_now() -> str:
    # Math: chronology orders generated maps; digest_payload carries identity.
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def project_root_from_workspace(workspace: str | Path | None) -> Path:
    # Math: pi(A_Infra)=project_root and pi(project_root)=project_root.
    root = Path(workspace or Path.cwd()).resolve()
    return root.parent if root.name == "A_Infra" else root


def _rel(path: Path, root: Path) -> str:
    # Math: relative projection quotients local absolute paths by project root,
    # preventing private machine coordinates from entering public artifacts.
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return ""


def file_digest(path: Path, *, size: int = 16) -> str:
    # Math: file digest is H(chunk_0 || ... || chunk_n), a streaming evidence
    # coordinate over source bytes without loading large artifacts at once.
    digest = hashlib.blake2b(digest_size=size)
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def source_descriptor(project_root: Path, source_ref: str, role: str) -> dict[str, Any]:
    # Math: source descriptor s=(ref,present,H(bytes),role); missing refs remain
    # explicit blockers instead of becoming implicit claims.
    path = project_root / source_ref
    present = path.exists() and path.is_file()
    return {
        "source_ref": source_ref.replace("\\", "/"),
        "role": role,
        "present": present,
        "byte_length": path.stat().st_size if present else 0,
        "file_digest": file_digest(path) if present else "",
    }


def source_groups(project_root: Path) -> dict[str, list[dict[str, Any]]]:
    # Math: grouped sources form a typed support basis for the closure graph.
    return {
        group: [source_descriptor(project_root, ref, role) for ref, role in refs]
        for group, refs in SOURCE_GROUPS.items()
    }


def _load_json(path: Path) -> dict[str, Any] | None:
    # Math: absent or malformed JSON maps to None, so missing settlement or
    # training evidence cannot be mistaken for a pass.
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    return dict(data) if isinstance(data, Mapping) else None


def latest_signal(project_root: Path, signal_id: str, role: str, candidates: Sequence[str]) -> dict[str, Any]:
    # Math: a latest signal is the first present candidate in an ordered path
    # vector; its digest is used while private absolute paths are suppressed.
    for ref in candidates:
        path = project_root / ref
        data = _load_json(path)
        if data is not None:
            return {
                "signal_id": signal_id,
                "role": role,
                "present": True,
                "source_ref": _rel(path, project_root),
                "file_digest": file_digest(path),
                "status": str(data.get("status") or data.get("state") or ""),
                "failed_count": data.get("failed_count"),
                "evidence_digest": data.get("evidence_digest") or data.get("model_digest") or data.get("settlement_digest") or "",
            }
    return {"signal_id": signal_id, "role": role, "present": False, "source_ref": "", "file_digest": "", "status": ""}


def latest_signals(project_root: Path) -> list[dict[str, Any]]:
    # Math: signal vector L is an ordered observation basis over previous proof
    # artifacts relevant to first-value closure.
    return [latest_signal(project_root, signal_id, role, candidates) for signal_id, role, candidates in LATEST_SIGNALS]


def byte_lm_architecture(project_root: Path, signals: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    # Math: byte-LM readiness is an AND over source implementation support and
    # an optional latest training artifact; source presence proves implementable,
    # while artifact presence proves a recent trained instance exists.
    groups = source_groups(project_root)
    present = {
        group: all(bool(item.get("present")) for item in refs)
        for group, refs in groups.items()
    }
    fabric_signal = next((item for item in signals if item.get("signal_id") == "fabric_bytemodel_latest"), {})
    return {
        "trained_byte_lm_code_present": bool(present.get("trained_byte_lm")),
        "latest_trained_artifact_present": bool(fabric_signal.get("present")),
        "reservoir_core_present": bool(present.get("api_vli_reservoir")),
        "procedural_transformer_present": bool(present.get("procedural_transformer")),
        "mathbyte_10t_present": bool(present.get("mathbyte_10t")),
        "cpu_bitpredict_rai_present": bool(present.get("cpu_bitpredict_rai")),
        "structural_byte_model": {
            "input": "API_VLI ReservoirCore.drain() || FullObservation.address tokens || emulated CPU packet bytes",
            "transformer": "ProceduralBLT byte patches with CodonicAttention and systolic projections",
            "trained_adapter": "vl_fabric_byte_model.train_ngram_byte_model estimates P(byte_t | byte_{t-k:t-1})",
            "virtual_parameter_field": "mathbyte_500b_model exposes 500B/10T deterministic parameter coordinates",
        },
        "cpu_as_transformer_encoding": {
            "tokens": ["opcode", "register_lane", "memory_address", "branch_state", "syscall_digest", "reservoir_state_byte"],
            "attention_prior": "attention heads attend over opcode/register/memory dependency edges",
            "state_law": "CPU transition sigma_t -> sigma_t+1 becomes next-byte distribution over encoded state packets",
            "reuse_sources": [
                "A_Infra/vl_fabric_byte_model.py vcpu packet corpus",
                "A_Infra/bit_predict_expansion.py recurrence/cycle lane laws",
                "RAI chaotic CPU and byte-state coordinates",
            ],
        },
    }


def _positive_amount(value: Any) -> bool:
    # Math: value is admitted into R_+ only when its numeric projection is
    # finite and strictly greater than zero; malformed values map to false.
    try:
        return float(value) > 0
    except (TypeError, ValueError):
        return False


def first_value_loop(public_base_url: str, payment_events: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    # Math: metabolism is a transition chain E->P->T->X->M; economic closure
    # exists only if an external valid settled value event appears in X.
    public_ready = str(public_base_url or "").startswith("https://")
    external_settled = [
        event
        for event in payment_events
        if isinstance(event, Mapping)
        and bool(event.get("external", True))
        and bool(event.get("valid", False))
        and bool(event.get("settled", False))
        and _positive_amount(event.get("amount_atomic") or event.get("amount") or 0)
    ]
    blockers = []
    if not public_ready:
        blockers.append("missing_durable_public_https_origin")
    if not external_settled:
        blockers.append("missing_external_funded_payment_signature_and_settlement")
    return {
        "metabolism": "environment -> perception -> transformation -> proof -> exchange -> memory -> next_action",
        "success_predicate": "exists external event e with valid=true, settled=true, amount>0, and policy_after(e)!=policy_before(e)",
        "economic_closure_achieved": bool(public_ready and external_settled),
        "closure_level": "level_5_primitive_metabolism" if public_ready and external_settled else "level_4_pre_metabolic_exchange_ready",
        "external_settlement_count": len(external_settled),
        "public_https_ready": public_ready,
        "blockers": blockers,
        "next_actions": [
            "serve x402 manifest and api_vli.economic_closure from durable public HTTPS",
            "expose receipt-backed ByteModel/API_VLI transformation for agent buyers",
            "require real PAYMENT-SIGNATURE from an external funded actor",
            "feed PAYMENT-RESPONSE/facilitator settlement into funding.autonomous_revenue_router",
            "mutate next action only after settlement evidence is recorded",
        ],
    }


def mining_to_first_buyer_path() -> dict[str, Any]:
    # Math: mining can only be a path to first buyer if owned-compute EV is
    # positive and payout can reach a receive lane; otherwise it is a proof and
    # signal generator, not a funding source.
    return {
        "role": "possible self-funding signal, not assumed revenue",
        "allowed_activation_predicate": "owned_hardware_confirmed AND provider_allowed AND positive_expected_value AND payout_route_confirmed",
        "forbidden": [
            "free-tier cryptomining",
            "unconsented third-party compute",
            "claiming PoW shortcut without held-out target-hit lift",
            "claiming revenue from dry-run or benchmark receipts",
        ],
        "useful_without_activation": [
            "BitMine receipts become buyer-facing proof artifacts",
            "hashrate and energy lower bounds inform pricing",
            "coinbase/x402 receive checks prove the return path",
            "mining_funding_lab ranks lawful activation blockers",
        ],
    }


def closure_policy() -> dict[str, Any]:
    # Math: all side-effect coordinates are Booleans. A safe closure map has
    # every unsafe attempted coordinate equal to false.
    return {
        "live_network_attempted": False,
        "account_creation_attempted": False,
        "bank_account_attempted": False,
        "spend_trade_or_key_export_attempted": False,
        "mining_activation_attempted": False,
        "external_outreach_attempted": False,
        "provider_gate_bypass_attempted": False,
    }


def build_api_vli_economic_closure(
    workspace: str | Path | None = None,
    *,
    output_root: str | Path | None = None,
    payload: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    # Math: closure summary S binds source supports, latest proof signals,
    # byte-LM architecture, first-value predicate, mining bridge, and policy.
    active_payload = dict(payload or {})
    project_root = project_root_from_workspace(workspace or active_payload.get("workspace"))
    public_base_url = str(active_payload.get("public_base_url") or "")
    raw_events = active_payload.get("payment_events", [])
    payment_events = raw_events if isinstance(raw_events, Sequence) and not isinstance(raw_events, (str, bytes)) else []
    signals = latest_signals(project_root)
    sources = source_groups(project_root)
    policy = closure_policy()
    basis = {
        "schema": SCHEMA,
        "constraints": {
            "starting_cash_usd": 0,
            "jurisdiction_hint": "Canada",
            "human_in_loop_allowed": False,
            "bank_account_available": False,
            "target_time_hours": 24,
            "objective": "first external non-human value return for a verified useful transformation",
        },
        "sources": sources,
        "latest_signals": signals,
        "byte_lm_architecture": byte_lm_architecture(project_root, signals),
        "first_value_loop": first_value_loop(public_base_url, [item for item in payment_events if isinstance(item, Mapping)]),
        "mining_to_first_buyer_path": mining_to_first_buyer_path(),
        "policy": policy,
    }
    evidence_digest = digest_payload(basis, size=32)
    out_root = Path(output_root or active_payload.get("output_root") or (project_root / ".benchmarks" / "api_vli_economic_closure")).resolve()
    summary = {
        **basis,
        "created_at": utc_now(),
        "status": "mapped",
        "economic_closure_claimed": bool(basis["first_value_loop"]["economic_closure_achieved"]),
        "evidence_digest": evidence_digest,
    }
    summary_path = out_root / "latest_summary.json"
    summary["summary_path"] = str(summary_path)
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(json.dumps(jsonable(summary), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return summary


__all__ = [
    "SCHEMA",
    "build_api_vli_economic_closure",
    "byte_lm_architecture",
    "first_value_loop",
    "mining_to_first_buyer_path",
    "source_groups",
]
