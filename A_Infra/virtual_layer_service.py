from __future__ import annotations

"""Recovered source wrapper for the Intelligent Emulation HTTP service."""

import importlib.machinery
import importlib.util
import hashlib
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Mapping

from fastapi import Header, HTTPException, Request, Response


_IMPL_PATH = Path(__file__).resolve().parent / "_compiled_recovery" / "virtual_layer_service_impl.cpython-314.pyc"


def _load_impl():
    # Math: this source wrapper preserves the compiled service function graph
    # as the base state and adds source-visible route metadata as an overlay.
    if not _IMPL_PATH.exists():
        raise ImportError(f"recovered service bytecode not found: {_IMPL_PATH}")
    module_name = "_vl_recovered_virtual_layer_service_impl"
    if module_name in sys.modules:
        return sys.modules[module_name]
    loader = importlib.machinery.SourcelessFileLoader(module_name, str(_IMPL_PATH))
    spec = importlib.util.spec_from_loader(module_name, loader)
    if spec is None:
        raise ImportError(f"cannot build import spec for {_IMPL_PATH}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    loader.exec_module(module)
    module.__file__ = __file__
    return module


_impl = _load_impl()
_ORIGINAL_SERVICE_MANIFEST = _impl.service_manifest


_X402_DEFAULT_PRICING: dict[str, str] = {
    "emulation.vector_add_bigint": "$0.002",
    "emulation.vector_add_mod_width": "$0.002",
    "emulation.geometric_fast_forward": "$0.005",
    "benchmark.vl_navigation_advantage": "$0.010",
    "fabric.gpu_field": "$0.010",
    "bytemodel.fabric_specialize": "$0.010",
    "byteagent.fabric_field": "$0.015",
    "fabric.distributed_agent_frame": "$0.010",
    "compute.post_ground_navigate": "$0.005",
    "compute.universal_frontier": "$0.005",
    "benchmark.qemu_competition": "$0.012",
    "benchmark.qemu_gap_closure": "$0.012",
    "training.closed_form_adapter": "$0.005",
    "bitpredict.byte_trace_expand": "$0.005",
    "compute.byte_task_runtime": "$0.005",
    "benchmark.byte_task_runtime": "$0.010",
    "wasm.compile": "$0.003",
    "wasm.invoke": "$0.004",
    "chip.anf_compile": "$0.006",
    "gpu.process_create": "$0.002",
    "gpu.process_run": "$0.008",
    "gpu.process_read": "$0.001",
    "gpu.process_commit_mathbyte_state": "$0.004",
    "self.offload_execute": "$0.006",
    "procedural.proof_demo": "$0.006",
    "byte.system_lab": "$0.015",
    "impact.world_change_lab": "$0.020",
    "strategy.opportunity_radar": "$0.005",
    "agent.usecase_lab": "$0.010",
    "api_vli.field_map": "$0.006",
    "api_vli.economic_closure": "$0.008",
    "funding.operations_plan": "$0.005",
    "capital.navigational_ground_engine": "$0.005",
    "capital.public_rpc_quorum_collector": "$0.004",
    "capital.confirmed_ground_catalog": "$0.003",
    "funding.autonomous_revenue_router": "$0.004",
    "funding.lead_engine": "$0.006",
    "funding.mining_signal_lab": "$0.004",
    "mission.institution_lab": "$0.020",
    "mission.grand_challenge_lab": "$0.025",
}


def x402_default_pricing_catalog() -> dict[str, str]:
    # Math: this exposes the default price function p: capability_id -> amount
    # as a copied finite map, so funding planners can reference payable routes
    # without mutating the service's billing coordinate.
    return dict(_X402_DEFAULT_PRICING)


def service_manifest(settings: Any) -> dict[str, Any]:
    # Math: route overlays are finite map updates on the manifest coordinate
    # system; existing routes remain unchanged.
    manifest = _ORIGINAL_SERVICE_MANIFEST(settings)
    routes = dict(manifest.get("routes", {}))
    routes["vector_add_bigint"] = "/v1/call/emulation.vector_add_bigint"
    routes["vector_add_mod_width"] = "/v1/call/emulation.vector_add_mod_width"
    routes["benchmark_vl_navigation_advantage"] = "/v1/call/benchmark.vl_navigation_advantage"
    routes["vl_gpu_fabric"] = "/v1/call/fabric.gpu_field"
    routes["fabric_bytemodel_specialize"] = "/v1/call/bytemodel.fabric_specialize"
    routes["byte_agent_fabric"] = "/v1/call/byteagent.fabric_field"
    routes["distributed_agent_frame"] = "/v1/call/fabric.distributed_agent_frame"
    routes["post_ground_navigate"] = "/v1/call/compute.post_ground_navigate"
    routes["universal_compute_frontier"] = "/v1/call/compute.universal_frontier"
    routes["qemu_competition"] = "/v1/call/benchmark.qemu_competition"
    routes["qemu_gap_closure"] = "/v1/call/benchmark.qemu_gap_closure"
    routes["training_closed_form_adapter"] = "/v1/call/training.closed_form_adapter"
    routes["bitpredict_byte_trace_expand"] = "/v1/call/bitpredict.byte_trace_expand"
    routes["byte_task_runtime"] = "/v1/call/compute.byte_task_runtime"
    routes["byte_task_benchmark"] = "/v1/call/benchmark.byte_task_runtime"
    routes["byte_system_lab"] = "/v1/call/byte.system_lab"
    routes["world_change_lab"] = "/v1/call/impact.world_change_lab"
    routes["opportunity_radar"] = "/v1/call/strategy.opportunity_radar"
    routes["agent_usecase_lab"] = "/v1/call/agent.usecase_lab"
    routes["api_vli_field_map"] = "/v1/call/api_vli.field_map"
    routes["api_vli_economic_closure"] = "/v1/call/api_vli.economic_closure"
    routes["funding_evidence_bundle"] = "/v1/call/funding.evidence_bundle"
    routes["funding_operations_plan"] = "/v1/call/funding.operations_plan"
    routes["navigational_capital"] = "/v1/call/capital.navigational_ground_engine"
    routes["public_rpc_quorum"] = "/v1/call/capital.public_rpc_quorum_collector"
    routes["confirmed_ground_catalog"] = "/v1/call/capital.confirmed_ground_catalog"
    routes["autonomous_revenue_router"] = "/v1/call/funding.autonomous_revenue_router"
    routes["funding_lead_engine"] = "/v1/call/funding.lead_engine"
    routes["mining_signal_lab"] = "/v1/call/funding.mining_signal_lab"
    routes["public_endpoint_model"] = "/v1/public-endpoint-model"
    routes["institution_mission_lab"] = "/v1/call/mission.institution_lab"
    routes["grand_challenge_lab"] = "/v1/call/mission.grand_challenge_lab"
    routes["x402_manifest"] = "/v1/x402/manifest"
    routes["x402_call"] = "/v1/x402/call/{capability_id}"
    if _x402_dev_pay_enabled(settings):
        routes["x402_dev_pay"] = "/v1/x402/dev/pay"
    manifest = dict(manifest)
    manifest["routes"] = routes
    billing = dict(manifest.get("billing", {}))
    billing["x402"] = {
        "protocol": "x402",
        "version": 2,
        "call_route": routes["x402_call"],
        "manifest_route": routes["x402_manifest"],
        "payment_required_header": "PAYMENT-REQUIRED",
        "payment_signature_header": "PAYMENT-SIGNATURE",
        "payment_response_header": "PAYMENT-RESPONSE",
        "network": os.environ.get("VL_X402_NETWORK", "eip155:8453"),
        "asset": os.environ.get("VL_X402_ASSET", "USDC"),
        "facilitator": os.environ.get("VL_X402_FACILITATOR_URL", "https://api.cdp.coinbase.com/platform/v2/x402"),
        "dev_pay_enabled": "x402_dev_pay" in routes,
        "settlement_mode": os.environ.get("VL_X402_MODE", "local" if "x402_dev_pay" in routes else "facilitator"),
    }
    manifest["billing"] = billing
    return manifest


_impl.service_manifest = service_manifest


for _name in dir(_impl):
    if _name.startswith("__") and _name not in {"__doc__", "__all__"}:
        continue
    globals()[_name] = getattr(_impl, _name)


globals()["service_manifest"] = service_manifest


def _default_service_settings() -> Any:
    # Math: default settings project process environment variables into the
    # same service parameter tuple used by explicit tests and deployments.
    root = Path(__file__).resolve().parent
    state_root = Path(os.environ.get("VL_STATE_ROOT", root / "agent_machine_state"))
    raw_keys = os.environ.get("VL_API_KEYS", "")
    api_keys = tuple(item.strip() for item in raw_keys.split(",") if item.strip())
    try:
        unit_price = float(os.environ.get("VL_UNIT_PRICE_USD", "0.0025"))
    except ValueError:
        unit_price = 0.0025
    return ServiceSettings(
        root=root,
        state_root=state_root,
        api_keys=api_keys,
        unit_price_usd=unit_price,
        billing_url=os.environ.get("VL_BILLING_URL", ""),
        public_base_url=os.environ.get("VL_PUBLIC_BASE_URL", ""),
    )


def _x402_module_path() -> Path:
    # Math: the x402 package is a sibling coordinate of A_Infra in the shared
    # workspace; inserting it once makes gateway imports stable from any cwd.
    return Path(__file__).resolve().parent.parent / "x402"


def _x402_pricing_table() -> dict[str, Any]:
    # Math: environment pricing overlays the default price function; exact keys
    # replace defaults and wildcard keys extend the payable capability support.
    pricing = dict(_X402_DEFAULT_PRICING)
    raw = os.environ.get("VL_X402_PRICE_TABLE", "")
    if raw.strip():
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            parsed = {}
        if isinstance(parsed, Mapping):
            pricing.update({str(key): value for key, value in parsed.items()})
    return pricing


def _x402_receive_address_from_file(settings: Any) -> str:
    # Math: public payTo discovery is an ordered finite projection over local
    # receive-address artifacts; env vars still dominate when explicitly set.
    raw_path = os.environ.get("VL_X402_RECEIVE_ADDRESS_FILE", "").strip()
    service_root = Path(getattr(settings, "root", Path(__file__).resolve().parent)).resolve()
    workspace_root = service_root.parent if service_root.name == "A_Infra" else service_root
    candidates: list[Path] = []
    if raw_path:
        candidates.append(Path(raw_path).expanduser())
    # Math: the public x402 folder is a receive-only coordinate in the same
    # finite projection as Coinbase artifacts; it carries no signing authority.
    for root in (workspace_root, Path(__file__).resolve().parents[1]):
        x402_public = root / "x402"
        candidates.extend(
            x402_public / filename
            for filename in (
                "x402_receive_address.json",
                "receive_address.json",
            )
        )
    for root in (workspace_root, Path(__file__).resolve().parents[1]):
        for folder_name in ("coinbase", "Coinbase"):
            folder = root / folder_name
            candidates.extend(
                folder / filename
                for filename in (
                    "virtual_layer_x402_receive_address.json",
                    "x402_receive_address.json",
                    "receive_address.json",
                )
            )
    seen: set[str] = set()
    for candidate in candidates:
        key = str(candidate.resolve()) if candidate.exists() else str(candidate)
        if key in seen:
            continue
        seen.add(key)
        try:
            if candidate.exists():
                data = json.loads(candidate.read_text(encoding="utf-8"))
                address = str(data.get("address") or data.get("payTo") or data.get("pay_to") or "").strip()
                if address:
                    return address
        except Exception:
            continue
    return ""


def _x402_pay_to(settings: Any) -> str:
    # Math: payTo = explicit env coordinate if present, otherwise the public
    # receive-address artifact created for this Virtual Layer node.
    return os.environ.get("VL_X402_PAY_TO", "").strip() or _x402_receive_address_from_file(settings)


def _x402_dev_pay_enabled(settings: Any) -> bool:
    # Math: dev payment simulation is a Boolean gate D. Production keeps D=0,
    # while tests can set D=1 to exercise the 402 retry algebra locally.
    raw = os.environ.get("VL_X402_ENABLE_DEV_PAY", "")
    if raw:
        return raw.lower() in {"1", "true", "yes", "on"}
    base_url = str(getattr(settings, "public_base_url", "") or os.environ.get("VL_PUBLIC_BASE_URL", ""))
    return base_url.startswith("http://127.0.0.1") or base_url.startswith("http://localhost")


def _load_x402_cdp_key(settings: Any) -> tuple[str, str]:
    # Math: CDP key discovery is an ordered projection over candidate paths;
    # the first valid (name, privateKey) pair becomes the signing coordinate.
    x402_path = _x402_module_path()
    if str(x402_path) not in sys.path:
        sys.path.insert(0, str(x402_path))
    from cdp_jwt import load_cdp_api_key

    raw_path = os.environ.get("VL_X402_CDP_KEY_FILE", "").strip()
    candidates: list[Path] = []
    if raw_path:
        candidates.append(Path(raw_path).expanduser())
    service_root = Path(getattr(settings, "root", Path(__file__).resolve().parent)).resolve()
    workspace_root = service_root.parent if service_root.name == "A_Infra" else service_root
    filenames = (
        "cdp_api_key_recieve.json",
        "cdp_api_key_receive.json",
        "cdp_api_key.json",
        "cdp_api_key_full_perm.json",
    )
    for root in (workspace_root, Path(__file__).resolve().parents[1]):
        for folder_name in ("coinbase", "Coinbase"):
            folder = root / folder_name
            candidates.extend(folder / filename for filename in filenames)
            if folder.exists():
                candidates.extend(sorted(folder.glob("cdp_api_key*.json")))
    deduped: list[Path] = []
    seen: set[str] = set()
    for candidate in candidates:
        key = str(candidate.resolve()) if candidate.exists() else str(candidate)
        if key not in seen:
            seen.add(key)
            deduped.append(candidate)
    for candidate in deduped:
        try:
            if candidate.exists():
                return load_cdp_api_key(candidate)
        except Exception:
            continue
    return "", ""


def _x402_gateway(settings: Any) -> Any:
    # Math: gateway parameters define the payment manifold: network, asset,
    # payee, facilitator, expiry, and the capability price function.
    x402_path = _x402_module_path()
    if str(x402_path) not in sys.path:
        sys.path.insert(0, str(x402_path))
    from x402_gateway import X402Gateway
    settlement_mode = os.environ.get("VL_X402_MODE", "")
    if not settlement_mode:
        settlement_mode = "local" if _x402_dev_pay_enabled(settings) else "facilitator"
    cdp_key_name, cdp_private_key_pem = _load_x402_cdp_key(settings)

    return X402Gateway(
        pricing_table=_x402_pricing_table(),
        network=os.environ.get("VL_X402_NETWORK", "eip155:8453"),
        asset=os.environ.get("VL_X402_ASSET", "USDC"),
        pay_to=_x402_pay_to(settings),
        facilitator_url=os.environ.get("VL_X402_FACILITATOR_URL", "https://api.cdp.coinbase.com/platform/v2/x402"),
        service_name=SERVICE_ALIAS,
        ttl_seconds=int(os.environ.get("VL_X402_TTL_SECONDS", "300")),
        settlement_mode=settlement_mode,
        facilitator_bearer=os.environ.get("VL_X402_FACILITATOR_BEARER", os.environ.get("CDP_BEARER_TOKEN", "")),
        cdp_key_name=cdp_key_name,
        cdp_private_key_pem=cdp_private_key_pem,
    )


def _capability_summary_map(api: Any) -> dict[str, Mapping[str, Any]]:
    # Math: capability summaries become a finite map id->metadata so payment
    # discovery can enrich priced resources with purpose and contracts.
    summaries: dict[str, Mapping[str, Any]] = {}
    for capability in api.capabilities():
        summary = capability.summary()
        summaries[str(summary.get("capability_id", ""))] = summary
    return summaries


def _service_digest_payload(value: Any, *, size: int = 24) -> str:
    # Math: service fallback model digests use canonical JSON so equal public
    # endpoint states produce equal digest coordinates.
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.blake2b(text.encode("utf-8"), digest_size=size).hexdigest()


def _service_byte_profile(data: bytes) -> dict[str, Any]:
    # Math: a byte profile observes endpoint-state shape through length,
    # symbol support, zero ratio, and cryptographic digests.
    zero_count = data.count(0)
    return {
        "byte_length": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "blake2b24": hashlib.blake2b(data, digest_size=24).hexdigest(),
        "unique_byte_count": len(set(data)) if data else 0,
        "zero_ratio": (zero_count / len(data)) if data else 0.0,
        "first_32_hex": data[:32].hex(),
    }


def _public_endpoint_model_path(settings: Any) -> Path:
    # Math: model path selection is a deterministic projection from env/root
    # coordinates to the public model artifact location.
    explicit = os.environ.get("VL_PUBLIC_ENDPOINT_MODEL_PATH", "").strip()
    if explicit:
        return Path(explicit).expanduser()
    service_root = Path(getattr(settings, "root", Path(__file__).resolve().parent)).resolve()
    workspace_root = service_root.parent if service_root.name == "A_Infra" else service_root
    return workspace_root / "A_Infra" / "distribution" / "virtual_layer_public_endpoint_model.json"


def _read_public_endpoint_model(settings: Any) -> dict[str, Any] | None:
    # Math: the public model is optional; parse failure maps to None so the
    # service can synthesize a fallback state instead of failing the route.
    path = _public_endpoint_model_path(settings)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    return dict(data) if isinstance(data, Mapping) else None


def _install_x402_routes(app: Any, settings: Any) -> Any:
    # Math: installing routes is an idempotent graph overlay on the FastAPI app;
    # a state flag prevents duplicate payable edges on repeated construction.
    if getattr(app.state, "x402_routes_installed", False):
        return app
    app.state.x402_routes_installed = True
    gateway = _x402_gateway(settings)
    api = AgentMachineAPI(root=settings.root, state_root=settings.state_root)
    meter = UsageMeter(settings.state_root, unit_price_usd=settings.unit_price_usd)
    dev_pay_enabled = _x402_dev_pay_enabled(settings)
    capability_summaries = _capability_summary_map(api)

    @app.get("/v1/x402/manifest")
    def x402_manifest() -> dict[str, Any]:
        # Math: the manifest is the x402/Bazaar projection of the current
        # capability basis, filtered to capabilities with nonzero price.
        base_url = getattr(settings, "public_base_url", "") or os.environ.get("VL_PUBLIC_BASE_URL", "")
        listing = gateway.marketplace_listing(base_url=base_url, capabilities=capability_summaries)
        listing["routes"] = {
            "paid_call": "/v1/x402/call/{capability_id}",
            "discover": "/v1/discover",
            "agent_manifest": "/v1/agent/manifest",
            "public_endpoint_model": "/v1/public-endpoint-model",
            "openapi": "/openapi.json",
        }
        if dev_pay_enabled:
            listing["routes"]["local_dev_pay"] = "/v1/x402/dev/pay"
        listing["headers"] = {
            "payment_required": "PAYMENT-REQUIRED",
            "payment_signature": "PAYMENT-SIGNATURE",
            "payment_response": "PAYMENT-RESPONSE",
        }
        listing["local_development"] = {
            "enabled": dev_pay_enabled,
            "note": "Enable /v1/x402/dev/pay only for local tests; production should verify and settle through an x402 facilitator.",
        }
        return listing

    @app.get("/v1/public-endpoint-model")
    def public_endpoint_model() -> dict[str, Any]:
        # Math: this route returns the operator's byte model when present; the
        # fallback encodes the live service basis so the route is never empty.
        stored = _read_public_endpoint_model(settings)
        if stored is not None:
            return stored
        base_url = str(getattr(settings, "public_base_url", "") or os.environ.get("VL_PUBLIC_BASE_URL", "")).rstrip("/")
        basis = {
            "schema": "intelligent_emulation.virtual_layer_public_endpoint_model.v1",
            "status": "generated_without_operator_artifact",
            "public_base_url": base_url,
            "routes": {
                "public_endpoint_model": "/v1/public-endpoint-model",
                "x402_manifest": "/v1/x402/manifest",
                "x402_paid_call": "/v1/x402/call/{capability_id}",
                "funding_operations_plan": "/v1/call/funding.operations_plan",
            },
            "capability_count": len(capability_summaries),
            "priced_capability_count": len(_x402_pricing_table()),
            "pay_to_present": bool(_x402_pay_to(settings)),
            "settlement_mode": os.environ.get("VL_X402_MODE", "local" if dev_pay_enabled else "facilitator"),
        }
        encoded = json.dumps(basis, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
        model = {
            "schema": basis["schema"],
            "kind": "public_mathbyte_endpoint_model",
            "status": basis["status"],
            "service": "The Virtual Layer",
            "routes": basis["routes"],
            "mathbyte_encoding": {
                "byte_canvas": "canonical_json(public_endpoint_basis)",
                "codonic_chain": ["public_origin", "x402_requirement", "settlement_receipt", "funding_search", "bazaar_index"],
                "byte_profile": _service_byte_profile(encoded),
                "basis_digest": _service_digest_payload(basis, size=32),
            },
            "public_basis": basis,
            "model_digest": _service_digest_payload(basis, size=32),
        }
        return model

    if dev_pay_enabled:
        @app.post("/v1/x402/dev/pay")
        async def x402_dev_pay(request: Request) -> dict[str, Any]:
            # Math: local pay converts an invoice coordinate and amount into a
            # one-time payment signature used to exercise the retry path.
            payload = await payload_from_request(request)
            invoice_id = str(payload.get("invoice_id") or payload.get("id") or "")
            amount = int(payload.get("amount") or payload.get("payment_amount") or 0)
            payer = str(payload.get("payer") or "local-dev-wallet")
            paid = gateway.pay_invoice(invoice_id, amount, payer=payer)
            if int(paid.get("status", 500)) != 200:
                raise HTTPException(status_code=int(paid.get("status", 500)), detail=paid)
            return paid

    @app.post("/v1/x402/call/{capability_id}")
    async def x402_call_capability(
        capability_id: str,
        request: Request,
        response: Response,
        payment_signature: str | None = Header(default=None, alias="PAYMENT-SIGNATURE"),
        request_id: str | None = Header(default=None, alias="X-Request-ID"),
    ) -> dict[str, Any]:
        # Math: paid call = verify(payment, capability, payload) followed by
        # the same exact/navigated capability projection used by normal routes.
        payload = await payload_from_request(request)
        verification = gateway.verify_payment(payment_signature, capability_id, payload)
        if not verification.get("valid"):
            base_url = str(getattr(settings, "public_base_url", "") or os.environ.get("VL_PUBLIC_BASE_URL", "")).rstrip("/")
            route_path = f"/v1/x402/call/{capability_id}"
            # Math: the payable resource coordinate is absolute when a public
            # origin exists, so the facilitator and agent sign the same URL.
            resource = f"{base_url}{route_path}" if base_url else route_path
            summary = capability_summaries.get(capability_id, {})
            requirement = gateway.build_requirement(
                capability_id,
                payload,
                resource=resource,
                description=str(summary.get("purpose") or ""),
                capability_summary=summary,
            )
            raise HTTPException(
                status_code=402,
                detail=gateway.payment_required_body(requirement),
                headers={
                    "PAYMENT-REQUIRED": gateway.payment_required_header(requirement),
                    "X-Payment-Protocol": "x402",
                },
            )
        started = time.perf_counter()
        result = api.call(capability_id, payload)
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        usage = meter.record(
            principal_id=str(verification.get("payer") or "x402-agent"),
            request_id=request_id or str(verification.get("payment_id") or f"x402-{time.time_ns()}"),
            route=f"/v1/x402/call/{capability_id}",
            capability_id=capability_id,
            payload=payload,
            response=result,
            elapsed_ms=elapsed_ms,
        )
        enriched = dict(result)
        enriched["usage"] = usage
        enriched["x402_payment"] = {
            "valid": bool(verification.get("valid")),
            "reason": verification.get("reason", ""),
            "payment_id": verification.get("payment_id", ""),
            "invoice_id": verification.get("invoice_id", ""),
            "amount": verification.get("amount", 0),
            "asset": verification.get("asset", gateway.asset),
            "network": verification.get("network", gateway.network),
        }
        response.headers["PAYMENT-RESPONSE"] = gateway.payment_response_header(verification, enriched)
        return enriched

    return app


_ORIGINAL_CREATE_APP = globals()["create_app"]


def _install_receipt_routes(app: Any, settings: Any) -> Any:
    # Math: receipt routes are a finite overlay that replaces legacy filename
    # lookup with compact-or-legacy digest lookup over the same receipt root.
    from agent_machine_api import AgentMachineAPI
    from receipt_tools import compare_receipts, load_receipt, replay_receipt

    receipt_root = Path(getattr(settings, "state_root")).resolve() / "receipts"
    target_paths = {"/v1/receipts/{receipt_digest}", "/v1/receipts/{receipt_digest}/replay", "/v1/receipts/compare"}
    app.router.routes = [route for route in app.router.routes if getattr(route, "path", "") not in target_paths]

    @app.get("/v1/receipts/{receipt_digest}")
    def read_receipt(receipt_digest: str) -> dict[str, Any]:
        # Math: digest d selects one receipt coordinate from the compact or
        # legacy radix-partitioned proof store.
        try:
            return load_receipt(receipt_root, receipt_digest)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/v1/receipts/{receipt_digest}/replay")
    def replay_stored_receipt(receipt_digest: str) -> dict[str, Any]:
        # Math: replay applies the original capability/payload coordinate to a
        # fresh API instance and compares the resulting proof digests.
        try:
            api = AgentMachineAPI(root=getattr(settings, "root"), state_root=getattr(settings, "state_root"))
            return replay_receipt(api, receipt_root, receipt_digest)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/v1/receipts/compare")
    def compare_receipt_set(payload: dict[str, Any]) -> dict[str, Any]:
        # Math: comparison folds a finite receipt digest vector into equality
        # predicates over capability ids, payloads, and proof coordinates.
        try:
            receipt_digests = payload.get("receipt_digests", ())
            return compare_receipts(receipt_root, receipt_digests if isinstance(receipt_digests, list) else [])
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    return app


def create_app(settings: Any | None = None) -> Any:
    # Math: create_app' = install_x402(create_app(settings)); the wrapped app
    # preserves all original routes and adds a payable route family.
    effective_settings = settings or _default_service_settings()
    app = _ORIGINAL_CREATE_APP(effective_settings)
    app = _install_receipt_routes(app, effective_settings)
    return _install_x402_routes(app, effective_settings)


globals()["create_app"] = create_app
globals()["app"] = create_app()


__all__ = [name for name in globals() if not name.startswith("_")]
