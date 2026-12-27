# 25-peer byte n-gram model bridge

## Purpose

Intelligent Emulation now has an independent adapter for the canonical CPU byte n-gram release produced by In-Formation-Space from the 25-repository exchange corpus.

The adapter does not replace the repository's exact byte-lane recurrence discovery. It provides a separate statistical prior that can be measured alongside deterministic recurrence hypotheses.

## Pinned source

- Release: [25-peer CPU byte model](https://github.com/Kier73/In-Formation-Space/releases/tag/byte-lm-03fe1e78-06303dbe2fe6f3eb-69e0cf2dda4b5c89)
- Trainer: \`Kier73/temp\`
- Trainer commit: \`03fe1e78ee8fae56014969e7d053e3d510d4e6b5\`
- Source exchange run: \`52037675736\`
- Release tag: \`byte-lm-03fe1e78-06303dbe2fe6f3eb-69e0cf2dda4b5c89\`

The release contains separate README and directed-exchange byte n-gram models plus a content-addressed registry manifest.

## Independent adapter contract

\`intelligent_emulation.byte_ngram_adapter.ByteNGramPrior\` validates:

- The \`tempsynth.byte-ngram.v1\` schema, 258-token vocabulary and BOS/EOS identifiers.
- Integer-count-only training state and rational additive smoothing.
- Canonical context/symbol ordering, unique rows, positive counts and bounded contexts.
- Model fingerprints and deterministic probability, next-token and bits-per-token behavior.

The CI verifier additionally checks release asset SHA-256 values, promoted fingerprints, selected orders, accepted status, trainer commit, source exchange run and source artifact digest. It compares the independent adapter against TEMP's pinned \`ByteNGramModel\` implementation over deterministic histories, symbols and held-out files.

## Held-out evaluation

The cold-start workflow scores:

- The complete Intelligent-Emulation README.
- \`intelligent_emulation/byte_language.py\`.
- \`tests/test_emulation_v2.py\`.

These files are evaluated without training or adapting the released model. The receipt records bits per token and perplexity per file. No improvement threshold is imposed on arbitrary source code: the release was trained on repository text and exchange messages, not general binary execution traces.

## Claim boundary

The adapter is a **statistical byte prior**. It does not establish a recurrence law, semantic understanding, causal explanation, invariant, or verified observation. The existing byte-language model remains responsible for exact lane-level recurrence claims and their held-out checks.

A future hybrid may use exact recurrence predictions when their invariants and challenge tests pass, and use the n-gram distribution only as a probabilistic fallback or ranking signal. Those two evidence classes must remain separately typed and separately scored.
