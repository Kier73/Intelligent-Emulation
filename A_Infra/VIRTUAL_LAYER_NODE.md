# Virtual Layer Node

The Virtual Layer Node is the zero-budget distribution product for Intelligent
Emulation. It lets an agent run the system on its own compute, inspect the
capability surface, invoke deterministic operations, and verify proof receipts.

## Run

```powershell
cd A_Infra
python -m uvicorn virtual_layer_service:app --host 127.0.0.1 --port 8080
```

Optional API-key gate:

```powershell
$env:VL_API_KEYS="local-agent-key"
python -m uvicorn virtual_layer_service:app --host 127.0.0.1 --port 8080
```

## Agent Contract

```text
GET  /
GET  /health
GET  /v1/agent/manifest
POST /v1/agent/route-plan
GET  /v1/discover
POST /v1/call/{capability_id}
GET  /v1/x402/manifest
POST /v1/x402/call/{capability_id}
POST /v1/batch
POST /v1/graphs/execute
GET  /v1/mathbyte/index
POST /v1/mathbyte/search
POST /v1/procedural/blueprint
POST /v1/procedural/synthesize
POST /v1/procedural/interact
POST /v1/procedural/proof-demo
POST /v1/mathbyte/10t/architecture
POST /v1/mathbyte/10t/tensor-window
POST /v1/mathbyte/10t/shard-window
POST /v1/mathbyte/10t/parameter-page
POST /v1/mathbyte/10t/prefix-projection
POST /v1/mathbyte/10t/state/commit
GET  /v1/mathbyte/10t/state/{model_id}
POST /v1/mathbyte/10t/generate
POST /v1/gpu/processes
POST /v1/gpu/processes/{process_id}/run
GET  /v1/gpu/processes/{process_id}
POST /v1/gpu/processes/{process_id}/commit-mathbyte-state
POST /v1/self/offload-plan
POST /v1/self/offload
GET  /v1/self/offload-trace
POST /v1/wasm/compile
POST /v1/wasm/invoke
POST /v1/translate/plan
POST /v1/translate/execute
POST /v1/chip/compile
POST /v1/scaffold/audit
POST /v1/offload
GET  /v1/receipts/{receipt_digest}
POST /v1/receipts/{receipt_digest}/replay
POST /v1/receipts/compare
GET  /v1/metering/usage
GET  /openapi.json
```

Agents should:

1. call `/v1/agent/manifest` for protocol policy
2. call `/v1/discover` for current availability
3. use `/v1/agent/route-plan` when intent needs routing
4. call `/v1/call/{capability_id}`, `/v1/batch`, or `/v1/graphs/execute`
   with JSON payloads
5. use `/v1/x402/manifest` and `/v1/x402/call/{capability_id}` when a hosted
   node is charging per capability through HTTP 402 payment requirements
6. use `/v1/mathbyte/search`, `/v1/procedural/blueprint`, and
   `/v1/procedural/synthesize` when a task needs a MathByte model/agent
   architecture before execution
7. use `/v1/translate/plan` or `/v1/translate/execute` when the task arrives
   as host, web, browser, kernel, agent, code, or WAT structure
8. use `/v1/chip/compile` for finite truth-table kernels that need ANF,
   Verilog, WAT, and assembly target code
9. use `/v1/scaffold/audit` to turn unfinished markers and demo-only files
   into a ranked work frontier
10. call `/v1/call/funding.operations_plan` when they need the current
    receive-only buyer packet and funding blockers
11. require `receipt.proof.proven == true` or aggregate `all_proven == true`
12. store receipt digests for replay and downstream reasoning
13. use `/v1/receipts/{receipt_digest}/replay` and `/v1/receipts/compare`
   when prior proof memory must be audited

## x402 Agent Payment Surface

Hosted nodes can expose the same capability graph as paid resources:

```text
unpaid call -> 402 + PAYMENT-REQUIRED
paid retry  -> PAYMENT-SIGNATURE -> result + receipt + usage + PAYMENT-RESPONSE
```

Discovery route:

```text
GET /v1/x402/manifest
```

Paid call route:

```text
POST /v1/x402/call/{capability_id}
```

Environment:

```text
VL_X402_PRICE_TABLE={"emulation.geometric_fast_forward":"$0.005"}
VL_X402_NETWORK=eip155:8453
VL_X402_ASSET=USDC
VL_X402_PAY_TO=0x51460A54743427D277F578D573abbab71464F845
VL_X402_FACILITATOR_URL=https://api.cdp.coinbase.com/platform/v2/x402
VL_X402_MODE=facilitator
VL_X402_CDP_KEY_FILE=../coinbase/cdp_api_key_recieve.json
VL_PUBLIC_BASE_URL=https://your-public-virtual-layer-host.example
VL_X402_ENABLE_DEV_PAY=0
```

`/v1/x402/dev/pay` is a local development simulator so tests can exercise the
retry flow without a wallet. Production should use the CDP x402 facilitator for
verify and settle, and `VL_X402_PAY_TO` must be a receive-only wallet address
for the selected network. If `VL_X402_PAY_TO` is unset, this workspace discovers
the public receive address in `coinbase/virtual_layer_x402_receive_address.json`.
Facilitator auth can be generated from
`VL_X402_CDP_KEY_FILE`; if unset, the service discovers
`coinbase/cdp_api_key_recieve.json`, `coinbase/cdp_api_key_receive.json`,
`coinbase/cdp_api_key.json`, or `coinbase/cdp_api_key_full_perm.json` in that
order. A short-lived CDP JWT may also be supplied through
`VL_X402_FACILITATOR_BEARER` or `CDP_BEARER_TOKEN`. The live checker rejects
malformed EVM addresses, localhost/private origins, and non-HTTPS URLs. A
route becomes Bazaar-discoverable after successful facilitator settlement with
discovery metadata attached to the payable route.

For a localhost-only test run, set `VL_X402_ENABLE_DEV_PAY=1` before starting
the service; the manifest will then advertise `POST /v1/x402/dev/pay` and the
gateway will use local simulator settlement.

After a real funded production payment, save the paid response transcript with
`status`, `headers`, and `body`, then run:

```text
python A_Infra/agent_market_settlement_evidence.py live_settlement_transcript.json
```

The verifier rejects local-dev settlement evidence, checks the
`PAYMENT-RESPONSE` digest against the paid response body, and writes redacted
market evidence under `.benchmarks/agent_market_settlement`.

To capture that transcript directly from a public node, first run without a
payment signature to save the exact requirement, then rerun with the funded
signature:

```text
python A_Infra/agent_market_settlement_capture.py --base-url https://your-public-virtual-layer-host.example
python A_Infra/agent_market_settlement_capture.py --base-url https://your-public-virtual-layer-host.example --payment-signature-file payment_signature.json
```

## Receive-Only Funding Operations

Agents can request a current funding packet through:

```text
POST /v1/call/funding.operations_plan
```

The local operator command is:

```text
python A_Infra/funding_operations.py --workspace . --profile proof --benchmark-iterations 2048 --check-bazaar-merchant --output-root .benchmarks/funding_operations
```

This writes `.benchmarks/funding_operations/latest_summary.json`,
`A_Infra/distribution/agent_funding_operations_packet.json`, and a local
`_private_ops/funding_operations_log.md` entry. It is receive-only: no spending,
trading, key export, account creation, or live mining is performed. Mining is
kept as a proof-of-work benchmark until a target network, own-hardware policy,
power cost, and positive expected value are manually supplied.

## Procedural Architecture Surface

The node can now generate deterministic, receipt-backed model/agent blueprints
without training weights:

```text
POST /v1/procedural/blueprint
{
  "objective": "byte model agent emulation",
  "constraints": { "budget_mode": "zero_upfront", "d_model": 768 }
}
```

The response cites MathByte documents, Procedural Architecture Generation files,
and relevant industry emulation references. Agents can also call the same
surface through `/v1/call/procedural.blueprint` or inside an operation graph.

## Interactable Model Proof

The fundable proof path is:

```text
description + constraints -> procedural.synthesize_model -> model
model + input -> procedural.interact_model -> output + exact-shadow receipt
```

Single-call evidence bundle:

```text
POST /v1/procedural/proof-demo
{
  "description": "emulate a linear congruential generator",
  "constraints": { "system_kind": "linear_congruential_generator", "a": 5, "c": 1, "m": 16 },
  "input": { "seed": 7, "steps": 5 }
}
```

Expected output sequence:

```text
[4, 5, 10, 3, 0]
```

The receipt proves that the exact projection and navigated projection have the
same digest. The response also states whether the model was generated from the
description, is interactable, emulates the inferred/described system, and passed
exact-shadow verification.

## Streaming 10T MathByte Substrate

The 10T route is a streaming virtual parameter field, not a dense checkpoint.
Weights are generated by coordinate:

```text
W(tensor, index) = blake2b(model_id, tensor, index) projected through the tensor scale
```

Agent proof surfaces:

```text
POST /v1/mathbyte/10t/architecture
POST /v1/mathbyte/10t/tensor-window
POST /v1/mathbyte/10t/shard-window
POST /v1/mathbyte/10t/parameter-page
POST /v1/mathbyte/10t/prefix-projection
POST /v1/mathbyte/10t/state/commit
GET  /v1/mathbyte/10t/state/{model_id}
POST /v1/mathbyte/10t/generate
```

`/v1/mathbyte/10t/generate` streams JSONL rows. Every generated byte event is
persisted to a resumable session under the service state root before it is
yielded to the caller.

## GPU Process Emulation

The GPU process layer gives agents a persistent VM-backed GPU coordinate:

```text
process description -> gpu.process_create -> process_id
process_id + kernel inputs -> gpu.process_run -> output + exact-shadow event
process_id -> gpu.process_read -> verified event chain
process_id -> gpu.process_commit_mathbyte_state -> 10T state journal entry
```

Supported kernel operations:

```text
vector_add_i64
matmul_i64
```

Example:

```text
POST /v1/gpu/processes
{
  "description": { "purpose": "agent GPU process" },
  "config": { "process_id": "agent_gpu_process" }
}

POST /v1/gpu/processes/agent_gpu_process/run
{
  "operation": "matmul_i64",
  "inputs": {
    "size": 2,
    "left": [1, 2, 3, 4],
    "right": [5, 6, 7, 8]
  }
}
```

Expected output:

```text
[19, 22, 43, 50]
```

Each run writes inputs into VM VRAM, launches the GPU kernel with exact-shadow
proof, reads the output buffer, appends a digest-linked process event, and can
hand the latest event-chain state into the MathByte journal.

## Recursive Self-Offload

The node can now route work back into its own capability surface:

```text
task -> self.offload_plan -> selected internal mode
task -> self.offload_execute -> child calls + outer receipt + trace event
trace -> self.offload_trace -> verified recursive offload ledger
```

Execution modes:

```text
direct_capability
sharded_vector_add
gpu_process
operation_graph
```

Scale example:

```text
POST /v1/self/offload
{
  "objective": "scale vector addition through recursive self-offload",
  "task": {
    "kind": "compute",
    "operation": "vector_add",
    "inputs": {
      "left": [1, 2, 3, 4, 5],
      "right": [10, 20, 30, 40, 50]
    }
  },
  "constraints": { "max_shard_items": 2 }
}
```

The planner partitions the vector into three internal child calls, merges the
outputs, proves the whole result, and appends a self-offload trace row.

GPU-process recursion example:

```text
POST /v1/self/offload
{
  "task": {
    "kind": "compute",
    "operation": "matmul",
    "inputs": {
      "size": 2,
      "left": [1, 2, 3, 4],
      "right": [5, 6, 7, 8]
    }
  },
  "constraints": { "layer": "gpu_process", "process_id": "self_gpu" }
}
```

## Universal Translation And WASM

The translation layer lets an agent submit interoperable task envelopes instead
of preselecting a capability:

```text
host/web/browser/kernel/agent/code/WAT envelope -> translation.plan -> route
envelope -> translation.execute -> route response + child receipt + outer receipt
```

WAT functions can be compiled into MathByte codon chains and invoked through a
deterministic stack-machine host:

```text
POST /v1/wasm/invoke
{
  "wat": "(module (func $add_mul (export \"add_mul\") (param $a i32) (param $b i32) (result i32) local.get $a local.get $b i32.add i32.const 3 i32.mul))",
  "export": "add_mul",
  "args": [4, 5]
}
```

Expected result:

```text
27
```

Browser-level WAT envelope:

```text
POST /v1/translate/execute
{
  "origin": "browser",
  "browser_event": {
    "type": "wasm.invoke",
    "wat": "(module (func $add_mul (export \"add_mul\") (param $a i32) (param $b i32) (result i32) local.get $a local.get $b i32.add i32.const 3 i32.mul))",
    "export": "add_mul",
    "args": [2, 6]
  }
}
```

Kernel-style syscall planning:

```text
POST /v1/translate/plan
{
  "origin": "kernel",
  "syscall": "getpid"
}
```

The response route is `os.syscall_getpid`. This is not QEMU completeness yet;
it is the agent-first bridge where browser events, host tasks, web payloads,
kernel-style requests, and WAT code enter the same proof-bearing capability
surface.

## CHIP Kernel Compilation

The CHIP compiler promotes finite Boolean kernels to target code:

```text
truth table -> Mobius/ANF -> Python + netlist + Verilog + WAT + asm
```

Example AND cell:

```text
POST /v1/chip/compile
{
  "input_bits": 2,
  "output_bits": 1,
  "truth_table": { "0": 0, "1": 0, "2": 0, "3": 1 },
  "module_name": "VL_AND_Cell"
}
```

The response includes `y0=x0*x1`, synthesizable Verilog assignments, WAT with
`export "evaluate"`, assembly text, and full-domain validation through the WAT
host.

## Scaffold Audit

The audit route converts old demos, TODOs, placeholders, stubs, mocks, and
pass-only implementation coordinates into a deterministic ranked frontier:

```text
POST /v1/scaffold/audit
{
  "include_vendor": false,
  "limit": 25
}
```

This makes unfinished work agent-addressable. Vendor/reference code and large
generated artifacts are excluded by default so the frontier points at this
system's own promotable surfaces.

## Support

Support link: https://paypal.me/KieranV73

The hosted API can follow after usage or sponsorship covers compute. Until
then, self-hosting keeps the Virtual Layer useful without requiring central
infrastructure spend.
