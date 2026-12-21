# Semantic transition benchmark: nine 6502 variants

## Run provenance

- Workflow: [BSD structural evidence bridge run #125](https://github.com/Kier73/Intelligent-Emulation/actions/runs/50698684344)
- Commit: `bfc7e09a702b1d7033dd2ebf53705f3f9a5d95de`
- Artifact: `byte-lane-heldout-report`
- Artifact SHA-256: `a4355192e0af32d7ad0317f094fb905eaf86fadfd7e5e1f3febe38ca633f3527`
- Workload: three linear variants, three Fibonacci variants, three memory-scatter variants; up to 128 recursive open-loop steps per variant.

The report compares persistence, contextual recurrence prediction, and the
conflict-aware semantic/recurrence composition. The composition advances the
next rollout step; recurrence-only metrics remain separately reported.

## Changed-lane accuracy

| Program variant | Persistence | Recurrence only | Composed |
|---|---:|---:|---:|
| Linear, step 1 | 80.0% | 100.0% | 100.0% |
| Linear, step 3 | 80.0% | 100.0% | 100.0% |
| Linear, step 7 | 80.0% | 100.0% | 100.0% |
| Fibonacci, seeds 1-1 | 48.7% | 85.6% | 100.0% |
| Fibonacci, seeds 2-3 | 50.0% | 86.7% | 100.0% |
| Fibonacci, seeds 7-11 | 51.1% | 89.2% | 100.0% |
| Scatter, base 30/value 41 | 47.6% | 66.5% | 100.0% |
| Scatter, base 40/value 55 | 46.5% | 65.1% | 100.0% |
| Scatter, base 50/value 80 | 47.4% | 80.7% | 100.0% |

The composed predictor matched every changed lane in all nine variants in this
run. Relative to recurrence alone, the observed gains were 10.8-14.4 percentage
points on Fibonacci and 19.3-34.9 points on scatter. Linear recurrence was
already perfect on the changed-lane metric, so composition added no measured
accuracy there.

## Semantic and evidence diagnostics

Across all nine variants:

- Semantic register accuracy: 100%.
- Semantic status accuracy: 100%.
- Semantic PC accuracy: 100%.
- Semantic store precision and recall: 100%.
- Semantic transition write precision and recall: 100%.
- Composition conflicts: zero.

The exact predicted-source/actual-source match rate varied by workload:

| Workload | Source match | Source-bound support claims |
|---|---:|---:|
| Linear variants | 100.0% | 96 per variant |
| Fibonacci variants | 71.1% | 91 per variant |
| Scatter variants | 21.1% | 27 per variant |

This distinction matters. Open-loop sequence prediction can remain accurate
after the synthetic source state has drifted from the actual state. Such a
forecast is still scoreable, but it is not evidence for the transition law at
the actual source state. The evidence ledger records only exact source-state
matches. Every recorded claim in this run was support-only; no refutation or
conflict was observed in the admitted scope.

## Interpretation and limits

This is strong evidence that a bounded instruction-semantic model can
complement contextual recurrence prediction on these workloads. It is not a
claim of universal 6502 prediction, complete ISA coverage, cross-architecture
transfer, cycle accuracy, or proof of future equivalence.

The benchmark is tied to one local emulator, a static program image, a
263-byte rollout projection, and nine related program variants. The benchmark
commit preceded the later absolute INC/DEC full-memory extension; those
instructions were not part of these nine workloads. Subsequent CI separately
validated the expanded semantic subset and full-state adapter.

The next evaluation should add independently authored programs, randomized
instruction sequences within the supported subset, adversarial source-state
perturbations, and at least one second realizer or independent ISA reference.
