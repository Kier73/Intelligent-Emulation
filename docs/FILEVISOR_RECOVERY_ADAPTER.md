# FileVisor recovery adapter

**Source schema:** `filevisor.recovery-envelope.v2`  
**Normalized schema:** `intelligent_emulation.recovery-checkpoint.v1`

The adapter imports FileVisor's consistent recovery envelope without depending on the FileVisor runtime package. It independently verifies:
- the FileVisor journal checkpoint digest;
- the nested session checkpoint digest;
- source revision pin shape, uniqueness and canonical ordering;
- snapshot and operation-result artifact reference identities;
- every operation descriptor digest and lifecycle state;
- the outer FileVisor recovery envelope digest.

The normalized checkpoint retains session identity, interpreter/backend fingerprint, journal frontier, snapshot reference, source pins, transport cursors, operation ledger projection, observation events, observation-reuse events and origin revision.

## Commit and publication are separate

The adapter exposes operation states without flattening them:
- `prepared`: no committed result is recorded;
- `committed`: semantic result is committed but publication acknowledgement is not recorded;
- `published`: the result has a publication acknowledgement in the journal.

A committed-but-unpublished operation appears in `pending_publication_ids`. The recovery policy is to reuse the committed result and publish it through an idempotent sink; do not execute the operation again. The sink must deduplicate retries. FileVisor does not claim exactly-once delivery to arbitrary external systems.

## Integrity is not restoration

A successful import reports `integrity-verified-only`. It does not establish that:
- the journal file contains the declared verified prefix;
- referenced artifacts are present or their bytes still match;
- remote source revisions remain current;
- the interpreter/backend profile is still admitted;
- current permissions authorize continuation;
- the original transport connections remain available.

Those checks must be performed by FileVisor's recovery runtime and its current authority before state is exposed or work resumes. The normalized checkpoint carries explicit flags requiring journal-prefix verification, source revalidation, artifact availability checks, backend rebinding and authority reauthorization.

The adapter does not deserialize interpreter state, execute operations, publish results, or grant permission. It is an interchange and audit surface, not a restore implementation.
