# Structural Vision adapter

**Source contract:** `structural-vision.agent-interoperability.v1`  
**Graph contract:** `structural-vision.observation-graph.v1`

The adapter imports Structural Vision's read-only peer report into an Intelligent Emulation `ObservationEnvelope`. It does not import or execute the Structural Vision Python package.

## Source binding

The caller supplies the exact source bytes retained from the Structural Vision request and the source revision. The adapter recomputes the peer's 24-hex `source_id` from the opaque source label and supplied bytes, then independently binds the complete source bytes with SHA-256 in the ObservationEnvelope.

This is important because the peer report deliberately omits raw source content. The adapter does not attempt to recover it from the report or resolve the source label as a path.

## Graph admission

The adapter checks:
- peer contract version and read-only flags;
- source identity against the caller-supplied bytes;
- graph schema, counts, unit identifiers and relationship endpoints;
- latent-field dimensions and finite coordinates;
- feature and position maps;
- per-unit provenance and source-label consistency;
- neighbor references;
- consistency between the report's top-level unit catalogue and structural graph;
- truncation metadata and byte counts where supplied.

The full structural graph is retained as the observation value. The original source digest, source label, modality, revision and coverage scope remain separately addressable.

## Epistemic boundary

The adapter intentionally does not import Structural Vision's predictions or attention rankings as observations. They remain heuristic inspection outputs.

Latent vectors are preserved as deterministic feature-hash coordinates. The adapter explicitly records that they are not pretrained semantic embeddings. A structurally valid graph is not thereby a proof that its interpretation is semantically correct.

The adapter creates no VerificationRecord. A future independent observer or task-specific comparison must supply that evidence.

## Scope

This adapter supports the bounded peer graph only. It does not import Structural Vision's signed peer contributions, peer trust registry, shared-state merge, persistent memory, model Ground or ObservationReceipt. Those contracts have distinct authority and provenance requirements and should receive separate adapters rather than being flattened into this one.
