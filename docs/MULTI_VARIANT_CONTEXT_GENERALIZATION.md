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
