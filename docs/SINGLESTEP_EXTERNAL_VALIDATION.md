# Independent semantic and bus-trace validation with SingleStepTests

## Dataset and pin

The external comparison uses the `6502/v1` vectors from
`SingleStepTests/65x02`, pinned to repository commit
`2f6980a2d95757486c7bee24355c360e40e2a224`.

Each opcode file contains 10,000 single-instruction scenarios with initial
processor/RAM state, expected final state, and bus-cycle records. The upstream
guide states that unlisted RAM addresses must not be accessed by a test.

Upstream:
- Repository: https://github.com/SingleStepTests/65x02
- Dataset guide: https://github.com/SingleStepTests/65x02/blob/2f6980a2d95757486c7bee24355c360e40e2a224/6502/README.md

## Semantic campaign

The first bounded campaign samples up to 2,000 deterministic cases from each
of these opcode files: `a9`, `a5`, `ad`, `69`, `e9`, `85`, `e6`,
`f0`, `4c`, and `0a`.

It compares the semantic predictor directly against the external final state:
A, X, Y, SP, P, PC, and represented memory writes. It does not use the local
emulator as the expected-result oracle.

The predictor's currently unsupported cases are counted and excluded rather
than being treated as passes. Decimal-mode ADC/SBC vectors are separately
excluded because the present predictor specifies binary arithmetic only.

## Bus-trace campaign

The bus-trace campaign now covers 67 selected opcode files. The original
ten semantic files are `a9`, `a5`, `ad`, `69`, `e9`, `85`,
`e6`, `f0`, `4c`, and `0a`. The 57 additional bus-only files are
`b5`, `bd`, `9d`, `b1`, `a1`, `95`, `06`, `ee`, `c6`,
`b9`, `99`, `4a`, `2a`, `6a`, `d0`, `48`, `68`, `08`,
`28`, `20`, `60`, `40`, `00`, `ea`, `e8`, `c8`, `ca`,
`88`, `aa`, `a8`, `8a`, `98`, `ba`, `9a`, `18`, `38`,
`b8`, `d8`, `f8`, `58`, `78`, `f6`, `fe`, `d6`,
`de`, `0e`, `16`, `1e`, `4e`, `56`, `5e`, `2e`, `36`,
`3e`, `6e`, `76`, and `7e`.

For every selected case, the local emulator's ordered bus operations are
compared exactly with the external `cycles` sequence, including address,
value and read/write direction. The returned cycle count must also equal the
external trace length. At 2,000 sampled cases per file, the campaign evaluates
up to 134,000 bus traces. The 57 added files are bus-trace-only: they are not
included in semantic-predictor accuracy claims.

The micro-operation set now includes zero-page indexed dummy reads, indexed
indirect operand dummy reads, wrong-page reads for page-crossing indexed loads,
unconditional dummy reads for absolute-indexed stores, original-value writes
before final RMW writes, and the stack/subroutine/interrupt bus sequences for
PHA/PHP/PLA/PLP, JSR/RTS/RTI and BRK. Implied operations now emit their
discarded next-PC read.

The measured PR #62 campaign completed with 134,000 exact bus-trace matches
across all 67 selected files. The separate semantic comparison remains at
17,972 supported matches while decimal-mode support is being added; the
current branch includes NMOS BCD arithmetic and will be scored against the
same pinned external vectors.

This remains a bounded micro-operation campaign. Remaining RMW addressing
modes, interrupt timing edge cases, decimal-mode arithmetic, undocumented
opcodes and complete opcode coverage remain future targets.

## Reproduction

Set `SINGLESTEP_TEST_DIR` to a directory containing the 67 selected JSON
files, then run:

```bash
cd "8bit Predict"
SINGLESTEP_TEST_DIR=/path/to/6502/v1 python -m unittest test_singlesteptests_external -v
```

The repository workflow downloads the exact pinned files before running test
discovery. The dataset is not vendored into this repository.

## Evidence boundary

A passing campaign is independent-vector differential evidence for the
supported instruction cases sampled from these files. The bus campaign
establishes exact trace agreement only for its explicitly named subset. It is
not a proof of complete 6502 conformance, does not validate every bus-visible
micro-operation, and does not cover decimal-mode arithmetic or unsupported
addressing/operation domains. The next stages should expand opcode and
addressing-mode coverage, implement/verify dummy bus operations, and add
variant-specific campaigns (NES 2A03, 65C02) separately.
