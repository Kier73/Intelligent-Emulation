# Byte-language research — v2 track

## Core distinction

A byte sequence is a representation, not yet a language. A byte language model must discover repeatable structure in the representation and establish when that structure predicts transitions in a target system.

The work is divided into four levels:

1. **Carrier:** exact bytes and stable boundaries.
2. **Structure:** regions, repeated units, state-dependent patterns and cross-lane relations.
3. **Law:** a candidate transition rule with an explicit domain.
4. **Execution:** a runtime that can apply the law and compare its output with an independent target.

## Existing foundation

`VL_Continuity/BLM_D.py` contains a second-order byte recurrence over `Z/256Z`, exact matrix exponentiation, a GF(2⁸) layer, sliding signature profiles and a meta-orbit tower.

The old modular estimator attempted a real-valued least-squares fallback when the modular determinant was even. It then checked only one of the two recurrence equations. That could accept a candidate that did not satisfy the full four-byte observation, or hide multiple possible coefficient pairs. The estimator now solves the modular equations exactly and returns a law only when the four observations identify one unique pair.

The 8-bit CPU predictor also used a zero-order hold for byte lanes without a fitted daemon, then included those fallback bytes in its overall accuracy. Its reported accuracy could therefore mix actual model predictions with unchanged placeholders. The comparison now scores only lanes with a fitted, high-match recurrence and reports modeled/unknown lane counts separately.

## v2 byte trace model

`intelligent_emulation/byte_language.py` accepts equal-width snapshots and fits each byte lane independently.

Candidate families, in order of simplicity:

- constant lane;
- affine lane: (b_n = a + dn pmod{256});
- periodic lane with a bounded period;
- second-order recurrence: (b_n = c_1 b_{n-1} + c_2 b_{n-2} pmod{256}).

The observed sequence is split into a training prefix and a held-out suffix. A model is promoted only if it fits the training prefix and predicts every held-out byte exactly. The second-order path searches the finite coefficient space and rejects ambiguous coefficient pairs.

The recurrence evaluator uses exponentiation by squaring over the byte ring, so large target indices do not require sequential iteration. Exhaustive second-order coefficient search is capped at 128 lanes per call by default; callers can lower or raise that explicit budget. Lanes beyond the budget may still receive constant, affine or periodic models, but are not subjected to the exhaustive recurrence search.

## Known-bytecode bridge

The first microVM now has a byte-addressed instruction format alongside its structured-instruction form. The bytecode interpreter performs explicit fetch/decode, uses variable-width instructions, and treats branch targets as byte offsets. Its independent reference interpreter decodes the raw byte stream separately from the kernel adapter.

This creates a useful separation for the research:

- **Known language:** an explicit ISA with specified opcodes, operands, widths and state transitions. It can be emulated and compared instruction-by-instruction.
- **Unknown language:** an observed byte stream whose boundaries, grammar and transition laws must be inferred. It remains a hypothesis until controlled observations and held-out tests support it.

The known microVM is a controlled ground target for testing byte segmentation, decoder correctness, program-counter semantics, state receipts and later grammar induction. The existing 6502 emulator now exports full-memory, fixed-width per-instruction trace frames. Those snapshots are verified against receipt chains and can be fed directly into `infer_byte_trace`; the first integration test models more than 65,000 of the 65,560 byte lanes in a short execution trace. Its memory-mapped I/O boundary supplies deterministic external observations and records emitted outputs, making it possible to test whether a learned byte law depends on the environment or only on internal state. It is not evidence that arbitrary binary files have been decoded.

## What the model does not yet capture

Independent byte lanes are only a first projection. Real systems commonly have coupled structure:

- carries and borrows connect adjacent lanes;
- instruction decoding creates conditional control flow;
- register and memory updates depend on shared machine state;
- byte boundaries may shift or change width;
- external inputs and clocks may alter the transition law;
- a trace can be partially observed or contain conflicting measurements.

A high per-lane coverage score is not a universal model of the system.

## Next research stages

### Stage 1 — structural segmentation

Identify candidate regions and boundaries using changes in local signatures, entropy, repetition, alignment, and known file/container metadata. Keep competing boundary hypotheses when evidence is ambiguous.

### Stage 2 — coupled state laws

Move from independent byte lanes to small coupled blocks, carry graphs, dependency hyperedges and state-conditioned operators. Prefer compact exact rules when a held-out test supports them.

### Stage 3 — instruction and protocol hypotheses

Use the same machinery over CPU traces, binary formats, network protocol captures, file-system events and VM state transitions. An inferred opcode or message boundary remains a hypothesis until it predicts controlled observations.

### Stage 4 — multimodal observation adapters

Connect pixel/video, audio and other structured streams as observation sources. Preserve the distinction between the raw observation, a compressed structural token, and the target system's state transition. Structural Vision and FileVisor should provide adapters rather than forcing image or remote-file semantics into the byte core.

### Stage 5 — law memory and transfer

Store confirmed laws with target identity, representation version, training/held-out evidence, reference receipts, invariant set and known failure conditions. A law from one system may be a prior for another, but it is not proof of equivalence until the new target passes its own tests.

## Evaluation policy

Every experiment should report:

- training and held-out ranges;
- model family and parameters;
- modeled lane count and unknown lane count;
- exact byte matches and mismatches;
- state-level exact match separately from per-lane accuracy;
- reference implementation and version;
- target horizon and resource cost;
- explicit claim class: representation, hypothesis, held-out verified, or reference equivalent.

Never call a model exact merely because its digest is stable, because it fits its training data, or because an unmodeled lane was held constant.
