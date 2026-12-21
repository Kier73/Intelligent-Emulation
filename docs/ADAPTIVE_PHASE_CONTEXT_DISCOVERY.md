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


## Full-suffix benchmark outcome

A 100-snapshot training prefix and all 32 subsequent one-step transitions were
evaluated for each deterministic program. The changed-lane counts were 40,
70, and 67 for linear, Fibonacci, and scatter.

- Linear: opcode conditioning raised changed-lane accuracy from 80.0% to
  100.0%; admitted models covered 20.0% of changed-lane observations.
- Fibonacci: PC + opcode raised accuracy from 45.7% to 82.9%; admitted models
  covered 37.1% of changed-lane observations.
- Scatter: opcode conditioning raised accuracy from 50.7% to 68.7%; admitted
  models covered 17.9% of changed-lane observations.
- In each case, the admitted models were 100% accurate on the changed-lane
  observations they actually covered. Coverage remains sparse.
- Opcode-only matched PC+opcode for linear and scatter, suggesting that adding
  exact PC can be unnecessary conditioning in those cases. Flags did not
  improve these results and often increased fragmentation.

The context candidates were compared on the same held-out suffix. Therefore
the best-of-candidates result is exploratory and selection-biased; it is not
an unbiased score for an automatically selected context. The next stage is
training-only context selection using a chronological validation window,
followed by a frozen choice evaluated on a separate untouched suffix and
additional program seeds.

Benchmark artifact:
https://github.com/Kier73/Intelligent-Emulation/actions/runs/50662280265


## Next-stage selection architecture

The follow-on evaluator avoids selecting a context feature by looking at the
final test suffix:

1. The first chronological portion of the training prefix fits candidate
   context-specific recurrence models.
2. A later validation window compares candidates using changed-lane accuracy
   against context-local persistence.
3. Ties prefer more changed-lane model coverage, fewer distinct contexts,
   and lower context entropy.
4. The chosen context feature is refitted on the complete training prefix.
5. Only that frozen feature is evaluated on the untouched test suffix.

A regression test changes every snapshot in the test suffix and verifies that
the selected feature remains unchanged. This checks the selection boundary,
not the predictive quality of any real-world model.


## Train-only selection benchmark outcome (2026-12-20)

Using 75 fit transitions, 24 chronological validation transitions, and 32
untouched test transitions, the selector chose different context features:

| Program | Selected context | Changed-lane persistence | Selected hybrid | Delta | Model-covered changed lanes | Accuracy on covered lanes |
|---|---|---:|---:|---:|---:|---:|
| Linear | opcode | 80.0% | 100.0% | +20.0 pp | 20.0% | 100.0% |
| Fibonacci | PC | 45.7% | 82.9% | +37.1 pp | 37.1% | 100.0% |
| Scatter | opcode | 50.7% | 68.7% | +17.9 pp | 17.9% | 100.0% |

This result is stronger than selecting the best context after inspecting the
test suffix: the feature was chosen from the internal validation window, then
refitted on the complete 100-snapshot training prefix. The untouched test
suffix was used only for the selected feature. The selector's tie-break now
prefers lower encoded feature cost, so it chooses opcode rather than PC when
their validation performance and support are otherwise equal.

The benchmark still covers only three deterministic programs and one seed
each. It is not evidence of generalization across arbitrary 6502 workloads.
Next: vary program parameters / memory layouts, repeat chronological
validation, and test whether the same context-selection rule transfers.
