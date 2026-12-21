# Active cross-lane experiments and structural memory

## Stage 9: choose a discriminating probe

`plan_cross_lane_probe` accepts competing pairwise byte-lane relations and
searches a bounded set of source-byte values. It selects the input that
maximizes the number of candidate pairs predicting different target bytes,
then prefers the most balanced partition and the smallest input value.

The plan contains candidate digests, predicted outputs, partitions, and a
deterministic plan digest. Its status explicitly says that the probe has not
been executed. An external observer must perform the experiment and supply the
actual target observation; planning alone does not eliminate hypotheses.

## Stage 10: retain discoveries without premature promotion

`record_cross_lane_discoveries` sends each relation into
`StructuralMemoryStore` using its exact relation digest as the subject.
Residual is computed from validation and holdout mismatches, never from the
training fit. By default, promotion requires zero suffix residual and an
independent `VerificationRecord` whose subject digest exactly matches the
relation.

- No witness: retain as a hypothesis.
- Low residual plus subject-bound support: promote to authoritative memory.
- Refuting witness: retain as refuted.
- Contradictory support and refutation: preserve conflict.
- Nonzero residual above threshold: block promotion even if a witness is
  supplied.

The existing structural memory WAL preserves append-only evidence history.
Raw pixel bytes remain outside the memory boundary; only relation digests,
residuals, status and witness metadata are retained.

## Limits

Pairwise affine/XOR candidates are not a complete law language. The probe
planner is bounded by candidate count and a caller-supplied byte domain. A
successful probe distinguishes the supplied candidates only; it does not
prove that the true law belongs to that candidate set.
