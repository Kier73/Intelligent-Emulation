# Semantic transition prediction

## Purpose

The semantic transition predictor forecasts a bounded set of effects from a
single pre-instruction snapshot and a static program image. It is a distinct
mechanism from recurrence-based byte prediction. It returns an explicit
unsupported result when the instruction or required evidence is outside its
declared scope.

## State contract

The base input snapshot is the 263-byte 6502 representation:

- A, X, Y, SP
- PC low byte, PC high byte
- processor status P
- zero-page memory bytes 0..255

The output separates:
- register updates (A, X, Y, SP)
- status-register update
- next program counter
- memory writes as address/value pairs
- support status and a reason when unsupported

A missing register update means the register is predicted unchanged. A null
status update means P is predicted unchanged. Memory writes use full 16-bit
addresses; the snapshot itself only contains zero-page RAM.

## Supported operation families

The initial bounded subset includes:

- Immediate loads, arithmetic, logic and comparisons.
- Zero-page loads, arithmetic, logic and comparisons supported by the emulator.
- Absolute, indexed-absolute and indexed-indirect loads/arithmetic when a full
  64 KiB memory image is supplied; without it, reads are limited to zero page.
- STA, STX and STY store forms implemented by the local emulator.
- Zero-page INC/DEC and ASL/LSR/ROL/ROR read-modify-write operations.
- Absolute INC/DEC when a full 64 KiB memory image is supplied.
- Register increments/decrements and register transfers.
- Accumulator shifts and rotates.
- Conditional branches using the pre-instruction status flags.
- Absolute JMP and indirect JMP when its pointer is within observed zero page.
- Single-flag operations and NOP.

ADC/SBC and compare flag calculations mirror the local emulator's current
binary arithmetic semantics. This is not an independent MOS 6502 conformance
claim. Decimal-mode arithmetic is not implemented by the local emulator and
is therefore not inferred here.

Stack operations, general indirect addressing modes not explicitly listed
above, absolute-address shifts/rotates, memory-mapped devices, interrupts and
self-modifying code remain unsupported in this transition slice. Indirect JMP is supported only
when its pointer bytes are inside the observed zero page; other pointer
locations remain explicitly unsupported. In particular, the current
snapshot does not include the stack page, so stack-dependent instructions
cannot be predicted faithfully from this representation.

## Evaluation

The open-loop evaluator scores semantic predictions against the emulator's
post-instruction snapshots and write traces. It reports separate register,
status, PC and memory-write measures. Actual targets and traces are evaluation
evidence only; they are never passed into the predictor.

Semantic transition scores are kept separate from contextual recurrence
scores. A predictor may be supported but wrong; support coverage must not be
mistaken for accuracy.

## Composition path

The next integration stage should treat semantic transitions as candidate
partial transitions. A composition controller can compare each candidate's
declared write set and state-field coverage with recurrence predictions,
admit non-conflicting predictions, and preserve conflicts as unresolved
evidence rather than silently choosing one model.

## Conflict-aware composition

`compose_semantic_transition` combines the partial semantic transition with
the contextual recurrence snapshot:

- If the recurrence predictor actively models a field and agrees, the agreement
  is recorded.
- If it actively models a field and disagrees, the recurrence value is left
  intact and a model-disagreement record is emitted.
- If the recurrence model does not actively model the field, the semantic
  value may fill that lane.
- Memory writes outside the 263-byte snapshot are retained as explicit
  out-of-snapshot effects rather than discarded.

The evaluator starts from an observed training-boundary snapshot, so its source
is trusted. A supported semantic transition preserves that trust because it
computes every represented state effect and carries non-written fields
forward. An unsupported instruction falls back to recurrence and invalidates
semantic source trust for subsequent open-loop steps; no semantic override is
re-admitted without a new observation. The evaluator reports recurrence-only
and composed accuracy separately. The composed snapshot advances the next
open-loop step, keeping the baseline independently visible.

A model disagreement is not itself contradictory target evidence. Only an
independent comparison with an acquired target observation can support or
refute a transition claim; the repository's four-valued evidence and
verification envelopes remain the appropriate place to retain that result.

## Full-state core adapter

`intelligent_emulation.cpu6502_adapter.predict_cpu6502_semantic_transition`
exposes the bounded predictor through the core's full 64 KiB 6502 state
contract. It binds the partial register/status/zero-page projection to a digest
of the complete source observation and to the static program digest. It also
checks that the supplied static program bytes still match the corresponding
region of the observed full memory image. A mismatch is refused as unsupported
rather than decoded from stale program bytes.

The core adapter retains the full memory image in its state and receipts and
passes it as the optional memory view. The 263-byte snapshot remains the
rollout projection. Writes outside zero page remain present in the prediction
result, even though they cannot be written into that projection.

## Four-valued transition evidence

`TransitionEvidenceLedger` accumulates support and refutation independently
for a claim keyed by source-state digest, program digest and observation
scope. Its statuses are `neither`, `support_only`, `refutation_only` and
`conflict`, matching the four-valued evidence distinction formalized in
VL-Math's OperationalLTS work.

The open-loop evaluator records transition evidence only when the synthetic
predicted source snapshot exactly equals the actual observed pre-instruction
snapshot. If the rollout has already diverged, comparing its next prediction
with the actual target is still a valid sequence-forecast score, but it is not
a counterexample to the transition rule at that actual source state. Those
steps remain outside the transition-evidence ledger.

Repeated observations of the same projected source state can accumulate both
support and refutation. That conflict is retained rather than averaged away;
it may indicate hidden state omitted from the 263-byte observer, an incomplete
program/source binding, or a genuinely nondeterministic target. The ledger is
scoped to the declared projection and does not promote model output into
observation.
