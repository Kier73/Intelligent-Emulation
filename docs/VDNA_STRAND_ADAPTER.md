# vDNA-Lang strand adapter

**Source format:** vDNA-Lang v0.1, 64-byte strand envelope  
**Text format:** `.vdnat` quad-codon representation

This adapter adds two utilities:

1. A reversible `.vdnat` text codec. Each byte is represented by four A/C/G/T bases, with two-bit base values in big-endian order. Explicit hexadecimal tokens are accepted for immediate operands, and semicolon comments are ignored.
2. A binary strand importer that parses the 64-byte header, checks the declared payload length and SHA-256 digest, and preserves the payload and any appended trailer.

## Imported header

The adapter reads the v0.1 little-endian fields:
- magic and spec version;
- execution profile and ECC mode;
- payload quad-codon count;
- gene-directory offset;
- payload SHA-256;
- F2 affine observer syndrome tag;
- WAL64 parent-lineage prefix.

The importer checks the payload digest and basic header bounds. It preserves the syndrome and lineage values as data, not as verified proofs.

## Execution boundary

The imported strand becomes a hypothesis ModelEnvelope plus a source-linked ObservationEnvelope. The raw payload is returned separately for a later authorized interpreter.

This adapter does **not**:
- perform Reed-Solomon or K5 ECC correction;
- verify the F2 affine observer syndrome;
- parse instruction operands or translate ORFs;
- interpret the epigenetic overlay trailer;
- execute instructions or certify a ribosome runtime.

Known ECC mode values are retained, but their correction algorithms are not run here. The trailer is bounded and preserved as opaque bytes. A valid header and payload digest establish byte integrity, not program safety or semantic correctness.

## Why the digest is not a Ground digest

The payload SHA-256 identifies the exact strand payload. It is kept in the model semantics and origin metadata, not mislabelled as a mathematical Ground digest. The ModelEnvelope's own canonical digest binds the imported declaration.
