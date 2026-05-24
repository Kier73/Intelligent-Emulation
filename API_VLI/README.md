# API_VLI

API_VLI is the API-space perception layer for Intelligent Emulation.

It has three prototype components:

- `API_VLI.py`: endpoint discovery, endpoint observation, schema field graph construction, and intent routing.
- `Interstice.py`: protocol-layer observations across DNS, TCP, TLS, HTTP, content, and temporal channels.
- `MEMBRANE.py`: receive-address, publication, and value-monitoring membrane.

## Safety Boundary

The repo integration treats API_VLI as a proof-bearing substrate first and a live network actor second.

By default, Intelligent Emulation calls API_VLI through `A_Infra/api_vli_bridge.py`, which performs deterministic local graph construction and does not create accounts, generate external identities, publish artifacts, spend funds, export keys, or attempt live outreach.

Generated membrane and payment artifacts are ignored by `API_VLI/.gitignore`. Do not commit `membrane_state.json`, payment signatures, local private keys, or disposable identity credentials.

## Revenue Surface

The connected payable surface is:

```text
api_vli.field_map -> /v1/x402/call/api_vli.field_map
api_vli.economic_closure -> /v1/x402/call/api_vli.economic_closure
```

The capability returns:

- API_VLI source digests
- deterministic field graph and wormhole routes
- a byte-reservoir contract for `Interstice.ReservoirCore`
- an intent route over API schema fields
- financial channel blockers and next actions
- no-human-loop safety flags

This makes API_VLI saleable as receipt-backed API-intelligence work while keeping live account creation and settlement as explicit external gates.

## Economic Closure Map

`A_Infra/api_vli_economic_closure.py` connects API_VLI to the wider Intelligent Emulation architecture:

- trained fabric ByteModels in `A_Infra/vl_fabric_byte_model.py`
- procedural byte transformers in `Procedural Architecture Generation/models/`
- 500B/10T MathByte coordinates in `A_Infra/mathbyte_500b_model.py`
- CPU, bit-predict, and RAI byte-coordinate sources
- x402 receive, settlement, Bazaar, and funding-operation surfaces
- guarded mining proof paths as signals only

The governing predicate is:

```text
economic_closure = public_https_ready AND exists(external valid settled payment event with amount > 0)
```

Without that event the route produces a blocker map and proof receipt, not a revenue claim. Mining activation remains forbidden unless owned hardware, provider permission, positive expected value, and a payout route are all established.

## Byte Reservoir Interface

`Interstice.py` now separates snapshot readout from recurrent dynamics:

```text
ReservoirMatrix = CSV/readout matrix over observation vectors
ReservoirCore   = echo-state recurrence + byte serialization
```

The governing update law is:

```text
x[t] = tanh(W_in * u[t] + W_res * x[t-1])
```

where `u[t]` is the 36-float INTERSTICE vector and `x[t]` is serialized as little-endian int16 bytes for byte-language context windows. `bytes_to_action()` maps byte model output back into finite action coordinates such as next probe URLs and Router intent fields.
