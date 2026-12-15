# Active Ground discrimination

**Status:** bounded executable research capability.

## Purpose

Intelligent Emulation can now compare supplied realizers, verify trace lineage, compute observer quotients, and plan passive observer acquisition. This module adds active experiment selection: choose a short action sequence that distinguishes a finite family of candidate transition models.

The capability has three separate objects:

1. A Ground hypothesis is a complete deterministic finite candidate with predicted outputs. It is not evidence about the target.
2. A probe plan is content-addressed and binds its predicted output partitions to the exact candidate family.
3. A probe observation is supplied by an independently authorized mechanism and used to eliminate inconsistent candidates.

The module does not execute actions, install callbacks, access a host, or authorize effects.

## Selection rule

For each bounded action word, candidate models are grouped by predicted output sequence. Ranking maximizes the number of distinct classes, then minimizes the largest surviving class and the sum of squared class sizes, then declared cost, word length, and lexical order. This is an exact integer ranking; it does not assume a uniform probabilistic prior or introduce floating-point entropy.

## Evidence contract

- Predicted transitions remain inside GroundHypothesis and are never inserted into FiniteSystemGround as supported edges.
- One surviving candidate is not a proof of equivalence.
- If no candidate survives, the contradiction is retained rather than silently regenerating the family.
- Plans bind the exact candidate digest set; stale and tampered plans are rejected.
- Session observations are append-only and digest-bound. Digests protect content integrity but do not authenticate the named probe source.
- An observation constrains only the tested word and finite candidate family.

## Cross-repository lineage

VL-64 supplies the upstream pattern: bounded action-trace synthesis followed by active discrimination of candidate finite machines. This implementation ports the discrimination layer without importing VL-64's runtime or treating conjectured completions as evidence.

In-Formation-Space and Navigable-Compute motivate task-shaped measurement acquisition. Their passive observer selection complements intervention-based discrimination. E-CPU motivates separating proposed work, actual observation, authority labels, and durable receipts. Structural Vision and VL-Math motivate explicit observer-relative equivalence and epistemic boundaries.

## Limits and next integration

The first version supports complete deterministic finite candidates with a shared ordered action alphabet, bounded JSON outputs, and short finite action words. It does not yet model nondeterministic candidates, timed actions, stochastic outputs, partial resets, or probes without a common initial-state contract.

The next experiment is to form candidate families from the microVM's structured, bytecode, and 6502 semantic projections, then select distinguishing probes over multiple initial conditions. A future trace synthesizer may feed candidates into this interface, provided conjectured edges remain explicitly hypothetical.
