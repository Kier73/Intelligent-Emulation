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
- Pending: inspect the dependency-corrected CI run and use its result to decide
  whether to widen the semantic subset or repair the test environment further.
