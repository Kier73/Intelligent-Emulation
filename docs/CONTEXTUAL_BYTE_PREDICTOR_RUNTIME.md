# Runtime contextual byte predictor

## Integration

`ContextualByteDaemonPredictor` in `8bit Predict/contextual_byte_predictor.py`
turns the benchmarked mechanism into a callable one-step predictor.

1. `fit(snapshots, contexts, train_count, validation_count)` selects a global
   context and sparse per-lane exceptions using the chronological validation
   window only.
2. The selected context for each lane is refitted on the complete training
   prefix. Each (lane, context-key) receives its own recurrence model if the
   training series is long enough and passes the in-sample admission gate.
3. `predict_next(source_context)` predicts one target snapshot using context
   known before the transition. Missing models use context-local persistence,
   then the final training snapshot as fallback.
4. Once the actual target is observed, the caller invokes
   `observe_transition(source_context, actual_target)` to advance context
   occurrence counters and fallback values.

Repeated calls to `predict_next` do not silently advance state. This keeps
prediction separate from observation and prevents imagined predictions from
being treated as evidence.

The existing `ByteDaemonPredictor` exposes `fit_contextual`,
`predict_contextual_next`, and `observe_contextual_transition` wrappers.
Its original global byte-position predictor remains available unchanged.

## Scope

This is one-step teacher-forced prediction with source context supplied by an
upstream interpreter. It does not yet infer instruction semantics from raw
bytes at runtime, perform open-loop rollout, or dynamically retrain recurrence
laws after every observation.


## Selective prediction and abstention

The runtime also exposes `predict_selective_next`. Unlike the full-width
`predict_next` path, it returns a partial vector with a per-lane acceptance
mask. A lane is emitted only when:

- an admitted model exists for the selected source-context key;
- the selected feature has at least four changed observations in the
  chronological validation window (configurable);
- the active model covers at least half of those changed observations
  (configurable); and
- the validation hybrid improves on context-local persistence.

Other lanes are returned as `None` with an explicit abstention reason. The
method does not replace abstention with a persistence guess and does not
advance model state. Validation accuracy and coverage are finite-sample
support diagnostics, not calibrated probabilities or guarantees about a
future distribution.

The original full-width predictor remains available for applications that
explicitly want persistence fallback. Consumers can now choose between a
complete heuristic output and a conservative partial prediction.
