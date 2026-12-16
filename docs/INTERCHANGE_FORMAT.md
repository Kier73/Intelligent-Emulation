# Interchange envelope format

**Schemas:** `observation-envelope.v1`, `model-envelope.v1`, `verification-record.v1`

These data-only envelopes provide a stable seam for adapters from the Virtual Layer ecosystem. They do not replace the native Ground, Genome, trace, signal, model, or authority schemas of sibling projects.

## ObservationEnvelope

An ObservationEnvelope represents an observation actually acquired from a declared source and observer. It includes:
- target identity and source revision;
- observer identity and version;
- SHA-256 digest of the source object;
- a structured source locator (for example byte range, document region, image region, signal interval, or model tensor coordinate);
- the observed value and declared units;
- uncertainty/calibration metadata;
- acquisition time and an optional authority reference;
- parent observation digests for derived observations.

The envelope's canonical SHA-256 digest binds all fields. The digest detects content changes; it does not authenticate the observer, prove source truth, or authorize access.

Predictions must not be placed in an ObservationEnvelope. A predicted output belongs to a model or execution result until an independent acquisition records a corresponding observation.

## ModelEnvelope

A ModelEnvelope describes a candidate operational model:
- identity and model class;
- target and optional Ground digest;
- domain and transition semantics;
- explicit assumptions;
- observation digests used to fit it;
- lifecycle status.

The permitted statuses are `hypothesis`, `fitted`, `contradicted`, and `superseded`. There is deliberately no `verified` status. Verification is a separate record with its own verifier, method, evidence, assumptions, and scope.

This prevents a model document from certifying itself by changing a status field.

## VerificationRecord

A VerificationRecord assesses a model or execution artifact under a declared method and finite scope. Outcomes are:
- `supported`;
- `refuted`;
- `indeterminate`;
- `conflicted`.

A record binds the subject digest, verifier identity/version, method, scope, evidence digests, and assumptions. It is still a content-addressed report, not an identity credential or a signature. If verifier authenticity matters, an external signing/authority system must authenticate the record.

## Canonicalization and immutability

The implementation uses the existing kernel's canonical JSON and SHA-256 digest functions. Mapping keys must be strings; NaN and Infinity are rejected; nested envelope data is frozen after construction. Schema identifiers are exact and unknown versions fail closed.

The envelope layer does not globally require zero floating-point values. A model that requires integer-only or fixed-point semantics must declare and enforce that restriction in its own domain and verification contract.

## Deliberate omissions in v1

- no automatic conversion between incompatible units;
- no universal source-locator grammar;
- no automatic authority grant or signature verification;
- no claim that an observer is independent merely because it has a different name;
- no conversion of predictions into Ground transition evidence;
- no universal model or realizer plugin loader.

These remain adapter-specific obligations rather than hidden assumptions in the interchange core.
