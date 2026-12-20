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


## Results

- All 9 variants passed the full bridge test workflow and deterministic
  benchmark.
- The selector was stable across all variants: opcode for all linear and
  scatter variants; PC for all Fibonacci-style variants.
- Changed-lane test accuracy improved by 17.4–20.0 percentage points for
  linear, 37.1–39.4 points for Fibonacci, and 17.4–17.9 points for scatter.
- Model coverage of changed-lane observations ranged from 17.4% to 39.4%.
  The admitted models were 100% accurate on covered changed-lane observations.
- Interpretation: the selected context feature appears stable under these
  controlled parameter changes. The model remains sparse and one-step. The
  benchmark does not establish transfer to arbitrary 6502 code or hardware.
- Artifact:
  https://github.com/Kier73/Intelligent-Emulation/actions/runs/50662848709
