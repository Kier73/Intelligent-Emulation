from __future__ import annotations

"""x402 payment gateway helpers for Virtual Layer capability calls.

The module keeps the original in-process demo gateway shape while adding the
HTTP-native pieces a real x402 resource server needs: payment requirements,
payment-signature verification hooks, settlement response headers, and Bazaar
discovery metadata.
"""

import hashlib
import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, Mapping, Optional

from cdp_jwt import generate_cdp_jwt_for_url


X402_VERSION = 2
DEFAULT_NETWORK = "eip155:8453"
DEFAULT_ASSET = "USDC"
DEFAULT_SCHEME = "exact"
DEFAULT_FACILITATOR_URL = "https://api.cdp.coinbase.com/platform/v2/x402"


def canonical_json(value: Any) -> str:
    # Math: canonical JSON is the deterministic serialization function C(x);
    # hashing C(x) makes semantically identical payloads share one coordinate.
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def digest_payload(value: Any, *, size: int = 16) -> str:
    # Math: digest = BLAKE2b(C(value)); this is the finite address of a
    # potentially large payment or capability payload.
    return hashlib.blake2b(canonical_json(value).encode("utf-8"), digest_size=size).hexdigest()


def _now() -> int:
    # Math: floor(time) is used only for invoice expiry windows, not for proof
    # coordinates; receipts remain keyed by deterministic payload digests.
    return int(time.time())


def _price_to_atomic_units(price: Any, *, decimals: int = 6) -> int:
    # Math: atomic = round(price * 10^decimals). USDC uses 6 decimal places, so
    # "$0.001" becomes 1000 indivisible token units.
    if isinstance(price, Mapping):
        if "amount" in price:
            return max(0, int(price["amount"]))
        price = price.get("price", 0)
    if isinstance(price, str):
        text = price.strip().lower().replace("usd", "").replace("usdc", "")
        if text.startswith("$"):
            text = text[1:]
        if not text:
            return 0
        try:
            value = Decimal(text)
        except InvalidOperation:
            return 0
        return max(0, int((value * (Decimal(10) ** decimals)).to_integral_value()))
    if isinstance(price, float):
        return max(0, int((Decimal(str(price)) * (Decimal(10) ** decimals)).to_integral_value()))
    return max(0, int(price or 0))


def _price_to_display(price: Any, *, decimals: int = 6) -> str:
    # Math: display_price = atomic / 10^decimals; it is a human-readable view
    # of the same scalar price used in payment requirements.
    if isinstance(price, Mapping) and "price" in price:
        return str(price["price"])
    if isinstance(price, str):
        text = price.strip()
        return text if text.startswith("$") else f"${text}"
    atomic = _price_to_atomic_units(price, decimals=decimals)
    value = Decimal(atomic) / (Decimal(10) ** decimals)
    return f"${value.normalize():f}"


def normalize_pricing_table(pricing_table: Mapping[str, Any] | None) -> dict[str, Any]:
    # Math: pricing is a finite function P(capability_id)->price; normalizing
    # keys to strings makes exact and wildcard lookup deterministic.
    if not pricing_table:
        return {}
    return {str(key): value for key, value in pricing_table.items()}


def _mapping(value: Any) -> dict[str, Any]:
    # Math: capability metadata is a partial finite map; non-map values project
    # to the empty map so downstream selectors have a neutral element.
    return dict(value) if isinstance(value, Mapping) else {}


def _contract_schema(contract: Mapping[str, Any]) -> dict[str, Any]:
    # Math: a human contract map K->description is lifted into a permissive JSON
    # schema over the same key set, preserving field labels for agent planners.
    properties = {
        str(key): {"description": str(description)}
        for key, description in sorted(contract.items(), key=lambda item: str(item[0]))
    }
    return {
        "type": "object",
        "additionalProperties": True,
        "properties": properties,
    }


def _default_payload_example(capability_id: str) -> dict[str, Any]:
    # Math: examples are sample points in the payload space; they make the
    # manifest searchable without constraining the full accepted domain.
    examples: dict[str, dict[str, Any]] = {
        "emulation.vector_add_bigint": {"left": [10**42], "right": [7]},
        "emulation.vector_add_mod_width": {"left": [18446744073709551615], "right": [2], "bits": 64},
        "emulation.geometric_fast_forward": {"kernel_name": "thermal_lattice", "target_cycle": 1000000},
        "benchmark.vl_navigation_advantage": {"profile": "smoke"},
        "fabric.gpu_field": {"profile": "smoke", "gpu_count": 8},
        "bytemodel.fabric_specialize": {"profile": "smoke", "systems": ["vlcpu"]},
        "byteagent.fabric_field": {"profile": "smoke", "actual_agent_count": 4},
        "fabric.distributed_agent_frame": {
            "operation": "vector_add",
            "inputs": {"left": [1, 2], "right": [3, 4]},
            "max_shard_items": 1,
        },
        "compute.post_ground_navigate": {
            "operation": "affine_mod",
            "bits": 16,
            "initial": 7,
            "increment": 3,
            "ground_timestamp": 8,
            "target_timestamp": 1000000,
        },
        "compute.universal_frontier": {"operation": "linear_recurrence", "target_timestamp": 1000000},
        "benchmark.qemu_competition": {"run_live_qemu_probe": False, "run_industry_smoke": False},
        "benchmark.qemu_gap_closure": {"profile": "proof"},
        "training.closed_form_adapter": {"features": [[1, 0], [1, 1]], "targets": [1, 3]},
        "bitpredict.byte_trace_expand": {
            "trace_snapshots": ["hex:0001", "hex:0102", "hex:0203"],
            "word_bits": 8,
            "target_cycle": 8,
        },
        "compute.byte_task_runtime": {"text": "agent task bytes", "run_apps": True, "profile": "smoke"},
        "benchmark.byte_task_runtime": {"profile": "smoke"},
        "byte.system_lab": {"profile": "smoke"},
        "impact.world_change_lab": {"profile": "smoke"},
        "strategy.opportunity_radar": {"profile": "smoke"},
        "agent.usecase_lab": {"profile": "smoke"},
        "funding.operations_plan": {"profile": "proof", "check_bazaar_merchant": True},
        "capital.navigational_ground_engine": {
            "observations": [
                {"source_id": "rpc_a", "equivalence_key": "base.block.sample", "response": {"number": "0x1"}},
                {"source_id": "rpc_b", "equivalence_key": "base.block.sample", "response": {"number": "0x1"}},
            ]
        },
        "capital.public_rpc_quorum_collector": {"min_confirmations": 2, "finality_lag_blocks": 2},
        "capital.confirmed_ground_catalog": {},
        "funding.autonomous_revenue_router": {
            "payment_events": [{"amount_atomic": 3000, "asset": "USDC", "network": "eip155:8453", "settled": True}]
        },
        "funding.lead_engine": {"public_base_url": ""},
        "funding.mining_signal_lab": {"run_local_hash_benchmark": False},
        "mission.institution_lab": {"profile": "smoke"},
        "mission.grand_challenge_lab": {"profile": "smoke"},
    }
    return dict(examples.get(str(capability_id), {}))


@dataclass(frozen=True)
class X402PaymentRequirement:
    """One payable capability requirement emitted in a 402 response."""

    invoice_id: str
    capability_id: str
    resource: str
    price: str
    amount_atomic: int
    network: str
    asset: str
    pay_to: str
    description: str
    payload_digest: str
    expires_at: int
    scheme: str = DEFAULT_SCHEME
    facilitator_url: str = DEFAULT_FACILITATOR_URL
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def accepts_entry(self) -> dict[str, Any]:
        # Math: the accepts entry is the x402 constraint vector; a valid
        # payment must satisfy scheme, network, amount, resource, and payee.
        entry: dict[str, Any] = {
            "scheme": self.scheme,
            "network": self.network,
            "asset": self.asset,
            "payTo": self.pay_to,
            "resource": self.resource,
            "price": self.price,
            "maxAmountRequired": str(self.amount_atomic),
            "description": self.description,
            "mimeType": "application/json",
            "extra": {
                "invoiceId": self.invoice_id,
                "capabilityId": self.capability_id,
                "payloadDigest": self.payload_digest,
                "expiresAt": self.expires_at,
            },
        }
        if self.metadata:
            entry["extensions"] = dict(self.metadata)
        return entry

    def requirement_body(self) -> dict[str, Any]:
        # Math: a 402 body is the requirement set R plus invoice coordinates;
        # clients retry when they can produce a signature satisfying R.
        return {
            "status": 402,
            "error": "Payment Required",
            "x402Version": X402_VERSION,
            "invoice": {
                "id": self.invoice_id,
                "amount": self.amount_atomic,
                "currency": self.asset,
                "price": self.price,
                "network": self.network,
                "expires_at": self.expires_at,
            },
            "accepts": [self.accepts_entry()],
            "facilitator": {"url": self.facilitator_url},
        }


class X402Gateway:
    """Payment gate around an AgentMachineAPI-compatible target API."""

    def __init__(
        self,
        target_api: Any = None,
        pricing_table: Mapping[str, Any] | None = None,
        *,
        network: str = DEFAULT_NETWORK,
        asset: str = DEFAULT_ASSET,
        pay_to: str = "",
        facilitator_url: str = DEFAULT_FACILITATOR_URL,
        service_name: str = "The Virtual Layer",
        ttl_seconds: int = 300,
        settlement_mode: str = "local",
        facilitator_bearer: str = "",
        cdp_key_name: str = "",
        cdp_private_key_pem: str = "",
    ) -> None:
        # Math: gateway state is a small ledger: pending invoices P, valid
        # local tokens T, settled payment ids S, settlement mode m, and an
        # optional signing key K for facilitator bearer generation.
        self.target_api = target_api
        self.pricing_table = normalize_pricing_table(pricing_table)
        self.network = network
        self.asset = asset
        self.pay_to = pay_to
        self.facilitator_url = facilitator_url
        self.service_name = service_name
        self.ttl_seconds = max(1, int(ttl_seconds))
        self.settlement_mode = str(settlement_mode or "local").strip().lower()
        self.facilitator_bearer = str(facilitator_bearer or "").strip()
        self.cdp_key_name = str(cdp_key_name or "").strip()
        self.cdp_private_key_pem = str(cdp_private_key_pem or "")
        self._pending_invoices: dict[str, X402PaymentRequirement] = {}
        self._valid_tokens: dict[str, str] = {}
        self._settled_payment_ids: set[str] = set()

    def price_for(self, capability_id: str) -> Any:
        # Math: exact lookup wins; otherwise the longest prefix wildcard
        # defines the piecewise price function over capability ids.
        capability_id = str(capability_id)
        if capability_id in self.pricing_table:
            return self.pricing_table[capability_id]
        wildcard_matches = [
            (key[:-1], value)
            for key, value in self.pricing_table.items()
            if key.endswith("*") and capability_id.startswith(key[:-1])
        ]
        if not wildcard_matches:
            return 0
        wildcard_matches.sort(key=lambda item: len(item[0]), reverse=True)
        return wildcard_matches[0][1]

    def amount_for(self, capability_id: str) -> int:
        # Math: amount_for composes price lookup with token-unit projection,
        # yielding the scalar threshold required for payment acceptance.
        return _price_to_atomic_units(self.price_for(capability_id))

    def priced_capabilities(self) -> dict[str, dict[str, Any]]:
        # Math: the nonzero support of P is the set of paywalled capability
        # coordinates advertised to agents and discovery layers.
        priced: dict[str, dict[str, Any]] = {}
        for capability_id, price in sorted(self.pricing_table.items()):
            amount = _price_to_atomic_units(price)
            if amount <= 0:
                continue
            priced[capability_id] = {
                "price": _price_to_display(price),
                "amount": str(amount),
                "asset": self.asset,
                "network": self.network,
                "scheme": DEFAULT_SCHEME,
            }
        return priced

    def _invoice_id(self, capability_id: str, payload_digest: str) -> str:
        # Math: invoice id hashes capability, payload digest, and time nonce;
        # this keeps repeated calls distinct while preserving payload linkage.
        raw = {
            "capability_id": capability_id,
            "payload_digest": payload_digest,
            "issued_at_ns": time.time_ns(),
        }
        return "x402_" + digest_payload(raw, size=12)

    def bazaar_extension(
        self,
        capability_id: str,
        payload_example: Mapping[str, Any] | None = None,
        *,
        capability_summary: Mapping[str, Any] | None = None,
        price_info: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        # Math: Bazaar metadata is a projection from the capability vector
        # (id, contract, proof, price) into searchable selection coordinates.
        summary = _mapping(capability_summary)
        input_contract = _mapping(summary.get("input_contract"))
        proof_contract = _mapping(summary.get("proof_contract"))
        subsystem = str(summary.get("subsystem") or "virtual_layer")
        purpose = str(summary.get("purpose") or f"{self.service_name} capability {capability_id}")
        price_source: Any = price_info if price_info is not None else self.price_for(capability_id)
        price_display = str(_mapping(price_info).get("price") or _price_to_display(price_source))
        amount = str(_mapping(price_info).get("amount") or _price_to_atomic_units(price_source))
        example = dict(payload_example or _default_payload_example(capability_id))
        return {
            "bazaar": {
                "service": self.service_name,
                "capability_id": capability_id,
                "subsystem": subsystem,
                "category": "receipt_backed_compute",
                "price": price_display,
                "amount": amount,
                "asset": self.asset,
                "network": self.network,
                "info": {
                    "input": {
                        "type": "http",
                        "method": "POST",
                        "bodyType": "json",
                        "schema": _contract_schema(input_contract),
                        "example": example,
                    },
                    "output": {
                        "type": "json",
                        "example": {
                            "status": "modeled",
                            "receipt": {"proof": {"proven": True}},
                            "usage": {"billable_units": 1},
                        },
                    },
                },
                "agent_selection": {
                    "short_name": capability_id,
                    "cost": price_display,
                    "latency_hint": "Use profile='smoke' for fast proofs and profile='proof' for deeper evidence where supported.",
                    "proof_acceptance_rule": "Accept result only when receipt.proof.proven == true or receipt.proof.digest_match == true.",
                    "reliability_signal": "Every paid call returns a receipt, usage row, and PAYMENT-RESPONSE settlement header.",
                    "best_for": purpose,
                },
                "proof": {
                    "receipt_field": "receipt.proof",
                    "contract": proof_contract,
                },
                "schema": {
                    "$schema": "https://json-schema.org/draft/2020-12/schema",
                    "type": "object",
                    "properties": {
                        "input": {"type": "object"},
                        "output": {"type": "object"},
                    },
                },
                "description": purpose,
            }
        }

    def build_requirement(
        self,
        capability_id: str,
        payload: Mapping[str, Any] | None = None,
        *,
        resource: str = "",
        description: str = "",
        capability_summary: Mapping[str, Any] | None = None,
    ) -> X402PaymentRequirement:
        # Math: requirement R binds resource, capability, payload digest, price,
        # and expiry; a valid signature is checked against this same tuple.
        active_payload = dict(payload or {})
        summary = _mapping(capability_summary)
        summary_description = str(summary.get("purpose") or "")
        payload_digest = digest_payload(active_payload)
        invoice_id = self._invoice_id(capability_id, payload_digest)
        price = self.price_for(capability_id)
        amount = _price_to_atomic_units(price)
        requirement = X402PaymentRequirement(
            invoice_id=invoice_id,
            capability_id=str(capability_id),
            resource=resource or f"/v1/x402/call/{capability_id}",
            price=_price_to_display(price),
            amount_atomic=amount,
            network=self.network,
            asset=self.asset,
            pay_to=self.pay_to,
            description=description or summary_description or f"{self.service_name} capability call: {capability_id}",
            payload_digest=payload_digest,
            expires_at=_now() + self.ttl_seconds,
            facilitator_url=self.facilitator_url,
            metadata=self.bazaar_extension(
                capability_id,
                active_payload,
                capability_summary=summary,
            ),
        )
        self._pending_invoices[invoice_id] = requirement
        return requirement

    def payment_required_body(self, requirement: X402PaymentRequirement) -> dict[str, Any]:
        # Math: body(R) is the JSON response projection of the same payment
        # constraints placed in the PAYMENT-REQUIRED header.
        return requirement.requirement_body()

    def payment_required_header(self, requirement: X402PaymentRequirement) -> str:
        # Math: header(R)=C({version,accepts}); clients sign against the finite
        # requirement vector rather than a mutable server session.
        return canonical_json(
            {
                "x402Version": X402_VERSION,
                "accepts": [requirement.accepts_entry()],
                "invoiceId": requirement.invoice_id,
            }
        )

    def _token_payload(self, invoice_id: str, payer: str = "local-dev-wallet") -> dict[str, Any]:
        # Math: local dev payment payload emulates a settled signature by
        # binding invoice id, payer, and a one-time digest token.
        requirement = self._pending_invoices[invoice_id]
        return {
            "x402Version": X402_VERSION,
            "invoiceId": invoice_id,
            "payer": payer,
            "amount": str(requirement.amount_atomic),
            "asset": requirement.asset,
            "network": requirement.network,
            "payloadDigest": requirement.payload_digest,
            "settled": True,
            "token": "local_" + digest_payload({"invoice_id": invoice_id, "payer": payer, "issued_at_ns": time.time_ns()}, size=16),
        }

    def payment_requirements(self, requirement: X402PaymentRequirement) -> dict[str, Any]:
        # Math: facilitator requirements are the same scalar constraints as the
        # 402 accepts entry, projected into the CDP verify/settle body shape.
        payment_requirements = {
            "scheme": requirement.scheme,
            "network": requirement.network,
            "asset": requirement.asset,
            "amount": str(requirement.amount_atomic),
            "payTo": requirement.pay_to,
            "resource": requirement.resource,
            "maxTimeoutSeconds": self.ttl_seconds,
            "extra": {
                "name": requirement.asset,
                "version": "2",
                "invoiceId": requirement.invoice_id,
                "capabilityId": requirement.capability_id,
                "payloadDigest": requirement.payload_digest,
            },
        }
        if requirement.metadata:
            payment_requirements["extensions"] = dict(requirement.metadata)
        return payment_requirements

    def _parse_payment_payload(self, payment_signature: str) -> dict[str, Any]:
        # Math: clients may submit a raw JSON payment payload or a bearer-style
        # wrapper; parsing maps either representation back to one payload point.
        signature = str(payment_signature or "").strip()
        if signature.lower().startswith("bearer "):
            signature = signature[7:].strip()
        parsed = json.loads(signature)
        if not isinstance(parsed, Mapping):
            raise ValueError("payment payload must be a JSON object")
        return dict(parsed)

    def facilitator_body(self, payment_payload: Mapping[str, Any], requirement: X402PaymentRequirement) -> dict[str, Any]:
        # Math: verify and settle both receive (payment payload, requirement);
        # the facilitator checks whether the signed payload satisfies R.
        active_payment_payload = dict(payment_payload)
        active_payment_payload.setdefault("resource", requirement.resource)
        return {
            "x402Version": X402_VERSION,
            "paymentPayload": active_payment_payload,
            "paymentRequirements": self.payment_requirements(requirement),
        }

    def _post_facilitator(self, endpoint: str, body: Mapping[str, Any]) -> dict[str, Any]:
        # Math: facilitator call is an external proof oracle F(endpoint, body).
        # The local gateway treats non-2xx responses as invalid payment facts.
        url = self.facilitator_url.rstrip("/") + endpoint
        try:
            bearer = self._facilitator_bearer_for(endpoint)
        except Exception as exc:
            return {"ok": False, "errorReason": "facilitator_auth_error", "errorMessage": f"{type(exc).__name__}: {exc}"}
        if not bearer:
            return {
                "ok": False,
                "errorReason": "missing_facilitator_auth",
                "errorMessage": "Set VL_X402_FACILITATOR_BEARER/CDP_BEARER_TOKEN or provide a CDP API key file",
            }
        payload = canonical_json(body).encode("utf-8")
        request = urllib.request.Request(
            url,
            data=payload,
            headers={
                "Authorization": f"Bearer {bearer}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                text = response.read().decode("utf-8")
                parsed = json.loads(text) if text else {}
                return dict(parsed) if isinstance(parsed, Mapping) else {"ok": False, "errorReason": "invalid_facilitator_response"}
        except urllib.error.HTTPError as exc:
            error_text = exc.read().decode("utf-8", errors="replace")
            return {"ok": False, "status": exc.code, "errorReason": "facilitator_http_error", "errorMessage": error_text}
        except Exception as exc:
            return {"ok": False, "errorReason": type(exc).__name__, "errorMessage": str(exc)}

    def _facilitator_bearer_for(self, endpoint: str) -> str:
        # Math: explicit bearer B is a constant auth coordinate. Otherwise a
        # CDP key signs a fresh JWT bound to the exact POST facilitator URL.
        if self.facilitator_bearer:
            return self.facilitator_bearer
        if not self.cdp_key_name or not self.cdp_private_key_pem:
            return ""
        url = self.facilitator_url.rstrip("/") + endpoint
        return generate_cdp_jwt_for_url(
            key_name=self.cdp_key_name,
            private_key_pem=self.cdp_private_key_pem,
            request_method="POST",
            url=url,
        )

    def verify_with_facilitator(
        self,
        payment_signature: str,
        requirement: X402PaymentRequirement,
    ) -> dict[str, Any]:
        # Math: production validation is verify(R,payload) followed by
        # settle(R,payload); both must succeed before compute is delivered.
        try:
            payment_payload = self._parse_payment_payload(payment_signature)
        except Exception as exc:
            return {"valid": False, "reason": f"malformed_payment_payload:{type(exc).__name__}", "amount": requirement.amount_atomic}
        body = self.facilitator_body(payment_payload, requirement)
        verified = self._post_facilitator("/verify", body)
        if not bool(verified.get("isValid")):
            return {
                "valid": False,
                "reason": str(verified.get("invalidReason") or verified.get("errorReason") or "facilitator_verify_failed"),
                "amount": requirement.amount_atomic,
                "invoice_id": requirement.invoice_id,
                "facilitator_response": verified,
            }
        settled = self._post_facilitator("/settle", body)
        if not bool(settled.get("success")):
            return {
                "valid": False,
                "reason": str(settled.get("errorReason") or "facilitator_settle_failed"),
                "amount": requirement.amount_atomic,
                "invoice_id": requirement.invoice_id,
                "facilitator_response": settled,
            }
        payment_id = str(settled.get("transaction") or "pay_" + digest_payload(settled, size=12))
        self._settled_payment_ids.add(payment_id)
        del self._pending_invoices[requirement.invoice_id]
        return {
            "valid": True,
            "reason": "facilitator_settled",
            "invoice_id": requirement.invoice_id,
            "payment_id": payment_id,
            "payer": str(settled.get("payer") or verified.get("payer") or "x402-agent"),
            "amount": int(settled.get("amount") or requirement.amount_atomic),
            "asset": requirement.asset,
            "network": requirement.network,
            "resource": requirement.resource,
            "facilitator_response": settled,
        }

    def pay_invoice(self, invoice_id: str, payment_amount: int, *, payer: str = "local-dev-wallet") -> Dict[str, Any]:
        # Math: local settlement accepts payment iff amount_paid >= amount_due;
        # it returns a one-time signature payload for the retry request.
        if invoice_id not in self._pending_invoices:
            return {"status": 404, "error": "Invoice not found"}
        requirement = self._pending_invoices[invoice_id]
        if int(payment_amount) < requirement.amount_atomic:
            return {"status": 400, "error": f"Insufficient payment. Required: {requirement.amount_atomic}"}
        payload = self._token_payload(invoice_id, payer=payer)
        signature = canonical_json(payload)
        self._valid_tokens[signature] = invoice_id
        return {
            "status": 200,
            "token": signature,
            "payment": payload,
        }

    def verify_payment(
        self,
        payment_signature: str | None,
        capability_id: str,
        payload: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        # Math: verification checks the signed payment vector against the
        # pending requirement R and consumes the token so payment is one-use.
        amount_due = self.amount_for(capability_id)
        if amount_due <= 0:
            return {"valid": True, "reason": "free", "amount": 0, "payer": "free"}
        if not payment_signature:
            return {"valid": False, "reason": "missing_payment_signature", "amount": amount_due}
        signature = str(payment_signature).strip()
        if signature.lower().startswith("bearer "):
            signature = signature[7:].strip()
        invoice_id = self._valid_tokens.pop(signature, None)
        payment: dict[str, Any] | None = None
        if invoice_id is None:
            try:
                parsed = json.loads(signature)
                if isinstance(parsed, Mapping):
                    payment = dict(parsed)
                    accepted = payment.get("accepted") if isinstance(payment.get("accepted"), Mapping) else {}
                    extra = accepted.get("extra") if isinstance(accepted.get("extra"), Mapping) else {}
                    invoice_id = str(payment.get("invoiceId") or payment.get("invoice_id") or extra.get("invoiceId") or "")
            except json.JSONDecodeError:
                return {"valid": False, "reason": "malformed_payment_signature", "amount": amount_due}
        if not invoice_id:
            active_payload_digest = digest_payload(dict(payload or {}))
            candidates = [
                key for key, item in self._pending_invoices.items()
                if item.capability_id == str(capability_id) and item.payload_digest == active_payload_digest
            ]
            if len(candidates) == 1:
                invoice_id = candidates[0]
        if not invoice_id or invoice_id not in self._pending_invoices:
            return {"valid": False, "reason": "unknown_or_consumed_invoice", "amount": amount_due}
        requirement = self._pending_invoices[invoice_id]
        active_payload_digest = digest_payload(dict(payload or {}))
        if requirement.capability_id != str(capability_id):
            return {"valid": False, "reason": "capability_mismatch", "amount": amount_due, "invoice_id": invoice_id}
        if requirement.payload_digest != active_payload_digest:
            return {"valid": False, "reason": "payload_digest_mismatch", "amount": amount_due, "invoice_id": invoice_id}
        if requirement.expires_at < _now():
            del self._pending_invoices[invoice_id]
            return {"valid": False, "reason": "expired_invoice", "amount": amount_due, "invoice_id": invoice_id}
        if self.settlement_mode == "facilitator":
            return self.verify_with_facilitator(signature, requirement)
        if payment is None:
            try:
                parsed = json.loads(signature)
                payment = dict(parsed) if isinstance(parsed, Mapping) else {}
            except json.JSONDecodeError:
                payment = {}
        paid_amount = int(payment.get("amount", requirement.amount_atomic))
        if paid_amount < requirement.amount_atomic:
            return {"valid": False, "reason": "insufficient_amount", "amount": amount_due, "invoice_id": invoice_id}
        payment_id = "pay_" + digest_payload({"invoice_id": invoice_id, "signature": signature}, size=12)
        self._settled_payment_ids.add(payment_id)
        del self._pending_invoices[invoice_id]
        return {
            "valid": True,
            "reason": "settled",
            "invoice_id": invoice_id,
            "payment_id": payment_id,
            "payer": str(payment.get("payer", "x402-agent")),
            "amount": requirement.amount_atomic,
            "asset": requirement.asset,
            "network": requirement.network,
            "resource": requirement.resource,
        }

    def payment_response_header(self, verification: Mapping[str, Any], response: Mapping[str, Any] | None = None) -> str:
        # Math: settlement response binds payment id to the delivered resource
        # digest, so pay and compute share one auditable coordinate.
        body = {
            "x402Version": X402_VERSION,
            "settled": bool(verification.get("valid")),
            "paymentId": verification.get("payment_id", ""),
            "invoiceId": verification.get("invoice_id", ""),
            "amount": str(verification.get("amount", 0)),
            "asset": verification.get("asset", self.asset),
            "network": verification.get("network", self.network),
            "facilitator": self.facilitator_url,
            "responseDigest": digest_payload(response or {}),
        }
        return canonical_json(body)

    def marketplace_listing(
        self,
        *,
        base_url: str = "",
        capabilities: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        # Math: listing projects priced capabilities into resource rows whose
        # URLs, payment constraints, and schemas can be indexed by agents.
        priced = self.priced_capabilities()
        resources: list[dict[str, Any]] = []
        for capability_id, price_info in priced.items():
            route = f"/v1/x402/call/{capability_id}"
            resource_url = f"{base_url.rstrip('/')}{route}" if base_url else route
            summary = _mapping(capabilities.get(capability_id, {}) if capabilities else {})
            description = str(summary.get("purpose") or f"{self.service_name} capability {capability_id}")
            accepts = {
                "scheme": DEFAULT_SCHEME,
                "network": self.network,
                "asset": self.asset,
                "payTo": self.pay_to,
                "resource": resource_url,
                "price": price_info["price"],
                "amount": price_info["amount"],
                "maxAmountRequired": price_info["amount"],
                "maxTimeoutSeconds": self.ttl_seconds,
                "description": description,
            }
            resources.append(
                {
                    "type": "http",
                    "resource": resource_url,
                    "method": "POST",
                    "x402Version": X402_VERSION,
                    "description": description,
                    "capability_id": capability_id,
                    "subsystem": str(summary.get("subsystem") or "virtual_layer"),
                    "price": price_info["price"],
                    "proof_contract": _mapping(summary.get("proof_contract")),
                    "input_contract": _mapping(summary.get("input_contract")),
                    "accepts": [accepts],
                    "metadata": self.bazaar_extension(
                        capability_id,
                        capability_summary=summary,
                        price_info=price_info,
                    ),
                }
            )
        return {
            "schema": "intelligent_emulation.x402_marketplace.v1",
            "service": self.service_name,
            "x402Version": X402_VERSION,
            "network": self.network,
            "asset": self.asset,
            "payTo": self.pay_to,
            "facilitator": self.facilitator_url,
            "settlementMode": self.settlement_mode,
            "resource_count": len(resources),
            "resources": resources,
        }

    def call(self, capability_id: str, payload: Dict[str, Any], token: Optional[str] = None) -> Dict[str, Any]:
        # Math: call is a gate function. Free calls pass through; paid calls
        # require verification before the target API is evaluated.
        if self.amount_for(capability_id) == 0:
            return self.target_api.call(capability_id, payload)
        verification = self.verify_payment(token, capability_id, payload)
        if verification.get("valid"):
            return self.target_api.call(capability_id, payload)
        requirement = self.build_requirement(capability_id, payload)
        return self.payment_required_body(requirement)
