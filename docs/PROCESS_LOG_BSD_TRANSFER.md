# BSD structural transfer process log

## 2026-12-20 — byte-lane evaluation

- Inspected the existing 8-bit 6502 prediction path, its committed experiment
  reports, byte-daemon recurrence estimator, and trace-format contracts.
- Identified a methodological gap: byte recurrence admission used an in-sample
  match rate. That rate is useful as a training-prefix filter but is not a
  calibrated confidence value and cannot replace held-out scoring.
- Added `8bit Predict/run_heldout_evaluation.py` and unit tests. The evaluator
  fits each lane from a prefix, admits only prefix-consistent recurrences, and
  evaluates future snapshots against a last-value persistence baseline.
- Added finite-window exact lane-rank stratification. A fast incremental
  rational basis labels innovative lanes; its count is cross-checked against
  the shared exact-rank implementation. The benchmark avoids repeatedly
  recomputing full rational RREF for each prefix.
- Extended `.github/workflows/bsd-structural-evidence-bridge.yml` to test the
  evaluator, run linear/Fibonacci/scatter 6502 cases, and upload a JSON report.
- Added explicit metric-boundary documentation: exact lane rank, recurrence
  admission fit, byte prediction accuracy, and S³ geometric error are separate
  measurements.
- CI note: the first evaluator import failed because the 8-bit script resolved
  `VL_Continuity` one directory too high. Corrected the path. The focused
  bridge tests and held-out evaluator unit tests then passed in GitHub Actions.
  The deterministic three-program benchmark is still running on the latest
  branch revision; do not report benchmark accuracy until its artifact exists.
- PR: https://github.com/Kier73/Intelligent-Emulation/pull/36 (open; awaiting
  benchmark CI completion).

## E-CPU integration status

- The focused recurrence/structural-evidence composition workflow passed, as
  did package build and source-ground verification.
- The broader verification matrix exposed unrelated repository-wide failures
  in Ubuntu jobs (including missing optional test dependencies/generated
  fixtures and an existing public-surface docstring assertion). Windows matrix
  jobs were still running at the time of this log.
- E-CPU PR #267 remains open and unmerged pending full verification review:
  https://github.com/Kier73/E-CPU/pull/267


## 2026-12-20 — source-PC-conditioned result

- Added source-PC-conditioned recurrence models. The phase key is read from
  the state *before* the instruction transition; target PC is not used to
  select a model. Recurrence fitting uses only prior transitions from the same
  source PC. Held-out target bytes are not fed back.
- Added a synthetic regression proving that two interleaved arithmetic laws
  become exactly predictable when conditioned on their distinct source PCs.
- CI passed the general structural bridge, byte-lane evidence adapter,
  leakage-resistant evaluator tests, and full linear/Fibonacci/scatter
  benchmark.
- Results: global recurrence admission remained 0/263 lanes in all programs.
  Phase-conditioned admission recovered 4 models for linear, 47 for
  Fibonacci, and 11 for scatter. At scored offsets, active admitted lanes
  predicted with 100% accuracy, but coverage was sparse (about 0.19%, 1.19%,
  and 0.46% of phase/lane slots). Aggregate hybrid improvement over
  phase-local persistence was about 0.38 percentage points (linear),
  1.52–1.90 points (Fibonacci), and 0.76 points (scatter).
- This supports phase-conditioned sparse laws as a useful direction, while
  clearly bounding the result: deterministic 6502 tasks, 100 training
  snapshots, finite held-out offsets, and teacher-forced one-step context.
  It is not an open-loop predictor or evidence of broad hardware generality.
- Benchmark artifact: https://github.com/Kier73/Intelligent-Emulation/actions/runs/50650528757
