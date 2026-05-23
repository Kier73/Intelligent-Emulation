# Distributed Agent Frame Synthesis

This workspace is best read as a proof-bearing emulation substrate for agents.
Its center of gravity is not one emulator, but a pattern:

1. Translate a task into a finite byte/capability coordinate.
2. Ground it against exact local execution when possible.
3. Compress repeated structure into a navigable law surface.
4. Return a receipt whose digests let another agent verify the route.

## Codebase Map

- `A_Infra` is the agent-facing service layer: capability discovery, calls,
  receipts, operation graphs, self-offload, GPU process state, benchmarks,
  MathByte routes, funding/proof packets, and service manifests.
- `VL_Continuity` is the geometric continuity layer: S3/quaternion coordinates,
  rotors, chirality, Feistel perception, and Living Map evidence journals.
- `Intelligent Emulator` and the `8bit/16bit/32bit/64bit Predict` folders hold
  architecture emulators and byte recurrence predictors.
- `General Bit Predict` generalizes recurrence extraction, orbit keys,
  geometric GPU prediction, bifurcation graphs, and a Universal Emulator path.
- `VL_Dev Folder/vl_CPU Full` and `vl_GPU Full` are standalone 256-bit CPU/GPU
  substrates with codonic addressing, recall, and spatial extrapolation.
- `VL_Dev Folder/C_AGI` is the autonomous operator/control plane: observe,
  score, schedule, act, ledger, and spawn bounded agent-facing work.
- `G version` is a small agent OS with scheduler, IPC, core, and memory models.

## Mathematical Methods

- Signed i64 arithmetic is modeled as residues modulo `2^64`, then projected
  back into the balanced signed interval.
- Byte predictors model state as modular recurrences, often with companion
  matrix exponentiation to jump from local observations to distant cycles.
- Virtual Layer continuity places state on S3 using unit quaternions and
  rotors: `q_t = r(t) * q_0` or `q_0 * r(t)` depending on chirality.
- Feistel networks provide reversible perception: address-like byte structure
  can be permuted, compared, and recovered without losing exactness.
- MathByte 500B/10T systems treat huge parameter fields as deterministic
  coordinate functions rather than fully materialized arrays.
- Operation graphs and self-offload use DAG/topological scheduling, child
  receipt vectors, and digest folding as the proof algebra.
- C_AGI scheduling scores work by priority, novelty, evidence pressure, and
  energy cost, which gives the agent layer a bounded attention economy.

## New Distributed Frame

The new capability is:

```text
fabric.distributed_agent_frame
```

It adds an explicit distributed compute frame that agents can form and use:

1. Normalize logical or physical nodes into `AgentNode` coordinates.
   HTTP(S) nodes can hydrate missing capabilities through `/v1/discover`.
   Nodes may also be loaded from a persisted JSON registry via
   `node_registry_path`, then overridden by inline node descriptors with the
   same `node_id`.
2. Normalize tasks into `WorkItem` capability calls.
3. Shard vector-add work into half-open ranges when useful.
4. Score each node for each work item with:

```text
score = support * capacity * trust / (1 + latency + payload_cost)
```

5. Assign each work item to the deterministic argmax node.
6. Execute local work through existing `AgentMachineAPI` capabilities or send
   HTTP work to remote `/v1/call/{capability_id}` endpoints. Independent
   topological waves can fan out with `max_workers`.
7. Resolve dependent work via JSON references such as
   `{"$from": "first", "path": "result.result"}`.
8. Fold child receipt digests, reduction digests, and the plan digest into one
   aggregate frame proof.
9. Persist an append-only distributed-frame event chain.
10. Redact secret-bearing node metadata from returned plans and receipts while
    still allowing dispatch to use the private in-memory node descriptor.

The proof invariant is simple: the parent frame is `modeled` only when every
child receipt is proven, all assigned work executes, and the reduction matches
the exact expected result when the reducer has an exact predicate.

The frame is now also part of the reproducible proof benchmark as
`distributed_frame_vector_add_i64`, which compares the distributed shard output
against an independent host vector-add baseline.

Latest local regression:

```text
python -m pytest A_Infra/Tests -q
```

Result: `226` passed, `0` failed.

Latest built-in smoke proof run:

```text
python A_Infra/reproducible_proof_benchmark.py --profile smoke --output-root .benchmarks/byte_task_runtime_builtin_probe --state-root .benchmarks/byte_task_runtime_builtin_state
```

Result: `15` workloads passed, `0` failed, functional evidence digest
`56d483b07ad65e5df0e95fc53ed4d63718892f3dd153cd29466ff29113804e13`.

Latest market proof campaign:

```text
python A_Infra/agent_market_proof_campaign.py --profile smoke --output-root .benchmarks/amp_market_final
```

Result: `26` passed, `0` failed, evidence digest
`a47149b18a90bf051a2866d4eb3e1842f68915a3d972f4f731f111aa08e5eb29`.

Post-ground smoke market proof:

```text
python A_Infra/agent_market_proof_campaign.py --profile smoke --output-root .benchmarks/post_ground_market_proof --state-root .benchmarks/post_ground_market_state
```

Result: `27` passed, `0` failed, evidence digest
`8ea9af2177fe825ce9298891fe00d351ac6996561450030a000bc0be15b33ac4`.

The market campaign also exposed Windows path-length pressure in nested proof
artifacts. The hardened form uses compact receipt filenames and compact
byte-agent artifact paths, plus a short derived state root for nested
reproducible-proof VM receipts, while preserving digest-based proof identity and
legacy receipt loading. A long-root stress campaign now passes `26/26` with
evidence digest
`98ebd6c9e7f5783ae35bc7acf469ad95c791ac2f0b8a5e4eb4ed30ad12dfde4a`.

The custom reproducible-proof suite example also includes direct and
registry-backed `fabric.distributed_agent_frame` workloads, a direct
`compute.post_ground_navigate` workload, and a byte-trace prediction workload.
It passed with `6` workloads, `0` failures, evidence digest
`ff68ef7634ae901438415c672cfd61344358080166da33082a686b0bd6a2bd78`.

## Why This Fits

`self.offload_execute` already proves recursive local sharding. The distributed
frame makes the agent formation layer explicit: nodes are first-class, work is
first-class, assignment math is first-class, and the output remains a normal
receipt-bearing API call. That gives future agents a stable place to add remote
transports, marketplace pricing, law-first routing, and trace-distilled workers
without changing the proof contract.

## Next Build Methods

- Add authenticated node registries and health probes for remote endpoints.
- Add x402 settlement around remote node execution for paid compute peers.
- Add route scoring that compares dense execution, VL navigation, byte-model
  prediction, WASM hosting, GPU process continuity, and MathByte projection.
- Promote failed or expensive frames into training tasks for byte-agent
  specialization.
- Let C_AGI register worker roles as node descriptors, then schedule them
  through `fabric.distributed_agent_frame`.
- Add benchmark coverage so the reproducible proof suite includes distributed
  sharding, dependent work references, and event-chain replay.
