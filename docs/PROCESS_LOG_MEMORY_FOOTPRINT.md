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
