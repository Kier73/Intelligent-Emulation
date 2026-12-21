# Process log: semantic transition prediction

## 2026-12-20

- Added a bounded source-state transition predictor for immediate and
  zero-page loads/arithmetic/logic/compare, register operations, accumulator
  shifts/rotates, status flag operations, NOP, and implemented STA/STX/STY forms.
- The predictor emits register deltas, status delta, next PC, and full
  16-bit memory write intents separately.
- Added emulator-backed tests for register, status, PC and memory effects,
  including carry/overflow boundaries and all currently supported store modes.
- Integrated semantic transition scoring into open-loop rollout evaluation,
  keeping it separate from recurrence and store-only metrics.
- Added a dedicated GitHub Actions test workflow. The first run found missing
  research dependencies (NumPy and the pinned Structural Evidence package);
  the workflow now installs those dependencies before discovery.
- Dependency-corrected GitHub Actions run #6 passed: all 43 tests in the
  8-bit prediction/emulator suite completed successfully in 0.449 seconds.
- The CI dependency issue was environmental, not a predictor failure; NumPy
  and the pinned In-Formation-Space Structural Evidence package are now installed
  explicitly before test discovery.

- Added conflict-aware composition between semantic transitions and the
  contextual recurrence prediction. Semantic values fill lanes only where
  recurrence has no active model; active-model disagreements remain explicit.
- The composed state now advances the next open-loop step, while the
  recurrence-only score remains separately reported.
- Added composition tests for semantic-only fills, model disagreement,
  corroboration and writes outside the snapshot.
- Pending: verify the new recursive composition path in the next CI run.

- Expanded control-flow coverage to all eight conditional branch predicates,
  direct absolute JMP, and indirect JMP when its pointer is inside observed
  zero page. Emulator-backed tests cover taken/untaken flag combinations and
  the NMOS 6502 indirect-JMP page-wrap case.
- The first composition CI run exposed an aggregation-scope regression in the
  existing lane-adaptive evaluator (a composed metric was accidentally read
  there instead of only in open-loop rollout). The error was corrected and a
  fresh full-suite run has been requested; do not treat the earlier failed run
  as a predictor-semantic failure.

- The corrected recursive-composition and branch/jump suite passed in GitHub
  Actions run #14: all 49 tests completed successfully in 0.680 seconds.
- This validates the bounded implementation against the local emulator on the
  declared cases; it does not establish complete 6502 conformance or future
  equivalence beyond the tested state and instruction subset.

- Added a core adapter bridge from the full 64 KiB MOS 6502 state into the
  bounded semantic predictor. The bridge binds the prediction to complete
  source-state and program digests and refuses stale static program images.
- Added core tests for source/program binding and stale-image refusal.
- Expanded CI to run both the 8-bit suite and the core full-state adapter tests.

- Added zero-page INC/DEC and ASL/LSR/ROL/ROR read-modify-write semantics,
  including carry and N/Z flag effects. Emulator-backed cases cover boundary
  values and carry-in behavior.
- Expanded CI run #17 passed: 50 8-bit tests and 3 full-state core adapter tests.

- Added a four-valued transition evidence ledger (neither, support-only,
  refutation-only, conflict), aligned with VL-Math OperationalLTS.
- Evidence is recorded only when the predicted source snapshot exactly matches
  the actual pre-instruction observation. Open-loop errors after source drift
  remain forecast errors, not refutations of a transition at a different state.
- Repeated projected source states preserve support/refutation conflicts,
  making omitted hidden state observable rather than averaging disagreement.
- Pending: run the updated 8-bit suite against the source-bound evidence path.

- Added an optional full 64 KiB memory view to semantic prediction. This
  enables absolute/indexed/indirect loads and arithmetic reads, plus absolute
  INC/DEC, while preserving explicit refusal when a partial snapshot cannot
  observe the required address.
- The core full-state adapter now passes its complete memory image to the
  semantic predictor after verifying the static program bytes against that
  image. The 263-byte rollout remains a deliberately narrower observer.
- Added full-memory regression cases for absolute, absolute-X, (zero-page,X),
  (zero-page),Y reads and absolute INC, plus a partial-view refusal test.
- Pending: verify the expanded memory-addressing suite in CI.

- The first full-memory CI run exposed one opcode-dispatch error: absolute
  INC/DEC were routed through the rotate-right fallback. The dispatch now
  groups absolute and zero-page INC/DEC explicitly; the regression test
  exercises the FF-to-00 zero-flag boundary.
- Added a core adapter regression proving an absolute read at $1234 uses the
  full observed memory image. The corrected run is pending.

- Corrected full-memory INC/DEC dispatch passed the next CI run: 54 8-bit
  tests and 4 full-state core adapter tests passed. The added absolute-read
  adapter case confirms that the 64 KiB memory view reaches the predictor.

- Captured the nine-variant held-out benchmark in
  `docs/SEMANTIC_TRANSITION_BENCHMARK.md`. Composed changed-lane accuracy was
  100% on all nine linear/Fibonacci/scatter variants; recurrence-only accuracy
  ranged from 65.1% to 100%. The benchmark records source-match rates and
  support-only evidence counts separately, so post-drift forecasts are not
  misreported as transition-law evidence.

- Added a fourth benchmark family, `memory_transform`, which composes
  zero-page INC/DEC/ASL/ROL with carry-dependent ADC and conditional control
  flow. This exercises the newly added read-modify-write semantics in a
  recursive rollout rather than only isolated instruction tests.
- The first rollout test incorrectly demanded 100% write precision even after
  the predicted source had diverged from the actual source. The observed
  66.7% forecast precision correctly exposed that distinction; the test now
  checks bounded forecast metrics separately and requires source-bound
  evidence to remain free of refutation/conflict for exact source matches.
- Updated full CI run #31 passed: 55 8-bit tests and 4 full-state core adapter
  tests.
- The expanded 12-variant held-out benchmark is running in BSD structural
  evidence bridge workflow #131.

- The 12-variant experiment exposed why source provenance matters: an earlier
  composer could propagate wrong memory values when it treated a predicted
  source as grounded and only patched selected fields. The trust-gated
  composer now starts from the source snapshot, applies the complete supported
  instruction transition, and preserves non-writes. Recurrence disagreements
  are retained while the semantic transition is selected only from a trusted
  source.
- The expanded run #135 reached 100% composed changed-lane accuracy across
  linear, Fibonacci, scatter and the new carry-coupled memory-transform family.
  The latter produced 24-292 recurrence disagreements per variant, all
  preserved as model conflicts without target refutations.
- An observed refutation now invalidates semantic source trust for subsequent
  steps. The updated full CI run #36 passed: 56 8-bit tests and 4 full-state
  core adapter tests. A fresh 12-variant benchmark is running in workflow #136.

- Final trust-invalidation benchmark run #136 completed successfully on commit
  `fa053d9`. All 12 variants again achieved 100% composed changed-lane
  accuracy; all admitted source-bound claims remained support-only, with no
  refutations or evidence conflicts. The three memory-transform variants
  retained 292/56/24 recurrence-model disagreements, respectively, while the
  trusted semantic transition produced the exact next projection.
- Artifact provenance and per-variant metrics are recorded in
  `docs/SEMANTIC_TRANSITION_BENCHMARK.md`.
