# Live x402 Funding Window

Status: ready for funded payer signature
Opened: 2026-05-24T02:54Z
Public origin: https://switched-transmission-withdrawal-friendship.trycloudflare.com

## First-Dollar Offer

```text
capability_id = api_vli.economic_closure
resource      = https://switched-transmission-withdrawal-friendship.trycloudflare.com/v1/x402/call/api_vli.economic_closure
price         = $1.000 USDC
amount        = 1000000 atomic USDC
network       = eip155:8453
payTo         = 0x51460A54743427D277F578D573abbab71464F845
facilitator   = https://api.cdp.coinbase.com/platform/v2/x402
```

This route sells the receipt-backed closure map tying API_VLI reservoirs,
trained fabric ByteModels, procedural BLT, MathByte 10T, CPU/bitpredict/RAI
traces, x402, and funding guards into one proof packet.

## Buyer Flow

1. `POST` JSON to the resource above.
2. Receive `402 Payment Required` with a `PAYMENT-REQUIRED` header.
3. Build a funded x402 payment payload for the returned requirement.
4. Retry the same `POST` with `PAYMENT-SIGNATURE`.
5. Accept only a response with `receipt.proof.proven == true`.

Example request body:

```json
{
  "workspace": ".",
  "public_base_url": "https://switched-transmission-withdrawal-friendship.trycloudflare.com"
}
```

## Current Evidence

```text
health check: 200 OK
x402 manifest: 200 OK
resource_count: 40
dev_pay_enabled: false
settlement_mode: facilitator
CDP supported check: supports eip155:8453 exact x402 v2 with Bazaar extension
merchant discovery: not indexed yet
```

The most recent captured first-dollar requirement returned:

```text
invoice_id = x402_4ef5a247a25609fc009ea504
price      = $1.000
amount     = 1000000
bazaar_ext = true
```

Do not rely on that invoice id after expiry. A buyer should always request a
fresh `PAYMENT-REQUIRED` vector from the live route.

## Known Blocker

No revenue has been claimed yet. Coinbase Bazaar discovery currently requires
at least one successful CDP settlement before merchant resources are indexed.
The endpoint is therefore at the useful pre-index state:

```text
public x402 resource exists -> funded buyer signature needed -> settlement -> Bazaar index
```
