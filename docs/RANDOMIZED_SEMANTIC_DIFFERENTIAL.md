# Randomized semantic differential validation

## Purpose

The bounded semantic transition predictor now has deterministic examples for
individual instruction families. This addition broadens coverage across
source registers, status flags, operands, zero-page contents, full-memory
contents, effective addresses and branch conditions.

The test uses a fixed PRNG seed and compares every predicted register update,
status result, next program counter and memory write against one execution by
the repository's local MOS 6502 emulator.

## Scope and reproducibility

- Seed: `0x6502_2026`.
- Trials: 20 randomized source states per opcode in the explicit supported set.
- Memory: a randomized 64 KiB image per trial, with the static instruction
  image loaded afterward at `$0600`.
- Decimal mode is cleared because the bounded predictor currently specifies
  binary ADC/SBC semantics.
- Indirect JMP (`JMP ($addr)`) cases constrain the pointer operand to zero
  page because that is the predictor's current supported subset; the target
  address remains randomized through the memory image.
- Unsupported instructions and unsupported addressing subdomains are
  intentionally outside this corpus.

## Evidence boundary

This is randomized differential testing between two separately implemented
paths in the same repository: the semantic predictor and the local emulator.
It is stronger than a handful of hand-selected examples, but it is **not** an
independent 6502 conformance proof. Shared misunderstandings of the ISA may
survive this comparison. The next external-validation stage should compare the
same generated cases against a separately maintained 6502 core or validated
hardware trace corpus, with variant-specific behavior (including NMOS indirect
JMP page-boundary wrapping and decimal arithmetic) declared explicitly.

A failure is a reproducible counterexample because the seed, opcode and trial
order are fixed. Preserve the failing opcode/state/program as a minimized
regression fixture before changing the predictor.

## Interpretation

Passing this corpus supports correctness only for the listed opcode subset,
the sampled state space, and the local emulator's declared semantics. It does
not justify promoting the predictor to a complete 6502 model or extrapolating
to untested silicon variants.
