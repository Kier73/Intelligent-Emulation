# Semantic opcode context discovery

## Motivation

The earlier context search used raw opcode bytes and a coarse upper-three-bit
opcode bucket. That bucket is not an ISA semantic class. This stage adds a
small explicit semantic map for the opcode subset actually implemented by
`emu6502.py`.

## Context fields

For each source state, before executing the instruction, the evaluator records:

- operation mnemonic;
- addressing mode;
- operation family (data movement, arithmetic, compare, logic, bit shift,
  control flow, stack, register transfer, status, or control);
- data-memory effect (none, read, write, read-write, stack-read/write);
- destination role;
- combined operation/mode and context combinations with flags or PC.

The map is descriptive metadata, not a complete 6502 disassembler. A regression
extracts every opcode dispatched by the emulator and requires the semantic
table to cover that exact set. The emulator remains the execution oracle.

## Hypotheses

Semantic operation may generalize better than raw opcode when the same
operation appears at multiple addresses or in different program layouts.
Addressing mode may matter when an operation's data dependency changes.
Flags and register buckets may add useful conditional context, but may also
fragment the training sample.

All context candidates are compared through the existing chronological
fit/validation/test protocol. Candidate selection remains training-only;
the final test suffix is reserved for the selected representation.
