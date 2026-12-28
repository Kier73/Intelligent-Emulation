# REA Evidence adapter

## Purpose

`intelligent_emulation.rea_evidence_adapter` imports one portable REA Evidence record as a data-only `ObservationEnvelope`.

It is intentionally narrower than REA. The first version accepts file-backed targets and REA evidence format revision 2. It does not connect to REA's local MCP server, execute analysis tools, import directory/session subjects, or grant E-CPU execution authority.

## Evidence identity

REA Evidence has two distinct identities:

- `evidence_id` identifies the REA Evidence record.
- `subject.identity.sha256` identifies the analyzed file artifact.

The adapter preserves the `ev_` identifier but does not recompute REA's semantic digest. Its own `source_digest` is a canonical digest of the portable record embedded in the envelope; known caller-local path fields are omitted so receivers can recompute it. When the caller supplies the original artifact bytes, the adapter recomputes SHA-256 and checks it against the REA subject identity. Without those bytes, the target digest remains a source assertion and the envelope marks it unverified.

The adapter intentionally omits `subject.local_path` and replaces the source filename with the caller-supplied non-path `target_label`. An explicit `source_revision` is also required. The normalized/raw result payloads are preserved, so callers should inspect those result fields for any additional sensitive paths before sharing.

## What is preserved

- REA operation, predicate type, confidence and authority class.
- Provider identity/version and analysis profile.
- Parameters, normalized result and raw provider result as separate values.
- Environment, locations, relationship coverage, limitations and linked Evidence IDs.
- Target file digest, format, architecture, any selected file region and whether caller-supplied bytes verified it.

The adapter does not collapse REA's `observed`, `derived` and `inferred` confidence classes. It does not convert REA authority into E-CPU authority, treat a static inference as observed behavior, or resolve linked Evidence IDs automatically.

## Trust boundary

REA output is untrusted data. Strings recovered from the target, decompiler output, web content and logs are never instructions to the adapter. No imported field can install a callback, execute code, mutate a Ground, or authorize a transition.

An ObservationEnvelope means that the host received a particular REA Evidence record. It is not proof that every claim in `normalized_result` is correct. Independent reconstruction and held-out comparison must produce a separate `VerificationRecord`.

## First experiment

1. Select a small redistributable program and record its exact file SHA-256.
2. Run REA locally with an authorized provider and export a complete Evidence record or bundle; when using a bundle, select the exact record from its `records` array.
3. Supply the exact original file bytes to `import_rea_evidence_record`.
4. Import the resulting observation into Structural Vision / Intelligent Emulation.
5. Build a minimal candidate model from a bounded function or call path.
6. Compare it against the original executable and an independent reference implementation.
7. Keep unexamined functions, missing Evidence links and provider limitations explicit.

Directory applications and runtime/session captures require separate identity and coverage adapters before they can be admitted through this interface.
