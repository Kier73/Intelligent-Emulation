# Process log: deterministic semantic store prediction

## 2026-12-20

- Followed the write-specific negative result: scatter's actual zero-page
  stores were not forecast by recurrence models.
- Added a separate source-state semantic predictor for a bounded STA/STX/STY
  addressing-mode subset.
- The predictor uses only the pre-instruction snapshot and static program
  bytes. It never receives actual future access traces or target memory.
- Added tests for register source selection, zero-page indexed wrapping,
  absolute indexed addressing, unsupported instructions, and snapshot bounds.
- Integrated independent precision/recall/value-accuracy scoring into the
  open-loop rollout report; recurrence metrics remain separate.
- Pending: execute focused tests and the nine-variant 128-step benchmark.
