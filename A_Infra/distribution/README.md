# Distribution Packet

This folder holds machine-readable launch artifacts for agents, marketplaces,
and future hosted deployments.

- `agent_product_manifest.json`: product, pricing, contact, and route metadata.
- `agent_goal_manifest.json`: machine-readable goal vector and expansion
  frontier.
- `funding_proof_manifest.json`: reproducible proof demo metadata for direct
  funding conversations.
- `agent_funding_operations_packet.json`: receive-only x402 funding packet for
  buyer agents, including proof digests, payment routes, blockers, and
  non-claims.
- `agent_market_deployment_packet.json`: machine-readable deployment handoff
  with entrypoint, env vars, proof gates, settlement gate, and blockers.
- `virtual_layer_public_endpoint_model.json`: public MathByte/byte model of the
  current endpoint state, including x402 requirement, settlement, Bazaar,
  funding-search, and Versor-inspired readiness coordinates.
- `cell_surface/public/`: Cell-0 static signaling membrane, including
  `.well-known/agent.json`, `.well-known/mcp.json`, `feed.json`,
  `proofs/index.json`, `artifacts/index.json`, `system/capability_atlas.json`,
  `receipts/cell0_exact_route_pulse.json`,
  `receipts/cell0_byte_task_runtime_pulse.json`, and `cells.json`.
- `run_durable_endpoint.ps1`: Windows runner for the durable endpoint operator
  loop, with optional service/tunnel startup.
- `X402_BAZAAR_COMPLETION_AUDIT.md`: prompt-to-artifact audit for the Bazaar
  outline, including covered repo work and live blockers.
- `A_Infra/x402_durable_endpoint_operator.py`: continuous operator that writes
  the public endpoint model and lets the Virtual Layer refresh funding leads.
- `A_Infra/x402_bazaar_launch.py`: executable helper for producing the Bazaar
  launch packet, starting a Cloudflare tunnel, setting production x402 env, and
  optionally capturing the first funded settlement.
- `MCP/vl_mcp_server.py`: MCP control surface for capability discovery, x402
  manifest inspection, market readiness checks, and the autonomous value loop.
- `.benchmarks/goal_completion_audit/latest_summary.json`: executable
  prompt-to-artifact completion audit written by `A_Infra/goal_completion_audit.py`.

Current route metadata includes the MathByte registry and procedural blueprint
surface so an agent can generate model/agent architecture plans before spending
compute on training or hosted execution.

It also includes the interactive proof surface:

```text
described system -> generated MathByte model -> interaction -> exact-shadow receipt
```

That is the current funder-demo path because it shows utility without requiring
hosted compute or model training spend.

The 10T proof surface adds a larger claim: deterministic, coordinate-stable
large-model weights can be addressed, paged, projected, streamed, and persisted
without storing a dense 10T checkpoint.

The GPU process proof surface adds durable emulated hardware execution:

```text
persistent GPU process -> VRAM kernel -> exact-shadow event chain -> MathByte state commit
```

That gives funders and agents a concrete bridge from emulated GPU work into the
same persistent MathByte state substrate.

The self-offload surface adds recursive scale:

```text
task -> internal plan -> child capability calls -> merged output -> outer receipt
```

That proves the node can offload computation onto itself instead of relying only
on external callers.

The translation and WASM surface adds interoperability:

```text
host/web/browser/kernel/agent/code/WAT envelope -> internal route -> proof receipt
WebAssembly Text -> MathByte codon chain -> deterministic invocation
```

That is the current path toward agent-first emulation across browser-level,
web-service, host-computer, and kernel-style task sources.

The CHIP compile surface upgrades a former shim into a utility:

```text
truth table -> exact ANF -> Verilog + WAT + asm -> full-domain validation
```

The scaffold audit surface keeps experiments from rotting:

```text
TODO/stub/mock/demo/toy/pass markers -> ranked utility-promotion frontier
```

The funding operations surface keeps the earning path explicit:

```text
proof artifacts + receive address + Bazaar lookup + PoW benchmark -> buyer packet + private operations log
```

It is receive-only by design: it does not spend, trade, export keys, or activate
mining.

The Bazaar surface now carries its own agent-readable marketing metadata:

```text
capability + price + input contract + proof contract + example payload -> Bazaar resource row
```

The MCP server gives frontier agents a control interface over the same surface:

```text
tools/list -> discover capabilities
tools/call -> call normal or x402 paid route
vl__autonomous_value_loop -> strategy, use-case proof, post-ground compute, distributed frame, funding evidence bundle, reproducible proof, funding packet
```

The durable endpoint operator adds the public byte-model lane:

```text
endpoint artifacts + x402 gate + settlement state + funding search -> /v1/public-endpoint-model
```

The funding-search lane is receive-only. It refreshes opportunity radar,
funding evidence, funding operations, optional configured read-only source
probes, and a scored lead queue. It does not spend, trade, export keys, create
accounts, or send outreach without a separate authorized connector.

The Cell-0 surface adds the static stigmergic lane:

```text
local manifests + proof summaries + C_AGI artifacts
-> redacted public descriptors
-> proof/artifact/feed/cell indexes
-> explicit claim classes
```

The Cell-0 atlas and route pulse add the first public proof membrane over the
full workspace shape:

```text
workspace source/doc/function scan + AgentMachineAPI discovery
-> public-safe capability atlas
-> exact modular vector-add and byte-task route pulses
-> fresh exact_verified receipt rows
```

It is deliberately not a metabolism claim. Missing, stale, or blocked evidence
remains visible as `stale_evidence` or `blocked` until fresh verification or a
real external value event changes the ledger.

These files are intentionally agent-first. Human-facing copy can be generated
from them, but the source of truth is the contract an automated system can
inspect.
