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


## Initial 32-step result and next horizon

The first full nine-variant run completed successfully. Source PC, opcode, and
operation-family match rates were 100% for every variant across the 32-step
open-loop suffix. Aggregate open-loop changed-lane accuracy matched the
teacher-forced lane-adaptive result for all nine variants; admitted models
remained 100% accurate on the changed-lane observations they covered.

This is not dense full-state accuracy: model coverage remains sparse, and
non-modeled lanes use persistence. The key result is that errors in those lanes
did not disturb the tested execution context over this short horizon. The CI
horizon is now expanded to 128 transitions to test whether that remains true.
