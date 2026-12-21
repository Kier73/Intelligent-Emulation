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


## Two-source law discovery

`discover_multi_lane_relations` extends the pairwise search to two-source
relations with three bounded families:

- (z = (x + y + c) \bmod 256);
- (z = (x - y + c) \bmod 256);
- (z = x \oplus y \oplus m).

Both source lanes and the target lane must be explicitly selected. Candidate
triples are budgeted before search, and all parameters are fitted on the
training prefix only. Validation and holdout mismatch counts are reported
separately. The memory adapter accepts these reports too, retaining each
candidate as a hypothesis unless exact-subject verification and residual
thresholds permit promotion.

This is still a small law language. Carry-conditioned relations, more than
two source lanes, bit permutations and operation-conditioned guards remain
future extensions.


## Active probes for two-source laws

`plan_multi_lane_probe` extends the same bounded disagreement search to
ordered pairs of source-byte values. Candidate relations must share the same
ordered source lanes and target lane. The caller supplies a bounded set of
input pairs; the planner selects the pair maximizing distinguished candidate
pairs, then prefers a balanced partition and lexicographically smaller input.

The source-lane order is preserved because subtraction is directional. The
plan contains only predicted outputs and candidate partitions; it is marked
`not-executed`. The observer must still perform the selected experiment and
supply a new observation before any candidate can be refuted or promoted.
