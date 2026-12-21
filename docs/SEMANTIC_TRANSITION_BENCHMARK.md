# Semantic transition benchmark: 12 6502 variants

## Latest expanded run

- Workflow: [BSD structural evidence bridge run #136](https://github.com/Kier73/Intelligent-Emulation/actions/runs/50699504735)
- Commit: `fa053d98c18a9975f057eaf88bb628c54a1a7b7d`
- Artifact: `byte-lane-heldout-report` (artifact ID `17395767042`)
- Artifact SHA-256: `c649a7bd869b68b57de87b6e4b3cd3b30925c0c62725b004292aeccfaa9fb8f0`
- Workload: four program families, three variants each, up to 128 recursive open-loop steps per variant.

This run uses source-trust-gated semantic composition. The semantic predictor
starts from an observed source state and, while its instruction subset remains
supported, computes the complete next 263-byte projection: changed fields are
updated and non-written fields are carried forward. Recurrence disagreement is
retained as a conflict, but the tested deterministic semantic transition is
selected while its source remains trusted.

## Changed-lane accuracy

| Program variant | Persistence | Recurrence only | Composed | Gain vs recurrence |
|---|---:|---:|---:|---:|
| Linear, step 1 | 80.0% | 100.0% | 100.0% | 0.0 pp |
| Linear, step 3 | 80.0% | 100.0% | 100.0% | 0.0 pp |
| Linear, step 7 | 80.0% | 100.0% | 100.0% | 0.0 pp |
| Fibonacci, seeds 1-1 | 48.7% | 85.6% | 100.0% | +14.4 pp |
| Fibonacci, seeds 2-3 | 50.0% | 86.7% | 100.0% | +13.3 pp |
| Fibonacci, seeds 7-11 | 51.1% | 89.2% | 100.0% | +10.8 pp |
| Scatter, base 30/value 41 | 47.6% | 66.5% | 100.0% | +33.5 pp |
| Scatter, base 40/value 55 | 46.5% | 65.1% | 100.0% | +34.9 pp |
| Scatter, base 50/value 80 | 47.4% | 80.7% | 100.0% | +19.3 pp |
| Memory transform, step 1 | 68.9% | 84.8% | 100.0% | +15.2 pp |
| Memory transform, step 3 | 70.1% | 86.0% | 100.0% | +14.0 pp |
| Memory transform, step 7 | 60.6% | 75.6% | 100.0% | +24.5 pp |

The composed predictor matched every changed lane in all 12 variants in this
run. Across the 12 variants, mean changed-lane accuracy was 60.9% for
persistence, 85.0% for recurrence alone, and 100.0% for the composed system
(an average gain of 15.0 percentage points over recurrence). The recurrence-
only predictor ranged from 65.1% to 100.0%; persistence ranged from 46.5% to
80.0%.

## Source alignment and evidence

| Workload | Exact source match rate | Support-only evidence claims |
|---|---:|---:|
| Linear variants | 75.0% | 64 per variant |
| Fibonacci variants | 100.0% | 128 per variant |
| Scatter variants | 100.0% | 128 per variant |
| Memory-transform variants | 100.0% | 128 per variant |

All admitted evidence claims in this run were support-only. No target
refutations or evidence conflicts were recorded. The evidence ledger admits a
comparison only when the predicted source snapshot exactly equals the actual
pre-instruction snapshot. Forecast errors after source divergence remain
sequence-forecast errors, not refutations of a transition at a different
source state.

The memory-transform variants produced 292, 56 and 24 disagreements with
active recurrence lanes, respectively. Those are model disagreements, not
target refutations. Because the source was trusted and the semantic transition
was supported, the semantic result was selected while the disagreements were
preserved in the report. This is precisely the case that the earlier
fallback-first composition policy handled poorly.

Semantic write precision and recall were 100% across the 12 variants. Semantic
status and PC accuracy were 100%; register accuracy was 100% except the linear
variants' 91.7% open-loop register score. These are forecast metrics; the
source-bound evidence ledger is the separate verification measure.

## Why the trust gate changed the result

The first expanded experiment added the memory-transform family but allowed
semantic fills from an ungrounded predicted source and preserved recurrence
values even when a trusted deterministic semantic transition disagreed. That
produced 84.4-86.0% composed accuracy on two memory-transform variants and
77.7% on the third, with source match below 1%.

The revised composer starts from the trusted source snapshot, applies the
complete supported instruction effect, and carries known non-writes forward.
An unsupported instruction or an observed refutation invalidates semantic
source trust; subsequent semantic overrides are blocked until a new
observation. The revised 12-variant run then reached 100% composed changed-lane
accuracy across all four families.

## Validation and limits

The expanded unit suite passed in [Intelligent Emulation test run #36](https://github.com/Kier73/Intelligent-Emulation/actions/runs/50699504516): 56 8-bit tests and 4 full-state core adapter tests. The final benchmark run #136 includes trust invalidation after an observed semantic refutation.

This is strong evidence for compositional instruction-semantic prediction on
these workloads, not a claim of universal 6502 prediction, complete ISA
coverage, cycle accuracy, cross-architecture transfer, or formal equivalence.
The rollout benchmark uses a 263-byte projection, static program images, one
local emulator and four related program families. The full-state adapter also
has targeted tests for optional 64 KiB memory reads and source/program binding.
A second independent realizer, randomized program generation and adversarial
hidden-state tests remain necessary before broader claims.
