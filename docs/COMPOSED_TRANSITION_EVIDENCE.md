# Composed transition evidence

## Purpose

Stage 5 composes individual transition records into a larger evidence-bearing
sequence. `compose_transition_bundles` requires every step to have an observed
outcome and requires the previous step's observed observation digest to equal
the next step's initial observation digest.

It also requires a stable target identity and target revision across the
sequence. The resulting `ComposedTransitionBundle` preserves operation order,
claim digests, bundle digests and event receipt digests.

## Evidence validation

The composition can validate each step against its actual
ObservationEnvelope, ModelEnvelope and optional VerificationRecord. The
optional `require_supported=True` mode requires every step to carry a
subject-bound VerificationRecord with outcome `SUPPORTED`.

A linked chain is not automatically a verified chain. With the default
`require_supported=False`, refuted or unverified steps can still be retained
for analysis, but cannot be promoted as supported composition. The composed
bundle does not execute operations or prove semantic equivalence between
different realizers.

## Why this matters

The same contract can compose processor instructions, microVM operations,
remote-file observations or other Virtual Layer transformations without
assuming they share an implementation. Only the observation continuity and
declared target identity must match; each step retains its own model, scope,
assumptions and verifier.
