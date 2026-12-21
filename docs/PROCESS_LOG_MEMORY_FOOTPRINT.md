# Memory footprint prediction evidence process log

## 2026-12-20

- Added optional read/write access tracing to CPU6502. It is disabled by
  default; when enabled, each instruction records ordered memory accesses.
- Added a shared trace-capture helper that records source PC/opcode and
  read/write addresses/values. The first source-PC read is tagged as opcode
  fetch.
- Added a regression on the memory-scatter program requiring the expected
  zero-page write addresses to appear in the trace.
- Extended open-loop evaluation to score predicted bytes at zero-page
  addresses actually written by the instruction, separately tracking
  unrepresented writes outside zero page.
- Access traces are used only as evaluation evidence; they are not supplied
  as future predictor context.
- Pending: CI and nine-variant 128-step benchmark. Analyze write-specific
  accuracy and coverage separately from aggregate changed-lane metrics.


## Benchmark outcome

- The trace test and full 128-step, nine-variant benchmark passed.
- Linear: one unique zero-page write address, 32 write observations, 100%
  predicted write accuracy, but 0% recurrence-model coverage. Persistence
  was sufficient because the same location/value pattern repeated.
- Fibonacci-style: three unique zero-page write addresses, 38 observations,
  100% predicted write accuracy and 100% recurrence-model coverage.
- Scatter: 26 unique zero-page write addresses, 26 observations, 0% predicted
  write accuracy and 0% recurrence-model coverage.
- The scatter result exposes a major weakness hidden by aggregate changed-byte
  accuracy (70.9–85.6% across variants). The predictor does not understand
  that STA writes the accumulator to the effective address; unseen memory
  lanes fall back to their initial value.
- Next: add source-side effective-address calculation and deterministic
  STA/STX/STY store-value rules, then measure write accuracy independently
  from recurrence accuracy.
