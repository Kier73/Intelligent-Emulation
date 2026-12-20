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
