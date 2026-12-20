# Semantic store prediction

## Problem exposed by memory-footprint evaluation

Aggregate changed-byte accuracy concealed that the scatter workload's actual
zero-page writes were predicted at 0%. The byte recurrence model had no
repeated samples for the one-time destination lanes and therefore fell back
to their initial values.

## Deterministic source-side rule

The pre-instruction context extractor now derives effective addresses for the
implemented addressing modes. For supported memory writes it also derives the
value that the instruction will write:

- STA: accumulator A
- STX: index register X
- STY: index register Y
- INC / DEC: current memory byte plus or minus one
- ASL / LSR / ROL / ROR: current memory byte transformed with the source carry

For zero-page destinations, the runtime predictor writes that derived value
directly into the corresponding snapshot lane. This is an instruction-semantic
transition rule, not a learned recurrence. Recurrence predictions, semantic
rule predictions, and persistence fallbacks are tracked separately.

## Evaluation boundary

The rule uses only source-state registers, flags, instruction bytes, and
current memory at the effective address. The emulator's later read/write trace
is used only to score the result; it is not an input to prediction.
