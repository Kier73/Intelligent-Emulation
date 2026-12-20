# Semantic store prediction process log

## 2026-12-20

- Derived effective addresses from the source PC, opcode addressing mode,
  instruction operands, and X/Y registers for the implemented memory modes.
- Derived deterministic source-side write values for STA/STX/STY and supported
  INC/DEC/ASL/LSR/ROL/ROR memory operations.
- Added direct zero-page write prediction to the contextual runtime. This
  overrides recurrence/persistence for the exact lane written by the current
  instruction, and records rule-predicted positions separately from
  recurrence-modeled positions.
- Added tests for the first STA $30,X effective address/value and for the
  runtime applying the semantic rule to the correct snapshot lane.
- Extended the report to distinguish recurrence accuracy, semantic-rule
  coverage/accuracy, and final write prediction accuracy.
- Pending: CI and nine-variant 128-step benchmark. The key test is whether
  scatter's previously 0% write accuracy is recovered without using future
  memory-access traces.
