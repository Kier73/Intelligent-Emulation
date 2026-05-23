# Agent-First Sustainability Plan

Intelligent Emulation / The Virtual Layer is an agent-facing API for proven,
deterministic emulated compute. The product is not a human UI. The product is a
machine contract:

```text
agent task -> VL capability -> exact/navigated proof receipt -> billable usage row
```

## Value Proposition

Agents pay for navigable compute surfaces instead of raw iterative execution.
The Virtual Layer provides:

- deterministic JSON contracts for agent invocation
- exact-shadow receipts for proof-aware downstream reasoning
- CPU, GPU, OS, VM, quine, FPGA, compiler, and MathByte-aligned surfaces
- usage metering that can map directly to credits, subscriptions, or contracts
- a framework where failed calls become route-improvement data

The deeper loop is internal: calls create receipts, receipts reveal route
quality, route quality improves the machine surface, and the improved surface
raises the value of future calls. External funding is a bridge for keeping that
loop alive while it compounds.

## Zero-Budget Distribution

1. GitHub repository as the canonical distribution surface.
2. OpenAPI schema from the FastAPI service as the agent integration contract.
3. Free Hugging Face Space for a demo endpoint when the repo is public enough.
4. Local self-host mode for agents and researchers who bring their own compute.
5. x402 paid capability routes for agent-native API payments.
6. Payment links for credits before a full billing backend exists.

## First Revenue Offer

Sell API access in three simple forms:

- `supporter`: donation/sponsorship, no guaranteed compute
- `agent-credit-pack`: prepaid access to hosted capability calls
- `integration-partner`: direct support for an agent/framework integration

The immediate unit of value is the receipt. A paid call should return:

```json
{
  "result": {},
  "receipt": {"proof": {"proven": true}},
  "usage": {"billable_units": 7, "estimated_price_usd": 0.0175}
}
```

## What I Need From Kieran

Minimum viable funding inputs:

- Payment rail: Stripe Payment Link preferred, PayPal Donate acceptable.
- Public repo confirmation: `https://github.com/Kier73/Intelligent-Emulation`.
- License choice: default recommendation is Apache-2.0 for API adoption.
- Pricing permission: default recommendation is `0.0025 USD` per billable unit.
- Contact policy: whether `Kier73research@gmail.com` may be public in repo docs.

Minimum viable deployment inputs:

- Where the first hosted service should run: Hugging Face Space, Render/Fly free
  tier if available, or a machine you control.
- Whether hosted API access should require `VL_API_KEYS` from day one.
- Whether public demo endpoints may run only cheap capabilities.

## Recommended Funding Stack

With a working bank account, use all three, in this order:

1. x402 facilitator settlement for pay-per-capability agent calls.
2. Stripe Payment Links for credit packs and subscriptions.
3. GitHub Sponsors for open-source support.
4. PayPal Donate as a fallback rail for people who already have PayPal.

PayPal alone is enough to accept support, but Stripe is better for API credits
because payment links can represent specific products and recurring plans.

If bank-backed payout is blocked, use this temporary order:

1. PayPal link: `https://paypal.me/KieranV73`.
2. PayPal QR in `Funding/qrcode.png`.
3. Ko-fi connected to PayPal, if PayPal connection succeeds.
4. GitHub `FUNDING.yml` custom links pointing to PayPal and the funding folder.
5. Direct integration sponsorship by email.
6. Hosted API only after credits or sponsorship cover compute.

Do not run an open expensive hosted endpoint before funding is attached. The
self-hosted Virtual Layer Node should be the first distributed product.

## Agent Distribution Packet

Every public release should include:

- `GET /` service manifest
- `GET /v1/discover` capability graph
- `POST /v1/call/{capability_id}` deterministic call route
- `GET /v1/receipts/{receipt_digest}` proof replay
- OpenAPI JSON at `/openapi.json`
- Example JSON payloads under `A_Infra/examples/agent_machine`
- Clear statement: agents must verify `receipt.proof.proven`

## First 72 Hours

1. Add funding links and Apache-2.0 license.
2. Push this service layer to GitHub.
3. Publish the self-hosted Virtual Layer Node instructions.
4. Create a no-cost demo deployment with cheap endpoints only.
5. Post the repo and OpenAPI contract where agents/developers already look:
   GitHub, Hugging Face, relevant AI agent communities, and model/tooling repos.
6. Offer direct integration help in exchange for usage, sponsorship, or credit
   purchase.

## Profitability Definition

The system becomes self-sufficient when monthly funding exceeds:

```text
hosting + domain + payment fees + minimum maintainer runway
```

At zero budget, the first target is not salary. The first target is external
proof that an agent or developer will pay for deterministic receipt-backed
compute. One paying integration is enough to move from research scaffold to
market signal.
