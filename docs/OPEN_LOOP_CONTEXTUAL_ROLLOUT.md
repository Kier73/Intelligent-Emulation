# Open-loop contextual rollout

## Why this stage exists

The earlier benchmarks were teacher-forced: each prediction received the
actual source context from the emulator. That measures conditional
one-step prediction, but it does not show whether errors compound when the
predictor must use its own predicted state to decide what context comes next.

## Mechanism

- `execution_context.py` extracts the same pre-instruction feature schema
  from either a live CPU or a serialized 263-byte snapshot.
- Snapshot reconstruction restores A/X/Y/SP/PC/P and zero-page memory; the
  supplied static program image restores code memory outside zero page.
- `ContextualByteDaemonPredictor.rollout` predicts a state, explicitly
  advances its internal occurrence/fallback state with that predicted value,
  reconstructs the next context from the predicted snapshot, and repeats.
- Predicted advancement is tracked separately from `observe_transition`.
  Synthetic rollout states are not counted as observed evidence.
- The held-out benchmark reports changed-lane accuracy, persistence baseline,
  active-model coverage, and source PC/opcode/operation-family match rates at
  every rollout step.

## Limits

The current snapshot schema captures registers and zero-page RAM, not the stack
page or arbitrary writable RAM. Reconstruction assumes static program bytes
outside zero page. It does not support self-modifying code or memory-mapped
devices; the current benchmark programs avoid these omitted state regions. Rollout is
still a learned state predictor, not a complete substitute for executing the
instruction semantics. Results must be compared with the teacher-forced
one-step baseline and interpreted as horizon-dependent error accumulation.


## Horizon expansion

The first nine-variant rollout confirmed that source PC, opcode, and operation
family stayed aligned for 32 predicted transitions. The CI benchmark is now
extended to 128 transitions per variant to locate the onset of context drift
and compare longer-horizon changed-lane accuracy against the teacher-forced
baseline.
