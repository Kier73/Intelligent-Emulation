# 28-peer byte n-gram model bridge

## Purpose

Intelligent Emulation consumes a content-addressed CPU byte n-gram model pair produced by In-Formation-Space from the complete 28-peer repository exchange. The README and directed-exchange corpora remain separate so their statistical roles can be evaluated independently.

The adapter does not replace exact byte-lane recurrence discovery. It provides a statistical prior that can be measured alongside deterministic recurrence hypotheses.

## Pinned source

- Release: [28-peer CPU byte model](https://github.com/Kier73/In-Formation-Space/releases/tag/byte-lm-e5edbb3b-40d7184aae8a7537-72da0f13973718e8)
- Current trainer: `Kier73/temp@e5edbb3b9771eb393a3d9e97d0cb1ba943094644`
- Current exchange model: order 3; validation gain 56.37%; challenge guard ratio 0.5631.
- The README model remains order 2; validation gain 35.19%; challenge guard ratio 0.7663.
- Trainer repository: `Kier73/temp`
- Trainer commit: `e5edbb3b9771eb393a3d9e97d0cb1ba943094644`
- Source exchange run: `52371697566`
- Source exchange commit: `819271522a8ec2a7f24016f332b664c9977945f2`
- Canonical release input artifact digest: `8ed6dd0118bcb6c9091d1130bf2455105e5724c166e3973e906c198f74155a93`
- Exchange size: 28 peers and 756 directed exchanges.

| Corpus | Selected order | Validation gain over unigram | Challenge guard |
|---|---:|---:|---|
| README | 2 | 35.19% | Passed |
| Directed exchange | 3 | 56.37% | Passed |

Both candidates were accepted under their training-domain promotion policy. The training state uses integer counts; floating-point arithmetic is used for evaluation only.

## Independent adapter contract

`intelligent_emulation.byte_ngram_adapter.ByteNGramPrior` validates:

- The `tempsynth.byte-ngram.v1` schema, 258-token vocabulary and BOS/EOS identifiers.
- Integer-count-only training state and rational additive smoothing.
- Canonical context/symbol ordering, unique rows, positive counts and bounded contexts.
- Model fingerprints and deterministic probability, next-token and bits-per-token behavior.

The CI verifier checks release asset SHA-256 values, promoted fingerprints, selected orders, accepted status, trainer commit, source exchange run and source artifact digest. It compares the independent adapter against TEMP's pinned `ByteNGramModel` implementation over deterministic histories, symbols and held-out files.

## Current release cross-repository held-out evaluation

The updated bridge audit for release `72da0f13973718e8` passed all provenance, asset-digest, independent implementation parity, and held-out scoring integrity checks. The three held-out files were not used for training or adaptation.

| Model | Weighted held-out bits/token | Uniform baseline | Relative result |
|---|---:|---:|---|
| README | 5.9932 | 8.0112 | Better overall |
| Exchange | 9.4128 | 8.0112 | Worse overall |

The README model beat uniform on the README and test file, but not the implementation file. The new order-3 exchange model beat uniform only on the README; it underperformed uniform on both the byte-language implementation and the emulation tests.

This is an important separation of claims: the exchange candidate passed its repository-disjoint training/validation/challenge promotion policy (56.37% validation gain; 0.5631 challenge guard ratio), but that did **not** translate into source-code generalization. Keep it as a communication-domain statistical prior, not a source-code predictor or semantic model. The result is diagnostic, not a correctness score.

Audit artifact: `28-peer-byte-ngram-bridge-52374753995-1`.

## Historical cross-repository held-out evaluation (previous exchange-model fingerprint `9bf6f87a9b36f3cb`)

The independent I.E. evaluation scores three files not used to train or adapt either model:

- `README.md`
- `intelligent_emulation/byte_language.py`
- `tests/test_emulation_v2.py`

The verifier reports weighted bits per token against a uniform 258-symbol baseline (`log2(258) ≈ 8.0112`). The previous release evaluation produced the following results. These figures are historical and must not be attributed to the new exchange fingerprint `72da0f13973718e8`. The updated bridge workflow is rerunning the same held-out evaluation against the new release.

| Model | Weighted held-out bits/token | Uniform baseline | Relative result |
|---|---:|---:|---|
| README | 5.9932 | 8.0112 | Better overall |
| Exchange | 9.4308 | 8.0112 | Worse overall |

The README model scored better than uniform on the README and test file, but worse on the implementation file. The exchange model scored better only on the README and worse on the implementation and test files.

This is a useful domain-shift result: passing the training-domain challenge guard and exact implementation-parity checks does not establish generalization to source code. The cross-repository evaluation is diagnostic only; it is not a semantic correctness score or a training-time promotion criterion.

## Claim boundary

The adapter is a **statistical byte prior**. It does not establish a recurrence law, semantic understanding, causal explanation, invariant, or verified observation. The existing byte-language model remains responsible for exact lane-level recurrence claims and their held-out checks.

A future hybrid may use exact recurrence predictions when their invariants and challenge tests pass, and use the n-gram distribution only as a probabilistic fallback or ranking signal. Those two evidence classes must remain separately typed and separately scored.
