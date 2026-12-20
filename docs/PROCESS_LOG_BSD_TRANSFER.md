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
