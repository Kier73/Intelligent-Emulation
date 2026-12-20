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


## Benchmark outcome and correction

- The first permissive lane gate (2 changed validation observations and any
  active model coverage) passed the synthetic test but degraded held-out
  accuracy on several real emulator variants. The report showed that sparse
  100%-accurate validation subsets could still fail to generalize.
- Tightened specialization to at least 4 changed validation observations
  and at least 50% active-model coverage of those changes.
- Re-ran the full nine-variant suite. Lane-adaptive composition matched the
  global model on eight variants and improved the third scatter layout from
  73.5% to 83.8% changed-lane accuracy.
- Only 1–3 of 263 lanes specialized per variant; all other lanes retained
  the global context. Covered changed-lane predictions remained 100% accurate.
- The result supports sparse, conservative lane exceptions, not unrestricted
  per-lane context selection.
- Artifact:
  https://github.com/Kier73/Intelligent-Emulation/actions/runs/50664025748
