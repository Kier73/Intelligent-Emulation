# Emulation trace format

**Schema:** `intelligent_emulation.trace.v1`

The trace format couples each committed or rejected execution receipt to a fixed-width byte observation. It is designed for reproducible experiments, byte-language analysis and differential execution—not as a signature or identity system.

## Header

Every JSONL file begins with one header object:

- `schema`: trace schema identifier.
- `system_id`, `system_version`: emulated target identity.
- `contract_digest`: immutable system contract commitment.
- `stop_reason`: why execution stopped.
- `frame_count`: number of receipt/observation pairs.
- `observation_width`: reconstructed byte width of each frame.
- `observation_encoding`: either `base64` or `page-delta-v1`.
- `trace_digest`: digest of the ordered receipt-digest/observation-digest pairs.
- `page_size`: present only for page-delta encoding.

## Frame records

Each following JSONL line contains:

- The complete execution receipt, including operation ID, input digest, before/candidate/after state commitments, revision transition, invariant outcomes, predecessor receipt digest and receipt digest.
- `observation_digest`: SHA-256 of the reconstructed observation bytes.
- The observation payload, encoded either as a full base64 snapshot or as page deltas.

## Full encoding

The `base64` encoding stores one complete observation in every frame. This is the default for small observations, such as the 117-byte microVM projection.

## Page-delta encoding

For large observations, the exporter may select `page-delta-v1`:

1. Frame zero stores a complete base64 snapshot.
2. Each later frame stores only changed fixed-size pages relative to the preceding reconstructed snapshot.
3. The default page size is 256 bytes. The final page may be shorter.
4. The exporter chooses this encoding only when changed-page bytes are less than half the corresponding full-snapshot bytes.
5. The loader reconstructs each snapshot in order, then verifies its observation digest.

The 6502 adapter's 65,560-byte frame is a strong candidate: register/counter changes and ordinary RAM writes often touch only one or a few pages, while the full memory image remains available after reconstruction.

## Verification

The loader rejects:

- Invalid JSONL structure, schema, frame count or observation width.
- Missing, duplicated or out-of-range page deltas.
- Invalid base64 or incorrect page lengths.
- Receipt digest mismatches or broken predecessor chains.
- Invalid revision transitions or rejected transitions that alter committed state.
- Observation digest mismatches or a trace-root mismatch.

The loader returns a deeply immutable TraceBundle: the header, frame records, nested receipts and page-delta entries cannot be changed after verification. Reconstructed snapshots are immutable bytes. The trace comparison utility operates on those snapshots, so full and page-delta encodings can compare as equivalent when their receipts and observations match.

## Trust boundary

SHA-256 commitments detect accidental or deliberate modification relative to a trusted trace root. They do not authenticate who created the trace. If provenance or authorship matters, sign or externally anchor the header's `trace_digest` and retain the signing identity/key policy outside this format.
