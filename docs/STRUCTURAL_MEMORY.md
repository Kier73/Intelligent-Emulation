# Stage-40-inspired structural memory

**Research source:** S.A.V.C.E. Stage 40, `structural_memory_residual_cow`  
**Module:** `intelligent_emulation/structural_memory.py`

This subsystem adds a witness-gated structural memory layer. It stores content digests, residual metrics, evidence states and witness identities—not raw pixels.

## Promotion policy

A structural observation begins as a hypothesis. It becomes authoritative only when:
1. raw pixel bytes are absent;
2. residual is at or below the configured integer-ppm threshold;
3. at least one subject-bound `VerificationRecord` supports the exact subject;
4. no refuting or conflicting witness exists.

The decision order is fail-closed:
- raw pixel bytes: reject and retain zero source bytes;
- support plus refutation: preserve conflict;
- refutation only: preserve a refuted state;
- residual above threshold: remain hypothesis;
- low residual without a witness: remain hypothesis;
- low residual with support-only evidence: promote to authoritative.

The evidence coordinates use Intelligent Emulation's existing four-valued `Evidence` type. Contradictory witnesses are joined; neither side is overwritten.

## Copy-on-write revisions

Every accepted structural update creates a new immutable `StructuralMemoryRevision`:
- the previous revision remains unchanged;
- the new revision points to its parent digest;
- only the changed subject is listed in the revision delta;
- the revision digest binds the complete resulting fact map.

Raw-pixel rejection events do not mutate the memory revision.

## Fixed 256-byte audit WAL

`StructuralMemoryStore` writes fixed 256-byte records with:
- contiguous sequence number;
- event and status codes;
- residual and threshold in integer ppm;
- attempted raw-pixel byte count (never the pixel bytes themselves);
- subject digest;
- first support/refutation witness digests;
- previous-record digest;
- metadata digest;
- SHA-256 record digest.

The verifier checks exact record size, sequence, event/status pairing, zero padding, previous-hash linkage, and record hashes.

This is a new Intelligent Emulation WAL256 format inspired by the Stage-40 256-byte WAL receipts; it is not claimed to be byte-compatible with S.A.V.C.E.'s WAL64 implementation.

## Recovery boundary

The WAL is an audit chain, not a complete memory snapshot. Restoring facts requires a separately retained and verified structural-memory revision snapshot. A valid WAL proves the integrity of its recorded event sequence; it does not by itself reconstruct the full memory state or authorize promotion.

## Stage-40 regression scenarios

The tests cover:
- high residual blocked at 1,470,000 ppm against a 400,000 ppm threshold;
- low residual (50,000 ppm) without a witness remaining hypothesis;
- low residual with a subject-bound supporting witness promoting;
- contradictory support/refutation witnesses preserved as conflict;
- raw pixel byte attempts rejected with zero bytes retained;
- copy-on-write parent revision preservation;
- 256-byte WAL integrity, tamper detection and append protection.
