# General Bit Predict

General Bit Predict models a state lane as a finite modular sequence and
attempts to identify a linear recurrence

\[
x_n = c_1 x_{n-1} + c_2 x_{n-2} + \cdots + c_k x_{n-k} \pmod M.
\]

For a verified recurrence, `GeneralBitDaemon` evaluates a target cycle using
modular matrix exponentiation in **O(log N)** matrix multiplications, with
matrix dimension determined by recurrence order. This is not O(1) time in the
target cycle.

## Evidence-aware compression

`TraceCompressor.compress` now:

1. validates fixed-width modular snapshots;
2. fits each lane on a training prefix;
3. checks the fitted recurrence on a disjoint validation suffix;
4. retains a lane key only when both training and validation agree exactly;
5. marks unsupported lanes as abstentions and returns their last observed
   value only as an explicitly labelled fallback.

Use `CompressedExecutionTrace.reconstruct_with_status` when interpreting
results. It distinguishes values within the observed validation window from
extrapolations beyond that window. Future extrapolation is not independently
verified merely because the recurrence passed a finite holdout.

## Composite moduli

The recurrence coefficient solver works over modular rings, not only fields.
However, its current Gaussian elimination is deliberately conservative: it
uses invertible (unit) pivots only. If a non-unit pivot is required, it returns
`None` rather than dividing rows by a non-unit and silently changing the
system. This is sound but incomplete. A complete solver using Smith normal
form or prime-power decomposition with CRT remains future work.

## Holonomy

`HolonomyEngine` remains available for exploratory spectral/trajectory
analysis. Its sinusoidal correction is heuristic, not a verified recurrence
law. Default `GeneralBitDaemon.predict_state` does not apply it. A caller
must explicitly request `apply_heuristic_holonomy=True` to experiment with
that correction.

## Benchmarks

The scale and multi-width scripts use generated recurrence fixtures. They are
useful for checking arithmetic and asymptotic runtime, but they are not
evidence of generalization to arbitrary real execution traces. Run them from
this directory with the repository's research dependencies installed.

## Tests

The main CI workflow runs:

```bash
python -m unittest discover -s "General Bit Predict" -p "test_general_bit_predict.py" -v
```

The tests cover unit-pivot solving, conservative abstention on non-unit
systems, recurrence orders, long-horizon prediction, held-out lane validation,
fallback semantics and explicit holonomy opt-in.


## Shared orbit-fit contract

`fit_verified_orbit_key` is the common fitting boundary used by the trace
compressor, geometric ISA/GPU lane extraction and Holographic Heap spatial or
temporal region extraction. It fits on a prefix and returns a key only when
training and disjoint validation both match exactly. Callers receive explicit
statuses when there are too few observations, no exact training recurrence,
or a validation mismatch.

Holographic Heap no longer fills missing temporal addresses with synthetic
zero observations. Spatial and temporal predictions expose whether a value is
within the observed validated region/window or is an extrapolation beyond it.


## Geometric ISA and GPU adapters

Geometric ISA blocks and Geometric GPU register lanes use the same
`fit_verified_orbit_key` boundary. ISA blocks retain last-observed fallback
values for unsupported registers and report when a query leaves the observed
block. GPU training requires thread IDs to form a regular positive-step
lattice; prediction maps a thread ID to its sequence index explicitly, rather
than assuming arbitrary IDs are zero-based contiguous positions. GPU results
distinguish observed training threads, extrapolated threads and abstained
lanes. Batch cost still scales with requested threads and modeled lanes.
