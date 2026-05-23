# Product Surface Decision

The API is important, but it should not be the only product surface.

With a zero-dollar budget, a hosted API creates immediate cost pressure:

```text
users -> hosted calls -> maintainer pays compute before revenue clears
```

The better first product shape is:

```text
self-hosted agent node -> proof receipts -> optional paid hosted credits
```

## Recommended Product Stack

1. **Virtual Layer Node**

   A self-hosted agent compute node. This is the immediate product because it
   costs nothing to distribute through GitHub and lets agents run the framework
   wherever they already have compute.

2. **Agent Protocol / Tool Contract**

   The machine-readable contract: OpenAPI, JSON capability manifest, receipts,
   and examples. This lets agents integrate without a human-facing app.

3. **Hosted API**

   A later convenience product. Hosted calls should be API-key gated and
   limited to cheap proof-backed capabilities until payment rails are stable.

4. **Integration Bounties / Partner Work**

   The earliest revenue path may be one agent framework or developer paying for
   integration help, not anonymous API traffic.

## Product Names

- Service: `Intelligent Emulation`
- Layer/product category: `The Virtual Layer`
- Installable unit: `Virtual Layer Node`
- Model direction: `MathByte Language and Emulation Model`

## Why This Beats Hosted-API-Only

- no infrastructure cost to distribute
- agents can run local calls immediately
- every usage still generates proof receipts
- hosted API can arrive after demand is proven
- contributors can improve substrates without waiting for central deployment

## Practical Offer

The first offer should be:

```text
Install Virtual Layer Node.
Call /v1/agent/manifest.
Call /v1/discover.
Ask /v1/agent/route-plan for candidate routes.
Invoke deterministic capabilities.
Verify receipt.proof.proven.
Sponsor or pay for hosted credits if you need maintained uptime.
```

This keeps the architecture agent-first and lets distribution happen before
bank-backed payout infrastructure is solved.

## Internal Value Loop

The system should be allowed to discover value in its own operation:

```text
route -> receipt -> proof/failure signal -> substrate improvement -> stronger route
```

Do not force every internal value signal into a financial frame. Funding is a
runtime resource, not the whole measure of the Virtual Layer.
