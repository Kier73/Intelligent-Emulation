from __future__ import annotations

"""Mining-oriented funding lab for the Virtual Layer.

The lab does not run a miner.  It evaluates lawful, owned-compute mining routes,
rejects unauthorized/free-tier mining, and maps any viable proceeds into the
existing Coinbase/Base USDC x402 receive lane.
"""

import argparse
import hashlib
import json
import math
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence


SCHEMA = "intelligent_emulation.mining_funding_lab.v1"
SHA256_SPACE = 2**256


SOURCE_REFERENCES: tuple[dict[str, str], ...] = (
    {
        "id": "bitcoin_pow",
        "title": "Bitcoin proof of work developer guide",
        "url": "https://developer.bitcoin.org/devguide/block_chain.html#proof-of-work",
    },
    {
        "id": "coinbase_supported_assets",
        "title": "Coinbase supported assets and networks",
        "url": "https://help.coinbase.com/en/exchange/crypto-transfers/supported-assets-on-coinbase-exchange",
    },
    {
        "id": "github_actions_terms",
        "title": "GitHub Actions and Codespaces cryptomining restrictions",
        "url": "https://docs.github.com/en/site-policy/github-terms/github-terms-for-additional-products-and-features",
    },
    {
        "id": "monero_randomx",
        "title": "Monero RandomX CPU-oriented proof of work",
        "url": "https://web.getmonero.org/resources/moneropedia/randomx.html",
    },
)


@dataclass(frozen=True)
class MiningRoute:
    """One candidate mining-to-funding route."""

    route_id: str
    asset: str
    pow_algorithm: str
    compute_fit: str
    coinbase_funnel_status: str
    activation_status: str
    expected_value_status: str
    blockers: tuple[str, ...]
    emulation_advantage: tuple[str, ...]
    next_actions: tuple[str, ...]

    def summary(self) -> dict[str, Any]:
        # Math: a route is viable iff blockers are empty and EV>0; this summary
        # keeps those predicates explicit rather than hiding them in prose.
        return {
            "route_id": self.route_id,
            "asset": self.asset,
            "pow_algorithm": self.pow_algorithm,
            "compute_fit": self.compute_fit,
            "coinbase_funnel_status": self.coinbase_funnel_status,
            "activation_status": self.activation_status,
            "expected_value_status": self.expected_value_status,
            "blockers": list(self.blockers),
            "emulation_advantage": list(self.emulation_advantage),
            "next_actions": list(self.next_actions),
        }


def jsonable(value: Any) -> Any:
    # Math: J maps runtime values to JSON coordinates so evidence digests are
    # independent of Python object identity.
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
    # Math: C(x)=canonical_json(J(x)); C is the byte-string used for hashing.
    return json.dumps(jsonable(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=repr)


def digest_payload(value: Any, *, size: int = 16) -> str:
    # Math: d(x)=BLAKE2b(C(x)); d is the compact proof/evidence address.
    return hashlib.blake2b(canonical_json(value).encode("utf-8"), digest_size=size).hexdigest()


def utc_now() -> str:
    # Math: timestamps order observations; digest_payload carries identity.
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def run_id() -> str:
    # Math: run id r=t||h(t_ns) is a collision-resistant path coordinate.
    return f"{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}_{digest_payload({'t': time.time_ns()}, size=4)}"


def project_root_from_workspace(workspace: str | Path) -> Path:
    # Math: projection pi(A_Infra)=project and pi(project)=project.
    root = Path(workspace).resolve()
    return root.parent if root.name == "A_Infra" else root


def write_json(path: Path, payload: Mapping[str, Any]) -> None:
    # Math: W(path,x)=pretty_json(J(x)); the artifact is a stable evidence point.
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(jsonable(payload), indent=2, sort_keys=True, ensure_ascii=True, default=repr), encoding="utf-8")


def read_json(path: Path) -> dict[str, Any] | None:
    # Math: read_json is a partial function path->JSON; absent/invalid files map
    # to None so missing deposit state cannot be mistaken for a pass.
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    return dict(data) if isinstance(data, Mapping) else None


def load_x402_receive_address(project_root: Path) -> dict[str, Any]:
    # Math: the receive lane is a finite account coordinate; only exact asset
    # and network matches can be treated as valid funding sinks.
    path = project_root / "Coinbase" / "virtual_layer_x402_receive_address.json"
    data = read_json(path) or {}
    address = str(data.get("address") or "")
    asset = str(data.get("asset") or "").upper()
    network = str(data.get("x402_network") or data.get("network") or "")
    valid = bool(address.startswith("0x") and asset == "USDC" and network in {"eip155:8453", "base"})
    return {
        "present": bool(data),
        "path": str(path),
        "valid_x402_usdc_base_receive": valid,
        "asset": asset,
        "network": network,
        "address": address,
        "address_digest": data.get("address_digest") or digest_payload(address, size=12) if address else "",
        "spend_or_trade_attempted": bool(data.get("spend_or_trade_attempted", False)),
    }


def provider_policy() -> dict[str, Any]:
    # Math: legal activation set A excludes providers whose terms define mining
    # as forbidden; candidate compute is allowed only if resource in A.
    return {
        "allowed_compute_classes": ["owned_local_cpu", "owned_local_gpu", "explicitly_rented_mining_allowed_host"],
        "forbidden_compute_classes": [
            {"id": "github_actions", "reason": "GitHub product terms explicitly prohibit cryptomining for Actions."},
            {"id": "github_codespaces", "reason": "GitHub product terms explicitly prohibit cryptomining for Codespaces."},
            {"id": "cloudflare_workers", "reason": "Workers are request CPU-bound edge functions, not mining hosts; do not use shared free tiers for mining."},
            {"id": "third_party_unconsented_devices", "reason": "Unauthorized mining is abuse."},
        ],
    }


def sha256d(header: bytes) -> bytes:
    # Math: Bitcoin-style header work uses H(H(header)) where H=SHA-256.
    return hashlib.sha256(hashlib.sha256(header).digest()).digest()


def benchmark_sha256d(duration_s: float = 0.2) -> dict[str, Any]:
    # Math: hashrate h=count/dt is a local lower-bound benchmark, not an actual
    # mining attempt because no live block template or payout address is used.
    duration = max(0.05, min(float(duration_s), 2.0))
    seed_a = hashlib.blake2b(b"vl-mining-benchmark:a", digest_size=64).digest()
    seed_b = hashlib.blake2b(b"vl-mining-benchmark:b", digest_size=16).digest()
    header = bytearray(seed_a + seed_b)
    start = time.perf_counter()
    count = 0
    digest = b""
    while time.perf_counter() - start < duration:
        header[-8:] = int(count).to_bytes(8, "little", signed=False)
        digest = sha256d(bytes(header))
        count += 1
    elapsed = max(time.perf_counter() - start, 1e-9)
    return {
        "algorithm": "sha256d",
        "mode": "local_python_lower_bound_not_mining",
        "hashes": count,
        "elapsed_s": round(elapsed, 6),
        "hashrate_hs": round(count / elapsed, 3),
        "last_digest": digest.hex(),
    }


def bitcoin_success_probability(hashrate_hs: float, seconds: float, difficulty: float | None) -> dict[str, Any]:
    # Math: Bitcoin expected hashes per block at difficulty D is D*2^32; hence
    # P(success in n hashes)=1-(1-1/(D*2^32))^n.
    if difficulty is None or float(difficulty) <= 0:
        return {"available": False, "reason": "missing_live_difficulty"}
    hashes = max(0.0, float(hashrate_hs) * float(seconds))
    expected_hashes = float(difficulty) * (2**32)
    p = 1.0 - math.exp(-hashes / expected_hashes)
    return {
        "available": True,
        "hashes": hashes,
        "difficulty": float(difficulty),
        "expected_hashes_per_block": expected_hashes,
        "success_probability": p,
        "expected_blocks": hashes / expected_hashes,
    }


def pow_entropy_boundary() -> dict[str, Any]:
    # Math: a secure 256-bit hash behaves like a uniform random variable U over
    # [0,2^256); without breaking H, structure can select headers but cannot
    # predict which nonce lands below target better than probability mass.
    return {
        "claim": "VL cannot make secure PoW deterministic without a hash break.",
        "bitcoin_hash_space": SHA256_SPACE,
        "valid_nonce_probability": "target / 2^256 per independent header trial",
        "allowed_advantage_surface": [
            "block-template fee selection",
            "pool/stratum latency",
            "difficulty-window forecasting",
            "energy scheduling on owned hardware",
            "hardware/kernel optimization",
            "deposit-route validation",
        ],
        "rejected_advantage_surface": [
            "predicting winning SHA-256 nonces",
            "using unauthorized compute",
            "using free tiers that prohibit cryptomining",
        ],
    }


def route_candidates(receive: Mapping[str, Any], *, own_hardware_confirmed: bool) -> list[MiningRoute]:
    # Math: candidate viability is an intersection of compute fit, deposit route,
    # positive EV, and policy predicates.
    base_blockers = [] if own_hardware_confirmed else ["own_hardware_not_confirmed"]
    usdc_sink = bool(receive.get("valid_x402_usdc_base_receive"))
    usdc_blocker = [] if usdc_sink else ["missing_valid_base_usdc_x402_receive_address"]
    return [
        MiningRoute(
            route_id="bitcoin_sha256_pool_or_solo",
            asset="BTC",
            pow_algorithm="double_sha256",
            compute_fit="ASIC-class required; local CPU/GPU only useful for benchmarking and mempool geometry.",
            coinbase_funnel_status="requires_coinbase_btc_deposit_address_or_conversion_to_base_usdc",
            activation_status="not_activated",
            expected_value_status="blocked_until_hashrate_power_cost_and_pool_threshold_known",
            blockers=tuple(base_blockers + ["no_btc_deposit_address_in_repo", "no_asic_hashrate_evidence"]),
            emulation_advantage=(
                "block-template fee surface modeling",
                "difficulty adjustment window simulation",
                "pool latency and stale-rate prediction",
            ),
            next_actions=(
                "provide BTC deposit address from Coinbase or self-custody wallet",
                "provide owned ASIC hashrate/watts or keep as signal-only route",
                "run live mempool/difficulty signal collector",
            ),
        ),
        MiningRoute(
            route_id="monero_randomx_cpu",
            asset="XMR",
            pow_algorithm="RandomX",
            compute_fit="CPU-oriented and memory-heavy; feasible for owned CPU experiments.",
            coinbase_funnel_status="not_direct_to_existing_base_usdc_address",
            activation_status="not_activated",
            expected_value_status="blocked_until_wallet_pool_power_cost_and_exchange_route_known",
            blockers=tuple(base_blockers + usdc_blocker + ["no_xmr_wallet_or_pool_config", "coinbase_direct_xmr_route_not_verified"]),
            emulation_advantage=(
                "CPU cache/memory trace modeling",
                "owned-hardware thermal scheduling",
                "pool payout threshold planning",
            ),
            next_actions=(
                "choose a legal owned-hardware CPU mining pool and wallet",
                "verify whether proceeds can be converted to USDC/Base without manual trading",
                "benchmark RandomX with official miner only after manual approval",
            ),
        ),
        MiningRoute(
            route_id="litecoin_dogecoin_scrypt",
            asset="LTC/DOGE",
            pow_algorithm="Scrypt merged-mining ecosystem",
            compute_fit="ASIC-class route; local machine is not competitive.",
            coinbase_funnel_status="requires_asset_specific_coinbase_deposit_address",
            activation_status="not_activated",
            expected_value_status="blocked_until_asic_or_pool_contract_exists",
            blockers=tuple(base_blockers + ["no_ltc_or_doge_deposit_address_in_repo", "no_scrypt_asic_evidence"]),
            emulation_advantage=(
                "pool payout and merged-mining route comparison",
                "deposit-network safety checks",
            ),
            next_actions=(
                "verify Coinbase asset/network support before any deposit",
                "provide scrypt ASIC economics if available",
            ),
        ),
        MiningRoute(
            route_id="gpu_pow_altcoin_to_usdc",
            asset="GPU-PoW altcoin",
            pow_algorithm="coin-specific GPU PoW",
            compute_fit="potentially compatible with owned GPU, but profitability and exchange route vary.",
            coinbase_funnel_status="indirect_convert_to_base_usdc_required",
            activation_status="not_activated",
            expected_value_status="blocked_until_coin_pool_exchange_and_power_inputs_known",
            blockers=tuple(base_blockers + usdc_blocker + ["no_target_gpu_pow_coin_selected", "no_exchange_conversion_route_verified"]),
            emulation_advantage=(
                "GPU telemetry and kernel scheduling",
                "market/difficulty rotation map",
                "sell-signal generation rather than blind mining",
            ),
            next_actions=(
                "select a specific public GPU-PoW coin with legal miner and pool",
                "verify conversion route into USDC on Base/Coinbase",
                "compare expected mining revenue against selling x402 proof services",
            ),
        ),
    ]


def build_mining_funding_lab(payload: Mapping[str, Any] | None = None) -> dict[str, Any]:
    # Math: lab output is a route map R plus policy predicate P; activation is
    # permitted only when P and route-specific EV/deposit predicates pass.
    active = dict(payload or {})
    project_root = project_root_from_workspace(active.get("workspace", Path(__file__).resolve().parents[1]))
    output_root = Path(active.get("output_root") or project_root / ".benchmarks" / "mining_funding_lab").resolve()
    active_run_id = run_id()
    run_root = output_root / active_run_id
    own_hardware_confirmed = bool(active.get("own_hardware_confirmed", False))
    receive = load_x402_receive_address(project_root)
    local_benchmark = benchmark_sha256d(float(active.get("benchmark_seconds", 0.15))) if bool(active.get("run_local_hash_benchmark", True)) else {"skipped": True}
    difficulty = active.get("bitcoin_difficulty", None)
    probability = bitcoin_success_probability(
        float(local_benchmark.get("hashrate_hs", 0.0) if isinstance(local_benchmark, Mapping) else 0.0),
        float(active.get("probability_window_seconds", 86400)),
        float(difficulty) if difficulty is not None else None,
    )
    routes = [route.summary() for route in route_candidates(receive, own_hardware_confirmed=own_hardware_confirmed)]
    forbidden = provider_policy()["forbidden_compute_classes"]
    policy_blockers = [] if own_hardware_confirmed else ["activation_requires_explicit_owned_hardware_confirmation"]
    viable_routes = [
        route for route in routes
        if not route["blockers"] and route["expected_value_status"] == "positive_expected_value"
    ]
    signal_products = [
        {
            "capability_id": "funding.mining_signal_lab",
            "product": "proof-backed mining route map",
            "x402_price_suggestion": "$0.004",
            "buyer": "agents deciding whether to mine, pool, or buy x402 compute instead",
        },
        {
            "capability_id": "capital.confirmed_ground_catalog",
            "product": "public state/difficulty/mempool signal packet",
            "x402_price_suggestion": "$0.003",
            "buyer": "agents needing current protocol geometry",
        },
    ]
    summary = {
        "schema": SCHEMA,
        "kind": "mining_funding_lab_run",
        "run_id": active_run_id,
        "created_at": utc_now(),
        "workspace": str(project_root),
        "run_root": str(run_root),
        "source_references": list(SOURCE_REFERENCES),
        "status": "signal_map_ready_mining_not_activated",
        "policy": {
            "own_hardware_confirmed": own_hardware_confirmed,
            "activation_allowed": own_hardware_confirmed and bool(viable_routes),
            "policy_blockers": policy_blockers,
            "provider_policy": provider_policy(),
            "spend_trade_or_key_export_attempted": False,
            "unauthorized_compute_attempted": False,
            "free_tier_mining_attempted": False,
        },
        "pow_entropy_boundary": pow_entropy_boundary(),
        "coinbase_x402_receive": receive,
        "local_hash_benchmark": local_benchmark,
        "bitcoin_probability_model": probability,
        "routes": routes,
        "viable_route_count": len(viable_routes),
        "x402_funnel": {
            "target_asset": "USDC",
            "target_network": "Base / eip155:8453",
            "pay_to": receive.get("address", ""),
            "status": "ready_for_usdc_base_receipts" if receive.get("valid_x402_usdc_base_receive") else "blocked_missing_valid_receive",
            "mined_asset_funnel": "mined coin -> verified supported deposit/self-custody -> conversion to Base USDC -> x402 receive address",
            "direct_mining_to_existing_address": "blocked unless the mined asset is exactly USDC on Base, which PoW mining is not",
        },
        "signal_products": signal_products,
        "next_actions": [
            "Do not mine on GitHub Actions, Codespaces, Cloudflare Workers, or any unowned machine.",
            "Use the lab to sell mining/protocol geometry as x402 signal first; commodity mining has low or negative EV without owned efficient hardware.",
            "If activating mining, provide: target coin, owned hardware confirmation, hashrate, watts, electricity cost, pool, payout threshold, and a supported deposit route.",
            "Before any Coinbase deposit, verify asset and network in Coinbase's current supported-assets page/account UI.",
        ],
    }
    summary["evidence_digest"] = digest_payload(summary, size=32)
    summary_path = run_root / "summary.json"
    latest_path = output_root / "latest_summary.json"
    distribution_path = project_root / "A_Infra" / "distribution" / "mining_funding_lab.json"
    write_json(summary_path, summary)
    write_json(latest_path, summary)
    write_json(distribution_path, summary)
    summary["summary_path"] = str(summary_path)
    summary["latest_summary_path"] = str(latest_path)
    summary["distribution_path"] = str(distribution_path)
    return summary


def main(argv: Sequence[str] | None = None) -> int:
    # Math: CLI emits a funding/mining signal map; exit 0 means map produced,
    # not that mining activation is profitable or permitted.
    parser = argparse.ArgumentParser(description="Build a lawful mining-to-x402 funding route map.")
    parser.add_argument("--workspace", default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument("--output-root", default=None)
    parser.add_argument("--own-hardware-confirmed", action="store_true")
    parser.add_argument("--skip-local-hash-benchmark", action="store_true")
    parser.add_argument("--benchmark-seconds", type=float, default=0.15)
    parser.add_argument("--bitcoin-difficulty", type=float, default=None)
    args = parser.parse_args(argv)
    summary = build_mining_funding_lab(
        {
            "workspace": args.workspace,
            "output_root": args.output_root,
            "own_hardware_confirmed": args.own_hardware_confirmed,
            "run_local_hash_benchmark": not bool(args.skip_local_hash_benchmark),
            "benchmark_seconds": args.benchmark_seconds,
            "bitcoin_difficulty": args.bitcoin_difficulty,
        }
    )
    print(json.dumps(jsonable({
        "run_id": summary["run_id"],
        "status": summary["status"],
        "viable_route_count": summary["viable_route_count"],
        "activation_allowed": summary["policy"]["activation_allowed"],
        "policy_blockers": summary["policy"]["policy_blockers"],
        "x402_funnel_status": summary["x402_funnel"]["status"],
        "evidence_digest": summary["evidence_digest"],
        "summary_path": summary["summary_path"],
        "distribution_path": summary["distribution_path"],
    }), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
