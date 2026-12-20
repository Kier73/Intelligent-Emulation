# Adaptive phase-context discovery process log

## 2026-12-20 — from PC conditioning to context discovery

- Started from the merged prefix-only byte-lane evaluator and its sparse
  source-PC-conditioned results.
- Added pre-instruction context capture from the deterministic 6502 emulator:
  PC, opcode, coarse opcode group, N/V/Z/C flags, opcode/flag combinations,
  PC/opcode combinations, and coarse A/X/Y register buckets.
- Added training-prefix-only context diagnostics: distinct keys, minimum
  support, supported transition coverage, singleton fragmentation, and
  Shannon entropy of the observed key distribution.
- Generalized the phase-conditioned recurrence evaluator to accept one
  selected source-context feature at a time. Every candidate is fitted on
  training transitions only and scored on the held-out suffix.
- Added changed-byte scoring for both the hybrid predictor and admitted
  context-specific models. Empty changed-lane sets report null, not 100%.
- Added synthetic tests for context support, context-conditioned recurrence,
  and transition-sensitive scoring.
- Added documentation explaining that context candidates are hypotheses,
  not semantic ISA classes, and that this remains teacher-forced one-step
  prediction rather than open-loop rollout.
- Pending: CI benchmark comparison across all candidate keys. Do not promote
  a context feature based only on support entropy or training fit; compare
  changed-lane holdout accuracy, coverage, and fragmentation together.

## Interpretation target

The adaptive objective is to discover the least-fragmented source context
that preserves predictive regularity. Exact PC may over-condition; coarse
opcode or flag keys may under-condition. A useful representation should
improve held-out transition prediction without exploding the number of
unsupported context/lane models.
