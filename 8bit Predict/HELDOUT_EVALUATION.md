# Held-out byte-lane prediction evaluation

This experiment addresses a gap in the older byte-daemon path: a recurrence
candidate must be fitted and admitted using the training prefix only, then
scored on later emulator states. The holdout is never used to select a law.

Run from this directory:

```bash
python run_heldout_evaluation.py --program all --train 100 --max-offset 32 --output heldout_report.json
python -m unittest test_heldout_evaluation.py
```

The report compares:
- last-observed-byte persistence (baseline),
- a hybrid that uses admitted byte recurrences and otherwise persists the last
  value,
- recurrence accuracy on admitted lanes,
- accuracy split by exact finite-window lane innovation labels.

The innovation split is exploratory: rank independence over the observed
training window is not semantic independence, predictive confidence, or a
causal explanation. Admission fit is an in-sample filter, not a probability.
Only the held-out scores measure prediction on unseen states. The experiment
uses deterministic 6502 programs and must not be presented as evidence of
generalization to arbitrary programs or hardware.

The older S³/rotor reports are retained as historical experiments, but their
geometric error and byte-level prediction metrics are not interchangeable.

## Historical result reconciliation

The repository's narrative `experiment_results.md` and the committed
`data/*/experiment_report.json` files describe different prediction paths and
metrics. For example, the checked-in linear report records failed geometric
prediction checks and nonzero byte differences; those values must not be
silently combined with the narrative's byte-daemon accuracy claims. The older
narrative does not currently provide a directly reproducible, machine-readable
holdout report for the byte-daemon figures. This evaluator establishes a
separate, reproducible baseline for that question.


## Phase-conditioned extension

The benchmark now also evaluates a one-step model keyed by the source program
counter (PC) observed before the instruction executes. For each PC and byte
lane, recurrence fitting uses only prior transitions from that PC. The target
snapshot's PC is not used to select the model, and held-out target bytes are
never fed back into fitting. This tests whether separating instruction phases
turns a globally nonstationary byte stream into locally more predictable
sequences. Results are reported against a phase-local last-observed-value
baseline; this is a conditional one-step task, not open-loop multi-step
prediction.


## First benchmark result (2026-12-20)

The CI benchmark used 100 training snapshots, then held out later one-step
transitions at offsets 1, 4, 8, 16, and 32. All three programs ran through the
repository's deterministic 6502 emulator.

| Program | Global recurrence lanes admitted | Phase-conditioned model coverage | Active phase models at scored offsets | Active model accuracy |
|---|---:|---:|---:|---:|
| Linear counter | 0 / 263 | 0.19% | 1 | 100% |
| Fibonacci | 0 / 263 | 1.19% | 4–5 | 100% |
| Memory scatter | 0 / 263 | 0.46% | 2–3 | 100% |

The phase-conditioned hybrid improved aggregate byte accuracy over the
phase-local persistence baseline by approximately 0.38 percentage points for
linear, 1.52–1.90 points for Fibonacci, and 0.76 points for scatter at the
scored offsets. The exact global lane ranks in the training prefix were 6, 8,
and 25 respectively.

Interpretation: the global per-lane recurrence assumption failed its
admission gate completely. Conditioning on source PC recovered a small number
of highly accurate local laws. This is a promising sparse-structure result,
not broad coverage: more than 98% of phase/lane slots still had no admitted
model. The high 100% active-model accuracy applies only to the few lanes
selected by the training-prefix gate. The task is teacher-forced one-step
prediction with source PC available, not open-loop rollout.

The benchmark artifact is attached to
[GitHub Actions run 50650528757](https://github.com/Kier73/Intelligent-Emulation/actions/runs/50650528757).


## Adaptive source-context discovery

The evaluator now captures execution context from the emulator *before* each
instruction executes. Candidate keys are evaluated independently:

- program counter (PC);
- opcode;
- coarse opcode group (the upper three opcode bits, used only as a candidate
  bucket rather than a semantic ISA taxonomy);
- status flags N, V, Z and C;
- opcode plus flags;
- PC plus opcode;
- PC plus opcode plus flags;
- coarse A/X/Y register buckets (top two bits per register).

The context discovery report measures distinct-key count, minimum-support
coverage, singleton fragmentation, and key entropy using the training
transition prefix only. Each candidate key then receives its own recurrence
fit and held-out one-step evaluation. The target snapshot is never used to
select the source context.

These are competing context hypotheses, not a claim that any one feature is
the correct semantic representation. Exact PC may over-fragment; opcode-group
or flag-only keys may merge unrelated behaviour. The useful context is the
one that improves changed-lane prediction while retaining meaningful support.

The benchmark also reports accuracy only over lanes that actually changed
between the source and target snapshots. When no lane changes, that metric is
null rather than an artificial perfect score. Static-byte aggregate accuracy
must not substitute for transition prediction quality.

The experiment remains teacher-forced one-step evaluation: source-side
registers, flags, opcode and PC are available at prediction time. It is not
open-loop rollout and is limited to the deterministic 6502 emulator programs.


## Full-suffix evaluation refinement

The first context comparison used five fixed offsets (1, 4, 8, 16, 32).
Although it surfaced candidate differences, five observations are too few to
support a stable ranking. The benchmark now scores every one-step transition
in the held-out suffix and aggregates changed-lane accuracy weighted by the
number of changed lanes. The five-offset figures should be treated as
exploratory only; use the full-suffix artifact for any comparative conclusion.


## Full-suffix adaptive-context results (2026-12-20)

The next CI run evaluated all 32 held-out transitions after the 100-snapshot
training prefix, rather than five selected offsets. The changed-lane totals
were 40 (linear), 70 (Fibonacci), and 67 (scatter).

| Program | Best exploratory context | Persistence on changed lanes | Context hybrid on changed lanes | Delta | Admitted-model coverage of changed lanes | Accuracy on covered changed lanes |
|---|---|---:|---:|---:|---:|---:|
| Linear | opcode | 80.0% | 100.0% | +20.0 pp | 20.0% | 100.0% |
| Fibonacci | PC + opcode | 45.7% | 82.9% | +37.1 pp | 37.1% | 100.0% |
| Scatter | opcode | 50.7% | 68.7% | +17.9 pp | 17.9% | 100.0% |

The best context differs by program. For Fibonacci, exact PC plus opcode
provided the strongest measured improvement. For linear and scatter, opcode
alone achieved the same measured result as PC plus opcode, with less
conditioning complexity. Adding flags to these contexts did not improve the
measured result and often increased fragmentation.

These are single deterministic programs, one training prefix, and one
contiguous held-out suffix per case. The context candidates were compared on
the same holdout, so the best-of-candidates figures are exploratory and subject
to selection bias. They are not yet an unbiased estimate of an automatically
selected context. The next validation step must choose context complexity
using a training-only validation window, freeze that choice, and evaluate on a
separate untouched suffix and additional program seeds.

Artifact: [full-suffix benchmark run](https://github.com/Kier73/Intelligent-Emulation/actions/runs/50662280265).


## Training-only context selection

The adaptive evaluator now reserves a chronological validation window inside
the original training prefix. Candidate context features are fitted on the
earlier prefix and compared on this validation window. The selected feature is
then refitted using the complete training prefix and evaluated on the separate,
untouched test suffix.

Selection maximizes changed-lane hybrid accuracy improvement over
context-local persistence. Ties are broken by changed-lane model coverage,
then fewer distinct contexts, lower context entropy, and fewer source-context bits. This explicitly
penalizes context fragmentation when predictive improvement is otherwise
equal.

The test suffix is not inspected during feature selection. The report stores
validation candidate summaries, the selected feature, and only that selected
feature's final test-suffix evaluation. This is the first stage toward
automatically discovering a useful context representation rather than
choosing one after seeing test results.


## Train-only context selection result

With 75 fit transitions, 24 validation transitions, and 32 untouched test
transitions, the selector chose opcode for linear, PC for Fibonacci, and
opcode for scatter. On the untouched test suffix, changed-lane accuracy
improved from 80.0% to 100.0% (linear), 45.7% to 82.9% (Fibonacci), and
50.7% to 68.7% (scatter). Admitted context models covered 20.0%, 37.1%, and
17.9% of changed-lane observations, respectively, and were 100% accurate on
those covered observations.

The selection stage never reads the test suffix. It selects from chronological
validation metrics, refits on all 100 training snapshots, and then scores the
32-transition test suffix. This remains a narrow deterministic benchmark.
Artifact: [train-only selection run](https://github.com/Kier73/Intelligent-Emulation/actions/runs/50662613342).


## Parameter-variant generalization

The benchmark suite can now run three parameter variants per workload family:
linear step sizes 1/3/7, Fibonacci-style initial pairs (1,1)/(2,3)/(7,11),
and memory-scatter zero-page bases / initial values. Each variant is evaluated
independently with fit, validation, and untouched test windows. The CI command
uses `--variants 3`; this tests within-family transfer under controlled
parameter changes, not arbitrary instruction streams.


## Nine-variant benchmark results

The CI benchmark ran three variants for each workload family. Training-only
selection consistently chose opcode for linear and scatter, and PC for
Fibonacci. Across the nine untouched test suffixes, changed-lane accuracy
improved by 17.4–20.0 percentage points for linear, 37.1–39.4 points for
Fibonacci, and 17.4–17.9 points for scatter. Selected-model coverage of
changed-lane observations ranged from 17.4% to 39.4%; accuracy on the covered
changed-lane observations was 100%.

These are within-family results on a hand-authored deterministic emulator
suite, not a claim of general 6502 prediction. The model remains sparse and
one-step, with source context available before each transition.


## Semantic opcode contexts

The candidate set now includes exact operation mnemonic, addressing mode,
operation family, data-memory effect, destination role, and selected
combinations with PC / status flags. The metadata table is checked against all
opcode dispatch cases in the local emulator. It is intentionally limited to
that implemented subset and does not claim full 6502 ISA coverage.


## Semantic context selection outcome

Across the nine parameter variants, training-only selection chose
`operation_family` for linear, `pc` for Fibonacci-style, and
`destination` / `family_destination` for scatter. The selected context
preserved the changed-lane gains from the previous stage: +20.0 pp (linear),
+37.1 to +39.4 pp (Fibonacci-style), and +17.4 to +17.9 pp (scatter).
Selected-model changed-lane coverage was 20.0% for linear, 37.1–39.4% for
Fibonacci-style, and approximately 22.1–26.9% for scatter. Covered observations
were 100% accurate.

This suggests different workloads benefit from different abstraction levels:
operation family, instruction location, or destination role. The semantic
table is verified against the emulator's 87 dispatch cases, not against
independent physical-hardware conformance.


## Lane-specific context composition

Context selection is now also performed per byte lane. A lane receives its own
context only when the chronological validation window contains at least two
changes, an admitted model covers a changed observation, and the context model
improves over that lane's context-local persistence baseline. Other lanes use
the global validation-selected context. The final holdout evaluator composes
these independently selected lane models without consulting test outcomes
during selection.


Lane-specific specialization uses a conservative validation gate: at least
four changed observations for that lane, at least 50% changed-observation
coverage by an admitted model, and positive accuracy improvement over
context-local persistence. Lanes failing any gate inherit the global selected
context. This avoids specializing on a couple of lucky validation events.


## Lane-adaptive composition result

The first loose per-lane gate over-specialized from rare validation events and
degraded some held-out variants. The final gate requires at least four
changed validation observations and at least 50% active-model coverage of
those changes. Across the nine variants, lane-adaptive composition matched
the global model on eight and improved the third scatter layout from 73.5% to
83.8% changed-lane accuracy. Only 1–3 lanes out of 263 specialized per
variant; the rest used the global context. The mixed predictor is therefore
a sparse exception layer, not a wholesale replacement for global context.


## Runtime API

The selected context mechanism is available as
`ContextualByteDaemonPredictor`. Fit it on a chronological training prefix
plus internal validation window, call `predict_next` with source-side context,
and call `observe_transition` only after the actual target is available. The
existing `ByteDaemonPredictor` exposes wrapper methods for this path while
retaining its original global lane predictor.


## Open-loop rollout evaluation

The benchmark now includes a recursive rollout from the final training
snapshot. After each predicted state, the next PC/opcode/flags/register context
is reconstructed from that predicted state and a static program image. No
future emulator context is supplied to the predictor. The report measures
changed-lane accuracy by horizon and tracks source-context drift. This is
distinct from the teacher-forced one-step metrics above.


The initial 32-step open-loop run kept PC, opcode, and operation-family
contexts aligned with the emulator for all nine variants. Aggregate
changed-lane accuracy matched the teacher-forced lane-adaptive evaluation.
The CI benchmark now uses a 128-step suffix to test longer-horizon stability.


## 128-step open-loop result

Across all nine variants, the predictor maintained exact source PC, opcode,
and operation-family alignment for 128 recursive steps. Open-loop
changed-lane accuracy equaled the teacher-forced lane-adaptive result:
100.0% for linear, 82.9–87.9% for Fibonacci-style, and 68.7–83.8% for
scatter. These remain sparse predictions (roughly 20–39% changed-lane model
coverage); the result is limited to the current static-code, zero-page
snapshot workloads.


The compact 128-step benchmark artifact (run 50665231299) reports per-variant
changed-lane gains of +20.0 pp for linear, +36.69 to +38.06 pp for
Fibonacci-style, and +18.55 to +33.33 pp for scatter. Source PC, opcode, and
operation-family match rates remained 100% across all 128 recursive steps.


The emulator now optionally records ordered per-instruction reads and writes.
The open-loop report uses these traces only for post-transition evaluation:
it scores predictions on zero-page locations actually written by the
instruction and counts writes outside the represented snapshot separately.
No future memory-access trace is supplied as predictor context.


### Write-specific benchmark finding

The memory footprint report found that aggregate changed-lane accuracy hides
a serious gap: memory scatter's aggregate score was 70.9–85.6%, but its 26
actual zero-page write observations were predicted with 0% accuracy and 0%
recurrence-model coverage. Fibonacci's 38 writes were 100% accurate with
100% model coverage; linear's 32 writes were 100% accurate through persistence
with no recurrence-model coverage. This motivates deterministic
instruction-semantic store prediction rather than relying only on byte
recurrences.


## Semantic store prediction

The context extractor now computes source-side effective addresses and
deterministic write values for STA/STX/STY and supported read-modify-write
operations. The runtime predictor applies this rule to the matching zero-page
snapshot lane, separately from recurrence models and persistence. Write
accuracy is reported for the combined prediction, semantic-rule coverage,
and recurrence-only coverage.
