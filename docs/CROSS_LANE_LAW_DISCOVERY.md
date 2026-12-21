# Cross-lane byte-law discovery

## Purpose

The first byte-language model discovers laws independently for each byte
position. That is useful for sparse recurrence discovery, but it cannot express
a relationship where one byte lane is determined by another lane.

This experiment adds a deliberately bounded next step: pairwise relations
between source and target byte lanes.

## Candidate families

For source byte (x_t) and target byte (y_t), the current search tests:

- affine modular relation: (y_t = (a x_t + b) \bmod 256);
- XOR relation: (y_t = x_t \oplus m).

The affine coefficient search is exhaustive over the 256 possible byte
multipliers. Its offset is determined by the first training sample, and every
training sample must match exactly. XOR uses the corresponding first-sample
mask and also requires exact training agreement.

The implementation intentionally does not yet search multi-source equations,
carry-conditioned rules, bit permutations, or arbitrary Boolean functions.

## Leakage-resistant protocol

The chronological trace is split into:

1. training prefix — candidate generation and coefficient selection only;
2. validation suffix — independent candidate assessment;
3. holdout suffix — final evaluation only.

Neither validation nor holdout values select coefficients or candidate
families. A candidate can fit training and validation but fail on holdout; that
failure is retained as evidence against generalization.

## Resource boundaries

- Snapshots must have fixed, non-zero byte width.
- At least two training samples, one validation sample and one holdout sample
  are required.
- Automatic all-lane search is limited to widths of 64 bytes.
- Wider traces require explicit source and target lane lists.
- Candidate pair count is checked against a caller-supplied budget before
  search begins.

These limits prevent accidental quadratic searches across full memory images.
For a 65,560-byte 6502 observation, callers should select relevant register,
status, program-counter or memory-region lanes rather than searching every pair.

## Interpretation

A relation exact on the training prefix is only a candidate. Validation and
holdout exactness are reported separately. Even an exact holdout result is
evidence over the supplied finite trace, not proof of an invariant for all
future executions.

The next research steps are multi-source modular relations, carry/borrow
dependencies, operation-conditioned relations, symbolic guard discovery,
counterexample minimization, and integration with the transition evidence
bundle.
