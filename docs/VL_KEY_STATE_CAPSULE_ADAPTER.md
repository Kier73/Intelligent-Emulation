# Virtual Layer Key State Capsule v1 adapter

**Upstream:** [Kier73/The-Virtual-Layer](https://github.com/Kier73/The-Virtual-Layer)  
**Source contract:** `The Virtual Layer/python/vl/capsule.py`  
**Schema:** `vl.key-state-capsule.v1`

This adapter imports the two non-jumpable capsule substrates most relevant to the current integrations:
- `vdnat_strand`;
- `gtns_container`.

It verifies the exact top-level schema, substrate-specific state/law fields, Observable Time frame, external-anchor declarations, local-memory ceiling, parent digest format, and canonical domain-separated capsule digest.

## Canonical identity

The capsule digest is reproduced as:

```text
SHA256("vl.key-state-capsule.v1" || 0x00 || canonical_json(capsule_body))
```

The canonical body includes the schema, substrate, claimed epistemic status, Observable Time, intention scope, state, law, external anchors, local memory budget, and parent capsule digest.

## Artifact binding

For `vdnat_strand`, callers may supply the raw strand bytes. When supplied, the adapter verifies both the declared byte length and SHA-256.

For `gtns_container`, the capsule's triple-seal digest remains a claim about the source GTN/GTNS integrity process. This adapter verifies its format and digest field but does not infer which underlying container bytes it describes.

## Epistemic boundary

The upstream capsule may claim `certified_ground`. The importer preserves that claim but always emits an Intelligent Emulation `ModelEnvelope` with status `hypothesis`.

A valid capsule digest establishes internal consistency, not the truth of the state, the correctness of the underlying model, or the authenticity of its publisher. The `VerificationRecord` is deliberately scoped to the capsule structure and digest, plus raw vDNA byte binding when provided.

The K3/conflict pairing is also checked: `conflict_h1=true` requires `k3_status="unknown"`, preserving the four-valued evidence distinction rather than collapsing conflict into an ordinary true/false result.


## Formal evidence connection

The K3/conflict boundary follows the lossless pairing formalized in `Kier73/VL-MATH/VLMath/Core/OperationalLTS.lean`: a three-valued Kleene projection plus an explicit conflict bit preserves the underlying four-valued evidence state. The Virtual Layer's `vl.triad.normalize_k3_and_conflict` applies the same normalization operationally. This adapter rejects a capsule that claims a conflict while retaining a decisive `true` or `false` K3 projection.
