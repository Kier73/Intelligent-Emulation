# Multi-variant context generalization process log

## 2026-12-20

- Added seeded initial values to the Fibonacci-style emulator workload.
- Parameterized memory scatter's zero-page base and starting value, with
  explicit bounds preventing zero-page wraparound.
- Added three variants for each workload family: three linear increments,
  three recurrence seed pairs, and three scatter layouts.
- Updated the held-out CI benchmark to run all nine program variants. Each
  variant independently performs training-only context selection, refits on
  the complete training prefix, and scores an untouched test suffix.
- Added tests that verify the parameter variants produce distinct machine
  programs.
- Pending: CI tests and all nine benchmark runs. Compare selected context,
  changed-lane accuracy delta, and model coverage across variants. A high
  accuracy with negligible coverage is not sufficient evidence of transfer.
