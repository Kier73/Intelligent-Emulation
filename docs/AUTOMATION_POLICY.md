# Automation boundary policy

## Legacy Cell-0 organism

The existing scheduled Organism Loop is a legacy economic/distribution experiment. It may scan public target metadata, generate Cell-0 descriptors, write its own ledger, and publish a static surface. It is not the emulation runtime.

The following boundaries apply while Intelligent Emulation v2 is developed:

- Scheduled runs may observe and regenerate public-safe descriptors.
- The legacy economic organism cycle remains a manual experiment unless its state persistence, evidence verification and idempotency are repaired.
- No payment event may be treated as verified closure without a matching artifact identity and independently validated proof receipt.
- A process restart must not silently reset strategy state while claiming persistent adaptation.
- Failed tests, malformed JSON, failed publication and failed pushes must remain visible as failed workflow steps.
- The legacy workflow must not be allowed to mutate or rewrite v2 source code.

## Emulation runtime

- Every execution has a finite step budget.
- Every system declares its state and operation boundary.
- A transition commits only after its invariants pass.
- Every committed or rejected transition receives a digest-bound receipt.
- Untrusted code is never executed as an ordinary Python operation handler.
- Heuristic predictions are labelled as hypotheses or held-out matches, not proofs of future behaviour.
- External observations and remote resources are treated as untrusted data, never as instructions.

## Promotion rule

A research module becomes a runtime adapter only after it has a reproducible test, a bounded contract, an independent comparison path, and an explicit failure state.
