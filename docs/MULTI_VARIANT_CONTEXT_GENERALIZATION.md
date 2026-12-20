# Multi-variant context generalization

## Objective

The initial adaptive-context result used one deterministic program instance
per workload. This stage tests whether training-only context selection
transfers when the same workload family changes its parameters.

## Variants

- Linear counter: additive steps 1, 3, and 7.
- Fibonacci-style recurrence: initial pairs (1, 1), (2, 3), and (7, 11).
- Memory scatter: different zero-page bases and initial values, preserving
  indexed-write structure.

Each variant is independently emulated, split into fit / chronological
validation / untouched test suffix, and passed through the same context
selection rule. No variant's test suffix is used to select its context.

## Evaluation questions

1. Does the selected context feature remain stable within a workload family?
2. Does selected-model changed-lane accuracy remain above context-local
   persistence on unseen transitions?
3. Does coverage remain useful, rather than obtaining high accuracy on a tiny
   number of transitions?
4. Do parameter changes cause context fragmentation or invalidate recurrence
   laws?

The benchmark remains a small deterministic emulator suite. Parameter
variants test transfer within these toy families, not arbitrary 6502 programs.


## Results (2026-12-20)

All nine parameter variants passed the structural bridge tests and benchmark.

| Family | Variant | Selected context | Persistence accuracy on changed lanes | Selected hybrid accuracy | Delta | Model coverage |
|---|---|---|---:|---:|---:|---:|
| Linear | step 1 | opcode | 80.0% | 100.0% | +20.0 pp | 20.0% |
| Linear | step 3 | opcode | 80.0% | 100.0% | +20.0 pp | 20.0% |
| Linear | step 7 | opcode | 80.0% | 100.0% | +20.0 pp | 20.0% |
| Fibonacci | seeds 1,1 | PC | 45.7% | 82.9% | +37.1 pp | 37.1% |
| Fibonacci | seeds 2,3 | PC | 45.7% | 82.9% | +37.1 pp | 37.1% |
| Fibonacci | seeds 7,11 | PC | 48.5% | 87.9% | +39.4 pp | 39.4% |
| Scatter | base 0x30, value 0x41 | opcode | 50.7% | 68.7% | +17.9 pp | 17.9% |
| Scatter | base 0x40, value 0x55 | opcode | 52.2% | 69.6% | +17.4 pp | 17.4% |
| Scatter | base 0x50, value 0x80 | opcode | 55.9% | 73.5% | +17.6 pp | 22.1% |

All admitted models were 100% accurate on the changed-lane observations they
covered. Coverage is still sparse, so this is not a dense full-state predictor.
The selector consistently chose opcode for linear and scatter, and PC for
Fibonacci, across all three parameter variants per family.

This is stronger evidence of within-family stability than the original
single-instance experiment. It is still a narrow, hand-authored deterministic
6502 suite with three parameter variants per family, a fixed split policy,
and one contiguous held-out suffix per variant. It does not establish
generalization to arbitrary programs, self-modifying code, or physical CPUs.

Artifact: [nine-variant benchmark run](https://github.com/Kier73/Intelligent-Emulation/actions/runs/50662848709).
