# VLD GenomicTensor (.gtn) v1.0 adapter

**Upstream:** [Kier73/VLD-Genomic-Algebra](https://github.com/Kier73/VLD-Genomic-Algebra)  
**Wire implementation:** `src/vld_genomic_algebra/gtn_container.py`  
**Format:** `GTN1`, 64-byte alignment, 64-byte Master Seal footer

This adapter independently implements the documented container framing and integrity checks. It does not import the upstream package or execute its tensor runtime.

## What is imported

The reader validates:
- the 64-byte header, version, flags, declared total size, and fixed table-of-contents offset;
- 64-byte alignment and bounds of the table of contents and data section;
- the pre-seal SHA-256 digest;
- the eight-lane ARX integrity seal;
- the 5-adic polynomial guard over the container body;
- each locus's codec identifier, metadata, aligned payload range, and 5-adic payload guard;
- unique locus names, non-overlapping ranges, and zero-filled alignment gaps and padding.

The supported codec identifiers are `ABSORBED_DPLUS`, `FWHT_Q4G32`, `FWHT_TERNARY5`, `DUAL_CONSENSUS_Q4`, `EXACT_Q16`, and `FWHT_Q8G32`.

## Interchange result

`import_gtn_container` returns:
- parsed header and locus records, including exact payload bytes and per-payload SHA-256;
- a hypothesis `ModelEnvelope` describing the container and its codec/locus layout;
- a source-linked `ObservationEnvelope` recording the exact byte sequence;
- a `VerificationRecord` scoped to this container's byte integrity and structure.

The model remains a hypothesis. The verification outcome `supported` means the listed integrity checks passed for this exact byte sequence; it does not mean that the model is semantically correct.

## Explicit exclusions

The adapter does not decode quantized tensors, run FWHT, evaluate a ribosome, reproduce the EmbeddingGemma forward pass, verify a benchmark receipt, authenticate a publisher, or establish mathematical Ground truth.

The ARX and 5-adic checks are treated as integrity mechanisms, not cryptographic authentication. SHA-256 binds bytes but does not prove who produced them. A valid container can still contain semantically invalid tensors or misleading metadata.

## Defensive differences from the upstream reader

The upstream v1.0 reader establishes the seal and extracts loci. This adapter adds strict bounds and structural checks before treating the locus table as safe to navigate:
- header/TOC/data-section layout checks;
- configurable container and locus-count ceilings;
- known codec enforcement;
- unique UTF-8 locus names;
- non-overlapping payload ranges;
- zero-padding and gap checks.

These checks prevent a validly re-sealed but malformed container from using overlapping or out-of-range offsets to confuse downstream interpreters.

## License and provenance

The upstream VLD-Genomic-Algebra repository declares the MIT License. This is an independent implementation of its documented wire contract, with source attribution retained here. No upstream runtime code is copied into this adapter.


## Separate GTN2VLD artifact family

The public sample `samples/eg2_translated.gtn` in VLD-Genomic-Algebra begins with the distinct magic `GTN2VLD\x00` and version 2. A JSON manifest follows its header. It is not a GTN1 v1.0 container and is deliberately rejected by this adapter.

The current source module `src/vld_genomic_algebra/gtn_container.py` documents and implements GTN1. The GTN2VLD sample's complete authoritative header/manifest specification and matching parser were not established from the inspected source files. The adapter therefore does not infer a v2 layout from one binary example. A separate GTN2VLD adapter should be added only after its full format contract and integrity rules are located and cross-checked.
