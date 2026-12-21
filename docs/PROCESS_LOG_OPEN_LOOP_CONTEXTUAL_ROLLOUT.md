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


## 128-step result

- Extended CI from 32 to 128 held-out recursive transitions for all nine
  parameter variants.
- Predicted source PC, opcode, and operation-family matched the real emulator
  at 100% of all 128 source states in every variant.
- Open-loop changed-lane accuracy matched teacher-forced lane-adaptive
  accuracy: 100.0% for linear, 82.9–87.9% for Fibonacci-style, and 68.7–83.8%
  for scatter.
- Admitted models remained 100% accurate on the changed-lane observations
  they covered; overall changed-lane coverage remained sparse at about 20–39%.
- Interpretation: errors in persistence-fallback lanes did not disturb
  execution context in these simple programs. This is not a general 6502
  claim because snapshots omit stack-page and arbitrary writable RAM and the
  program image is assumed static.
- Artifact:
  https://github.com/Kier73/Intelligent-Emulation/actions/runs/50665031909
- Follow-up: compacted the benchmark report to retain per-lane summaries
  without emitting raw per-lane trace detail in CI logs.


### Compact 128-step CI artifact

The compact-report revision passed both structural bridge and pulse checks.
The artifact was 106 KB rather than the multi-megabyte raw-trace report.

| Family | Changed-lane accuracy | Persistence | Gain | Model coverage |
|---|---:|---:|---:|---:|
| Linear | 100.0% | 80.0% | +20.0 pp | 20.0% |
| Fibonacci-style | 86.33–90.30% | 49.64–52.24% | +36.69–38.06 pp | 36.82–38.10% |
| Scatter | 70.91–85.56% | 52.04–52.36% | +18.55–33.33 pp | 28.00–33.33% |

All 9 variants had 100% source PC, opcode, and operation-family match rates
across 128 rollout steps. Admitted models were 100% accurate on covered
changed-lane observations. Artifact:
https://github.com/Kier73/Intelligent-Emulation/actions/runs/50665231299
