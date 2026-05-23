# Funding Proof Demo

This proof path is intended for direct funding conversations. It demonstrates
that the Virtual Layer can procedurally generate an interactable MathByte model
from a described system, run it, and return an exact-shadow receipt.

## Demo Contract

```text
described system
  -> procedural.synthesize_model
  -> interactive MathByte model
  -> procedural.interact_model
  -> output + receipt
```

Single-call route:

```text
POST /v1/procedural/proof-demo
```

Payload:

```json
{
  "description": "emulate a linear congruential generator",
  "constraints": {
    "system_kind": "linear_congruential_generator",
    "a": 5,
    "c": 1,
    "m": 16
  },
  "input": {
    "seed": 7,
    "steps": 5
  }
}
```

Expected output:

```json
{
  "sequence": [4, 5, 10, 3, 0],
  "final_state": 0
}
```

Proof fields to inspect:

```text
status == modeled
receipt.proof.proven == true
receipt.proof.digest_match == true
result.proof_claims.generated_from_description == true
result.proof_claims.interactable == true
result.proof_claims.emulates_described_system == true
result.proof_claims.exact_shadow_verified == true
```

## Operation Graph Form

Agents can also prove the two-stage path explicitly:

```json
{
  "nodes": [
    {
      "id": "synthesize",
      "capability_id": "procedural.synthesize_model",
      "payload": {
        "description": "emulate a linear congruential generator",
        "constraints": {
          "system_kind": "linear_congruential_generator",
          "a": 5,
          "c": 1,
          "m": 16
        }
      }
    },
    {
      "id": "interact",
      "capability_id": "procedural.interact_model",
      "depends_on": ["synthesize"],
      "payload": {
        "model": { "$from": "synthesize", "path": "result.model" },
        "input": { "seed": 7, "steps": 5 }
      }
    }
  ]
}
```

The aggregate graph proof is usable when:

```text
aggregate_proof.all_proven == true
```

## 10T Streaming Evidence

The larger substrate proof is:

```text
10T architecture -> paged tensor/shard ledgers -> coordinate-stable parameter pages
  -> bounded projection receipt -> persistent stream session
```

Key routes:

```text
POST /v1/mathbyte/10t/architecture
POST /v1/mathbyte/10t/parameter-page
POST /v1/mathbyte/10t/prefix-projection
POST /v1/mathbyte/10t/generate
```

Required proof fields:

```text
result.summary.total_parameters >= 10000000000000
result.summary.streaming == true
receipt.proof.proven == true
receipt.proof.digest_match == true
```

The model is not claimed to be a trained dense checkpoint. The proof claim is
that the Virtual Layer can define, address, page, execute bounded projections
against, and persist state for a 10T+ MathByte parameter field.

## GPU Process Evidence

The hardware-emulation proof path is:

```text
GPU process -> VRAM-backed kernel run -> exact-shadow event -> MathByte state commit
```

Key routes:

```text
POST /v1/gpu/processes
POST /v1/gpu/processes/{process_id}/run
GET  /v1/gpu/processes/{process_id}
POST /v1/gpu/processes/{process_id}/commit-mathbyte-state
```

Matmul proof payload:

```json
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

```json
[19, 22, 43, 50]
```

Required proof fields:

```text
status == modeled
receipt.proof.proven == true
receipt.proof.digest_match == true
result.chain_valid == true
result.event.event_digest exists
```

This establishes a durable path from emulated GPU work into the same persistent
MathByte state layer used by the 10T substrate.

## Self-Offload Evidence

The recursive scale proof path is:

```text
task -> plan -> internal child calls -> merged output -> outer receipt -> trace
```

Key routes:

```text
POST /v1/self/offload-plan
POST /v1/self/offload
GET  /v1/self/offload-trace
```

Sharded vector payload:

```json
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

Expected output:

```json
[11, 22, 33, 44, 55]
```

Required proof fields:

```text
status == modeled
receipt.proof.proven == true
receipt.proof.digest_match == true
result.plan.mode == sharded_vector_add
result.execution.shard_count == 3
```

This demonstrates that the API can scale a task by recursively offloading work
onto its own deterministic capability surface.

## Translation And WASM Evidence

The interoperability proof path is:

```text
host/web/browser/kernel/agent/code/WAT envelope -> route plan -> internal capability response
WAT -> MathByte codon chain -> deterministic invocation receipt
```

Key routes:

```text
POST /v1/wasm/compile
POST /v1/wasm/invoke
POST /v1/translate/plan
POST /v1/translate/execute
```

Browser-level WAT payload:

```json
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

Expected output:

```json
{
  "route": "wasm.invoke",
  "result": 24
}
```

Kernel-style plan payload:

```json
{
  "origin": "kernel",
  "syscall": "getpid"
}
```

Required proof fields:

```text
status == modeled
receipt.proof.proven == true
receipt.proof.digest_match == true
result.route == wasm.invoke
result.response.receipt.proof.proven == true
```

This is the current bridge from browser-level or kernel-style requests into
the same receipt-backed Virtual Layer execution surface.

## CHIP And Scaffold-Hardening Evidence

The direct utility-promotion proof path is:

```text
finite kernel truth table -> exact ANF -> Verilog/WAT/asm targets -> WAT validation
workspace tree -> scaffold audit -> ranked utility-promotion frontier
```

Key routes:

```text
POST /v1/chip/compile
POST /v1/scaffold/audit
```

AND-cell payload:

```json
{
  "input_bits": 2,
  "output_bits": 1,
  "truth_table": { "0": 0, "1": 0, "2": 0, "3": 1 },
  "module_name": "VL_AND_Cell"
}
```

Required proof fields:

```text
status == modeled
receipt.proof.proven == true
result.program.anf_terms contains y0=x0*x1
result.validation.mismatch_count == 0
result.targets.wasm.wat contains export "evaluate"
```

Audit payload:

```json
{
  "include_vendor": false,
  "limit": 25
}
```

Required audit fields:

```text
status == modeled
receipt.proof.proven == true
result.frontier_digest exists
result.items is a ranked utility-promotion frontier
```
