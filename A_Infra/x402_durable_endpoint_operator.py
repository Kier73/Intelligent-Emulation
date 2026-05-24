from __future__ import annotations

"""Continuous operator for the Virtual Layer public x402 endpoint.

The operator keeps the durable endpoint problem as a finite state machine:
public origin, x402 manifest, payment requirement, funded settlement evidence,
Bazaar indexing, and funding-search leads.  It writes a public MathByte/byte
model that the HTTP service can expose at /v1/public-endpoint-model.
"""

import argparse
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

from x402_bazaar_launch import (
    cloudflared_command,
    find_cloudflared,
    readiness_summary,
    run_requirement_capture,
    run_settlement_capture,
    service_command,
    service_environment,
    wait_for_readiness,
    wait_for_tunnel_url,
)


SCHEMA = "intelligent_emulation.x402_durable_endpoint_operator.v1"
PUBLIC_ENDPOINT_MODEL_SCHEMA = "intelligent_emulation.virtual_layer_public_endpoint_model.v1"
DEFAULT_CAPABILITY_ID = "emulation.geometric_fast_forward"
DEFAULT_OUTPUT_ROOT = ".benchmarks/x402_durable_endpoint_operator"
TRYCLOUDFLARE_RE = re.compile(r"https://[A-Za-z0-9-]+\.trycloudflare\.com/?$")
LAUNCH_PACKET_RELATIVES = (
    ".benchmarks/x402_bazaar_launch/latest_x402_bazaar_launch.json",
    ".benchmarks/x402_bazaar_launch_requirement_probe/latest_x402_bazaar_launch.json",
    ".benchmarks/x402_bazaar_launch_live_probe/latest_x402_bazaar_launch.json",
)


def jsonable(value: Any) -> Any:
    # Math: every runtime carrier is projected into finite JSON coordinates
    # before hashing, so equal operator states have equal byte identities.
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


def public_safe_value(value: Any) -> Any:
    # Math: public projection P removes machine-local coordinates while
    # preserving proof identity fields. P(path) is a relative evidence pointer
    # when the project root segment is visible, otherwise only basename(path).
    if isinstance(value, Mapping):
        return {str(key): public_safe_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [public_safe_value(item) for item in value]
    if isinstance(value, Path):
        return public_path_ref(str(value))
    if isinstance(value, str):
        return public_path_ref(value)
    return value


def public_path_ref(value: str) -> str:
    # Math: local path suppression is a quotient map over filesystem strings:
    # all absolute machine prefixes collapse to a repo-relative or basename ref.
    text = str(value)
    if "://" in text and not text.lower().startswith("file://"):
        return text
    normalized = text.replace("\\", "/")
    marker = "Intelligent Emulation/"
    if marker in normalized:
        return normalized.split(marker, 1)[1]
    if re.match(r"^[A-Za-z]:/", normalized) or normalized.startswith("/Users/") or "/Users/" in normalized:
        return Path(normalized).name
    return text


def canonical_json(value: Any) -> str:
    # Math: canonical JSON J(x) is the byte normal form used for endpoint
    # state hashing and MathByte model encoding.
    return json.dumps(jsonable(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=repr)


def digest_payload(value: Any, *, size: int = 24) -> str:
    # Math: BLAKE2b(J(x)) compresses the finite endpoint state into a stable
    # address coordinate without publishing hidden runtime state.
    return hashlib.blake2b(canonical_json(value).encode("utf-8"), digest_size=size).hexdigest()


def utc_now() -> str:
    # Math: timestamps order observations; state identity still comes from the
    # content digest rather than wall-clock time.
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def workspace_root_from(workspace: str | Path | None = None) -> Path:
    # Math: A_Infra is a subsystem coordinate; its parent is the project root
    # that owns .benchmarks, x402, Coinbase, and distribution artifacts.
    root = Path(workspace or Path(__file__).resolve().parents[1]).resolve()
    return root.parent if root.name == "A_Infra" else root


def read_json(path: str | Path) -> dict[str, Any] | None:
    # Math: optional artifacts are partial coordinates; missing or malformed
    # files map to None so one absent proof cannot collapse the operator.  The
    # UTF-8-SIG decoder quotients BOM and no-BOM encodings into the same JSON
    # vector, preventing stale fallback coordinates from winning accidentally.
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except Exception:
        return None
    return dict(data) if isinstance(data, Mapping) else None


def write_json(path: str | Path, payload: Mapping[str, Any]) -> None:
    # Math: writing persists the exact finite vector whose digest is carried in
    # the operator summary and public endpoint model.
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(jsonable(payload), indent=2, sort_keys=True) + "\n", encoding="utf-8")


def latest_json_signal(root: Path, relative: str) -> dict[str, Any]:
    # Math: a latest-json signal is a pair (present, digest); digest binds the
    # file contents while the summary keeps the public packet compact.
    path = root / relative
    data = read_json(path)
    if data is None:
        return {"present": False, "relative_path": relative, "path": str(path)}
    return {
        "present": True,
        "relative_path": relative,
        "path": str(path),
        "status": str(data.get("status") or data.get("mode") or ""),
        "ready_for_live_market": bool(data.get("ready_for_live_market", False)),
        "valid_live_settlement": bool(data.get("valid_live_settlement", False)),
        "manifest_reachable": bool(data.get("readiness", {}).get("manifest_reachable")) if isinstance(data.get("readiness"), Mapping) else bool(data.get("manifest_reachable", False)),
        "resource_count": int(data.get("readiness", {}).get("resource_count") or data.get("resource_count") or 0) if isinstance(data.get("readiness"), Mapping) or "resource_count" in data else 0,
        "evidence_digest": str(data.get("evidence_digest") or data.get("check_digest") or data.get("requirement_digest") or ""),
        "file_digest": digest_payload(data, size=24),
    }


def byte_entropy(data: bytes) -> float:
    # Math: Shannon entropy H=-sum(p_i log2 p_i) measures the spread of byte
    # symbols in the public endpoint state canvas.
    if not data:
        return 0.0
    counts: dict[int, int] = {}
    for byte in data:
        counts[byte] = counts.get(byte, 0) + 1
    total = float(len(data))
    return -sum((count / total) * math.log2(count / total) for count in counts.values())


def byte_profile(data: bytes) -> dict[str, Any]:
    # Math: the byte profile is a low-dimensional projection of b in
    # {0..255}^n, enough for agents to compare endpoint state shape.
    zero_count = data.count(0)
    return {
        "byte_length": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "blake2b24": hashlib.blake2b(data, digest_size=24).hexdigest(),
        "unique_byte_count": len(set(data)) if data else 0,
        "zero_ratio": round((zero_count / len(data)) if data else 0.0, 9),
        "byte_entropy": round(byte_entropy(data), 9),
        "first_32_hex": data[:32].hex(),
    }


def bitmasked_geometric_product(left_mask: int, right_mask: int, *, basis_bits: int = 5, negative_metric_bit: int = 4) -> dict[str, Any]:
    # Math: Versor Eq. 16-19 maps blade product e_i e_j to k=i XOR j and
    # sign=(-1)^swaps times the metric contraction of repeated negative bits.
    left = int(left_mask)
    right = int(right_mask)
    target = left ^ right
    swaps = 0
    for bit in range(int(basis_bits)):
        if (right >> bit) & 1:
            higher_mask = ~((1 << (bit + 1)) - 1)
            swaps += int((left & higher_mask).bit_count())
    sign = -1 if swaps % 2 else 1
    intersection = left & right
    metric_weight = -1 if ((intersection >> int(negative_metric_bit)) & 1) else 1
    return {
        "left_mask": left,
        "right_mask": right,
        "target_mask": target,
        "swap_count": swaps,
        "sign": sign * metric_weight,
        "metric_weight": metric_weight,
    }


def _norm(values: Sequence[float]) -> float:
    # Math: Euclidean norm ||v||_2 is the square root of the vector self-dot
    # product; the epsilon floor prevents zero-division in empty states.
    return max(math.sqrt(sum(float(item) * float(item) for item in values)), 1e-12)


def versor_endpoint_projection(state: Mapping[str, Any], plan: Mapping[str, Any], funding_search: Mapping[str, Any]) -> dict[str, Any]:
    # Math: endpoint readiness becomes a bounded vector v; conformal lifting
    # uses K(x)=x+0.5||x||^2 e_inf+e_o, and cosine alignment scores v against
    # the ideal fully-funded endpoint vector.
    readiness = state.get("readiness", {}) if isinstance(state.get("readiness"), Mapping) else {}
    requirement = state.get("payment_requirement", {}) if isinstance(state.get("payment_requirement"), Mapping) else {}
    settlement = state.get("settlement", {}) if isinstance(state.get("settlement"), Mapping) else {}
    bazaar = state.get("bazaar", {}) if isinstance(state.get("bazaar"), Mapping) else {}
    public_base_url = str(state.get("public_base_url") or "")
    durable_mode = str(plan.get("durability_mode") or "")
    funding_score = float(funding_search.get("top_score") or 0.0)
    resource_count = int(readiness.get("resource_count") or state.get("resource_count") or 0)
    vector = [
        1.0 if public_base_url.startswith("https://") else 0.0,
        1.0 if bool(readiness.get("manifest_reachable")) else min(1.0, resource_count / 32.0),
        min(1.0, resource_count / 32.0),
        1.0 if int(requirement.get("status") or 0) == 402 or bool(requirement.get("present")) else 0.0,
        1.0 if bool(settlement.get("valid_live_settlement")) else 0.0,
        1.0 if int(bazaar.get("indexed_count") or 0) > 0 else 0.0,
        min(1.0, max(0.0, funding_score)),
        1.0 if "token" in durable_mode or "external" in durable_mode else (0.5 if "quick" in durable_mode else 0.0),
    ]
    target = [1.0 for _ in vector]
    alignment = sum(a * b for a, b in zip(vector, target)) / (_norm(vector) * _norm(target))
    x = vector[:3]
    norm2 = sum(item * item for item in x)
    axis = [vector[3] + 1e-9, vector[4] + vector[5] + 1e-9, vector[6] + vector[7] + 1e-9]
    axis_norm = _norm(axis)
    unit_axis = [round(item / axis_norm, 9) for item in axis]
    theta = math.atan2(vector[4] + vector[6], vector[0] + vector[1] + 1e-9)
    rotor = [
        round(math.cos(theta / 2.0), 9),
        round(unit_axis[0] * math.sin(theta / 2.0), 9),
        round(unit_axis[1] * math.sin(theta / 2.0), 9),
        round(unit_axis[2] * math.sin(theta / 2.0), 9),
    ]
    return {
        "basis": "versor_inspired_Cl_4_1_endpoint_projection",
        "feature_names": [
            "public_https_origin",
            "manifest_reachable",
            "resource_density",
            "payment_requirement_visible",
            "funded_settlement_valid",
            "bazaar_indexed",
            "funding_search_score",
            "durability_score",
        ],
        "feature_vector": [round(item, 9) for item in vector],
        "conformal_lift": {
            "x": [round(item, 9) for item in x],
            "x_norm_squared": round(norm2, 9),
            "coordinates_e1_e2_e3_einf_eo": [round(x[0], 9), round(x[1], 9), round(x[2], 9), round(0.5 * norm2, 9), 1.0],
        },
        "rotor_proxy_wxyz": rotor,
        "alignment_to_funded_endpoint": round(max(0.0, min(1.0, alignment)), 9),
        "bitmasked_kernel_samples": [
            bitmasked_geometric_product(0b00001, 0b00010),
            bitmasked_geometric_product(0b10000, 0b10000),
            bitmasked_geometric_product(0b00101, 0b10010),
        ],
    }


def token_presence(env: Mapping[str, str]) -> dict[str, Any]:
    # Math: secret discovery is projected to booleans and source names only;
    # the token value never enters the public state vector.
    for key in ("VL_CLOUDFLARED_TOKEN", "CLOUDFLARED_TOKEN", "TUNNEL_TOKEN"):
        if str(env.get(key) or "").strip():
            return {"present": True, "source": key}
    for key in ("VL_CLOUDFLARED_TOKEN_FILE", "CLOUDFLARED_TOKEN_FILE", "TUNNEL_TOKEN_FILE"):
        path = str(env.get(key) or "").strip()
        if path and Path(path).expanduser().exists():
            return {"present": True, "source": key, "token_file": str(Path(path).expanduser())}
    return {"present": False, "source": ""}


def durable_tunnel_command(
    *,
    port: int,
    executable: str,
    token: bool = False,
    token_file: str = "",
    tunnel_name: str = "",
    config_file: str = "",
    redacted: bool = True,
) -> list[str]:
    # Math: a durable tunnel maps the fixed local origin L to a stable edge
    # route; token/config/name select the tunnel coordinate without changing L.
    command = [executable, "tunnel", "--no-autoupdate"]
    if config_file:
        command.extend(["--config", str(config_file)])
    command.append("run")
    command.extend(["--url", f"http://127.0.0.1:{int(port)}"])
    if token:
        command.extend(["--token", "${CLOUDFLARED_TOKEN}" if redacted else str(os.environ.get("VL_CLOUDFLARED_TOKEN") or os.environ.get("CLOUDFLARED_TOKEN") or os.environ.get("TUNNEL_TOKEN") or "")])
    if token_file:
        command.extend(["--token-file", str(token_file)])
    if tunnel_name:
        command.append(str(tunnel_name))
    return command


def is_quick_tunnel(public_base_url: str) -> bool:
    # Math: trycloudflare origins are random quick-tunnel coordinates, so they
    # prove reachability but not durable address identity.
    return bool(TRYCLOUDFLARE_RE.match(str(public_base_url or "").rstrip("/")))


def build_operator_plan(
    *,
    workspace: Path,
    port: int,
    public_base_url: str = "",
    env: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    # Math: the operator plan is a deployment graph: local service, tunnel
    # mapping, x402 settlement leg, and recurring funding-search loop.
    active_env = dict(env or os.environ)
    cloudflared = find_cloudflared(workspace)
    token = token_presence(active_env)
    tunnel_name = str(active_env.get("VL_CLOUDFLARED_TUNNEL") or active_env.get("CLOUDFLARED_TUNNEL") or "")
    tunnel_config = str(active_env.get("VL_CLOUDFLARED_CONFIG") or active_env.get("TUNNEL_CONFIG") or "")
    hostname = str(active_env.get("VL_PUBLIC_HOSTNAME") or active_env.get("TUNNEL_HOSTNAME") or "")
    base = str(public_base_url or active_env.get("VL_PUBLIC_BASE_URL") or "").rstrip("/")
    if not base and hostname:
        base = "https://" + hostname.strip().removeprefix("https://").removeprefix("http://").rstrip("/")
    if base and not is_quick_tunnel(base):
        mode = "external_stable_https_origin"
    elif token.get("present"):
        mode = "cloudflare_named_tunnel_token"
    elif tunnel_name or tunnel_config or hostname:
        mode = "cloudflare_named_tunnel_config"
    elif cloudflared:
        mode = "cloudflare_quick_tunnel"
    else:
        mode = "blocked_missing_public_origin"
    durable_command = durable_tunnel_command(
        port=port,
        executable=cloudflared or "cloudflared",
        token=bool(token.get("present") and not token.get("token_file")),
        token_file=str(token.get("token_file") or ""),
        tunnel_name=tunnel_name,
        config_file=tunnel_config,
        redacted=True,
    )
    return {
        "schema": SCHEMA,
        "kind": "durable_endpoint_operator_plan",
        "workspace": str(workspace),
        "durability_mode": mode,
        "stable_origin_expected": mode in {"external_stable_https_origin", "cloudflare_named_tunnel_token", "cloudflare_named_tunnel_config"},
        "public_base_url": base,
        "public_endpoint_model_route": "/v1/public-endpoint-model",
        "cloudflared_found": bool(cloudflared),
        "cloudflared_path": cloudflared,
        "tunnel_token": token,
        "tunnel_hostname": hostname,
        "service_command": service_command(port),
        "service_environment": service_environment(public_base_url=base or "${VL_PUBLIC_BASE_URL}"),
        "quick_tunnel_command": cloudflared_command(port, cloudflared or "cloudflared"),
        "durable_tunnel_command": durable_command,
        "requirement_capture_command": [
            sys.executable,
            str(workspace / "A_Infra" / "agent_market_settlement_capture.py"),
            "--base-url",
            "${VL_PUBLIC_BASE_URL}",
        ],
        "settlement_capture_command": [
            sys.executable,
            str(workspace / "A_Infra" / "agent_market_settlement_capture.py"),
            "--base-url",
            "${VL_PUBLIC_BASE_URL}",
            "--payment-signature-file",
            "payment_signature.json",
        ],
        "operator_loop_command": [
            sys.executable,
            str(workspace / "A_Infra" / "x402_durable_endpoint_operator.py"),
            "--loop",
            "--public-base-url",
            "${VL_PUBLIC_BASE_URL}",
        ],
    }


def payment_signature_candidates(workspace: Path, explicit: str = "") -> list[Path]:
    # Math: signature discovery is an ordered search over finite local
    # coordinates; the first existing coordinate feeds the settlement leg.
    candidates: list[Path] = []
    for raw in (
        explicit,
        os.environ.get("VL_X402_PAYMENT_SIGNATURE_FILE", ""),
        os.environ.get("PAYMENT_SIGNATURE_FILE", ""),
        "payment_signature.json",
        ".benchmarks/agent_market_settlement/payment_signature.json",
        "_private_ops/secrets/payment_signature.json",
    ):
        if str(raw or "").strip():
            path = Path(str(raw)).expanduser()
            candidates.append(path if path.is_absolute() else workspace / path)
    return candidates


def discover_payment_signature(workspace: Path, explicit: str = "") -> dict[str, Any]:
    # Math: the signature itself is never published; only existence, size, and
    # a digest of the file bytes enter the operator state.
    for path in payment_signature_candidates(workspace, explicit):
        if path.exists() and path.is_file():
            data = path.read_bytes()
            return {
                "present": True,
                "path": str(path),
                "byte_length": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
            }
    return {"present": False, "checked_paths": [str(path) for path in payment_signature_candidates(workspace, explicit)]}


def latest_public_base_url(workspace: Path, explicit: str = "") -> str:
    # Math: public origin selection is an ordered projection: explicit/env
    # coordinate, latest launch packet, then empty string when unobserved.
    direct = str(explicit or os.environ.get("VL_PUBLIC_BASE_URL") or "").rstrip("/")
    if direct:
        return direct
    latest_launch = latest_launch_packet(workspace)
    return str(latest_launch.get("public_base_url") or "").rstrip("/")


def latest_launch_packet(workspace: Path) -> dict[str, Any]:
    # Math: launch packet selection searches known Bazaar launch roots in
    # priority order so the newest live probe can seed the durable operator.
    for relative in LAUNCH_PACKET_RELATIVES:
        data = read_json(workspace / relative)
        if data and str(data.get("public_base_url") or "").strip():
            return data
    return read_json(workspace / LAUNCH_PACKET_RELATIVES[0]) or {}


def load_market_state(workspace: Path) -> dict[str, Any]:
    # Math: market state is the product of latest known readiness, settlement,
    # requirement, funding, and Bazaar discovery artifacts.
    return {
        "launch": latest_json_signal(workspace, ".benchmarks/x402_bazaar_launch/latest_x402_bazaar_launch.json"),
        "launch_requirement_probe": latest_json_signal(workspace, ".benchmarks/x402_bazaar_launch_requirement_probe/latest_x402_bazaar_launch.json"),
        "launch_live_probe": latest_json_signal(workspace, ".benchmarks/x402_bazaar_launch_live_probe/latest_x402_bazaar_launch.json"),
        "live_check": latest_json_signal(workspace, ".benchmarks/agent_market_live_check/latest_public_tunnel_check.json"),
        "market_posting": latest_json_signal(workspace, ".benchmarks/agent_market_live_check/latest_market_posting_check.json"),
        "payment_requirement": latest_json_signal(workspace, ".benchmarks/agent_market_settlement/latest_payment_requirement.json"),
        "settlement_evidence": latest_json_signal(workspace, ".benchmarks/agent_market_settlement/latest_settlement_evidence.json"),
        "funding_operations": latest_json_signal(workspace, ".benchmarks/funding_operations/latest_summary.json"),
        "funding_evidence_bundle": latest_json_signal(workspace, ".benchmarks/funding_evidence_bundle/latest_summary.json"),
        "opportunity_radar": latest_json_signal(workspace, ".benchmarks/opportunity_radar/latest_summary.json"),
    }


def html_title(text: str) -> str:
    # Math: title extraction is a lossy projection from fetched source bytes to
    # a short funding-source coordinate for the search packet.
    match = re.search(r"<title[^>]*>(.*?)</title>", text, flags=re.IGNORECASE | re.DOTALL)
    if not match:
        return ""
    title = re.sub(r"\s+", " ", match.group(1)).strip()
    return title[:160]


def probe_funding_source(url: str, *, timeout: float = 8.0) -> dict[str, Any]:
    # Math: external funding search is read-only URL sampling; the operator
    # stores status and content digest, not an account action or application.
    target = str(url or "").strip()
    if not target:
        return {"url": "", "checked": False, "reason": "empty_url"}
    try:
        request = urllib.request.Request(target, headers={"Accept": "text/html,application/json"})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read(512_000)
            status = int(response.status)
            content_type = str(response.headers.get("content-type") or "")
    except urllib.error.HTTPError as exc:
        raw = exc.read(4096)
        return {
            "url": target,
            "checked": True,
            "status": int(exc.code),
            "content_digest": hashlib.blake2b(raw, digest_size=16).hexdigest(),
            "reason": "http_error",
        }
    except Exception as exc:
        return {"url": target, "checked": True, "status": 0, "reason": f"{type(exc).__name__}: {exc}"}
    text = raw.decode("utf-8", errors="replace")
    return {
        "url": target,
        "checked": True,
        "status": status,
        "content_type": content_type,
        "title": html_title(text),
        "content_digest": hashlib.blake2b(raw, digest_size=24).hexdigest(),
    }


def configured_funding_source_urls(env: Mapping[str, str] | None = None) -> list[str]:
    # Math: configured source parsing maps separators into a finite ordered URL
    # set while removing duplicates by first occurrence.
    active_env = dict(env or os.environ)
    raw = str(active_env.get("VL_FUNDING_SEARCH_URLS") or "")
    urls: list[str] = []
    seen: set[str] = set()
    for item in re.split(r"[\n;,]+", raw):
        url = item.strip()
        if url and url not in seen:
            urls.append(url)
            seen.add(url)
    return urls


def derive_funding_leads(
    *,
    opportunity_summary: Mapping[str, Any],
    funding_summary: Mapping[str, Any],
    endpoint_status: str,
) -> list[dict[str, Any]]:
    # Math: each lead is a scored tuple over evidence, funding leverage, and
    # endpoint readiness; sorting by score yields the next autonomous action.
    leads: list[dict[str, Any]] = []
    opportunities = opportunity_summary.get("opportunities", [])
    if isinstance(opportunities, list):
        for item in opportunities[:5]:
            if not isinstance(item, Mapping):
                continue
            score = float(item.get("priority") or item.get("scores", {}).get("funding") or 0.0)
            leads.append(
                {
                    "lead_id": f"opportunity:{item.get('opportunity_id', 'unknown')}",
                    "kind": str(item.get("kind") or "opportunity"),
                    "score": round(max(0.0, min(1.0, score)), 3),
                    "offer": str(item.get("title") or item.get("opportunity_id") or ""),
                    "evidence_refs": list(item.get("evidence_refs", [])) if isinstance(item.get("evidence_refs"), list) else [],
                    "operator_action": "refresh proof packet and expose x402 route for this opportunity",
                }
            )
    channels = funding_summary.get("channels", [])
    if isinstance(channels, list):
        for channel in channels:
            if not isinstance(channel, Mapping):
                continue
            leads.append(
                {
                    "lead_id": f"channel:{channel.get('channel_id', 'unknown')}",
                    "kind": "funding_channel",
                    "score": round(float(channel.get("score") or 0.0), 3),
                    "offer": str(channel.get("channel_id") or ""),
                    "blockers": list(channel.get("blockers", [])) if isinstance(channel.get("blockers"), list) else [],
                    "operator_action": "advance every safe next action and leave spend/contact steps explicit",
                }
            )
    if not leads:
        leads.append(
            {
                "lead_id": "bootstrap:x402_paid_compute",
                "kind": "funding_channel",
                "score": 0.25 if endpoint_status else 0.1,
                "offer": "x402 paid Virtual Layer compute endpoint",
                "blockers": ["needs_public_endpoint_model", "needs_funded_settlement"],
                "operator_action": "keep endpoint model fresh and wait for a funded payer signature",
            }
        )
    static_leads = [
        {
            "lead_id": "bootstrap:agent_market_buyer_invite",
            "kind": "buyer_search",
            "score": 0.45,
            "offer": "receipt-backed byte/model/emulation calls for autonomous buyer agents",
            "operator_action": "publish agent_funding_operations_packet.json and requirement digest",
        },
        {
            "lead_id": "bootstrap:compute_shortage_pilot",
            "kind": "pilot_search",
            "score": 0.4,
            "offer": "structured-task emulation pilot for compute-constrained workloads",
            "operator_action": "package benchmark receipts and public endpoint model for review",
        },
    ]
    leads.extend(static_leads)
    return sorted(leads, key=lambda item: (-float(item.get("score") or 0.0), str(item.get("lead_id") or "")))


def run_funding_search(
    *,
    workspace: Path,
    output_root: Path,
    state_root: str = "",
    profile: str = "smoke",
    execute: bool = True,
    check_bazaar_merchant: bool = False,
    probe_external_sources: bool = False,
) -> dict[str, Any]:
    # Math: funding search composes local opportunity radar, funding evidence,
    # safe receive-only operations, and optional read-only source probes.
    radar: dict[str, Any] = {}
    evidence_bundle: dict[str, Any] = {}
    funding_plan: dict[str, Any] = {}
    if execute:
        try:
            from funding_evidence_bundle import build_funding_evidence_bundle
            from funding_operations import build_funding_operations_plan
            from vl_opportunity_radar import run_opportunity_radar

            radar = run_opportunity_radar(workspace=workspace, state_root=state_root or None, profile=profile)
            evidence_bundle = build_funding_evidence_bundle(workspace=workspace, profile=profile)
            funding_plan = build_funding_operations_plan(
                workspace=workspace,
                state_root=state_root or None,
                profile=profile,
                benchmark_iterations=1024 if str(profile).lower() == "smoke" else 4096,
                check_bazaar_merchant=check_bazaar_merchant,
            )
        except Exception as exc:
            funding_plan = {"status": "funding_search_error", "error": f"{type(exc).__name__}: {exc}"}
    if not radar:
        radar = read_json(workspace / ".benchmarks" / "opportunity_radar" / "latest_summary.json") or {}
    if not evidence_bundle:
        evidence_bundle = read_json(workspace / ".benchmarks" / "funding_evidence_bundle" / "latest_summary.json") or {}
    if not funding_plan:
        funding_plan = read_json(workspace / ".benchmarks" / "funding_operations" / "latest_summary.json") or {}
    leads = derive_funding_leads(opportunity_summary=radar, funding_summary=funding_plan, endpoint_status=str(funding_plan.get("status") or ""))
    urls = configured_funding_source_urls()
    source_probes = [probe_funding_source(url) for url in urls] if probe_external_sources else []
    summary = {
        "schema": SCHEMA,
        "kind": "operator_funding_search",
        "created_at": utc_now(),
        "execute_local_search": bool(execute),
        "check_bazaar_merchant": bool(check_bazaar_merchant),
        "external_source_url_count": len(urls),
        "external_sources_checked": bool(probe_external_sources),
        "external_source_probes": source_probes,
        "opportunity_radar_digest": str(radar.get("evidence_digest") or ""),
        "funding_evidence_digest": str(evidence_bundle.get("evidence_digest") or ""),
        "funding_plan_digest": str(funding_plan.get("evidence_digest") or ""),
        "lead_count": len(leads),
        "top_score": float(leads[0].get("score") or 0.0) if leads else 0.0,
        "leads": leads,
        "non_actions": [
            "no spending",
            "no trading",
            "no key export",
            "no external account creation",
            "no outreach sent without a connector and explicit user authorization",
        ],
    }
    summary["search_digest"] = digest_payload({key: value for key, value in summary.items() if key not in {"created_at", "search_digest"}}, size=32)
    write_json(output_root / "latest_funding_search.json", summary)
    return summary


def requirement_from_latest(
    workspace: Path,
    *,
    active_after_command_returns: Any = None,
    activity_note: str = "",
) -> dict[str, Any]:
    # Math: the latest 402 requirement is the unpaid leg vector; status 402 is
    # the proof that a funded payer has an exact resource to satisfy.
    data = latest_requirement_data(workspace)
    if not data:
        return {"present": False}
    launch = latest_launch_packet(workspace)
    capture = launch.get("payment_requirement_capture", {}) if isinstance(launch.get("payment_requirement_capture"), Mapping) else {}
    if active_after_command_returns is not None:
        active_marker = active_after_command_returns
    elif "active_after_command_returns" in data:
        active_marker = data.get("active_after_command_returns")
    elif "active_after_command_returns" in capture:
        active_marker = capture.get("active_after_command_returns")
    elif capture and launch.get("keep_running") is False:
        active_marker = False
    else:
        active_marker = True
    return {
        "present": True,
        "status": int(data.get("status") or 0),
        "active_after_command_returns": active_marker,
        "active_for_payment": active_marker is not False,
        "activity_note": str(activity_note or capture.get("activity_note") or ""),
        "capability_id": str(data.get("capability_id") or DEFAULT_CAPABILITY_ID),
        "resource": str(data.get("resource") or ""),
        "pay_to": str(data.get("payTo") or data.get("pay_to") or ""),
        "network": str(data.get("network") or ""),
        "asset": str(data.get("asset") or ""),
        "amount": data.get("amount"),
        "requirement_digest": str(data.get("requirement_digest") or digest_payload(data, size=24)),
    }


def _requirement_data_from_capture(capture: Mapping[str, Any]) -> dict[str, Any]:
    # Math: a launch capture result is normalized to the same finite
    # requirement vector as latest_payment_requirement.json.
    result = capture.get("result", {}) if isinstance(capture.get("result"), Mapping) else capture
    if int(result.get("status") or 0) != 402:
        return {}
    requirement = result.get("requirement", {}) if isinstance(result.get("requirement"), Mapping) else {}
    accepts = requirement.get("accepts", []) if isinstance(requirement.get("accepts"), list) else []
    accept = accepts[0] if accepts and isinstance(accepts[0], Mapping) else {}
    extra = accept.get("extra", {}) if isinstance(accept.get("extra"), Mapping) else {}
    return {
        "status": int(result.get("status") or 402),
        "capability_id": str(result.get("capability_id") or extra.get("capabilityId") or DEFAULT_CAPABILITY_ID),
        "resource": str(result.get("resource") or accept.get("resource") or ""),
        "payTo": str(result.get("payTo") or accept.get("payTo") or ""),
        "network": str(result.get("network") or accept.get("network") or ""),
        "asset": str(result.get("asset") or accept.get("asset") or ""),
        "amount": result.get("amount") or accept.get("maxAmountRequired") or accept.get("amount"),
        "requirement_digest": str(result.get("requirement_digest") or digest_payload(requirement or result, size=24)),
    }


def latest_requirement_data(workspace: Path) -> dict[str, Any]:
    # Math: requirement selection prefers the latest direct 402 artifact, then
    # falls back to successful launch probes when a later failed probe exists.
    data = read_json(workspace / ".benchmarks" / "agent_market_settlement" / "latest_payment_requirement.json") or {}
    if int(data.get("status") or 0) == 402:
        normalized = _requirement_data_from_capture(data) or data
        normalized["active_after_command_returns"] = data.get("active_after_command_returns", True)
        normalized["activity_note"] = str(
            data.get("activity_note")
            or "The invoice remains payable while the currently captured public service/tunnel processes keep running."
        )
        return normalized
    for relative in LAUNCH_PACKET_RELATIVES:
        packet = read_json(workspace / relative) or {}
        capture = packet.get("payment_requirement_capture", {}) if isinstance(packet.get("payment_requirement_capture"), Mapping) else {}
        normalized = _requirement_data_from_capture(capture)
        if normalized:
            return normalized
    return data


def settlement_from_latest(workspace: Path) -> dict[str, Any]:
    # Math: settlement status is the Boolean gate that turns a payable route
    # into Bazaar-indexable merchant evidence.
    data = read_json(workspace / ".benchmarks" / "agent_market_settlement" / "latest_settlement_evidence.json") or {}
    if not data:
        return {"present": False, "valid_live_settlement": False}
    return {
        "present": True,
        "valid_live_settlement": bool(data.get("valid_live_settlement")),
        "ready_for_live_market": bool(data.get("ready_for_live_market")),
        "settlement_evidence_digest": str(data.get("evidence_digest") or digest_payload(data, size=24)),
        "blockers": list(data.get("blockers", [])) if isinstance(data.get("blockers"), list) else [],
    }


def bazaar_from_latest(workspace: Path) -> dict[str, Any]:
    # Math: Bazaar indexing is counted as an integer resource projection; zero
    # means the merchant is not discoverable yet.
    plan = read_json(workspace / ".benchmarks" / "funding_operations" / "latest_summary.json") or {}
    bazaar = plan.get("bazaar", {}) if isinstance(plan.get("bazaar"), Mapping) else {}
    return {
        "checked": bool(bazaar.get("checked")),
        "status": bazaar.get("status", 0),
        "indexed_count": int(bazaar.get("indexed_count") or 0),
        "response_digest": str(bazaar.get("response_digest") or ""),
    }


def derive_endpoint_status(state: Mapping[str, Any], plan: Mapping[str, Any]) -> str:
    # Math: endpoint status is a threshold classifier over durability,
    # requirement, settlement, and Bazaar-index coordinates.
    readiness = state.get("readiness", {}) if isinstance(state.get("readiness"), Mapping) else {}
    requirement = state.get("payment_requirement", {}) if isinstance(state.get("payment_requirement"), Mapping) else {}
    settlement = state.get("settlement", {}) if isinstance(state.get("settlement"), Mapping) else {}
    bazaar = state.get("bazaar", {}) if isinstance(state.get("bazaar"), Mapping) else {}
    if bool(settlement.get("valid_live_settlement")) and int(bazaar.get("indexed_count") or 0) > 0:
        return "bazaar_indexed_and_revenue_ready"
    if bool(settlement.get("valid_live_settlement")):
        return "settlement_proven_waiting_for_bazaar_index"
    if int(requirement.get("status") or 0) == 402 and bool(readiness.get("manifest_reachable")) and requirement.get("active_for_payment") is False:
        return "payment_requirement_captured_but_inactive"
    if int(requirement.get("status") or 0) == 402 and bool(readiness.get("manifest_reachable")):
        return "ready_for_funded_payer_signature"
    if bool(readiness.get("manifest_reachable")):
        return "public_manifest_ready_needs_requirement_capture"
    if plan.get("stable_origin_expected"):
        return "durable_origin_configured_needs_live_probe"
    return "needs_durable_public_https_origin"


def derive_next_actions(state: Mapping[str, Any], plan: Mapping[str, Any]) -> list[str]:
    # Math: next actions are selected by missing readiness coordinates, ordered
    # from public reachability to payment to indexing to funding expansion.
    actions: list[str] = []
    readiness = state.get("readiness", {}) if isinstance(state.get("readiness"), Mapping) else {}
    requirement = state.get("payment_requirement", {}) if isinstance(state.get("payment_requirement"), Mapping) else {}
    settlement = state.get("settlement", {}) if isinstance(state.get("settlement"), Mapping) else {}
    bazaar = state.get("bazaar", {}) if isinstance(state.get("bazaar"), Mapping) else {}
    if not plan.get("stable_origin_expected"):
        actions.append("provide VL_PUBLIC_BASE_URL or a Cloudflare named tunnel token for a stable public origin")
    if not bool(readiness.get("manifest_reachable")):
        actions.append("start the service and tunnel, then run the operator with --execute-live-checks")
    if int(requirement.get("status") or 0) != 402:
        actions.append("capture the public PAYMENT-REQUIRED vector with --capture-requirement")
    elif requirement.get("active_for_payment") is False:
        actions.append("rerun requirement capture while the durable service process remains active")
    if not bool(settlement.get("valid_live_settlement")):
        actions.append("place a funded buyer PAYMENT-SIGNATURE in payment_signature.json and rerun the operator")
    if int(bazaar.get("indexed_count") or 0) == 0:
        actions.append("run funding operations with --check-bazaar-merchant after a valid settlement")
    actions.append("let the funding-search loop refresh opportunity, evidence, and buyer packets")
    return actions


def build_endpoint_state(
    *,
    workspace: Path,
    port: int,
    public_base_url: str = "",
    payment_signature_file: str = "",
    output_root: Path,
    profile: str = "smoke",
    execute_live_checks: bool = False,
    capture_requirement: bool = False,
    execute_funding_search: bool = True,
    check_bazaar_merchant: bool = False,
    probe_external_sources: bool = False,
    requirement_active_override: Any = None,
    requirement_activity_note: str = "",
) -> dict[str, Any]:
    # Math: one operator cycle is S_{t+1}=F(S_t, env, artifacts); live probes
    # are optional edges that update the same finite state vector.
    base = latest_public_base_url(workspace, public_base_url)
    plan = build_operator_plan(workspace=workspace, port=port, public_base_url=base)
    readiness = {}
    if execute_live_checks and base:
        readiness = readiness_summary(base)
    latest_launch = latest_launch_packet(workspace)
    if not readiness and isinstance(latest_launch.get("readiness"), Mapping):
        readiness = dict(latest_launch.get("readiness") or {})
    if not readiness:
        readiness = {"manifest_reachable": False, "health_ok": False, "resource_count": 0}
    requirement_capture: dict[str, Any] = {}
    ready_for_requirement_capture = bool(readiness.get("manifest_reachable"))
    if execute_live_checks and capture_requirement and base and ready_for_requirement_capture:
        requirement_capture = run_requirement_capture(
            workspace=workspace,
            public_base_url=base,
            output_root=workspace / ".benchmarks" / "agent_market_settlement",
            capability_id=DEFAULT_CAPABILITY_ID,
        )
        if requirement_active_override is not None:
            requirement_capture["active_after_command_returns"] = requirement_active_override
            requirement_capture["activity_note"] = requirement_activity_note
    elif execute_live_checks and capture_requirement and base:
        requirement_capture = {
            "skipped": True,
            "reason": "public_manifest_not_reachable",
            "readiness": readiness,
            "active_after_command_returns": requirement_active_override,
            "activity_note": requirement_activity_note,
        }
    signature = discover_payment_signature(workspace, payment_signature_file)
    settlement_capture: dict[str, Any] = {}
    if execute_live_checks and signature.get("present") and base:
        settlement_capture = run_settlement_capture(
            workspace=workspace,
            public_base_url=base,
            payment_signature_file=str(signature.get("path") or ""),
            output_root=workspace / ".benchmarks" / "agent_market_settlement",
        )
    funding_search = run_funding_search(
        workspace=workspace,
        output_root=output_root,
        state_root=str(workspace / "A_Infra" / "agent_machine_state"),
        profile=profile,
        execute=execute_funding_search,
        check_bazaar_merchant=check_bazaar_merchant,
        probe_external_sources=probe_external_sources,
    )
    state_basis = {
        "schema": SCHEMA,
        "kind": "durable_endpoint_state",
        "workspace": str(workspace),
        "public_base_url": base,
        "port": int(port),
        "readiness": readiness,
        "payment_requirement": requirement_from_latest(
            workspace,
            active_after_command_returns=requirement_active_override,
            activity_note=requirement_activity_note,
        ),
        "payment_requirement_capture": requirement_capture,
        "payment_signature": signature,
        "settlement": settlement_from_latest(workspace),
        "settlement_capture": settlement_capture,
        "bazaar": bazaar_from_latest(workspace),
        "market_state": load_market_state(workspace),
        "funding_search": funding_search,
        "operator_plan": plan,
    }
    status = derive_endpoint_status(state_basis, plan)
    state = {
        **state_basis,
        "created_at": utc_now(),
        "status": status,
        "next_actions": derive_next_actions(state_basis, plan),
    }
    state["state_digest"] = digest_payload({key: value for key, value in state.items() if key not in {"created_at", "state_digest"}}, size=32)
    return state


def build_public_endpoint_model(state: Mapping[str, Any]) -> dict[str, Any]:
    # Math: the public model encodes endpoint state as canonical bytes, then
    # attaches a Versor-inspired projection and digest for agent comparison.
    plan = state.get("operator_plan", {}) if isinstance(state.get("operator_plan"), Mapping) else {}
    funding_search = state.get("funding_search", {}) if isinstance(state.get("funding_search"), Mapping) else {}
    public_basis = {
        "status": state.get("status", ""),
        "public_base_url": state.get("public_base_url", ""),
        "public_endpoint_model_url": f"{str(state.get('public_base_url') or '').rstrip('/')}/v1/public-endpoint-model" if state.get("public_base_url") else "/v1/public-endpoint-model",
        "x402_manifest_url": f"{str(state.get('public_base_url') or '').rstrip('/')}/v1/x402/manifest" if state.get("public_base_url") else "/v1/x402/manifest",
        "payment_requirement": state.get("payment_requirement", {}),
        "settlement": state.get("settlement", {}),
        "bazaar": state.get("bazaar", {}),
        "funding_search": {
            "lead_count": funding_search.get("lead_count", 0),
            "top_score": funding_search.get("top_score", 0.0),
            "top_leads": list(funding_search.get("leads", []))[:5] if isinstance(funding_search.get("leads"), list) else [],
            "search_digest": funding_search.get("search_digest", ""),
        },
        "operator_plan": {
            "durability_mode": plan.get("durability_mode", ""),
            "stable_origin_expected": bool(plan.get("stable_origin_expected")),
            "service_command": plan.get("service_command", []),
            "durable_tunnel_command": plan.get("durable_tunnel_command", []),
            "operator_loop_command": plan.get("operator_loop_command", []),
        },
        "next_actions": list(state.get("next_actions", [])) if isinstance(state.get("next_actions"), list) else [],
        "state_digest": state.get("state_digest", ""),
    }
    public_basis = public_safe_value(public_basis)
    encoded = canonical_json(public_basis).encode("utf-8")
    model = {
        "schema": PUBLIC_ENDPOINT_MODEL_SCHEMA,
        "kind": "public_mathbyte_endpoint_model",
        "created_at": utc_now(),
        "status": state.get("status", ""),
        "service": "The Virtual Layer",
        "routes": {
            "public_endpoint_model": "/v1/public-endpoint-model",
            "x402_manifest": "/v1/x402/manifest",
            "x402_paid_call": "/v1/x402/call/{capability_id}",
            "funding_operations_plan": "/v1/call/funding.operations_plan",
        },
        "mathbyte_encoding": {
            "byte_canvas": "canonical_json(public_endpoint_basis)",
            "codonic_chain": ["public_origin", "x402_requirement", "settlement_receipt", "funding_search", "bazaar_index"],
            "byte_profile": byte_profile(encoded),
            "basis_digest": digest_payload(public_basis, size=32),
        },
        "versor_projection": versor_endpoint_projection(state, plan, funding_search),
        "public_basis": public_basis,
        "non_claims": [
            "This model proves endpoint state shape and readiness, not revenue by itself.",
            "A funded x402 settlement requires a real payer PAYMENT-SIGNATURE.",
            "External outreach, spending, trading, and account creation are not autonomous actions.",
        ],
    }
    model["model_digest"] = digest_payload({key: value for key, value in model.items() if key not in {"created_at", "model_digest"}}, size=32)
    return model


def write_operator_artifacts(*, workspace: Path, output_root: Path, state: Mapping[str, Any], model: Mapping[str, Any]) -> dict[str, Any]:
    # Math: artifacts form a two-copy ledger: benchmark latest state for the
    # operator and distribution model for the public HTTP route.
    run_id = f"{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}_{digest_payload(state, size=4)}"
    run_dir = output_root / run_id
    summary = {
        "schema": SCHEMA,
        "run_id": run_id,
        "created_at": utc_now(),
        "status": state.get("status", ""),
        "workspace": str(workspace),
        "state": state,
        "public_endpoint_model": model,
        "state_digest": state.get("state_digest", ""),
        "model_digest": model.get("model_digest", ""),
    }
    summary["summary_digest"] = digest_payload({key: value for key, value in summary.items() if key not in {"created_at", "summary_digest"}}, size=32)
    write_json(run_dir / "summary.json", summary)
    write_json(output_root / "latest_summary.json", summary)
    write_json(output_root / "latest_public_endpoint_model.json", model)
    write_json(workspace / "A_Infra" / "distribution" / "virtual_layer_public_endpoint_model.json", model)
    return {
        "run_dir": str(run_dir),
        "summary_path": str(run_dir / "summary.json"),
        "latest_summary_path": str(output_root / "latest_summary.json"),
        "public_model_path": str(workspace / "A_Infra" / "distribution" / "virtual_layer_public_endpoint_model.json"),
        "summary_digest": summary["summary_digest"],
    }


def run_operator_once(
    *,
    workspace: str | Path | None = None,
    port: int = 8080,
    public_base_url: str = "",
    output_root: str | Path | None = None,
    payment_signature_file: str = "",
    profile: str = "smoke",
    execute_live_checks: bool = False,
    capture_requirement: bool = False,
    execute_funding_search: bool = True,
    check_bazaar_merchant: bool = False,
    probe_external_sources: bool = False,
    requirement_active_override: Any = None,
    requirement_activity_note: str = "",
) -> dict[str, Any]:
    # Math: one-shot execution builds S_t, encodes it as a public model M_t,
    # writes both, and returns their digests for orchestration.
    root = workspace_root_from(workspace)
    out_root = Path(output_root or (root / DEFAULT_OUTPUT_ROOT)).resolve()
    state = build_endpoint_state(
        workspace=root,
        port=port,
        public_base_url=public_base_url,
        payment_signature_file=payment_signature_file,
        output_root=out_root,
        profile=profile,
        execute_live_checks=execute_live_checks,
        capture_requirement=capture_requirement,
        execute_funding_search=execute_funding_search,
        check_bazaar_merchant=check_bazaar_merchant,
        probe_external_sources=probe_external_sources,
        requirement_active_override=requirement_active_override,
        requirement_activity_note=requirement_activity_note,
    )
    model = build_public_endpoint_model(state)
    artifacts = write_operator_artifacts(workspace=root, output_root=out_root, state=state, model=model)
    return {
        "schema": SCHEMA,
        "kind": "operator_once_result",
        "status": state.get("status", ""),
        "state_digest": state.get("state_digest", ""),
        "model_digest": model.get("model_digest", ""),
        "artifacts": artifacts,
        "next_actions": state.get("next_actions", []),
    }


def run_operator_loop(args: argparse.Namespace) -> dict[str, Any]:
    # Math: the loop repeatedly applies the one-cycle transition F at interval
    # dt; max_cycles bounds tests and foreground runs when requested.
    max_cycles = max(0, int(args.max_cycles or 0))
    interval = max(1.0, float(args.interval_seconds))
    cycle = 0
    latest: dict[str, Any] = {}
    while True:
        latest = run_operator_once(
            workspace=args.workspace,
            port=args.port,
            public_base_url=args.public_base_url,
            output_root=args.output_root or None,
            payment_signature_file=args.payment_signature_file,
            profile=args.profile,
            execute_live_checks=args.execute_live_checks,
            capture_requirement=args.capture_requirement,
            execute_funding_search=not args.skip_funding_search,
            check_bazaar_merchant=args.check_bazaar_merchant,
            probe_external_sources=args.probe_external_sources,
            requirement_active_override=getattr(args, "requirement_active_override", None),
            requirement_activity_note=getattr(args, "requirement_activity_note", ""),
        )
        cycle += 1
        if max_cycles and cycle >= max_cycles:
            break
        time.sleep(interval)
    return {"schema": SCHEMA, "kind": "operator_loop_result", "cycles": cycle, "latest": latest}


def _process_record(name: str, process: subprocess.Popen[str], command: Sequence[str]) -> dict[str, Any]:
    # Math: a process is exposed as a redacted runtime coordinate
    # (name,pid,command) so supervision can be audited without secret bytes.
    return {"name": name, "pid": int(process.pid), "command": [str(item) for item in command]}


def _terminate_started(processes: Sequence[subprocess.Popen[str]]) -> None:
    # Math: teardown walks the finite process vector in reverse launch order so
    # dependent tunnel/service edges collapse cleanly after one operator cycle.
    for process in reversed(list(processes)):
        try:
            if process.poll() is None:
                process.terminate()
        except Exception:
            continue


def _durable_start_command(workspace: Path, port: int) -> list[str]:
    # Math: durable start uses either token-file/config/name coordinates or an
    # inherited TUNNEL_TOKEN env var; no token value is placed in the command.
    env = os.environ
    cloudflared = find_cloudflared(workspace) or "cloudflared"
    token = token_presence(env)
    return durable_tunnel_command(
        port=port,
        executable=cloudflared,
        token=False,
        token_file=str(token.get("token_file") or ""),
        tunnel_name=str(env.get("VL_CLOUDFLARED_TUNNEL") or env.get("CLOUDFLARED_TUNNEL") or ""),
        config_file=str(env.get("VL_CLOUDFLARED_CONFIG") or env.get("TUNNEL_CONFIG") or ""),
        redacted=True,
    )


def run_supervised_operator(args: argparse.Namespace) -> dict[str, Any]:
    # Math: supervision composes optional tunnel/service process start with the
    # same one-shot or loop transition, making live endpoint state executable.
    root = workspace_root_from(args.workspace)
    out_root = Path(args.output_root or (root / DEFAULT_OUTPUT_ROOT)).resolve()
    started: list[subprocess.Popen[str]] = []
    records: list[dict[str, Any]] = []
    public_base_url = latest_public_base_url(root, args.public_base_url)
    if not public_base_url:
        public_base_url = str(build_operator_plan(workspace=root, port=args.port).get("public_base_url") or "")
    try:
        if args.start_quick_tunnel:
            cloudflared = find_cloudflared(root)
            if not cloudflared:
                raise FileNotFoundError("cloudflared executable not found")
            tunnel_command = cloudflared_command(args.port, cloudflared)
            tunnel_proc = subprocess.Popen(
                tunnel_command,
                cwd=str(root),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            started.append(tunnel_proc)
            records.append(_process_record("cloudflare_quick_tunnel", tunnel_proc, tunnel_command))
            public_base_url = wait_for_tunnel_url(tunnel_proc)
        elif args.start_durable_tunnel:
            tunnel_command = _durable_start_command(root, args.port)
            tunnel_proc = subprocess.Popen(
                tunnel_command,
                cwd=str(root),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                text=True,
            )
            started.append(tunnel_proc)
            records.append(_process_record("cloudflare_durable_tunnel", tunnel_proc, tunnel_command))
        if args.start_service:
            service_env = service_environment(public_base_url=public_base_url or "${VL_PUBLIC_BASE_URL}")
            service_proc = subprocess.Popen(
                service_command(args.port),
                cwd=str(root / "A_Infra"),
                env={**os.environ, **service_env},
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                text=True,
            )
            started.append(service_proc)
            records.append(_process_record("virtual_layer_service", service_proc, service_command(args.port)))
            if public_base_url:
                wait_for_readiness(public_base_url, timeout_seconds=max(1.0, float(args.ready_timeout_seconds)))
        requirement_active_after_return = bool(args.keep_running or (args.loop and not int(args.max_cycles or 0)))
        requirement_activity_note = (
            "The invoice remains payable after this command only while supervised service/tunnel processes keep running."
            if requirement_active_after_return
            else "The invoice is evidence only after this command returns because supervised service/tunnel processes are terminated."
        )
        if args.loop:
            run_args = argparse.Namespace(**vars(args))
            run_args.public_base_url = public_base_url
            run_args.execute_live_checks = bool(args.execute_live_checks or public_base_url)
            run_args.requirement_active_override = requirement_active_after_return
            run_args.requirement_activity_note = requirement_activity_note
            latest = run_operator_loop(run_args)
        else:
            latest = run_operator_once(
                workspace=root,
                port=args.port,
                public_base_url=public_base_url,
                output_root=out_root,
                payment_signature_file=args.payment_signature_file,
                profile=args.profile,
                execute_live_checks=bool(args.execute_live_checks or public_base_url),
                capture_requirement=args.capture_requirement,
                execute_funding_search=not args.skip_funding_search,
                check_bazaar_merchant=args.check_bazaar_merchant,
                probe_external_sources=args.probe_external_sources,
                requirement_active_override=requirement_active_after_return,
                requirement_activity_note=requirement_activity_note,
            )
        result = {
            "schema": SCHEMA,
            "kind": "supervised_operator_result",
            "public_base_url": public_base_url,
            "started_processes": records,
            "keep_running": bool(args.keep_running),
            "latest": latest,
        }
        result["result_digest"] = digest_payload({key: value for key, value in result.items() if key != "result_digest"}, size=32)
        write_json(out_root / "latest_supervision.json", result)
        return result
    finally:
        if not args.keep_running:
            _terminate_started(started)


def main(argv: Sequence[str] | None = None) -> int:
    # Math: CLI arguments select either one transition or repeated transitions;
    # success means artifacts were written, not that settlement is complete.
    parser = argparse.ArgumentParser(description="Run the durable Virtual Layer x402 endpoint operator")
    parser.add_argument("--workspace", default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--public-base-url", default="")
    parser.add_argument("--output-root", default="")
    parser.add_argument("--payment-signature-file", default="")
    parser.add_argument("--profile", default="smoke")
    parser.add_argument("--execute-live-checks", action="store_true")
    parser.add_argument("--capture-requirement", action="store_true")
    parser.add_argument("--skip-funding-search", action="store_true")
    parser.add_argument("--check-bazaar-merchant", action="store_true")
    parser.add_argument("--probe-external-sources", action="store_true")
    parser.add_argument("--loop", action="store_true")
    parser.add_argument("--start-service", action="store_true", help="Start uvicorn for the duration of the operator command.")
    parser.add_argument("--start-quick-tunnel", action="store_true", help="Start a Cloudflare quick tunnel and discover its public URL.")
    parser.add_argument("--start-durable-tunnel", action="store_true", help="Start a named/token Cloudflare tunnel using environment credentials.")
    parser.add_argument("--keep-running", action="store_true", help="Leave started service/tunnel processes running after the operator writes artifacts.")
    parser.add_argument("--ready-timeout-seconds", type=float, default=30.0)
    parser.add_argument("--interval-seconds", type=float, default=300.0)
    parser.add_argument("--max-cycles", type=int, default=0)
    args = parser.parse_args(argv)
    if args.start_service or args.start_quick_tunnel or args.start_durable_tunnel:
        result = run_supervised_operator(args)
    elif args.loop:
        result = run_operator_loop(args)
    else:
        result = run_operator_once(
            workspace=args.workspace,
            port=args.port,
            public_base_url=args.public_base_url,
            output_root=args.output_root or None,
            payment_signature_file=args.payment_signature_file,
            profile=args.profile,
            execute_live_checks=args.execute_live_checks,
            capture_requirement=args.capture_requirement,
            execute_funding_search=not args.skip_funding_search,
            check_bazaar_merchant=args.check_bazaar_merchant,
            probe_external_sources=args.probe_external_sources,
        )
    print(json.dumps(jsonable(result), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
