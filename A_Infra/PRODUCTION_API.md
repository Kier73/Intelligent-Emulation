# Intelligent Emulation Agent API

`virtual_layer_service.py` wraps the existing `AgentMachineAPI` in a production
HTTP shell for agents. It keeps deterministic receipts as the source of truth
and adds service discovery, API-key authentication, receipt lookup, and usage
metering for funding.

## Run Locally

```powershell
cd A_Infra
$env:VL_API_KEYS="dev-secret"
python -m uvicorn virtual_layer_service:app --host 127.0.0.1 --port 8080
```

## Core Routes

- `GET /` returns the machine-readable service manifest.
- `GET /health` returns shallow file-presence health.
- `GET /v1/agent/manifest` returns the agent protocol basis.
- `POST /v1/agent/route-plan` ranks candidate capability routes.
- `GET /v1/discover` returns current machine capabilities.
- `POST /v1/call/{capability_id}` invokes a deterministic capability.
- `POST /v1/batch` invokes multiple deterministic capabilities and aggregates
  receipt digests.
- `POST /v1/graphs/execute` executes a DAG of capability calls with references
  to prior node outputs.
- `GET /v1/mathbyte/index` returns the indexed MathByte document/codon basis.
- `POST /v1/mathbyte/search` ranks MathByte documents for a query.
- `POST /v1/procedural/blueprint` generates a deterministic AI model/agent
  blueprint from objective and constraints.
- `POST /v1/procedural/synthesize` generates an interactable MathByte model
  from a described system.
- `POST /v1/procedural/interact` applies input to a synthesized model and
  verifies exact-shadow emulation.
- `POST /v1/procedural/proof-demo` composes synthesis and interaction into one
  proof-bearing evidence bundle.
- `POST /v1/mathbyte/10t/architecture` returns the streaming 10T tensor/shard
  ledger summary without materializing the full manifest.
- `POST /v1/mathbyte/10t/tensor-window` pages tensor metadata.
- `POST /v1/mathbyte/10t/shard-window` pages global parameter shards.
- `POST /v1/mathbyte/10t/parameter-page` reads coordinate-stable generated
  parameter values.
- `POST /v1/mathbyte/10t/prefix-projection` executes bounded virtual-weight
  projections with exact-shadow receipts.
- `POST /v1/mathbyte/10t/state/commit` persists model state into a digest
  journal.
- `POST /v1/mathbyte/10t/generate` streams JSONL byte events and persists the
  stream session.
- `POST /v1/gpu/processes` creates or reopens a persistent GPU process.
- `POST /v1/gpu/processes/{process_id}/run` runs a VRAM-backed GPU kernel with
  exact-shadow proof and event-chain persistence.
- `GET /v1/gpu/processes/{process_id}` reads and verifies the GPU process event
  chain.
- `POST /v1/gpu/processes/{process_id}/commit-mathbyte-state` commits the GPU
  process state into a 10T MathByte journal.
- `POST /v1/self/offload-plan` plans recursive internal offload.
- `POST /v1/self/offload` executes work by routing into this node's own
  capabilities, shards, graphs, or GPU process layer.
- `GET /v1/self/offload-trace` reads and verifies the recursive offload trace.
- `POST /v1/wasm/compile` compiles WebAssembly Text into MathByte codon-chain
  structure.
- `POST /v1/wasm/invoke` invokes a WAT export through the deterministic
  MathByte stack-machine host.
- `POST /v1/translate/plan` normalizes host, agent, web, browser, kernel,
  code, or WAT envelopes into an internal route.
- `POST /v1/translate/execute` translates an envelope and executes the selected
  internal capability with an outer receipt.
- `POST /v1/chip/compile` compiles finite truth-table kernels into ANF,
  Verilog, WAT, and assembly with exact WAT validation.
- `POST /v1/scaffold/audit` ranks TODOs, placeholders, stubs, mocks, demos,
  toys, and pass-only coordinates for utility promotion.
- `POST /v1/call/benchmark.reproducible_proof` runs host-baseline-vs-VL proof
  workloads and returns stable functional evidence digests.
- `POST /v1/call/benchmark.industry_scale` runs the QEMU/AWS-style capability
  coverage benchmark and logs every API call.
- `POST /v1/call/fabric.distributed_agent_frame` plans agent nodes, shards
  suitable work, executes child capabilities, and aggregates receipts into one
  distributed frame proof.
- `POST /v1/call/compute.post_ground_navigate` pays for a finite affine
  byte-ring ground, then navigates later timestamps algebraically with a proof
  receipt.
- `POST /v1/call/compute.universal_frontier` reports universal representation
  boundaries, executable speedup theorem classes, planned proof classes, and
  industry comparison baselines.
- `POST /v1/call/training.closed_form_adapter` trains a convex linear adapter
  by normal equations and compares against gradient replay.
- `POST /v1/call/bitpredict.byte_trace_expand` fits byte snapshots into
  recurrence or finite-cycle laws and predicts target-cycle bytes.
- `POST /v1/call/compute.byte_task_runtime` profiles any byte-representable
  task and optionally runs byte prediction plus VL OS/app workloads.
- `POST /v1/call/benchmark.byte_task_runtime` runs the byte/app/OS benchmark
  suite and returns an evidence digest.
- `POST /v1/call/funding.operations_plan` builds a receive-only agent funding
  packet, private operations log entry, Bazaar merchant status, and mining
  feasibility benchmark.
- `GET /v1/x402/manifest` returns the x402/Bazaar-ready paid resource
  manifest with capability id, subsystem, price, input contract, proof contract,
  example payload, proof acceptance rule, and Bazaar metadata.
- `POST /v1/x402/call/{capability_id}` invokes a capability through the x402
  payment flow.
- `POST /v1/x402/dev/pay` issues a local one-time payment signature for tests
  and demos only.
- `POST /v1/offload` accepts connector-style compute tasks.
- `GET /v1/receipts/{receipt_digest}` reopens persisted proof receipts.
- `POST /v1/receipts/{receipt_digest}/replay` replays the original call and
  compares proof coordinates.
- `POST /v1/receipts/compare` compares receipt equivalence classes.
- `GET /v1/metering/usage` returns billable usage totals.

## Funding Hook

Usage rows are appended to:

```text
agent_machine_state/usage/usage_ledger.jsonl
```

Each row records request id, principal id, capability id, payload and response
digests, receipt digest, billable units, and estimated price. Set
`VL_UNIT_PRICE_USD` to change unit pricing and `VL_BILLING_URL` to advertise a
checkout or account-management URL in the service manifest.

Temporary support rail:

```text
https://paypal.me/KieranV73
```

Receive-only agent funding packet:

```powershell
python A_Infra\funding_operations.py --workspace . --profile proof --benchmark-iterations 2048 --check-bazaar-merchant --output-root .benchmarks\funding_operations
```

This writes `.benchmarks/funding_operations/latest_summary.json`,
`A_Infra/distribution/agent_funding_operations_packet.json`, and a local
`_private_ops/funding_operations_log.md` entry. It does not spend, trade,
export keys, create accounts, or activate mining.

## Example Call

```powershell
$headers = @{ Authorization = "Bearer dev-secret"; "Content-Type" = "application/json" }
$body = @{ left = @(1,2,3); right = @(4,5,6) } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8080/v1/call/emulation.vector_add_i64 -Headers $headers -Body $body
```

The response includes the original machine receipt plus a `usage` row, so an
agent can verify correctness and account for cost in the same packet.

## x402 Paid Agent Route

The x402 route wraps the same deterministic capability surface in HTTP-native
payment headers:

```text
POST /v1/x402/call/{capability_id}
```

If the capability has a nonzero x402 price, the first call returns HTTP `402`
with a `PAYMENT-REQUIRED` header. The agent signs or pays the requirement and
retries the same request with `PAYMENT-SIGNATURE`. A successful paid response
returns the normal proof receipt, a usage row, `x402_payment`, and a
`PAYMENT-RESPONSE` settlement header.

Configuration:

```powershell
$env:VL_X402_PRICE_TABLE='{"emulation.vector_add_i64":"$0.001"}'
$env:VL_X402_NETWORK="eip155:8453"
$env:VL_X402_ASSET="USDC"
$env:VL_X402_PAY_TO="0x51460A54743427D277F578D573abbab71464F845"
$env:VL_X402_FACILITATOR_URL="https://api.cdp.coinbase.com/platform/v2/x402"
$env:VL_X402_MODE="facilitator"
$env:VL_X402_CDP_KEY_FILE="..\coinbase\cdp_api_key_recieve.json"
$env:VL_PUBLIC_BASE_URL="https://your-public-virtual-layer-host.example"
$env:VL_X402_ENABLE_DEV_PAY="0"
```

Production should verify and settle through the CDP x402 facilitator when
accepting real payments. `VL_X402_PAY_TO` must be a receiving wallet address
for the selected network; if unset, the service discovers the public receive
address in `coinbase/virtual_layer_x402_receive_address.json`.
`VL_PUBLIC_BASE_URL` must be the public HTTPS origin agents and market crawlers
can reach. Facilitator auth can be generated from `VL_X402_CDP_KEY_FILE`; if unset, the service discovers
`coinbase/cdp_api_key_recieve.json`, `coinbase/cdp_api_key_receive.json`,
`coinbase/cdp_api_key.json`, or `coinbase/cdp_api_key_full_perm.json` in that
order. A short-lived CDP JWT may also be supplied through
`VL_X402_FACILITATOR_BEARER` or `CDP_BEARER_TOKEN`. The live checker rejects
malformed EVM addresses, localhost/private origins, and non-HTTPS URLs. The
local development route exists only for tests:

```powershell
$env:VL_X402_ENABLE_DEV_PAY="1"
$first = Invoke-WebRequest -Method Post -Uri http://127.0.0.1:8080/v1/x402/call/emulation.vector_add_i64 -Headers @{"Content-Type"="application/json"} -Body '{"left":[1],"right":[2]}' -SkipHttpErrorCheck
$invoice = ($first.Content | ConvertFrom-Json).detail.invoice
$paid = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8080/v1/x402/dev/pay -Headers @{"Content-Type"="application/json"} -Body (@{ invoice_id=$invoice.id; amount=$invoice.amount } | ConvertTo-Json)
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8080/v1/x402/call/emulation.vector_add_i64 -Headers @{"Content-Type"="application/json"; "PAYMENT-SIGNATURE"=$paid.token} -Body '{"left":[1],"right":[2]}'
```

After a real funded production payment, save the paid response transcript with
`status`, `headers`, and `body`, then verify and redact it:

```powershell
python A_Infra\agent_market_settlement_evidence.py live_settlement_transcript.json
```

The verifier requires facilitator-backed settlement, rejects local dev payment
evidence, checks the `PAYMENT-RESPONSE` digest against the response body, and
writes `.benchmarks/agent_market_settlement/latest_settlement_evidence.json`.

To generate the Bazaar launch packet, public tunnel commands, and production
x402 environment map:

```powershell
python A_Infra\x402_bazaar_launch.py --public-base-url https://your-public-virtual-layer-host.example --output-root .benchmarks\x402_bazaar_launch
```

To start a temporary Cloudflare tunnel and keep the service online:

```powershell
python A_Infra\x402_bazaar_launch.py --start --port 8080 --keep-running --output-root .benchmarks\x402_bazaar_launch
```

To capture the exact unpaid `PAYMENT-REQUIRED` vector a funded payer must sign:

```powershell
python A_Infra\x402_bazaar_launch.py --public-base-url ${VL_PUBLIC_BASE_URL} --capture-requirement --output-root .benchmarks\x402_bazaar_launch
```

Durable endpoint operator:

```powershell
python A_Infra\x402_durable_endpoint_operator.py --public-base-url ${VL_PUBLIC_BASE_URL} --execute-live-checks --capture-requirement
```

Continuous operator loop with funding search:

```powershell
python A_Infra\x402_durable_endpoint_operator.py --loop --public-base-url ${VL_PUBLIC_BASE_URL} --execute-live-checks
```

Windows helper:

```powershell
powershell -ExecutionPolicy Bypass -File A_Infra\distribution\run_durable_endpoint.ps1 -StartService -StartQuickTunnel -ExecuteLiveChecks -CaptureRequirement
```

The operator writes a public byte/MathByte endpoint model to
`A_Infra/distribution/virtual_layer_public_endpoint_model.json`, exposes it
through `GET /v1/public-endpoint-model`, and refreshes a receive-only
funding-search queue. The model includes a canonical byte profile, a
Versor-inspired readiness projection, the latest x402 requirement/settlement
state, Bazaar indexing state, and top funding leads. It does not spend, trade,
export keys, create external accounts, or send outreach by itself.

For the operator flow that captures the requirement, retries with a funded
payment signature, writes the raw transcript, and runs the verifier:

```powershell
python A_Infra\agent_market_settlement_capture.py --base-url https://your-public-virtual-layer-host.example --payment-signature-file payment_signature.json
```

If no payment signature is provided, the capture helper only writes
`.benchmarks/agent_market_settlement/latest_payment_requirement.json` so a
funded x402 client can pay/sign the exact requirement. The helper stores only a
digest of the submitted payment signature in the request transcript.

## MCP Control

`MCP/vl_mcp_server.py` exposes the same capability surface to MCP hosts. It maps
capability ids to tool names by replacing dots with double underscores, and adds
three x402/Bazaar meta-tools:

```text
vl__x402_manifest
vl__market_readiness
vl__autonomous_value_loop
```

Capability tools accept `payload`, `use_x402`, `payment_signature`, and
`request_id`, so an agent can discover, pay, call, and preserve usage evidence
without hardcoding raw HTTP routes.

`vl__autonomous_value_loop` follows the Bazaar outline sequence:
`strategy.opportunity_radar`, `agent.usecase_lab`,
`compute.post_ground_navigate`, `fabric.distributed_agent_frame`,
`funding.evidence_bundle`, `benchmark.reproducible_proof`, and
`funding.operations_plan`, with `mission.grand_challenge_lab` optional.

To prove the CDP key can authenticate to the production facilitator without
spend or trade behavior, run the live readiness check with the safe supported
schemes probe:

```powershell
python A_Infra\agent_market_live_check.py --check-cdp-supported --discover-cdp-evm-accounts --output .benchmarks\agent_market_live_check\latest_live_check.json
```

Those probes sign only read endpoints: x402 `GET /supported` and CDP
`GET /v2/evm/accounts`. They confirm facilitator support for the configured
x402 kind, check whether a pre-existing CDP EVM account can be used as a
receive address, and write a redacted artifact. The current receive address was
created through the Coinbase App receive-address API for Base USDC and is
recorded in `coinbase/virtual_layer_x402_receive_address.json`.

## Procedural Blueprint Call

```powershell
$body = @{
  objective = "byte model agent emulation with MathByte interpreter"
  constraints = @{ budget_mode = "zero_upfront"; d_model = 384; n_heads = 6 }
} | ConvertTo-Json -Depth 6
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8080/v1/procedural/blueprint -Headers $headers -Body $body
```

This returns a `blueprint_digest`, MathByte source coordinates, codon chains,
and an agent contract. It is intended as the zero-cost first step before any
model training or hosted execution.

## Interactable Model Proof Demo

```powershell
$body = @{
  description = "emulate a linear congruential generator"
  constraints = @{ system_kind = "linear_congruential_generator"; a = 5; c = 1; m = 16 }
  input = @{ seed = 7; steps = 5 }
} | ConvertTo-Json -Depth 8
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8080/v1/procedural/proof-demo -Headers $headers -Body $body
```

The output includes a generated `interactive_mathbyte_model`, the interaction
result, proof claims, and a receipt whose exact and navigated projection digests
match.

## GPU Process Proof

```powershell
$body = @{
  description = @{ purpose = "agent GPU process" }
  config = @{ process_id = "agent_gpu_process" }
} | ConvertTo-Json -Depth 6
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8080/v1/gpu/processes -Headers $headers -Body $body

$body = @{
  operation = "matmul_i64"
  inputs = @{
    size = 2
    left = @(1,2,3,4)
    right = @(5,6,7,8)
  }
} | ConvertTo-Json -Depth 8
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8080/v1/gpu/processes/agent_gpu_process/run -Headers $headers -Body $body
```

The run returns `[19, 22, 43, 50]`, a public `AgentMachineReceipt`, the lower
VM/kernel evidence, and a digest-linked GPU process event.

## Recursive Self-Offload

```powershell
$body = @{
  objective = "scale vector addition through recursive self-offload"
  task = @{
    kind = "compute"
    operation = "vector_add"
    inputs = @{
      left = @(1,2,3,4,5)
      right = @(10,20,30,40,50)
    }
  }
  constraints = @{ max_shard_items = 2 }
} | ConvertTo-Json -Depth 10
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8080/v1/self/offload -Headers $headers -Body $body
```

This produces three internal child calls, merges the output to
`[11, 22, 33, 44, 55]`, returns an outer receipt, and appends a trace event.

## Translation And WAT Hosting

```powershell
$wat = '(module (func $add_mul (export "add_mul") (param $a i32) (param $b i32) (result i32) local.get $a local.get $b i32.add i32.const 3 i32.mul))'
$body = @{ wat = $wat; export = "add_mul"; args = @(4,5) } | ConvertTo-Json -Depth 8
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8080/v1/wasm/invoke -Headers $headers -Body $body
```

The invocation result is `27`. The receipt compares exact parsed WAT execution
against the navigated compiled MathByte structure.

Universal envelope form:

```powershell
$body = @{
  origin = "browser"
  browser_event = @{
    type = "wasm.invoke"
    wat = $wat
    export = "add_mul"
    args = @(2,6)
  }
} | ConvertTo-Json -Depth 10
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8080/v1/translate/execute -Headers $headers -Body $body
```

The translation result routes to `wasm.invoke`, returns `24`, preserves the
child WAT receipt, and wraps it in a `translation.execute` receipt.

## Distributed Agent Frame

```powershell
$body = @{
  objective = "distributed vector addition for agent shards"
  operation = "vector_add"
  inputs = @{
    left = @(1,2,3,4)
    right = @(10,20,30,40)
  }
  max_shard_items = 2
  max_workers = 2
} | ConvertTo-Json -Depth 8
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8080/v1/call/fabric.distributed_agent_frame -Headers $headers -Body $body
```

The result includes `plan.plan_digest`, `aggregate_proof.frame_digest`,
`aggregate_proof.all_proven`, the merged `output`, and a persisted
distributed-frame event digest. Explicit `nodes` may use `local` endpoints or
remote HTTP(S) AgentMachine-compatible endpoints. When a remote node omits
`capabilities`, the planner probes `/v1/discover`; execution calls
`/v1/call/{capability_id}`. Agents can also pass `node_registry_path` to load a
JSON registry shaped as `{"nodes": [...]}` or a bare node list; inline `nodes`
override repeated registry `node_id` descriptors. Secret-bearing node metadata
is redacted from returned plans and receipts after dispatch.

## Post-Ground Compute Navigation

```powershell
$body = @{
  operation = "repeated_add_mod"
  bits = 64
  initial = 7
  increment = 3
  ground_timestamp = 32
  target_timestamp = 1000000000000
} | ConvertTo-Json -Depth 6
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8080/v1/call/compute.post_ground_navigate -Headers $headers -Body $body
```

The result includes `ground.ground_digest`, `navigation.result`,
`proof.algebraic_identity`, `economics.hardware_steps_replaced`, and a normal
receipt proof. This proves the affine law identity
`f^(t-g)(f^g(x0)) = f^t(x0)` and replaces sequential post-ground ticks with
`O(log n)` law navigation.

## Universal Compute Frontier

```powershell
$body = @{
  operation = "repeated_add_mod"
  increment = 3
  ground_timestamp = 32
  target_timestamp = 1000000
} | ConvertTo-Json -Depth 6
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8080/v1/call/compute.universal_frontier -Headers $headers -Body $body
```

The result labels the operation as executable, planned, or representation-only.
Unknown black-box tasks remain byte-representable but receive no acceleration
claim until a law, invariant, cycle, or closed form is found.

## Closed-Form Adapter Training

```powershell
$body = @{
  features = @(@(0),@(1),@(2),@(3),@(4),@(5))
  targets = @(3,5,7,9,11,13)
  gradient_steps = 8
  learning_rate = 0.01
} | ConvertTo-Json -Depth 6
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8080/v1/call/training.closed_form_adapter -Headers $headers -Body $body
```

The proof is class-bounded: for convex linear adapters, the optimum solves
`(X^T X + lambda I)w = X^T y`, replacing gradient replay with one linear solve.

## Byte-Task Runtime

Predict a byte trace:

```powershell
$body = @{
  trace_snapshots = @("00012a","03062a","060b2a","09102a")
  target_cycle = 10
  expected_snapshot = "1e332a"
  word_bits = 8
} | ConvertTo-Json -Depth 6
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8080/v1/call/bitpredict.byte_trace_expand -Headers $headers -Body $body
```

Run an arbitrary byte task through the frontier and OS/app layer:

```powershell
$body = @{
  object = @{ task = "app payload"; items = @(1,2,3) }
  run_apps = $true
  profile = "smoke"
} | ConvertTo-Json -Depth 8
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8080/v1/call/compute.byte_task_runtime -Headers $headers -Body $body
```

Run the byte/app/OS benchmark:

```powershell
$body = @{ profile = "smoke" } | ConvertTo-Json -Depth 4
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8080/v1/call/benchmark.byte_task_runtime -Headers $headers -Body $body
```

The benchmark covers affine byte prediction, finite-cycle byte prediction,
arbitrary JSON byte representation, cached boot/context/syscall behavior,
SQL aggregation, web request replay, and VM boot/migration/replication.

## Reproducible Proof Benchmark

```powershell
$body = @{ profile = "proof" } | ConvertTo-Json -Depth 4
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8080/v1/call/benchmark.reproducible_proof -Headers $headers -Body $body
```

The run compares independent host baselines against VL outputs for vector add,
matrix multiply, GPU process execution, self-offload, distributed agent-frame
sharding, post-ground navigation, closed-form adapter training, byte prediction,
finite-cycle navigation, the byte-task runtime, affine SQL aggregation, WAT
execution, browser translation, and 500B/10T model architecture floors.
Evidence is written to `.benchmarks/reproducible_proof*` and summarized by
`functional_evidence_digest` and `reproducibility_digest`.

Custom suites can be supplied with:

```powershell
$body = @{
  profile = "smoke"
  suite_file = "A_Infra\reproducible_proof_suite.example.json"
} | ConvertTo-Json -Depth 4
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8080/v1/call/benchmark.reproducible_proof -Headers $headers -Body $body
```

## CHIP Compile Call

```powershell
$body = @{
  input_bits = 2
  output_bits = 1
  truth_table = @{ "0" = 0; "1" = 0; "2" = 0; "3" = 1 }
  module_name = "VL_AND_Cell"
} | ConvertTo-Json -Depth 8
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8080/v1/chip/compile -Headers $headers -Body $body
```

The result includes ANF term `y0=x0*x1`, generated Python/netlist, Verilog,
WAT, assembly text, target digests, and full-domain validation rows.

## Scaffold Audit Call

```powershell
$body = @{ include_vendor = $false; limit = 25 } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8080/v1/scaffold/audit -Headers $headers -Body $body
```

This returns a ranked frontier of unfinished or demo-only coordinates, excluding
vendor/reference trees and large generated artifacts by default.

## 10T Streaming Call

```powershell
$body = @{
  prompt = "VL"
  steps = 2
  width = 4
  constraints = @{}
} | ConvertTo-Json -Depth 8
Invoke-WebRequest -Method Post -Uri http://127.0.0.1:8080/v1/mathbyte/10t/generate -Headers $headers -Body $body
```

The response body is JSONL: one `session_start` row, one row per generated byte,
and one `final` row with the metering record.
