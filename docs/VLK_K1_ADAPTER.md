# VL-K K1 model and independent result verifier

**Source contract:** VL-K K1 ABI (documented four-register u32 request/result)

This integration is deliberately contract-based. The VL-K repository currently has no selected license, so Intelligent Emulation does not copy or import its native implementation. A host may run its own authorized C/WASM build and pass the result to the verifier.

## Imported machine model

The adapter describes:
- four unsigned 32-bit registers;
- a fixed block of at most 64 instructions;
- a u64 repetition count;
- a u32 work budget;
- modulo-(2^{32}) register arithmetic;
- `auto`, `reference`, and `ground` selection modes.

The instruction set is `set`, `copy`, `add`, `mul`, `addr`, and `mulr`. All operations except `mulr` are affine over the four-register state and a homogeneous constant coordinate.

## Independent realization

The reference evaluator has two paths:
- an iterative register interpreter for bounded work;
- a separately implemented 5×5 homogeneous affine transformation and exponentiation path for affine blocks.

The latter permits exact checking of very large step counts without iterating every transition. It also checks the ABI's Ground cost schedule and automatic method-selection threshold.

For non-affine `mulr` blocks, the iterative verifier has a configurable local work ceiling. Exceeding that ceiling produces an `indeterminate` VerificationRecord rather than a false mismatch or an unbounded run.

## Native result verification

`verify_vlk_k1_result` accepts the result object returned by an external VL-K host and compares status, registers, method and work exactly. It emits a scope-limited VerificationRecord with one of:
- `supported`: exact result match;
- `refuted`: a valid result object differs from the independent evaluation;
- `indeterminate`: the non-affine reference exceeds the local verification ceiling.

This validates one request/result pair. It does not certify the entire VL-K kernel, native ABI implementation, compiler, WASM runtime, host process, or physical platform.
