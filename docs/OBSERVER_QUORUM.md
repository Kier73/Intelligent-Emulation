# Stage-39 multi-observer quorum and VGI witness engine

**Research source:** S.A.V.C.E. Stage 39, `multi_observer_ecpu_vgi_quorum`  
**Related systems:** E-CPU, Virtual Layer Observer, Virtual Ground Interpreter  
**Module:** `intelligent_emulation/observer_quorum.py`

This subsystem models a fail-closed join across independently identified observers. It does not create TLS sessions or authenticate certificates; it validates receipts supplied by an authenticated transport layer.

## Admission conditions

A default quorum requires at least three observers. Each observer must have:
- a unique observer ID;
- a distinct fault domain;
- a distinct observation modality;
- a unique TLS certificate fingerprint and Ed25519 public key;
- TLS 1.3;
- the same pinned source revision, subject digest and epoch;
- its own subject-bound precondition witness;
- a supporting observation VerificationRecord whose scope binds the observer, modality, source subject, revision and epoch.

The verifier is not counted as an observer. Majority voting is forbidden: all required observers and all required witnesses must be present.

## VGI morphism graph

A `VGIMorphismWitness` binds:
- source and target observer IDs;
- the common source subject;
- source revision and epoch;
- source and target observation digests.

Its canonical digest is recomputed. The directed morphism graph must reach every observer from the first observer, and duplicate, omitted, stale, tampered or endpoint-mismatched edges are rejected.

## E-CPU high-water and precondition ownership

The join is rejected if the current high-water epoch regresses or trails the join epoch.

A precondition witness is derived from its owner observer ID, subject digest, source revision, epoch and status. A different observer cannot borrow it. False, unknown, stale or malformed preconditions are refused.

## Sheaf conflict and inquiry

The engine uses the existing four-valued `Evidence` algebra. A conflict is not collapsed into a majority vote or overwritten by the latest observer.

A conflict is preserved only when distinct subject-bound supporting and refuting witnesses exist. When preserved, an inquiry policy may select the admissible probe with the lowest observation cost, then interpretation cost, while retaining the frontier-gain requirement. If every policy is inadmissible, the conflict remains preserved with `NO_COMPLETE_POLICY`.

## Cross-ISA result parity

`verify_cross_isa_quorum` compares the decision witness digest across:
- x86-64 SHA-NI;
- AArch64;
- RISC-V 64;
- WASM32;
- optionally x86-64 portable.

It verifies exact result parity of supplied native outputs. It does not claim that the binaries were compiled from trusted source or executed on authenticated hardware.

## Stage-39 falsification coverage

The tests reproduce the key rejection/admission classes:
- clean three-observer join;
- correlated certificate, public-key or fault-domain spoofing;
- missing, tampered, reversed or disconnected VGI morphisms;
- E-CPU high-water regression;
- borrowed, unknown or false preconditions;
- stale source revision and insufficient observation;
- preserved H1 conflict with cost-selected inquiry;
- no complete inquiry policy;
- four-ISA and five-target bit-exact result comparison.

## Trust boundary

The engine validates receipt structure and cryptographic digests, not live TLS handshakes, certificate chains, process isolation, host integrity, or the physical authenticity of an observer. Those properties remain with FileVisor/observer daemons and their deployment attestation.
