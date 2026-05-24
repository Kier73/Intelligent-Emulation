from __future__ import annotations

"""Receipt-backed bridge from API_VLI prototypes into Intelligent Emulation."""

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence


SCHEMA = "intelligent_emulation.api_vli_bridge.v1"
API_VLI_SOURCE_FILES = ("API_VLI.py", "Interstice.py", "MEMBRANE.py")


DEFAULT_API_SCHEMAS: tuple[dict[str, Any], ...] = (
    {
        "api": "weather.open",
        "fields": {"city": "string", "lat": "number", "lon": "number", "temperature": "number", "timestamp": "string"},
    },
    {
        "api": "logistics.route",
        "fields": {"city": "string", "eta": "string", "location": "object", "timestamp": "string"},
    },
    {
        "api": "x402.market",
        "fields": {"capability_id": "string", "pay_to": "string", "price": "string", "proof_digest": "string", "timestamp": "string"},
    },
    {
        "api": "vl.proof",
        "fields": {"capability_id": "string", "proof_digest": "string", "receipt_digest": "string", "result": "object", "timestamp": "string"},
    },
)


def jsonable(value: Any) -> Any:
    # Math: J maps Python runtime values into a finite JSON algebra so equality
    # of bridge receipts reduces to equality of canonical byte strings.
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
    # Math: canonical JSON C(x) is the total ordering used as the digest basis.
    return json.dumps(jsonable(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=repr)


def digest_payload(value: Any, *, size: int = 16) -> str:
    # Math: BLAKE2b(C(x)) projects arbitrarily nested API/VLI state to a fixed
    # address in {0,1}^{8*size}.
    return hashlib.blake2b(canonical_json(value).encode("utf-8"), digest_size=size).hexdigest()


def utc_now() -> str:
    # Math: wall-clock time is metadata; proof identity is the content digest.
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def project_root_from_workspace(workspace: str | Path | None) -> Path:
    # Math: A_Infra is a subsystem coordinate; the project root is its parent.
    root = Path(workspace or Path.cwd()).resolve()
    return root.parent if root.name == "A_Infra" else root


def _write_json(path: Path, payload: Mapping[str, Any]) -> None:
    # Math: a written artifact is the byte realization of the same finite map
    # whose digest is carried in the summary.
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(jsonable(payload), indent=2, sort_keys=True) + "\n", encoding="utf-8")


def source_surface(project_root: Path) -> list[dict[str, Any]]:
    # Math: the source surface is a checksum vector over API_VLI files; each
    # file coordinate contributes length, line count, definitions, and digest.
    root = project_root / "API_VLI"
    rows: list[dict[str, Any]] = []
    for name in API_VLI_SOURCE_FILES:
        path = root / name
        if not path.exists():
            rows.append({"path": str(path), "present": False})
            continue
        data = path.read_bytes()
        text = data.decode("utf-8", errors="replace")
        definitions = re.findall(r"^\s*(?:async\s+def|def|class)\s+([A-Za-z_][A-Za-z0-9_]*)", text, flags=re.MULTILINE)
        rows.append(
            {
                "path": str(path.relative_to(project_root)),
                "present": True,
                "bytes": len(data),
                "lines": len(text.splitlines()),
                "definition_count": len(definitions),
                "definition_sample": definitions[:16],
                "sha256": hashlib.sha256(data).hexdigest(),
            }
        )
    return rows


def _field_type(value: Any) -> str:
    # Math: field types are projected to a small finite alphabet so schema
    # wormholes are equivalence classes over (field_name, field_type).
    text = str(value or "").strip().lower()
    if text in {"str", "string", "text"}:
        return "string"
    if text in {"int", "integer", "float", "number", "double"}:
        return "number"
    if text in {"bool", "boolean"}:
        return "boolean"
    if text in {"dict", "object", "map"}:
        return "object"
    if text in {"list", "array", "sequence"}:
        return "array"
    return text or "unknown"


def normalize_api_schemas(raw_schemas: Sequence[Mapping[str, Any]] | None) -> list[dict[str, Any]]:
    # Math: schema normalization maps heterogeneous API descriptions into a
    # canonical bipartite graph basis API x Field.
    schemas = list(raw_schemas or DEFAULT_API_SCHEMAS)
    normalized: list[dict[str, Any]] = []
    for index, item in enumerate(schemas):
        api_name = str(item.get("api") or item.get("name") or f"api_{index}")
        fields = item.get("fields", {})
        if not isinstance(fields, Mapping):
            fields = {}
        normalized.append({"api": api_name, "fields": {str(key): _field_type(value) for key, value in fields.items()}})
    return normalized


def build_field_graph(api_schemas: Sequence[Mapping[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    # Math: field_graph[f] = all API occurrences of f; shared fields are graph
    # junctions where API composition paths can pass.
    graph: dict[str, list[dict[str, Any]]] = {}
    for schema in normalize_api_schemas(api_schemas):
        api_name = str(schema["api"])
        for field, field_type in schema["fields"].items():
            graph.setdefault(field, []).append({"api": api_name, "field": field, "type": field_type})
    return graph


def compute_wormholes(field_graph: Mapping[str, Sequence[Mapping[str, Any]]]) -> list[dict[str, Any]]:
    # Math: a wormhole is an equivalence class W_f,t with cardinality >= 2 for
    # the same field name and type across independent APIs.
    rows: list[dict[str, Any]] = []
    for field, occurrences in field_graph.items():
        by_type: dict[str, list[str]] = {}
        for occurrence in occurrences:
            by_type.setdefault(str(occurrence.get("type") or "unknown"), []).append(str(occurrence.get("api") or ""))
        for field_type, apis in by_type.items():
            unique_apis = sorted({api for api in apis if api})
            if len(unique_apis) >= 2:
                rows.append({"field": field, "type": field_type, "count": len(unique_apis), "apis": unique_apis})
    rows.sort(key=lambda item: (-int(item["count"]), str(item["field"]), str(item["type"])))
    return rows


def resolve_intent(field_graph: Mapping[str, Sequence[Mapping[str, Any]]], intent: str, *, top_k: int = 10) -> list[dict[str, Any]]:
    # Math: intent resolution scores APIs by exact field equality plus substring
    # overlap, giving a deterministic nearest-neighbor query in field-name space.
    target = str(intent or "").strip().lower()
    if not target:
        return []
    candidates: list[dict[str, Any]] = []
    for field, occurrences in field_graph.items():
        key = str(field).lower()
        score = 1.0 if key == target else 0.5 if target in key or key in target else 0.0
        if score <= 0.0:
            continue
        for occurrence in occurrences:
            candidates.append(
                {
                    "api": str(occurrence.get("api") or ""),
                    "field": field,
                    "type": str(occurrence.get("type") or "unknown"),
                    "score": score,
                }
            )
    candidates.sort(key=lambda item: (-float(item["score"]), str(item["api"]), str(item["field"])))
    return candidates[: max(1, int(top_k))]


def suggest_paths(
    field_graph: Mapping[str, Sequence[Mapping[str, Any]]],
    *,
    from_fields: Sequence[str],
    to_field: str,
) -> list[dict[str, Any]]:
    # Math: one-hop paths are intersections A(from_field) cap A(to_field); a
    # nonempty intersection proves one API can bridge source and target fields.
    target_apis = {str(item.get("api") or "") for item in field_graph.get(str(to_field), [])}
    rows: list[dict[str, Any]] = []
    for field in from_fields:
        for occurrence in field_graph.get(str(field), []):
            api_name = str(occurrence.get("api") or "")
            if api_name in target_apis:
                rows.append({"step": "direct", "api": api_name, "via_field": str(field), "to_field": str(to_field)})
    rows.sort(key=lambda item: (str(item["api"]), str(item["via_field"])))
    return rows[:10]


def financial_channels(*, public_base_url: str = "") -> list[dict[str, Any]]:
    # Math: each financial channel is a predicate vector over publication,
    # payment, and settlement coordinates; blockers are unsatisfied predicates.
    public_ready = str(public_base_url or "").startswith("https://")
    return [
        {
            "channel_id": "api_vli_x402_field_map",
            "capability_id": "api_vli.field_map",
            "route": "/v1/x402/call/api_vli.field_map",
            "status": "ready_for_funded_settlement" if public_ready else "needs_public_https_origin",
            "blockers": [item for item, blocked in (("missing_public_https_origin", not public_ready), ("missing_funded_live_x402_settlement", True)) if blocked],
            "next_actions": [
                "serve /v1/x402/manifest from a durable public HTTPS origin",
                "capture a live 402 requirement for api_vli.field_map",
                "have a funded buyer produce PAYMENT-SIGNATURE",
                "feed settlement evidence into funding.autonomous_revenue_router",
            ],
        },
        {
            "channel_id": "api_vli_interstice_dataset",
            "capability_id": "api_vli.field_map",
            "route": "/v1/call/api_vli.field_map",
            "status": "ready_as_receipt_backed_preview",
            "blockers": ["live_probe_requires_explicit_allow_live_network"],
            "next_actions": [
                "sell deterministic field-map preview first",
                "only run live protocol probes against allowed targets",
            ],
        },
    ]


def reservoir_contract(*, input_dim: int = 36, state_dim: int = 128, spectral_radius: float = 0.90) -> dict[str, Any]:
    # Math: the byte reservoir is the recurrent dynamical system
    # x[t]=tanh(W_in*u[t]+W_res*x[t-1]) with rho(W_res)<1, then serialized as
    # Q(x[t]) in signed int16 bytes for byte-language context.
    return {
        "core_class": "API_VLI.Interstice.ReservoirCore",
        "input_dim": int(input_dim),
        "state_dim": int(state_dim),
        "update_law": "x[t] = tanh(W_in*u[t] + W_res*x[t-1])",
        "spectral_radius_bound": float(spectral_radius),
        "spectral_certificate": "rho(W_res) <= ||W_res||_inf <= spectral_radius",
        "default_state_encoding": "little_endian_int16_quantized_tanh_state",
        "state_bytes": int(state_dim) * 2,
        "drain_header_bytes": 16,
        "address_token_bytes": 32,
        "byte_to_action": {
            "next_urls": "sha256(byte_output)[0:4] mod len(candidate_urls)",
            "intent": "sha256(byte_output)[4:8] mod len(candidate_fields)",
        },
        "controller_hook": {
            "environment_step": "IntersticeProbe.probe_batch(next_urls) -> FullObservation -> ReservoirCore.step(u)",
            "router_memory": "Router.field_graph + wormholes provide finite external memory for intent/action fields",
            "reward_signal": "MEMBRANE monitor balance delta remains external settlement evidence",
        },
    }


def build_api_vli_bridge(
    workspace: str | Path | None = None,
    *,
    output_root: str | Path | None = None,
    payload: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    # Math: the bridge summary is B=(sources, graph, wormholes, intent, finance,
    # policy); evidence_digest = H(B without time/path-only coordinates).
    active_payload = dict(payload or {})
    project_root = project_root_from_workspace(workspace or active_payload.get("workspace"))
    api_schemas = active_payload.get("api_schemas")
    if api_schemas is not None and (isinstance(api_schemas, (str, bytes)) or not isinstance(api_schemas, Sequence)):
        api_schemas = None
    intent = str(active_payload.get("intent") or "proof_digest")
    from_fields = [str(item) for item in active_payload.get("from_fields", ["capability_id", "timestamp"]) or []]
    public_base_url = str(active_payload.get("public_base_url") or "")
    out_root = Path(output_root or active_payload.get("output_root") or (project_root / ".benchmarks" / "api_vli_bridge")).resolve()
    graph = build_field_graph(normalize_api_schemas(api_schemas))
    wormholes = compute_wormholes(graph)
    intent_candidates = resolve_intent(graph, intent)
    paths = suggest_paths(graph, from_fields=from_fields, to_field=intent)
    policy = {
        "allow_live_network": bool(active_payload.get("allow_live_network", False)),
        "live_network_attempted": False,
        "account_creation_attempted": False,
        "publication_attempted": False,
        "spend_trade_or_key_export_attempted": False,
        "identity_creation_attempted": False,
    }
    summary_basis = {
        "schema": SCHEMA,
        "source_surface": source_surface(project_root),
        "field_graph": graph,
        "wormholes": wormholes,
        "intent": {"intent": intent, "from_fields": from_fields, "candidates": intent_candidates, "paths": paths},
        "reservoir_contract": reservoir_contract(),
        "financial_channels": financial_channels(public_base_url=public_base_url),
        "policy": policy,
    }
    evidence_digest = digest_payload(summary_basis, size=32)
    summary = {
        **summary_basis,
        "created_at": utc_now(),
        "status": "modeled",
        "field_graph_nodes": len(graph),
        "wormhole_count": len(wormholes),
        "source_surface_digest": digest_payload(summary_basis["source_surface"], size=24),
        "evidence_digest": evidence_digest,
    }
    summary_path = out_root / "latest_summary.json"
    distribution_path = project_root / "A_Infra" / "distribution" / "api_vli_financial_channels.json"
    summary["summary_path"] = str(summary_path)
    summary["distribution_path"] = str(distribution_path)
    _write_json(summary_path, summary)
    _write_json(distribution_path, summary)
    return summary


__all__ = [
    "SCHEMA",
    "build_api_vli_bridge",
    "build_field_graph",
    "compute_wormholes",
    "financial_channels",
    "reservoir_contract",
    "resolve_intent",
    "source_surface",
    "suggest_paths",
]
