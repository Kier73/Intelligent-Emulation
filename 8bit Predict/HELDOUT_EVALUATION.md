# Held-out byte-lane prediction evaluation

This experiment addresses a gap in the older byte-daemon path: a recurrence
candidate must be fitted and admitted using the training prefix only, then
scored on later emulator states. The holdout is never used to select a law.

Run from this directory:

```bash
python run_heldout_evaluation.py --program all --train 100 --max-offset 32 --output heldout_report.json
python -m unittest test_heldout_evaluation.py
```

The report compares:
- last-observed-byte persistence (baseline),
- a hybrid that uses admitted byte recurrences and otherwise persists the last
  value,
- recurrence accuracy on admitted lanes,
- accuracy split by exact finite-window lane innovation labels.

The innovation split is exploratory: rank independence over the observed
training window is not semantic independence, predictive confidence, or a
causal explanation. Admission fit is an in-sample filter, not a probability.
Only the held-out scores measure prediction on unseen states. The experiment
uses deterministic 6502 programs and must not be presented as evidence of
generalization to arbitrary programs or hardware.

The older S³/rotor reports are retained as historical experiments, but their
geometric error and byte-level prediction metrics are not interchangeable.

## Historical result reconciliation

The repository's narrative `experiment_results.md` and the committed
`data/*/experiment_report.json` files describe different prediction paths and
metrics. For example, the checked-in linear report records failed geometric
prediction checks and nonzero byte differences; those values must not be
silently combined with the narrative's byte-daemon accuracy claims. The older
narrative does not currently provide a directly reproducible, machine-readable
holdout report for the byte-daemon figures. This evaluator establishes a
separate, reproducible baseline for that question.


## Phase-conditioned extension

The benchmark now also evaluates a one-step model keyed by the source program
counter (PC) observed before the instruction executes. For each PC and byte
lane, recurrence fitting uses only prior transitions from that PC. The target
snapshot's PC is not used to select the model, and held-out target bytes are
never fed back into fitting. This tests whether separating instruction phases
turns a globally nonstationary byte stream into locally more predictable
sequences. Results are reported against a phase-local last-observed-value
baseline; this is a conditional one-step task, not open-loop multi-step
prediction.
