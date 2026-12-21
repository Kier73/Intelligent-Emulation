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

The bus-trace campaign now covers all ten selected opcode files: `a9`,
`a5`, `ad`, `69`, `e9`, `85`, `e6`, `f0`, `4c`, and `0a`.
The local emulator's ordered bus operations are compared exactly with the
external `cycles` sequence, including address, value and read/write
direction. The returned cycle count must also equal the external trace length.

To make the newly covered cases faithful, the emulator now emits the original
value write followed by the modified value write for zero-page INC, the
discarded next-PC read for accumulator ASL, and the taken-branch discarded
reads (including the page-crossing read) for BEQ.

This remains a bounded micro-operation campaign. Other RMW instructions,
other implied/accumulator operations, indexed page-crossing accesses, and
additional branch opcodes remain future expansion targets.

## Reproduction

Set `SINGLESTEP_TEST_DIR` to a directory containing the ten selected JSON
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
