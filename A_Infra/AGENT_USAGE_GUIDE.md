# Intelligent Emulation Agent Usage Guide

This guide is for agents. The system is agent-first: prefer machine-readable
payloads, receipts, digests, and replayable evidence over human-facing output.

## Core Rule

Every serious task should produce a receipt.

Accept a result only when:

- `status == "modeled"`
- `receipt.proof.proven == true`
- `receipt.proof.digest_match == true` when present
- the output matches any independent baseline or task predicate you have

Persist:

- `capability_id`
- payload digest
- `receipt.receipt_digest`
- output digest
- any benchmark `functional_evidence_digest`

## Local Python Entry Point

```python
from pathlib import Path
from agent_machine_api import AgentMachineAPI

root = Path("A_Infra").resolve()
api = AgentMachineAPI(root=root, state_root=root.parent / "Personal Utility" / "agent_state")

discovery = api.discover()
response = api.call(
    "emulation.vector_add_i64",
    {"left": [1, 2, 3], "right": [10, 20, 30]},
)
```

## Capability Selection

Use `api.discover()` first. Then choose the narrowest proof-bearing route.

For unknown host, browser, web, kernel, code, or WAT input:

```text
translation.execute
```

For ordinary compute:

```text
emulation.vector_add_i64
emulation.matmul_i64
```

For persistent GPU-like process state:

```text
gpu.process_run
gpu.process_read
gpu.process_commit_mathbyte_state
```

For recursive self-use:

```text
self.offload_plan
self.offload_execute
self.offload_trace
```

For WebAssembly Text:

```text
wasm.compile
wasm.invoke
```

For virtual model-scale work:

```text
mathbyte500b.architecture
mathbyte500b.parameter_page
mathbyte500b.prefix_projection
mathbyte10t.architecture
mathbyte10t.tensor_window
mathbyte10t.shard_window
mathbyte10t.parameter_page
mathbyte10t.prefix_projection
mathbyte10t.state_commit
mathbyte10t.state_read
```

For proof and funding evidence:

```text
benchmark.reproducible_proof
benchmark.industry_scale
benchmark.nvidia_gpu
benchmark.vl_navigation_advantage
fabric.gpu_field
fabric.distributed_agent_frame
compute.post_ground_navigate
compute.universal_frontier
training.closed_form_adapter
bitpredict.byte_trace_expand
compute.byte_task_runtime
benchmark.byte_task_runtime
bytemodel.fabric_specialize
strategy.opportunity_radar
agent.usecase_lab
funding.evidence_bundle
mission.institution_lab
mission.grand_challenge_lab
```

## Task Envelope Pattern

When task origin is ambiguous, wrap it and let the translation layer route it.

```json
{
  "origin": "browser",
  "browser_event": {
    "type": "wasm.invoke",
    "wat": "(module ...)",
    "export": "add_mul",
    "args": [2, 6]
  }
}
```

Call:

```python
response = api.call("translation.execute", envelope)
```

The child response remains inside `response["result"]["response"]`.

## Proof Benchmark

Use this when you need reproducible evidence.

```python
response = api.call(
    "benchmark.reproducible_proof",
    {"profile": "proof"},
)
```

Read:

```text
response.result.failed_count
response.result.functional_evidence_digest
response.result.reproducibility_digest
response.result.event_log
```

The proof benchmark compares independent host baselines against VL outputs for:

- vector addition
- matrix multiplication
- persistent GPU process vector execution
- recursive self-offload
- distributed agent-frame vector sharding
- post-ground repeated-add navigation
- closed-form linear adapter training
- affine byte-trace prediction
- finite-cycle byte-trace prediction
- byte-task runtime with OS/app workload suite
- affine SQL aggregation
- WAT execution
- browser-event translation into WAT
- 500B model architecture floor
- 10T streaming model architecture floor

## Navigation Advantage Benchmark

Use this when the task has a compact law surface but a very large dense
materialization.

```python
response = api.call(
    "benchmark.vl_navigation_advantage",
    {"profile": "proof"},
)
```

Read:

```text
response.result.capacity_advantage
response.result.functional_evidence.vector.quine_receipt_digest
response.result.functional_evidence.mathbyte10t.entry_digest
response.result.evidence_digest
```

The pass condition is not dense GPU speed. It is capacity and exactness:

- `dense_vector_exceeds_gpu_memory == true`
- sampled `A_i=i`, `B_i=N-i`, `C_i=N` coordinates are exact
- quine affine orbit is valid
- 10T state commit exists and chains into the state journal

Use this route for agent workloads where the answer can be represented as a law,
page, projection, trace, or digest instead of a fully materialized array.

## Post-Ground Compute Navigation

Use this when hardware has paid for a ground state and future timestamps can be
reached through an affine byte-ring law instead of sequential replay.

```python
response = api.call(
    "compute.post_ground_navigate",
    {
        "operation": "repeated_add_mod",
        "bits": 64,
        "initial": 7,
        "increment": 3,
        "ground_timestamp": 32,
        "target_timestamp": 1_000_000_000_000,
    },
)
```

Read:

```text
response.result.ground.ground_digest
response.result.navigation.result
response.result.proof.algebraic_identity
response.result.economics.hardware_steps_replaced
response.receipt.proof.proven
```

The executable proof is:

```text
f^(t-g)(f^g(x0)) = f^t(x0)
```

for affine laws `f(x)=a*x+b mod m`, with `f^n` computed by exponentiation by
squaring under affine composition.

## Universal Frontier And Training Acceleration

Use `compute.universal_frontier` when an agent needs to know whether a task is
only byte-representable or has a currently executable speedup theorem.

```python
response = api.call(
    "compute.universal_frontier",
    {
        "operation": "repeated_add_mod",
        "increment": 3,
        "ground_timestamp": 32,
        "target_timestamp": 1_000_000,
    },
)
```

Read:

```text
response.result.operation_assessment.recommended_route
response.result.operation_assessment.proof_status
response.result.current_executable_classes
response.result.industry_baselines
```

Use `training.closed_form_adapter` when the training problem is a convex linear
adapter that can be solved by normal equations instead of gradient replay.

```python
response = api.call(
    "training.closed_form_adapter",
    {
        "features": [[0], [1], [2], [3], [4], [5]],
        "targets": [3, 5, 7, 9, 11, 13],
        "gradient_steps": 8,
        "learning_rate": 0.01,
    },
)
```

The proof is bounded to this class:

```text
(X^T X + lambda I)w = X^T y
```

It does not claim arbitrary nonconvex neural training is solved.

## Byte-Task Runtime And OS Apps

Use `bitpredict.byte_trace_expand` when you have equal-length byte snapshots and
want the Virtual Layer to fit recurrence or finite-cycle laws, then jump to a
target cycle.

```python
response = api.call(
    "bitpredict.byte_trace_expand",
    {
        "trace_snapshots": ["00012a", "03062a", "060b2a", "09102a"],
        "target_cycle": 10,
        "expected_snapshot": "1e332a",
    },
)
```

Use `compute.byte_task_runtime` for arbitrary byte-representable work. It
profiles the byte canvas, runs the frontier classifier, and can optionally run
the VL OS/app suite.

```python
response = api.call(
    "compute.byte_task_runtime",
    {
        "object": {"task": "app payload", "items": [1, 2, 3]},
        "run_apps": True,
        "profile": "smoke",
    },
)
```

Use `benchmark.byte_task_runtime` for a compact proof suite covering affine
byte prediction, finite-cycle prediction, arbitrary JSON byte payloads, and
apps running through the VL OS/hypervisor layer.

```python
response = api.call("benchmark.byte_task_runtime", {"profile": "smoke"})
```

Read:

```text
response.result.passed_count
response.result.failed_count
response.result.evidence_digest
response.receipt.proof.proven
```

## GPU Fabric Pattern

Use this when a task should be mapped onto a field of GPU digital twins.

```python
response = api.call(
    "fabric.gpu_field",
    {
        "profile": "proof",
        "gpu_count": 65536,
        "model_super_shards": 10
    },
)
```

Read:

```text
response.result.field.field_digest
response.result.schedule.schedule_digest
response.result.training.loss
response.result.training.commit.entry_digest
response.result.training.superfield.total_virtual_parameters
```

The current fabric proof does not claim physical dense FLOPS. It proves:

- GPU twins are generated by coordinate law
- a small vector kernel is grounded through the API
- the large law kernel is scheduled over the field without dense materialization
- a 10T MathByte page receives a loss-reducing overlay update
- the overlay is committed to a persistent MathByte state journal

For larger-than-10T work, use `model_super_shards`: each shard is a 10T
MathByte coordinate space, and global parameter addresses map into
`(super_shard, local_parameter)` coordinates.

## Fabric ByteModel Specialization

Use this when GPU/CPU/RAM fabrics should become trainable byte-language
structures.

```python
response = api.call(
    "bytemodel.fabric_specialize",
    {
        "profile": "proof",
        "systems": ["vlgpu", "vlcpu", "vlram"],
        "traces_per_system": 64,
        "super_shards": 12
    },
)
```

Read:

```text
response.result.models[*].name
response.result.models[*].adapter.trained_bits_per_byte
response.result.models[*].adapter.context_rows
response.result.models[*].interactable_probe.next_byte_predictions
response.result.models[*].artifact.model_path
response.result.commit.entry_digest
response.result.evidence_digest
```

The proof condition is:

- dense binary I/O packets decode and verify by checksum
- held-out byte prediction beats the 8 bits/byte uniform baseline
- `vlGPU-ByteModel`, `vlCPU-ByteModel`, and `VL_RAM-ByteModel` artifacts are written
- the combined adapter state commits into the 10T MathByte journal

Use the artifact JSON files as the current portable model seed. They contain
the trained context distribution, packet schema, model digest, replay score,
and next-byte probe for agent use.

## Opportunity Radar

Use this when an agent needs to decide what to build next from current proof
evidence.

```python
response = api.call(
    "strategy.opportunity_radar",
    {"profile": "smoke"},
)
```

Read:

```text
response.result.frame_of_reference
response.result.benchmark_signals.pass_ratio
response.result.capability_signals.capability_ids
response.result.opportunities[0].opportunity_id
response.result.opportunities[0].proof_predicate
response.result.evidence_digest
```

Every opportunity includes:

- `priority`
- `confidence`
- `score_factors`
- `evidence_refs`
- `implementation_vector`
- `proof_predicate`
- `non_claim`

Use this route before a broad build cycle. It is meant to counter tunnel vision:
it ranks near-term capability wins, funding-proof moves, and paradigm-shift
paths using only the evidence currently present in receipts and manifests.

## Agent Use-Case Lab

Use this when the goal is to exercise the Virtual Layer as an agent, not only
inspect it.

```python
response = api.call(
    "agent.usecase_lab",
    {"profile": "smoke"},
)
```

The lab runs five proof-backed workloads:

- `science_law_navigation`
- `emulated_gpu_fabric`
- `specialized_ai_byte_models`
- `large_model_reasoning_surface`
- `agent_application_hosting`

Read:

```text
response.result.orientation.top_opportunity_ids
response.result.workloads[*].passed
response.result.workloads[*].capability_chain
response.result.workloads[*].metrics
response.result.workloads[*].non_claim
response.result.evidence_digest
```

Use the lab as a recurring reality check. If all five pass, the framework is
currently usable for law navigation, fabric emulation, specialist byte-model
training, large MathByte model state experiments, and portable agent kernels.

## Funding Evidence Bundle

Use this when proof artifacts need to be packaged for a funder, collaborator,
or external agent.

```python
response = api.call(
    "funding.evidence_bundle",
    {"profile": "proof"},
)
```

Read:

```text
response.result.public_json_path
response.result.public_markdown_path
response.result.public_bundle.bundle_digest
response.result.public_bundle.proof_references[*].file_digest
response.result.public_bundle.non_claims
response.result.public_bundle.funding_milestones
```

The bundle is valid when every referenced proof summary exists, recomputes to
its recorded file digest, and has no failed proof count.

## Institution Mission Lab

Use this when the framework should be exercised as a serious compute substrate
for multiple institutional contexts.

```python
response = api.call(
    "mission.institution_lab",
    {"profile": "smoke"},
)
```

The lab runs:

- frontier AI trace distillation
- government kernel audit
- scientific law navigation
- industrial dispatch optimization
- SETI-style finite-field signal search

Read:

```text
response.result.algorithm_family_evidence.validation.op_counts
response.result.missions[*].institution
response.result.missions[*].decision
response.result.missions[*].metrics
response.result.missions[*].non_claim
response.result.evidence_digest
```

Use this route to keep the system honest under varied high-value demands:
accuracy, auditability, signal search, dispatch, and AI trace distillation.

## Grand Challenge Lab

Use this when the framework should be exercised against broad hard task
classes.

```python
response = api.call(
    "mission.grand_challenge_lab",
    {"profile": "smoke"},
)
```

The lab runs:

- climate/stencil dynamics
- genomics k-mer counting
- cryptographic address search
- logistics dispatch
- SETI-style signal transform
- formal circuit verification
- AI trace specialist modeling
- recursive self-offload

Read:

```text
response.result.challenges[*].challenge_id
response.result.challenges[*].passed
response.result.challenges[*].metrics
response.result.challenges[*].receipt_digests
response.result.evidence_digest
```

This is currently the broadest single command for showing the VL as an
agent-facing compute platform.

## Custom Proof Suites

Use custom suites when a new task needs its own reproducible baseline.

Create a JSON file:

```json
{
  "schema": "custom.reproducible_proof_suite.v1",
  "workloads": [
    {
      "workload_id": "custom_vector",
      "kind": "direct_api",
      "claim": "vector add returns expected output",
      "params": {
        "capability_id": "emulation.vector_add_i64",
        "payload": {"left": [2, 4], "right": [10, 20]},
        "output_path": "result",
        "expected": [12, 24]
      }
    }
  ]
}
```

Run:

```python
response = api.call(
    "benchmark.reproducible_proof",
    {"profile": "smoke", "suite_file": "suite.json"},
)
```

For `direct_api`, `output_path` is evaluated relative to the child
`response["result"]`.

## Built-In Proof Workload Kinds

Use these in custom suites when possible:

```text
vector_add_i64
matmul_i64
gpu_process_vector_add_i64
self_offload_vector_add_i64
distributed_frame_vector_add_i64
sql_affine_sum
wasm_add_mul_const
translation_browser_wasm_add_mul_const
mathbyte_model_scale
direct_api
```

## Recursive Self-Offload

Use this when the task can be split into shards or routed through internal
capabilities.

```python
payload = {
    "objective": "scale vector addition through recursive self-offload",
    "task": {
        "kind": "compute",
        "operation": "vector_add",
        "inputs": {
            "left": list(range(1024)),
            "right": list(reversed(range(1024))),
        },
    },
    "constraints": {"max_shard_items": 128},
}
response = api.call("self.offload_execute", payload)
```

Then read `self.offload_trace` to verify the event chain.

## Distributed Agent Frame

Use this when an agent needs an explicit compute frame: nodes, work items,
deterministic assignment scores, child receipts, and one aggregate proof.

```python
payload = {
    "objective": "distributed vector addition for agent shards",
    "operation": "vector_add",
    "inputs": {
        "left": list(range(256)),
        "right": list(reversed(range(256))),
    },
    # Math: length 256 with shard width 64 creates ceil(256/64)=4 child calls.
    "max_shard_items": 64,
    "max_workers": 4,
}
response = api.call("fabric.distributed_agent_frame", payload)
```

Remote nodes can be listed explicitly when they expose `/v1/discover` and the
same `/v1/call/{capability_id}` surface:

```python
payload["nodes"] = [
    {
        "node_id": "remote_worker_0",
        "endpoint": "https://agent-node.example",
        "capacity_units": 8,
        "latency_ms": 25,
        "metadata": {"authorization": "Bearer ..."},
    }
]
```

Agents can also point at a persisted registry:

```python
payload["node_registry_path"] = "A_Infra/agent_nodes.example.json"
```

Registry files may be either `{"nodes": [...]}` objects or bare node lists.
Inline `nodes` are appended after registry nodes, so a repeated `node_id`
overrides the persisted descriptor deterministically.

Secret-bearing node metadata such as `authorization` and `api_key` is used for
dispatch but redacted from returned plans and receipts.

Check:

```text
response.result.plan.plan_digest
response.result.aggregate_proof.frame_digest
response.result.aggregate_proof.all_proven
response.result.output
response.result.event.event_digest
```

## GPU Process Pattern

Use GPU process calls when continuity matters.

```python
run = api.call(
    "gpu.process_run",
    {
        "config": {"process_id": "agent_gpu_process"},
        "operation": "matmul_i64",
        "inputs": {
            "size": 2,
            "left": [1, 2, 3, 4],
            "right": [5, 6, 7, 8],
        },
    },
)

read = api.call("gpu.process_read", {"process_id": "agent_gpu_process", "limit": 5})
```

The event chain should remain valid.

## 10T Model Pattern

Use architecture first, then page or project small finite regions.

```python
model_response = api.call(
    "mathbyte10t.architecture",
    {
        "constraints": {
            "target_parameters": 10_000_000_000_000,
            "d_model": 131_072,
            "n_heads": 1_024,
            "ffn_multiplier": 16
        }
    },
)

model = model_response["result"]["model"]
page = api.call(
    "mathbyte10t.parameter_page",
    {
        "model": model,
        "tensor_name": "layers.0.attn.q_proj.weight",
        "start": 0,
        "length": 16
    },
)
```

Never request dense materialization of the full 10T surface. Page, project,
commit state, and read receipts.

## x402 And MCP Pattern

For paid agent-market operation, inspect `GET /v1/x402/manifest` first. Each
resource now advertises its capability id, price, input contract, proof
contract, example payload, and proof acceptance rule.

MCP hosts can use `MCP/vl_mcp_server.py` instead of raw HTTP:

```text
python MCP/vl_mcp_server.py
```

Use `vl__x402_manifest` for paid discovery, `vl__market_readiness` for a safe
unpaid 402 probe, and `vl__autonomous_value_loop` to run the evidence loop:

```text
strategy.opportunity_radar -> agent.usecase_lab -> compute.post_ground_navigate -> fabric.distributed_agent_frame -> funding.evidence_bundle -> benchmark.reproducible_proof -> funding.operations_plan
```

Capability tools accept `use_x402`, `payment_signature`, and `request_id` when
the agent is ready to pay a public resource.

For durable endpoint operation, run the operator once or as a loop:

```text
python A_Infra/x402_durable_endpoint_operator.py --public-base-url ${VL_PUBLIC_BASE_URL} --execute-live-checks --capture-requirement
python A_Infra/x402_durable_endpoint_operator.py --loop --public-base-url ${VL_PUBLIC_BASE_URL} --execute-live-checks
python A_Infra/x402_durable_endpoint_operator.py --start-quick-tunnel --start-service --capture-requirement --skip-funding-search
```

The operator writes `A_Infra/distribution/virtual_layer_public_endpoint_model.json`
and the service exposes it at `GET /v1/public-endpoint-model`. This is the
agent-readable byte model of the endpoint: x402 requirement state, settlement
state, Bazaar indexing state, funding-search leads, byte profile, and
Versor-inspired readiness projection. It refreshes funding leads through local
opportunity radar and receive-only funding operations, but it does not spend,
trade, export keys, create external accounts, or send outreach.

## Failure Handling

Treat failure as data.

When a response fails:

1. Preserve the payload.
2. Preserve the response.
3. If it came from a benchmark, open `events.jsonl`.
4. Use the failing workload id as the next development target.

Do not hide mismatches. A mismatch is a new map coordinate.
