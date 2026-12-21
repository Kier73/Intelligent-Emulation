# Selective contextual prediction: held-out risk and coverage

`evaluate_selective_risk_coverage` audits fixed selective policies on the
post-fit held-out suffix. The fit prefix includes the validation window used
for context-feature selection; evaluation starts at the first transition after
that prefix.

For each policy the evaluator clones the unadvanced fitted predictor, compares
selective predictions with actual held-out lane values, advances only from
observed targets, and reports:

- **Coverage:** accepted lane predictions divided by all held-out lane
  predictions.
- **Selective risk:** errors divided by accepted predictions.
- **Selective accuracy:** correct accepted predictions divided by accepted
  predictions.
- **Full-width accuracy:** the original predictor's complete output,
  including persistence fallback.
- **Persistence accuracy:** the context-local persistence baseline.
- Per-lane accepted, abstained, correct and incorrect counts.

Policies must be fixed before this held-out audit. The evaluator does not
choose thresholds or calibrate probabilities from the held-out suffix. The
reported risk is an empirical finite-sample error fraction, not a guarantee
about future data or distribution shift.

The input predictor must be freshly fitted and not already advanced by
observed or predicted rollout transitions. Each policy receives an independent
copy so comparisons cannot contaminate one another.
