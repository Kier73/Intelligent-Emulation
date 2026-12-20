# Open-loop contextual rollout process log

## 2026-12-20

- Extracted pre-instruction context construction into reusable
  `execution_context.py`, shared by emulator capture and snapshot restore.
- Added snapshot reconstruction for the 263-byte schema: registers, PC,
  status, and zero-page memory are restored; the supplied static program
  image provides code bytes outside zero page.
- Added explicit `advance_predicted_transition`, separate from observing
  a real target. The runtime predictor tracks predicted rollout steps
  independently from observed transitions.
- Added recursive `rollout`: predict next snapshot, derive next context from
  that predicted snapshot, and repeat without reading the actual emulator
  state.
- Extended the benchmark to report open-loop changed-lane accuracy at every
  horizon and source PC/opcode/operation-family context match rates.
- Added tests for live CPU vs restored snapshot context equivalence and
  open-loop rollout bookkeeping.
- Pending: CI and nine-variant rollout analysis. Compare horizon decay with
  teacher-forced one-step accuracy; do not assume sparse one-step laws remain
  valid after context drift.
