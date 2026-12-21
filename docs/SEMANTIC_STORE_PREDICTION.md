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
# Deterministic semantic store prediction

## Motivation

The open-loop benchmark exposed a blind spot in byte-lane recurrence models:
memory-scatter had useful aggregate changed-lane accuracy while prediction
accuracy on actual zero-page stores remained zero. A store is not merely a
byte recurrence. It is a deterministic instruction transition whose value
comes from a source register and whose destination comes from effective-address
calculation.

## First supported slice

`semantic_store_predictor.py` decodes pre-instruction snapshots and static
program bytes for STA (zero-page, zero-page-X, absolute, absolute-X, absolute-Y),
STX (zero-page and absolute), and STY (zero-page and absolute).

It computes the destination and source value without using future memory
access traces or target snapshots. It emits only zero-page writes because the
current 263-byte snapshot represents registers, PC/status, and zero-page RAM;
other RAM and the stack page are outside this predictor's observation schema.

## Evaluation contract

The open-loop evaluator scores these semantic predictions against the
emulator's actual post-transition write trace. Actual traces are evaluation
evidence only: they do not select an opcode, address, register, or value.
Metrics distinguish precision (correct emitted writes), recall (correctly
predicted actual writes), and value accuracy on covered writes.

The recurrence predictor remains intact and is reported independently. The
semantic predictor is a second mechanism, not a replacement for the general
byte model.

## Limits and next extensions

This is not a complete 6502 decoder, bus-cycle model, or independent ISA proof.
It does not yet model read-modify-write instructions, indirect stores, memory
mapping, self-modifying code, or stores outside zero page. Extend the state
schema before claiming broader memory prediction.
