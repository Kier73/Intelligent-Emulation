# BSD-inspired structural evidence in bit prediction

The byte-daemon predictor now exposes `structural_lane_evidence()`. It treats
each byte position as a temporal vector over the supplied snapshot window and
uses the shared In-Formation-Space structural engine to report:

- exact rational rank of the observed lane family;
- which byte positions add a new independent direction;
- right-kernel witnesses for each admitted innovation;
- a sample-Gram participation ratio as a descriptive redundancy measure.

This is intentionally separate from `BytePositionDaemon.match_rate`. That
rate is computed against the predictor's ingested observations and is not
held-out predictive accuracy. The existing `predict_and_compare` result is
the separate future-sample comparison.

## Claim boundaries

- Exact lane rank is exact only for the finite snapshot matrix supplied.
- Linear independence over the observed window does not imply statistical,
  causal or semantic independence.
- Participation ratio is not exact rank and is not a confidence interval.
- A fitted recurrence does not establish that future states obey it.
- Zero-order fallback bytes are not counted as modeled predictions.

## Run

Install the pinned shared engine from `requirements-structural-evidence.txt`,
then:

```sh
cd "8bit Predict"
python -m unittest -v test_structural_lane_evidence.py
```

The broader general-bit adapter is in `General Bit Predict` and is tested by
the same workflow.


## Held-out prediction follow-through

The 8-bit adapter now has a separate prefix-only evaluator in
`8bit Predict/run_heldout_evaluation.py`. It fits recurrence candidates and
selects admitted lanes using training snapshots only, then scores future
snapshots against a last-value baseline. Structural lane innovation labels are
computed by an incremental exact rational basis and cross-checked against the
shared exact-rank implementation. The benchmark reports innovation and
redundancy strata separately; neither is promoted to a confidence score.

See `8bit Predict/HELDOUT_EVALUATION.md` for the run command, metric boundaries,
and reconciliation with historical S³/rotor reports.
