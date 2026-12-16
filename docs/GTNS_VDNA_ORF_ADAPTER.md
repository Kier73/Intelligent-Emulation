# GTNS v2.2 and embedded vDNA-Lang Stage-1 execution

**Upstream source:** [Kier73/The-Virtual-Layer](https://github.com/Kier73/The-Virtual-Layer)  
**Wire contract:** `The Virtual Layer/adapters/ecosystem_bridge/substrate_parity.py`  
**Container format:** `GTNS`, version 22 (v2.2)

This is a separate format from both GTN1 tensor containers and the GTN2VLD sample family.

## GTNS wrapper

The v2.2 wrapper is a compact binary envelope:
- 4-byte magic `GTNS`;
- u16 version (`22`);
- u32 manifest byte length;
- u32 embedded vDNA text byte length;
- canonical compact sorted JSON manifest;
- embedded UTF-8 A/C/G/T `.vdnat` text;
- 32-byte SHA-256 triple seal.

The triple seal is:

```text
SHA256(GTNS_MAGIC || manifest_bytes || embedded_vdnat_bytes)
```

The manifest binds the embedded strand length and SHA-256, plus its profile and ATP budget. The importer requires exact framing, canonical JSON, unique keys, exact manifest fields, matching payload length and digest, and a valid triple seal.

## Embedded Stage-1 ORF interpreter

After container verification, the adapter decodes the embedded A/C/G/T text and runs a bounded integer reference interpreter.

The currently supported opcode subset is:
- `OP_IMM_32`;
- `OP_I32_ADD`;
- `OP_Q16_ADD_SAT`;
- `OP_Q16_MUL_TIE_EVEN`;
- `OP_GF256_MUL`;
- inert `NOP`, operon-boundary, epigenetic-anchor, and membrane enter/exit markers.

The interpreter preserves the Stage-1 ATP costs for these operations, gene ATP caps, stack-underflow/overflow behavior, and exact integer semantics. It bounds total instructions, stack depth, gene count, and ATP budget. Unsupported opcodes are refused; they are never silently mapped to NOP.

## Cross-substrate parity

`verify_gtns_native_result` compares the documented `status`, stack-depth (`sp`), and `stack_top` tuple from an external Python/C11/Rust/WASM host against the independent reference interpreter. It returns `supported` or `refuted` for that exact result record.

The importer does not claim native parity unless a native result is separately supplied and checked.

## Canonical MT-2 reference program

The regression suite reproduces the upstream MT-2 program from The Virtual Layer's `build_canonical_mt2_vdnat_payload`:
- Q16.16 multiplication with ties-to-even;
- saturating Q16.16 addition;
- GF(2^8) multiplication under polynomial `0x11B`;
- wrapping signed 32-bit addition.

Expected result:
- status: `OK`;
- stack depth: `1`;
- stack top: `221379`;
- ATP consumed: `24`.

This matches the documented cross-substrate example's arithmetic. The test verifies the independent reference interpreter; it does not execute external C11/Rust/WASM binaries in CI.

## Trust boundary

The triple seal provides byte-integrity binding, not publisher authentication. The manifest does not provide a cryptographic signature. A supported verification record establishes only that this exact wrapper passed the listed framing, canonicalization, digest, and bounded reference-interpreter checks. It does not certify the compiler, all vDNA opcodes, a native binary, physical execution, or mathematical Ground truth.
