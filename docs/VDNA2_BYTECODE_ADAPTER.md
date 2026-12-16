# VLD vDNA-Lang v2.0 bytecode adapter

**Upstream:** [Kier73/VLD-Genomic-Algebra](https://github.com/Kier73/VLD-Genomic-Algebra)  
**Compiler contract:** `src/vld_genomic_algebra/vdna_lang_v2.py`  
**Binary format:** `VDNA2`, 64-byte header followed by compact declarative records

This is a separate format from the vDNA-Lang v0.1 strand envelope handled by `vdna_adapter.py`.

## Capabilities

The adapter:
- decodes and encodes canonical A/C/G/T sequences (four 2-bit bases per byte);
- verifies the VDNA2 magic, version, exact payload length, 5-adic payload guard, and the four stored ARX seal words;
- parses locus, adapter, Koopman-skip, and pipeline records with exact byte-count checks;
- validates codec identifiers, shape and parameter counts, FWHT alignment, zonotope contributions, the declared rho ceiling, Sheaf H1 zero, and sequential pipeline indices;
- executes the documented deterministic integer reference VM;
- compares a supplied C11/native result record exactly against the reference VM.

## VM safety boundary

The reference evaluator uses integer arithmetic only. It enforces signed 32-bit bounds for the state vector and unsigned 32-bit bounds for rho and ATP totals. This is intentionally stricter than allowing a C implementation to overflow signed `int32_t`, which would invoke undefined behavior.

`verify_vdna2_native_result` can return:
- `supported` when every required output field matches exactly;
- `refuted` when a well-formed supplied result differs;
- an adapter error when the supplied result is malformed or incomplete.

## Interchange and epistemic scope

A parsed bytecode stream becomes a hypothesis `ModelEnvelope`, a source-linked `ObservationEnvelope`, and a `VerificationRecord`.

A supported record establishes that this bytecode passed the enumerated framing, static checks, and independent reference execution. It does **not** establish native C11 parity unless a native result is separately supplied and checked. It does not authenticate the publisher, certify the compiler, establish physical execution, or prove the represented model's mathematical correctness.

The source's stored ARX seal is only a four-word prefix of its eight-word internal seal. The adapter reproduces and checks exactly the four words written to the VDNA2 header; it does not claim to verify omitted words that are not present in the format.


## Information not retained in the compiled bytecode

The compact VDNA2 payload stores ATP costs for pipeline operations, but it does not retain the source-level `max_atp` budget or the source-level tower declarations and locus names. The adapter can calculate and report total ATP consumption, but cannot independently re-check the original source ATP ceiling after compilation. It also assigns stable numeric locus indices rather than inventing names that are absent from the binary.


## Upstream golden bytecode result

The adapter's regression suite includes the real `vdna/eg2_v11_unified.vdnat` artifact from VLD-Genomic-Algebra revision `c76e9bbd90ed0f434d2a0d73357c53bda374ad0b`. The 472-byte artifact passes the header, 5-adic and stored ARX-prefix checks and parses as 13 loci, one adapter, one Koopman skip, and seven pipeline operations.

The independent reference VM produces:
- accumulator: `477260911` (`0x1C726C6F`);
- `h0 = -15842`;
- accumulated `rho = 48776`;
- ATP consumed: `12`;
- execution-state SHA-256: `26dac908e4b7e610a3c4be344052e35c25d8a379b390f82244584a3589f0582f`.

This is a reproducible interpretation of the published bytecode fixture, not yet a native C11 parity claim. The test pins the upstream source revision and expected reference result.
