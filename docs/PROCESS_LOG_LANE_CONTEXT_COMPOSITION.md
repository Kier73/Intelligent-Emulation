# Lane-specific context composition process log

## 2026-12-20

- Extended held-out phase evaluation with per-lane evidence: changed status,
  baseline/hybrid correctness, active-model status, and model correctness.
- Aggregated validation performance separately for each byte lane.
- Added lane-level context selection with a minimum of two changed validation
  observations, positive improvement over lane-local persistence, and active
  model coverage. Unsupported lanes inherit the global selected context.
- Added a mixed predictor that refits each lane's selected context on the full
  training prefix and composes predictions on the untouched test suffix.
- Added a synthetic crossed-context test: lane 0 follows opcode groups, lane 1
  follows operation-family groups. The test requires distinct selected
  contexts and perfect held-out changed-lane predictions.
- Pending: full CI and nine-variant benchmark. Compare mixed lane-adaptive
  prediction against the global-context model, including coverage and
  per-lane context distribution.
