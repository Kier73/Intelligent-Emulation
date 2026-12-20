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


## Nine-variant result

The semantic feature set passed the full workflow, including an exact coverage
test against the emulator's 87 opcode dispatch cases. Across the nine
parameter variants, the training-only selector chose:

- **Linear:** `operation_family` for all three step sizes.
- **Fibonacci-style:** `pc` for all three seed pairs.
- **Scatter:** `destination` for two layouts and
  `family_destination` for the third.

The selected representations retained the prior within-family held-out
improvements: +20.0 percentage points for linear, +37.1 to +39.4 for
Fibonacci-style, and +17.4 to +17.9 for scatter. Scatter model coverage rose
to approximately 22.1–26.9% of changed-lane observations, depending on
layout. Admitted models were 100% accurate on the changed-lane observations
they covered.

Interpretation: the useful abstraction varies by workload. A semantic family
can suffice for the linear program; Fibonacci remains tied to instruction
location; scatter benefits from destination role. This supports a layered
context vocabulary rather than a universal feature key. The sample remains
small and deterministic, and the semantic labels are derived from the local
emulator's implementation, not independently verified against a physical 6502.
