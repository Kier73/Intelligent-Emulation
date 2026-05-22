# Agent Machine Contract and Usage Guide

This guide records the first practical foray through the current agent-machine
surface.  Its purpose is to make the stack usable as a navigable AI computer
rather than a set of adjacent bundles.

The current stack has three live layers:

- Perception: the agent-facing operator and dispatch surface.
- Emulation: CPU, GPU, compiler, VM, and compute substrate.
- OS: kernel, process, syscall, application, hypervisor, and demo workloads.

The root bridge is `agent_machine_api.py`.  It is the stable contract point
between agents and the machine.

## Contract

An agent may discover capabilities, inspect their input and proof contracts,
invoke deterministic operations, receive receipts, and reject any operation
whose navigated execution cannot be shown to match exact execution.

The contract has seven rules.

1. Discover before calling.

   Agents should call discovery first and treat returned capability IDs as the
   current callable surface.

2. Call capabilities by stable ID.

   A capability ID has the form `subsystem.operation`, such as
   `emulation.vector_add_i64` or `os.boot_proof`.

3. Payloads are JSON objects.

   Payloads should be finite JSON-shaped data.  For repeatable command-line
   work, prefer `--payload-file` over raw shell JSON.

4. Every meaningful call must return a receipt.

   A machine response should include `schema`, `status`, `result`, `receipt`,
   and `receipt_path`.

5. Exactness is proven through projections.

   The API compares an `exact_projection` with a `navigated_projection`.  Both
   projections are canonicalized, hashed, and compared.  The result is usable
   only when `receipt.proof.proven` and `receipt.proof.digest_match` are both
   true.

6. Receipts are durable machine memory.

   A receipt is not just a log line.  It is the addressable proof artifact for
   a prior computation.

7. Failure is navigation data.

   A failed call should be preserved as information about the interface.  The
   first foray found that inline JSON quoting is fragile in nested PowerShell
   calls, so the guide standardizes payload files for CLI use.

## Quick Start

From the repository root:

```powershell
python agent_machine_api.py discover
```

Call a capability without a payload:

```powershell
python agent_machine_api.py call --capability os.boot_proof
```

Call a capability with a payload file:

```powershell
python agent_machine_api.py call --capability emulation.vector_add_i64 --payload-file examples/agent_machine/vector_add_i64.json
```

```powershell
python agent_machine_api.py call --capability emulation.matmul_i64 --payload-file examples/agent_machine/matmul_i64_2x2.json
```

```powershell
python agent_machine_api.py call --capability os.sql_aggregation --payload-file examples/agent_machine/sql_salary_100k.json
```

Through Perception:

```powershell
cd VL_Perception
python VL_Perception_V0_1_0.py agent-machine-discover
python VL_Perception_V0_1_0.py agent-machine-call --capability os.syscall_getpid
```

Programmatic use:

```python
from agent_machine_api import AgentMachineAPI

api = AgentMachineAPI()
discovery = api.discover()
response = api.call(
    "emulation.vector_add_i64",
    {"left": [3, 5, 8], "right": [13, 21, 34]},
)

receipt = response["receipt"]
assert receipt["proof"]["proven"]
assert receipt["proof"]["digest_match"]
```

## Receipt Reading

A receipt has this shape:

```json
{
  "schema": "vl_agent_machine.receipt.v1",
  "capability_id": "os.syscall_getpid",
  "proof_kind": "os_cached_syscall_exact_shadow",
  "proof": {
    "proven": true,
    "exact_digest": "...",
    "navigated_digest": "...",
    "digest_match": true
  },
  "exact_projection": {},
  "navigated_projection": {},
  "result": {},
  "receipt_digest": "..."
}
```

Read the fields this way:

- `capability_id`: what operation was called.
- `payload`: the finite input object.
- `proof_kind`: what proof model is being claimed.
- `exact_projection`: the direct or reference execution surface.
- `navigated_projection`: the accelerated, cached, extrapolated, or emulated
  execution surface.
- `proof.proven`: semantic proof flag from the capability.
- `proof.digest_match`: canonical projection equality check.
- `receipt_digest`: stable proof address.
- `receipt_path`: where the proof was persisted.

Standalone API receipts are stored under:

```text
agent_machine_state/receipts
```

Perception-routed receipts are stored under:

```text
VL_Perception/VL_Perception/state/agent_machine/receipts
```

## First Foray

The first live pass used the current API to discover and call the machine.

Discovery found:

- Perception present.
- Emulation present.
- OS present.
- Emulation runtime installed 25 modules.
- Emulation exposed CPU, GPU, compiler, compute-node, and machine packages.
- OS exported 32 names.
- The API exposed 10 callable capabilities.

The useful capability frontier is:

- `emulation.status`
- `emulation.smoke`
- `emulation.vm_smoke`
- `emulation.compile_source`
- `emulation.vector_add_i64`
- `emulation.matmul_i64`
- `os.boot_proof`
- `os.syscall_getpid`
- `os.sql_aggregation`
- `os.demo_report`

The syscall foray called `os.syscall_getpid`.  Exact execution and cached
navigation both returned PID 4, the process digest matched, the digest proof
matched, and the syscall cache reported one hit.  This is the current smallest
example of OS-level navigated execution matching exact execution.

The demo foray called `os.demo_report`.  The OS returned exact status across
boot extrapolation, context switching, syscall caching, SQL aggregation,
web-server concurrency, and hypervisor workloads.  The receipt projection for
the full demo matched.

The payload foray exposed a practical rule: use payload files for shell calls.
This keeps the machine contract about deterministic JSON objects instead of
about the quoting behavior of whichever shell launched the agent.

## Agent Operating Procedure

An agent should use this loop:

1. Discover machine state.
2. Select a capability by ID.
3. Build a JSON payload from the capability input contract.
4. Call the capability.
5. Inspect `receipt.proof.proven`.
6. Inspect `receipt.proof.digest_match`.
7. Persist or reference `receipt_path` in any downstream reasoning.
8. Treat failed proofs as observations to refine the next route.

For autonomous use, the agent should never treat speedup as proof.  The proof
is the equality of exact and navigated projections under the declared proof
kind.

## New Capability Definition Of Done

A new capability should not be considered first-class until it has:

- A stable `subsystem.operation` ID.
- A JSON input contract.
- A proof contract.
- An exact projection.
- A navigated projection.
- A proof kind.
- A persisted receipt.
- A regression test.
- Code comments for any mathematics used by its algorithm or function.

## Long-Term Direction

The current API is the first contract surface, not the final machine.

The next useful frontier is to make the agent-machine environment more
navigable:

- Add strict JSON Schemas for payloads and receipts.
- Add route traces so receipts show not only equality, but the path taken.
- Add deterministic replay by receipt digest.
- Add a capability graph so agents can plan across CPU, GPU, OS, memory,
  process, compiler, and hypervisor operations.
- Add state-transition receipts for memory, filesystem, network, and scheduler
  surfaces.
- Separate proof classes: digest equality, exact shadow execution, cached
  replay, affine extrapolation, VM kernel proof, and eventually formal proof
  adapters.
- Add resource accounting as first-class machine state.

The guiding idea is simple: an agent should not merely call tools.  It should
be able to navigate a deterministic computational geography, prove where it
went, and replay or refine its route.
