from __future__ import annotations

"""Public RPC quorum collector for zero-cash ground formation.

This module turns no-auth EVM RPC reads into confirmed navigational-capital
grounds. It deliberately does not sign, spend, trade, deploy, or create an
account; it only reads public chain state and asks the navigational capital
engine to confirm independent evidence.
"""

import argparse
import hashlib
import json
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from navigational_capital_engine import run_navigational_capital_engine


SCHEMA = "intelligent_emulation.public_rpc_quorum_collector.v1"
DEFAULT_CHAIN_ID = 8453
DEFAULT_NETWORK = "base"
DEFAULT_RPC_URLS: tuple[str, ...] = (
    "https://base-rpc.publicnode.com",
    "https://1rpc.io/base",
    "https://base.llamarpc.com",
)

RpcTransport = Callable[[str, str, Sequence[Any], float], Any]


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
    """Compute C(x)=canonical JSON(J(x)); equal public states get equal bytes."""
    return json.dumps(jsonable(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=repr)


def digest_payload(value: Any, *, size: int = 16) -> str:
    """Compute d(x)=BLAKE2b(C(x)); d is the finite address of evidence x."""
    return hashlib.blake2b(canonical_json(value).encode("utf-8"), digest_size=size).hexdigest()


def utc_now() -> str:
    """Return UTC wall time; proof identity is carried by content digests."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def parse_hex_int(value: Any) -> int:
    """Parse n from hex or decimal string; mathematically n in N."""
    if isinstance(value, int):
        return max(0, value)
    text = str(value or "0").strip()
    if text.lower().startswith("0x"):
        return int(text, 16)
    return int(text or "0")


def to_block_hex(block_number: int) -> str:
    """Encode n as the Ethereum block coordinate 0x%x."""
    return hex(max(0, int(block_number)))


def load_rpc_urls_from_config(config_path: str | Path) -> list[str]:
    """Read RPC URL vector U=[primary]+fallbacks from extraction config."""
    try:
        data = json.loads(Path(config_path).read_text(encoding="utf-8"))
    except Exception:
        return []
    network = data.get("network", {}) if isinstance(data, Mapping) else {}
    if not isinstance(network, Mapping):
        return []
    urls: list[str] = []
    primary = str(network.get("rpc_url") or "").strip()
    if primary:
        urls.append(primary)
    fallback = network.get("fallback_rpc_urls", [])
    if isinstance(fallback, list):
        urls.extend(str(item).strip() for item in fallback if str(item).strip())
    return dedupe_urls(urls)


def dedupe_urls(urls: Sequence[str]) -> list[str]:
    """Return ordered support set supp(U) without duplicate endpoint strings."""
    seen: set[str] = set()
    unique: list[str] = []
    for url in urls:
        text = str(url or "").strip()
        if text and text not in seen:
            seen.add(text)
            unique.append(text)
    return unique


def default_rpc_transport(endpoint: str, method: str, params: Sequence[Any], timeout: float) -> Any:
    """Call JSON-RPC f(endpoint,method,params) and return result or raise."""
    payload = {
        "jsonrpc": "2.0",
        "id": digest_payload({"endpoint": endpoint, "method": method, "params": list(params), "t": time.time_ns()}, size=6),
        "method": method,
        "params": list(params),
    }
    request = urllib.request.Request(
        endpoint,
        data=canonical_json(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "Intelligent-Emulation-Public-Quorum/1.0",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=max(0.1, float(timeout))) as response:
        body = json.loads(response.read().decode("utf-8"))
    if not isinstance(body, Mapping):
        raise ValueError("non_object_json_rpc_response")
    if body.get("error"):
        raise ValueError(f"json_rpc_error:{digest_payload(body.get('error'), size=10)}")
    return body.get("result")


def rpc_probe(
    endpoint: str,
    method: str,
    params: Sequence[Any],
    *,
    timeout: float,
    rpc_transport: RpcTransport | None = None,
) -> dict[str, Any]:
    """Evaluate one read-only RPC probe; failure is evidence, not hidden."""
    transport = rpc_transport or default_rpc_transport
    started = time.perf_counter()
    try:
        result = transport(endpoint, method, params, timeout)
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 3)
        return {
            "endpoint": endpoint,
            "method": method,
            "params_digest": digest_payload(list(params), size=10),
            "ok": True,
            "elapsed_ms": elapsed_ms,
            "result": result,
            "result_digest": digest_payload(result, size=24),
        }
    except urllib.error.HTTPError as exc:
        text = exc.read().decode("utf-8", errors="replace")
        return {
            "endpoint": endpoint,
            "method": method,
            "params_digest": digest_payload(list(params), size=10),
            "ok": False,
            "status": int(exc.code),
            "error_type": "HTTPError",
            "error_digest": digest_payload(text, size=16),
        }
    except Exception as exc:
        return {
            "endpoint": endpoint,
            "method": method,
            "params_digest": digest_payload(list(params), size=10),
            "ok": False,
            "status": 0,
            "error_type": type(exc).__name__,
            "error_digest": digest_payload(str(exc), size=16),
        }


def select_stable_block(latest_numbers: Sequence[int], *, finality_lag: int) -> int:
    """Select b=max(0,min(latest_i)-lag) to avoid latest-head skew."""
    if not latest_numbers:
        return 0
    return max(0, min(int(item) for item in latest_numbers) - max(0, int(finality_lag)))


def normalize_block_result(result: Mapping[str, Any], *, chain_id: int, network: str) -> dict[str, Any]:
    """Project block JSON to invariant coordinate B=(number,hash,roots,time)."""
    number = parse_hex_int(result.get("number"))
    return {
        "chain_id": int(chain_id),
        "network": str(network),
        "number": number,
        "number_hex": to_block_hex(number),
        "hash": str(result.get("hash") or ""),
        "parentHash": str(result.get("parentHash") or ""),
        "stateRoot": str(result.get("stateRoot") or ""),
        "receiptsRoot": str(result.get("receiptsRoot") or ""),
        "transactionsRoot": str(result.get("transactionsRoot") or ""),
        "timestamp": str(result.get("timestamp") or ""),
    }


def observation_from_block_probe(probe: Mapping[str, Any], *, chain_id: int, network: str) -> dict[str, Any] | None:
    """Map a successful block probe p to observation o for NCE confirmation."""
    if not probe.get("ok") or not isinstance(probe.get("result"), Mapping):
        return None
    normalized = normalize_block_result(probe["result"], chain_id=chain_id, network=network)
    if not normalized["hash"]:
        return None
    equivalence_key = f"eip155:{chain_id}.block.{normalized['number']}.{normalized['hash'].lower()}"
    return {
        "source_id": "rpc_" + digest_payload(str(probe.get("endpoint") or ""), size=6),
        "endpoint": str(probe.get("endpoint") or ""),
        "source_kind": "evm_public_rpc",
        "consensus": "cryptographic",
        "equivalence_key": equivalence_key,
        "response": normalized,
    }


def build_saleable_ground_packet(summary: Mapping[str, Any], *, capability_id: str = "capital.confirmed_ground_catalog") -> dict[str, Any]:
    """Build buyer packet G where each confirmed ground is a priced coordinate."""
    nce = summary.get("navigational_capital", {}) if isinstance(summary.get("navigational_capital"), Mapping) else {}
    confirmed = nce.get("confirmed_grounds", []) if isinstance(nce.get("confirmed_grounds"), list) else []
    grounds = [
        {
            "equivalence_key": str(item.get("equivalence_key") or ""),
            "independent_source_count": int(item.get("independent_source_count") or 0),
            "confirmation_digest": str(item.get("confirmation_digest") or ""),
            "consensus_classes": list(item.get("consensus_classes", [])) if isinstance(item.get("consensus_classes"), list) else [],
        }
        for item in confirmed
    ]
    packet = {
        "schema": "intelligent_emulation.saleable_ground_packet.v1",
        "capability_id": capability_id,
        "offer": "confirmed public on-chain ground lookup for buyer agents",
        "resource_hint": f"/v1/x402/call/{capability_id}",
        "ground_count": len(grounds),
        "grounds": grounds,
        "acceptance_rule": "buyer accepts only when receipt.proof.proven == true and independent_source_count >= 2",
    }
    packet["packet_digest"] = digest_payload(packet, size=24)
    return packet


def read_json(path: str | Path) -> dict[str, Any] | None:
    """Read optional JSON object; absent/invalid coordinates map to None."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return None
    return dict(data) if isinstance(data, Mapping) else None


def project_root_from_workspace(workspace: str | Path) -> Path:
    """Map A_Infra coordinate to project root by parent projection."""
    root = Path(workspace).resolve()
    return root.parent if root.name == "A_Infra" else root


def confirmed_grounds_from_summary(summary: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Extract confirmed grounds from either quorum summary or raw NCE summary."""
    nce = summary.get("navigational_capital", summary) if isinstance(summary.get("navigational_capital", summary), Mapping) else {}
    confirmed = nce.get("confirmed_grounds", []) if isinstance(nce.get("confirmed_grounds"), list) else []
    return [dict(item) for item in confirmed if isinstance(item, Mapping)]


def load_confirmed_ground_catalog(payload: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Load saleable confirmed grounds C from local proof artifacts."""
    active = dict(payload or {})
    root = project_root_from_workspace(active.get("workspace") or Path(__file__).resolve().parents[1])
    paths = [Path(item) for item in active.get("summary_paths", []) if str(item).strip()]
    if not paths or bool(active.get("include_default_paths", False)):
        paths.extend(
            [
                root / ".benchmarks" / "public_rpc_quorum" / "latest_summary.json",
                root / ".benchmarks" / "navigational_capital_live" / "navigational_capital_summary.json",
            ]
        )
    sources: list[dict[str, Any]] = []
    ground_records: list[dict[str, Any]] = []
    seen: set[str] = set()
    for path in paths:
        data = read_json(path)
        if data is None:
            continue
        grounds = confirmed_grounds_from_summary(data)
        for ground in grounds:
            key = str(ground.get("confirmation_digest") or ground.get("equivalence_key") or digest_payload(ground, size=12))
            if key in seen:
                continue
            seen.add(key)
            ground_records.append(
                {
                    "equivalence_key": str(ground.get("equivalence_key") or ""),
                    "status": str(ground.get("status") or "confirmed"),
                    "independent_source_count": int(ground.get("independent_source_count") or 0),
                    "required_confirmations": int(ground.get("required_confirmations") or 2),
                    "source_ids": list(ground.get("source_ids", [])) if isinstance(ground.get("source_ids"), list) else [],
                    "confirmation_digest": str(ground.get("confirmation_digest") or ""),
                    "consensus_classes": list(ground.get("consensus_classes", [])) if isinstance(ground.get("consensus_classes"), list) else [],
                }
            )
        sources.append(
            {
                "path": str(path),
                "status": str(data.get("status") or ""),
                "confirmed_ground_count": len(grounds),
                "evidence_digest": str(data.get("evidence_digest") or data.get("navigational_capital", {}).get("evidence_digest") or ""),
                "file_digest": digest_payload(data, size=24),
            }
        )
    basis = {"sources": sources, "grounds": ground_records}
    summary: dict[str, Any] = {
        "schema": "intelligent_emulation.confirmed_ground_catalog.v1",
        "created_at": utc_now(),
        "status": "ready" if ground_records else "empty",
        "workspace": str(root),
        "source_count": len(sources),
        "sources": sources,
        "confirmed_ground_count": len(ground_records),
        "confirmed_grounds": ground_records,
        "saleable_ground_packet": {},
        "non_claims": [
            "This catalog sells confirmed proof coordinates, not private data.",
            "A ground with fewer than two independent sources is not included.",
            "Economic value is only proven by buyer settlement evidence.",
        ],
        "no_human_loop_policy": {
            "read_only_local_artifacts": True,
            "spend_trade_or_key_export_attempted": False,
            "account_creation_attempted": False,
            "external_outreach_attempted": False,
        },
        "evidence_digest": digest_payload(basis, size=32),
    }
    summary["saleable_ground_packet"] = build_saleable_ground_packet({"navigational_capital": {"confirmed_grounds": ground_records}})
    output_root = active.get("output_root")
    if output_root:
        out = Path(str(output_root))
        out.mkdir(parents=True, exist_ok=True)
        (out / "confirmed_ground_catalog.json").write_text(canonical_json(summary) + "\n", encoding="utf-8")
        (out / "latest_catalog.json").write_text(canonical_json(summary) + "\n", encoding="utf-8")
    return summary


def collect_public_rpc_quorum(
    payload: Mapping[str, Any] | None = None,
    *,
    rpc_transport: RpcTransport | None = None,
) -> dict[str, Any]:
    """Run quorum Q: latest_i -> stable block b -> block_i(b) -> NCE."""
    active = dict(payload or {})
    chain_id = int(active.get("chain_id") or DEFAULT_CHAIN_ID)
    network = str(active.get("network") or DEFAULT_NETWORK)
    timeout = float(active.get("timeout_seconds") or 10.0)
    min_confirmations = max(2, int(active.get("min_confirmations") or 2))
    finality_lag = max(0, int(active.get("finality_lag_blocks") or 2))

    config_urls = load_rpc_urls_from_config(active["config_path"]) if active.get("config_path") else []
    rpc_urls = dedupe_urls(
        [str(item) for item in active.get("rpc_urls", []) if str(item).strip()]
        or config_urls
        or list(DEFAULT_RPC_URLS)
    )
    max_sources = max(min_confirmations, int(active.get("max_sources") or len(rpc_urls) or min_confirmations))
    active_urls = rpc_urls[:max_sources]

    latest_probes = [rpc_probe(url, "eth_blockNumber", [], timeout=timeout, rpc_transport=rpc_transport) for url in active_urls]
    latest_numbers = [parse_hex_int(probe.get("result")) for probe in latest_probes if probe.get("ok")]
    requested_block = active.get("block_number")
    target_block = parse_hex_int(requested_block) if requested_block is not None else select_stable_block(latest_numbers, finality_lag=finality_lag)

    block_probes = [
        rpc_probe(url, "eth_getBlockByNumber", [to_block_hex(target_block), False], timeout=timeout, rpc_transport=rpc_transport)
        for url in active_urls
    ]
    observations = [
        observation
        for observation in (
            observation_from_block_probe(probe, chain_id=chain_id, network=network)
            for probe in block_probes
        )
        if observation is not None
    ]
    nce_payload = {
        "objective": "form no-auth public RPC quorum ground",
        "observations": observations,
        "min_confirmations": min_confirmations,
        "max_depth": int(active.get("max_depth") or 4),
        "bridge_threshold": float(active.get("bridge_threshold") or 0.72),
    }
    nce_summary = run_navigational_capital_engine(nce_payload)
    blockers = [
        blocker
        for blocker, active_blocker in (
            ("no_rpc_urls_available", not active_urls),
            ("no_latest_block_probe_succeeded", not latest_numbers),
            ("target_block_unavailable", target_block <= 0),
            ("insufficient_successful_block_observations", len(observations) < min_confirmations),
            ("no_confirmed_ground_from_quorum", int(nce_summary.get("confirmed_ground_count") or 0) < 1),
        )
        if active_blocker
    ]
    summary_basis = {
        "chain_id": chain_id,
        "network": network,
        "target_block": target_block,
        "latest_probe_digests": [probe.get("result_digest") or probe.get("error_digest") for probe in latest_probes],
        "block_probe_digests": [probe.get("result_digest") or probe.get("error_digest") for probe in block_probes],
        "nce_evidence_digest": nce_summary.get("evidence_digest"),
        "blockers": blockers,
    }
    summary: dict[str, Any] = {
        "schema": SCHEMA,
        "created_at": utc_now(),
        "status": "confirmed" if not blockers else "blocked",
        "chain_id": chain_id,
        "network": network,
        "rpc_url_count": len(active_urls),
        "target_block": target_block,
        "target_block_hex": to_block_hex(target_block),
        "min_confirmations": min_confirmations,
        "latest_probes": latest_probes,
        "block_probes": block_probes,
        "observation_count": len(observations),
        "observations": observations,
        "navigational_capital": nce_summary,
        "confirmed_ground_count": int(nce_summary.get("confirmed_ground_count") or 0),
        "saleable_ground_packet": {},
        "blockers": blockers,
        "non_claims": [
            "Public RPC agreement proves a confirmed observation coordinate, not future price movement.",
            "Failed RPC endpoints are retained as blocker evidence rather than hidden.",
            "No key, spend, deployment, account creation, or trade is attempted by this collector.",
        ],
        "no_human_loop_policy": {
            "read_only_public_rpc": True,
            "spend_trade_or_key_export_attempted": False,
            "account_creation_attempted": False,
            "external_outreach_attempted": False,
        },
        "evidence_digest": digest_payload(summary_basis, size=32),
    }
    summary["saleable_ground_packet"] = build_saleable_ground_packet(summary)

    output_root = active.get("output_root")
    if output_root:
        out = Path(str(output_root))
        out.mkdir(parents=True, exist_ok=True)
        (out / "public_rpc_quorum_summary.json").write_text(canonical_json(summary) + "\n", encoding="utf-8")
        (out / "latest_summary.json").write_text(canonical_json(summary) + "\n", encoding="utf-8")

    return summary


def main(argv: Sequence[str] | None = None) -> int:
    """CLI: parse public-RPC quorum options and emit canonical JSON summary."""
    parser = argparse.ArgumentParser(description="Collect no-auth public RPC quorum grounds")
    parser.add_argument("--config", default="", help="Optional Coinbase extraction_config.json path")
    parser.add_argument("--rpc-url", action="append", default=[], help="Public RPC URL; may be repeated")
    parser.add_argument("--block-number", default="", help="Exact block number in decimal or hex")
    parser.add_argument("--output-root", default="", help="Directory for quorum artifacts")
    parser.add_argument("--min-confirmations", type=int, default=2)
    parser.add_argument("--finality-lag-blocks", type=int, default=2)
    parser.add_argument("--timeout-seconds", type=float, default=10.0)
    args = parser.parse_args(argv)
    payload: dict[str, Any] = {
        "rpc_urls": args.rpc_url,
        "min_confirmations": args.min_confirmations,
        "finality_lag_blocks": args.finality_lag_blocks,
        "timeout_seconds": args.timeout_seconds,
    }
    if args.config:
        payload["config_path"] = args.config
    if args.block_number:
        payload["block_number"] = args.block_number
    if args.output_root:
        payload["output_root"] = args.output_root
    summary = collect_public_rpc_quorum(payload)
    print(canonical_json(summary))
    return 0 if summary["status"] == "confirmed" else 2


if __name__ == "__main__":
    raise SystemExit(main())
