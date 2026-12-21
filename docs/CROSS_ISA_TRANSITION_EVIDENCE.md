# Cross-ISA verification of transition evidence

## Integration

The cross-ISA quorum verifier already compares the decision-witness digest
produced by four required targets:

- x86_64 with SHA-NI;
- AArch64 under QEMU;
- RISC-V 64-bit under QEMU;
- WASM32 under Wasmtime.

It now accepts optional `context_evidence_digests`. These references are
carried into the resulting `VerificationRecord`, allowing a
`TransitionEvidenceBundle` to check that the verifier record is linked to
the same initial observation, candidate model, observed outcome and event
receipts.

The verifier marks these context references as **not authenticated by the
cross-ISA parity check**. It compares the native result digests; it does not
fetch the referenced artifacts or prove that each native target consumed
them. The bundle's link validation checks internal reference consistency, not
source authenticity.

## Result semantics

- Matching required target digests produce a supported cross-ISA parity record.
- A mismatching target produces a refuted record.
- Both outcomes retain the same transition claim and context references.
- Link validation does not convert a refutation into support; consumers must
  inspect the VerificationRecord outcome before promotion.

This connects Stages 2, 7 and 8 without overstating what the cross-ISA check
establishes.
