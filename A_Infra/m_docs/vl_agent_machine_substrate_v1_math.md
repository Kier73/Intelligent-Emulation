# VL Agent Machine Substrate v1 Math

## Segmented Machine State

The v1 VM state is the finite tuple:

```text
S = (CPU, GPU, RAM, VRAM, MMIO, ART)
```

`RAM`, `VRAM`, and `MMIO` are byte vectors in `(Z/256Z)^n`. `ART` is a
content-addressed artifact map summarized by byte digests. The CPU uses `RAM`
as its backing memory; the GPU uses `VRAM`; movement between spaces is explicit.

## DMA

DMA is interval assignment between byte spaces:

```text
D[dst : dst + n] <- S[src : src + n]
```

The operation is deterministic when both source and destination intervals are
contained in their segment bounds. Out-of-range intervals are rejected before
mutation.

## Exact-Shadow Proof

For a transition `f`, v1 proves navigated execution by cloning one baseline
state into two shadows:

```text
S_exact = f_exact(S_0)
S_nav   = f_navigated(S_0)
```

The endpoint commits only when:

```text
digest(functional(S_exact)) == digest(functional(S_nav))
```

The functional projection excludes modeled timing counters and includes CPU
control state, registers, console output, and segment digests. This lets VL
navigation accelerate or recall work while preserving user-visible machine
results.

## Byte-Backed Kernels

`vector_add_i64` computes:

```text
C_i = wrap_i64(A_i + B_i)
```

`matmul_i64` computes row-major square matrix multiplication:

```text
C_{r,c} = wrap_i64(sum_k A_{r,k} * B_{k,c})
```

Every value is stored as an eight-byte little-endian signed integer. The exact
and navigated paths use the same byte-addressed inputs and compare the full VM
functional digest before committing VRAM changes.
