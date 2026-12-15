# Revival progress log

## 2026-12-15 — Stage 1: source audit and operational foundation

**Working branch:** `revival/intelligent-emulation-v2`  
**Base observed:** `main` at `ae883932ce008eae169b6e154e628a71650e15f2`

### Audit findings

- Repository inventory: 634 files, 353 Python files, 224 Markdown files, 25 top-level subsystems.
- Four Python parser failures were found and repaired: one f-string compatibility issue and three UTF-8 BOM prefixes.
- The Cell-0 runtime probe originally failed because the workflow used Python 3.11 while the recovered API implementation is CPython 3.14 bytecode.
- The recovered API now loads under Python 3.14 and exposes 84 capabilities.
- The scheduled Organism Loop runs every six hours, writes to `main`, and previously hid failures with `|| true`. Its production path generated no artifacts, while the “dry” cycle still wrote a ledger event and applied a non-persistent in-memory mutation.
- The legacy byte recurrence estimator used an approximate real least-squares fallback for singular modular systems and did not verify both equations. The fallback has been replaced by exact modular solving with unique-solution admission.
- The 8-bit predictor previously included hold-last fallback lanes in its reported byte accuracy. It now scores only lanes with a fitted, sufficiently matching model.

### Implemented

- Added `intelligent_emulation/kernel.py`: explicit system definitions, operations, state revisions, invariant-gated atomic transitions, bounded program execution and chained receipts.
- Added `intelligent_emulation/byte_language.py`: per-lane constant, affine, periodic and second-order recurrence discovery, exact held-out validation, modular fast-forward and an explicit recurrence-search lane budget.
- Added tests for commit/reject semantics, receipt chaining, step limits, byte-law discovery, ambiguous modular recovery and degenerate GF(2⁸) roots.
- Repaired four Python parse failures and hardened byte-daemon input boundaries.
- Added repository README, architecture, byte-language plan, audit and automation policy.
- Updated Cell-0 Pulse CI to use Python 3.14, run tests, compile revived modules, probe AgentMachineAPI, require live Cell-0 capability discovery and validate public JSON.
- Updated the scheduled Organism Loop so the economic organism is manual opt-in; the scheduled lane is limited to observation and Cell-0 publication. Runtime discovery and JSON validation are hard gates.

### CI evidence

- Workflow run `49589550057`: runtime probe returned 84 capabilities; initial v2 and legacy tests passed; 12/12 docs JSON files validated; leak scan clean.
- Workflow run `49589643434`: 11 v2/byte-law tests passed and 11 scanner/organism tests passed; runtime probe returned 84 capabilities.
- Workflow run `49589798509`: 12 v2/byte-law tests passed and 11 scanner/organism tests passed; runtime probe returned 84 capabilities; 12/12 docs JSON files validated; leak scan clean.
- Workflow run `49589891029`: 12 v2/byte-law tests passed, 11 scanner/organism tests passed, 84 runtime capabilities discovered, **zero Python parse errors**, 12/12 docs JSON files validated, leak scan clean.

The repository-wide Python parse-error gate is now confirmed clean: the capability atlas reported zero Python parse errors across the tracked source inventory.

### Next stage

1. Confirm the latest CI run with the repository-wide parse-error gate.
2. Build the first independent-reference virtual machine and compare every transition.
3. Add a portable Emulation Genome schema and an interpreter adapter layer.
4. Add cross-byte dependencies and conditional laws without weakening held-out verification.
5. Integrate one legacy CPU target and one VM target through thin adapters.
6. Add recovery/replay support from E-CPU/RAI receipts after execution semantics stabilize.

No changes have been merged into `main` at this stage.

## 2026-12-15 — Stage 2: first reference-backed machine

### Implemented

- Added `intelligent_emulation/microvm.py`, a bounded 8-bit virtual machine with four registers, 16 bytes of memory, program counter, halt state, immediate load, modular addition, XOR, memory load/store, conditional branch and halt.
- Added an independent reference interpreter that does not call the kernel's operation handlers.
- Added instruction-by-instruction post-state digest comparison, not merely final-output comparison.
- Added tests for negative branch rejection, execution step limits and stable machine contract identity.
- Exported the microVM API from the package and added the tests to both CI workflows.

### Verification in progress

The new CI workflow includes the four microVM tests. Runs `49590274473`, `49590282889` and `49590324757` completed successfully with 16 v2/byte-law/microVM tests and 11 scanner/organism tests passing. Run `49590815670` validated the first byte-addressed interpreter: 19 v2/byte-law/microVM tests and 11 scanner/organism tests passed. Run `49590955081` then validated the final bytecode PC/branch-coordinate fixes and reserved-metadata guard: **20 v2/byte-law/microVM tests** and 11 scanner/organism tests passed, with 84 runtime capabilities, zero Python parse errors, 12/12 JSON files valid and a clean leak scan.

The first bytecode test run exposed two useful errors: the kernel handlers initially advanced by one instruction-list unit instead of the encoded byte width, and branch targets in the bytecode test were instruction indices rather than byte offsets. Both were corrected and the independent reference comparison now passes. Each run also confirmed 84 runtime capabilities, zero Python parse errors, 12/12 JSON files valid and a clean leak scan.

### Next

The microVM now has both a structured instruction path and a byte-addressed program image with independent fetch/decode. Next, add an explicit memory-mapped I/O boundary and a bridge to the existing 6502 reference, then compare execution traces across both machine abstractions.

## 2026-12-15 — Stage 3: declarative Emulation Genome

### Implemented

- Added `intelligent_emulation/genome.py` and the portable example `examples/microvm8_genome.json`.
- Defined a JSON-only system contract with named operations, sequences of allow-listed primitives, initial state and declarative invariants.
- Added safe primitives for input/literal assignment, addition, XOR, increment, indexed reads/writes, conditional branches and boolean state changes.
- Added dynamic path segments that resolve from explicit operation inputs.
- Compiled Genome operations into kernel adapters without `eval`, dynamic import or source execution.
- Bound the Genome's instruction pointer movement to the decoder's trusted instruction width. Structured instructions receive a kernel-supplied width of one; bytecode instructions carry the width produced by the decoder.
- Ran the same microVM program through the original Python-handler system and the declarative Genome, in both structured and bytecode forms.

### CI evidence

Workflow run `49592182893` passed:
- 27 v2, byte-law, microVM, 6502 adapter and Genome tests.
- 11 scanner/organism tests.
- 84 AgentMachineAPI capabilities.
- Zero repository-wide Python parse errors.
- 12/12 documentation JSON files valid.
- No public documentation leaks detected.

The first Genome CI attempts exposed a mismatch between bytecode instruction widths and the Genome's fixed one-unit PC increment. The operation language was extended to consume a decoder-supplied width, and the same program now passes both structured and bytecode reference comparisons.

### Next

1. Add a declarative I/O boundary to the microVM: memory-mapped input/output ports, explicit device observations and deterministic replay of external inputs.
2. Add an execution trace importer for the existing 6502 emulator so real CPU traces can become training/evaluation material for byte-language laws.
3. Expand Genome state schemas and invariants, then add resource budgets and observer declarations.
4. Introduce a memory-page delta receipt while retaining a full-state commitment for large address spaces.

## 2026-12-15 — Stage 4: deterministic memory-mapped I/O and evidence binding

### Implemented

- Extended the 8-bit VM with replayable I/O state: observed input queue, input cursor and output queue.
- Defined a compact memory map: addresses 0–11 are RAM; 12 reads/consumes input; 13 writes/appends output; 14 reports input-ready; 15 reports output count.
- Empty input is an explicit operation fault. It is never silently substituted with zero.
- Added matching independent reference semantics for structured instructions and raw bytecode.
- Added Genome primitives `read_memory_mapped` and `write_memory_mapped`, plus a cursor-within-input invariant. The same I/O program runs through the Python-handler VM, bytecode VM and declarative Genome.
- Added `inputs_digest` to every execution receipt so the exact operation arguments are bound into the receipt chain.
- Versioned the microVM and Genome I/O contract as 1.1.0.
- Deep-froze SystemDefinition contract data and cached its digest, preventing caller mutation from silently changing a contract after its digest has been established.

### CI evidence

Workflow run `49592979095` passed:
- 33 v2, byte-law, microVM, 6502 adapter and Genome tests.
- 11 scanner/organism tests.
- 84 live AgentMachineAPI capabilities.
- Zero repository-wide Python parse errors.
- 12/12 documentation JSON files valid.
- No public documentation leaks detected.

### Design note

The I/O queues are part of the emulated state. A run can therefore be replayed from the same initial observation sequence, and receipts commit to both the queue/cursor transitions and the operation inputs. This provides the first explicit boundary between an emulator's internal computation and the external information it observes or emits.

### Next

1. Add trace import/export for the 6502 adapter and use the resulting instruction/state stream as a known-ground-truth byte-language corpus.
2. Introduce page-delta state receipts for large address spaces while retaining a full-state commitment.
3. Add an observation adapter interface so Structural Vision, FileVisor and other sources can feed typed observations without embedding their acquisition logic in the emulator.
4. Expand the Genome language only when a concrete target requires a new primitive; keep the allow-list small and verifiable.

## 2026-12-15 — Stage 5: trace artifacts and byte-language bridge

### Implemented

- Added optional fixed-width observation capture to structured and bytecode microVM execution.
- Added fixed-width full-state observations to the 6502 adapter: registers, PC, cycle/instruction counters, halt flag and all 64 KiB of memory.
- Added `intelligent_emulation/trace.py` with JSONL trace export/import.
- Each trace frame carries the complete execution receipt and an observation digest. The header commits to the ordered receipt/observation pairs with a trace-root digest.
- The loader verifies receipt digests, receipt-chain continuity, revision transitions, observation digests, frame widths and the trace root before exposing snapshots.
- Connected 6502 trace snapshots directly to `infer_byte_trace`; a short trace models more than 65,000 of its 65,560 byte lanes.

### CI evidence

Workflow run `49593976354` passed:
- 39 v2, byte-law, microVM, 6502, Genome and trace tests.
- 11 scanner/organism tests.
- 84 live AgentMachineAPI capabilities.
- Zero repository-wide Python parse errors.
- 12/12 documentation JSON files valid.
- No public documentation leaks detected.

### Research value

This is the first closed loop between a known legacy machine, a receipt-verifiable execution trace, and the byte-language discovery machinery. The learned lane models remain descriptive hypotheses with held-out checks; they do not replace the 6502 emulator or claim semantic recovery of the full instruction set.

### Next

1. Add trace import/export for the full 6502 program execution path with optional memory-page deltas to reduce trace size.
2. Add cross-run trace comparison and a differential corpus harness for 6502 programs.
3. Add an adapter contract for external observation sources (Structural Vision/FileVisor) that preserves acquisition provenance and timing.
4. Explore cross-byte and state-conditioned laws using the verified traces as ground truth.

## 2026-12-15 — Stage 6: differential trace corpus harness

### Implemented

- Added `compare_trace_bundles` for already-verified trace artifacts.
- It rejects incompatible system/observation contracts, confirms exact deterministic replay, and otherwise reports the first divergent frame, differing receipt fields and a bounded set of differing byte offsets.
- Added tests for identical replay, changed operation input and incompatible target systems.

### CI evidence

Workflow run `49594438110` passed:
- 42 v2, byte-law, microVM, 6502, Genome and trace tests.
- 11 scanner/organism tests.
- 84 live AgentMachineAPI capabilities.
- Zero repository-wide Python parse errors.
- 12/12 documentation JSON files valid.
- No public documentation leaks detected.

### Next

Use this comparison primitive to build a differential corpus runner over multiple 6502 programs and parameter sets. The next extension should compare traces across adapters only when an explicit state/observation correspondence is supplied; byte equality alone must not be mistaken for semantic equivalence.

## 2026-12-15 — Stage 7: isolate and harden the legacy automatic action

### Implemented

- Kept the six-hour scheduled action for static Cell-0 observation and public descriptor regeneration.
- Made the legacy economic-organism cycle manual opt-in only; the workflow input defaults to false.
- Added a concurrency group so scheduled publication runs cannot overlap.
- Added legacy scanner/organism tests before publication and a leak scan over generated public descriptors and documentation.
- Changed payment JSON ingestion to record unverified files as `payment_claimed`. A trusted verifier must be explicitly injected before a claim can become a payment.
- Required a positive amount, unique payment ID, generated artifact, matching published proof digest and verifier receipt digest before metabolic closure.
- Allowed a previously recorded claim to advance to verified status later, without double-counting repeated claims.
- Made malformed ledger rows fail closed and changed appends to flush/fsync before in-memory state advances.
- Added tests for claim-only behavior, idempotency, verified proof matching, claim upgrades and corrupt-ledger refusal.

### CI evidence

Workflow run `49595565205` passed:
- 42 v2, byte-law, microVM, 6502, Genome and trace tests.
- 16 legacy scanner/organism tests.
- 84 live AgentMachineAPI capabilities.
- Zero repository-wide Python parse errors.
- 12/12 documentation JSON files valid.
- Public documentation leak scan clean.

### Remaining boundary

The economic organism's strategy state is not yet rehydrated across process restarts, and no production payment-provider verifier is configured. Therefore it remains manual experimental code; the scheduled action only scans and republishes the static public Cell-0 surface.

## 2026-12-15 — Promotion to main

- Opened PR #1, “Revive Intelligent Emulation as a Virtual Layer execution driver”.
- Squash-merged to main as `40ffff69a267baca840e10eb98f22baa85b959a8`.
- Post-merge Cell-0 Pulse run `49595989809` passed: 42 v2 tests, 16 legacy scanner/organism tests, 84 runtime capabilities, zero Python parse errors, 12/12 JSON files valid and no public-surface leaks.
- The six-hour static Cell-0 publication workflow is now installed on main. The economic-organism cycle remains manual opt-in.

## 2026-12-15 — Stage 8: page-delta trace storage

### Implemented

- Added automatic page-delta encoding for large fixed-width observations.
- The first frame remains a full snapshot; subsequent frames store only changed 256-byte pages.
- The exporter selects page deltas only when changed-page bytes are less than half the full-snapshot cost; small observations retain full base64 encoding.
- The loader reconstructs snapshots and verifies observation digests, receipt chains and the trace root.
- Trace comparison now treats full and page-delta encodings as equivalent storage forms when their reconstructed observations and receipts match.
- Added a trace-format document covering encoding, reconstruction, integrity and the distinction between hash integrity and authenticated provenance.

### CI evidence

Workflow run `49596690664` passed:
- 46 v2, byte-law, microVM, 6502, Genome and trace tests.
- 16 legacy scanner/organism tests.
- 84 live AgentMachineAPI capabilities.
- Zero repository-wide Python parse errors.
- 12/12 documentation JSON files valid.
- Public documentation leak scan clean.

The 6502 trace test confirms the page-delta representation round-trips to the exact original 65,560-byte frames, rejects tampering, and remains equivalent to the full-snapshot representation.

## 2026-12-15 — Trace storage promotion to main

- Opened PR #2, “Compress large emulation traces with verified page deltas”.
- Squash-merged to main as `f6e233ba5459f651a0a3939fc07d0b56bb39d458`.
- Post-merge Cell-0 Pulse run `49597038446` passed: 46 v2 tests, 16 legacy scanner/organism tests, 84 runtime capabilities, zero Python parse errors, 12/12 JSON files valid and no public-surface leaks.
- Full and page-delta trace encodings are now both available on main; reconstructed snapshots are the comparison boundary.

## 2026-12-15 — Stage 9: immutable verified trace bundles

### Implemented

- Deep-froze the trace header, frame records, nested receipt mappings and page-delta records when a trace is loaded.
- Kept reconstructed snapshots as immutable byte strings.
- This prevents a caller from mutating a trace after verification and then accidentally treating the modified object as a verified artifact.

### CI evidence

Workflow run `49597317834` passed:
- 47 v2, byte-law, microVM, 6502, Genome and trace tests.
- 16 legacy scanner/organism tests.
- 84 live AgentMachineAPI capabilities.
- Zero repository-wide Python parse errors.
- 12/12 documentation JSON files valid.
- Public documentation leak scan clean.

## 2026-12-15 — Trace immutability promotion to main

- Opened PR #3, “Make verified emulation trace bundles immutable”.
- Squash-merged to main as `40affc58f45611c612dc1c5e101f93adeb1275bf`.
- Post-merge Cell-0 Pulse run `49597664191` passed: 47 v2 tests, 16 legacy scanner/organism tests, 84 runtime capabilities, zero Python parse errors, 12/12 JSON files valid and no public-surface leaks.
- Verified TraceBundle objects are now deeply immutable after loading and verification.

## 2026-12-15 — Stage 10: observer-relative finite Grounds

### Conceptual refactor

The v2 callable kernel remains a bounded execution substrate, not the definition of the whole research programme. Added a research architecture that separates target, Ground, candidate model, observer family, realizer and evidence. Added a disposition map for the historical repository and its relationship to newer Virtual Layer repositories.

### Implemented

- Added `intelligent_emulation.model`: immutable finite Ground contracts, observer projections, explicit open-/closed-world transition evidence, and four-valued evidence.
- Added observer-induced partitions and finite transition-congruence checks over supported successor observer classes.
- The checker reports indeterminate when evidence is incomplete and conflict when positive and negative evidence coexist. It only emits a non-congruence witness when both compared transition rows are complete and conflict-free.
- Exported the new model API from the package.
- Added a finite hidden-controller example and seven focused model tests plus an incomplete-positive-mismatch regression.
- Added the new model test file to the Cell-0 pulse test command.

### Research architecture decisions

- The target is not synonymous with its Ground, candidate model, or realizer.
- Multiple observers and model classes must coexist.
- Byte, geometric, algebraic, neural, ISA and physical-signal approaches are different model families, not one universal inference algorithm.
- Similarity routes hypotheses; structural equivalence requires a replayable witness.
- A finite exact result is scoped to its declared states, actions, observers and evidence.
- Historical implementations will be retained, adapted, rebuilt or quarantined according to capability and evidence—not historical age or code volume.

### Files

- `docs/RESEARCH_ARCHITECTURE.md`
- `docs/LEGACY_RESEARCH_MAP.md`
- `intelligent_emulation/model.py`
- `tests/test_model.py`
- `examples/finite_ground_observer.json`

### CI validation

- The first pulse exposed a missing explicit constructor for unknown evidence; added `Evidence.unknown()` and `Evidence.conflict()` and reran the full workflow.
- Final run `49602564002` passed: 55 core/adapter/model tests, 16 legacy scanner/organism tests, 84 live AgentMachineAPI capabilities, zero Python parse errors, 12/12 JSON documents valid, and no public-surface leaks.
- The quotient checker regression now confirms that a mismatch between observed positive successors is not a counterexample while either transition row remains incomplete.

## 2026-12-15 — Stage 11: Ground-to-realizer bridge

- Added `compile_finite_ground` to adapt a complete deterministic closed-world Ground into the bounded execution kernel.
- The adapter binds the Ground digest into the resulting SystemDefinition and preserves the initial state identity.
- It refuses open-world, incomplete, nondeterministic, or conflicting transition tables rather than guessing a successor.
- Added tests for a finite toggle machine executing through the kernel and for refusal of partial/nondeterministic inputs.
- Exported the adapter and documented its scope in the research architecture.

### Ground adapter CI confirmation

- Final run `49602949399` passed after all Ground, adapter, export and documentation changes.
- 57 core/adapter/model tests and 16 legacy scanner/organism tests passed; 84 runtime capabilities, zero parse errors, 12/12 JSON files and the leak scan remained clean.

## 2026-12-15 — Stage 12: relational Ground execution

- Added `FiniteGroundRuntime` for finite relational Grounds.
- Each step classifies the transition evidence as deterministic, nondeterministic, disabled, indeterminate or conflicted.
- Nondeterministic supported successors remain separate branches; the runtime never chooses one on behalf of the caller.
- Partial evidence can expose known candidate successors but cannot be treated as an executable complete branch set.
- Each step emits a digest-bound receipt linked to the preceding receipt, and each successor branch inherits that receipt identity.
- Added tests for nondeterministic branching, incomplete observations, conflicting edges, disabled actions and Ground revision identity.

### Relational runtime validation

- Latest workflow run `49603579044` passed: 60 core/adapter/model tests, 16 legacy scanner/organism tests, 84 runtime capabilities, zero Python parse errors, 12/12 JSON files valid, and leak scan clean.


## 2026-12-15 — Stage 13: cross-abstraction Ground correspondence

### Implemented

- Added `intelligent_emulation.correspondence` with explicit state relations and source-to-target action maps between two finite Ground revisions.
- The verifier checks successor matching in both directions, allowing relational and one-to-many state correspondence rather than assuming a state renaming function.
- Optional observer projections add exact observation-preservation obligations.
- Incomplete transition rows remain indeterminate; conflicts remain conflicted; only complete mismatches produce counterexample witnesses.
- Added explicit optional total-state coverage. By default, equivalence is scoped to the declared relation and mapped actions.
- Reports bind both Ground digests and the correspondence digest; a report digest supports integrity checking without claiming producer authentication.
- Exported the API and added the new test module to Cell-0 Pulse CI.

### Validation cases

- Two differently named toggle machines correspond under an explicit action map.
- A complete transition mismatch produces a witness.
- Nondeterministic branching is preserved through relational successor matching.
- Incomplete evidence remains indeterminate and conflicting evidence is not flattened.
- Total coverage is an explicit, checked option.

### Research boundary

This is the first executable cross-abstraction proof contract. It does not discover mappings automatically and does not yet cover approximate correspondence, temporal stuttering, probabilistic coupling, or symbolic/infinite Grounds. Those require distinct semantics and must not be smuggled into exact finite equivalence.


## 2026-12-15 — Stage 14: verified trace-to-Ground bridge

### Implemented

- Added `ground_from_traces`, which verifies serialized trace bundles before converting their receipt/observation sequences into a finite Ground.
- Uses committed before/after state digests as state identities and binds actions to both operation IDs and input digests.
- Aggregates compatible traces, deduplicates repeated observed edges, and preserves different observed successors.
- Requires compatible system identity, version, contract digest and observation width across the corpus.
- Keeps every trace-derived Ground open-world: recorded edges are supported, absent edges remain unknown.
- Added tests for trace conversion, corpus aggregation, parameterized action separation, incompatible contracts and the fact that one observed path cannot establish equivalence.
- Exported the conversion API and added its tests to Cell-0 Pulse CI.

### Research boundary

This adapter promotes verified trace artifacts into evidence-bearing model inputs. It does not infer unobserved transitions, treat a trace as a complete specification, or authenticate the trace producer. The next useful experiment is to construct paired traces from different realizers and see which state/action relations can be established from their overlapping evidence.


## 2026-12-15 — Stage 15: row-scoped completeness

### Implemented

- Extended finite Grounds with explicit `complete_rows` declarations, separate from the global `closed_world` shorthand.
- Missing edges are refuted only in globally closed-world Grounds or in explicitly complete state/action rows; all other missing edges remain unknown.
- Updated observer-congruence checking and the relational runtime through the shared `edge_evidence` contract.
- Added `fully_specified` detection and allowed deterministic compilation when every row is complete, regardless of whether completeness was declared globally or row-by-row.
- Extended trace-corpus conversion to accept explicit complete-row attestations supplied by an independent finite contract.
- Added tests for mixed complete/incomplete rows, local quotient certification, relational execution, serialization, compiler admission, and explicit trace-row declarations.

### Research boundary

Completeness is a claim about the successor universe of a particular state/action pair. A verified observation does not establish that claim. The source of each completeness declaration remains an external contract or exhaustive enumerator and should be carried as provenance in a later evidence-catalogue layer.


## 2026-12-15 — Stage 16: state-scoped correspondence and cross-realizer experiment

### Implemented

- Extended `GroundCorrespondence` with a state-scoped action map. Each related state pair can now have its own action mapping, avoiding an invalid global Cartesian product of every opcode against every program state.
- Added report scope labelling and tests for contextual action obligations and invalid mixed declarations.
- Added `compare_microvm_realizers`, an executable experiment relating structured-instruction and byte-addressed bytecode execution.
- Added branch-target relocation from instruction indices to byte offsets.
- Verifies both serialized receipt traces, then checks every kernel observation against its representation-specific reference interpreter.
- Normalizes byte-addressed PCs to instruction ordinals and derives full-state identities from normalized observations.
- Builds evidence-bearing Grounds and runs the correspondence verifier, with concrete divergence detection for altered bytecode.
- Covers arithmetic, memory, conditional branching, and memory-mapped I/O.
- Exports the experiment API and includes its tests in Cell-0 Pulse.

### Research boundary

The first experiment is a bounded, halted-program comparison. Its row-completeness attestations apply only to observed state/opcode rows under this fixed program and reference-check procedure. Both kernel paths still use the same transition kernel; the reference interpreters are separate implementations but not formal proof objects. The next research target is to relate the 6502 adapter to a higher-level program model through an explicit instruction/state observer rather than assuming the two machines share a state layout.


## 2026-12-15 — Stage 17: microVM ↔ MOS 6502 macro-step correspondence

### Implemented

- Added a bounded compiler for microVM immediate loads, 8-bit add, XOR, RAM load/store, conditional zero branch and halt into MOS 6502 blocks.
- Relocated microVM instruction-index branch targets to 6502 signed relative offsets.
- Mapped the microVM register file and RAM into declared zero-page regions.
- Captured and verified full 6502 receipt traces, then projected only at compiled macro-instruction boundaries.
- Built semantic state observations retaining registers, RAM, microVM PC and halted state while abstracting implementation-specific 6502 scratch registers, flags, stack, cycles and code storage.
- Compared each projected macro state against the independent microVM reference interpreter.
- Constructed Grounds with observed macro-row completeness and ran the state-scoped correspondence checker.
- Added tests for arithmetic, RAM, branch relocation and deliberate machine-code mutation.

### Research boundary

This is a compiler for a limited instruction subset and a program-specific macro-step abstraction. It does not establish general 6502/microVM equivalence, nor does it yet model interrupts, stack-visible behaviour, arbitrary 6502 programs or external I/O. The full 6502 trace remains available as evidence even though the current correspondence observer intentionally hides its internal micro-steps.


## 2026-12-15 — Stage 18: exact observer-relative Ground minimization

### Implemented

- Adapted Structural Vision's exact finite future-observation quotient method to Intelligent Emulation's FiniteSystemGround and four-valued edge evidence.
- Added partition refinement from present observer values through action-labelled successor classes.
- Requires complete rows and exactly one supported successor per state/action pair.
- Explicitly refuses unknown, conflicted, disabled and nondeterministic rows rather than flattening them.
- Emits a minimized closed-world Ground, source-state-to-class map, representatives and refinement-round count.
- Builds and verifies a total many-to-one GroundCorrespondence between source and quotient.
- Adds replay verification through the result's verify(source) method.
- Tests mergeable duplicated states, future distinctions, row-scoped completeness, and all refusal conditions.
- Records the Structural Vision source path and pinned upstream commit as design provenance without adding a runtime dependency.

### Research boundary

The quotient is exact only for the selected finite observer, complete deterministic action rows and declared state universe. Other observers may require finer quotients. Partial, nondeterministic, disabled or conflicting rows remain outside this first minimizer and are refused until a suitable relational quotient algorithm is implemented.


## 2026-12-15 — Stage 19: task sufficiency and adaptive observer acquisition

### Implemented

- Added tuple composition and binary XOR composition over existing complete observer projections.
- Added exact task-sufficiency checking over observation fibers, with concrete state-pair witnesses whenever equal observations imply different task results.
- Added an exhaustive cost-aware acquisition planner over up to twelve offered observers.
- Planner objective: minimum declared cost, then fewest new observers, then lexical observer IDs.
- Added optional total-cost budget and separate insufficient versus budget-exhausted outcomes.
- Added a combined assessment that reports task sufficiency and transition congruence independently.
- Tested the DCP-002 finite example: A alone answers current-x, B is the minimum additional measurement for next-x, and B+C are required for the mixed result.
- Verified that D_AB = A XOR B can be task-sufficient but not transition-congruent, while the joint AB observation is reusable under the finite actions.
- Tested XOR associativity, derived-coordinate information boundaries, wrong-composition witnesses and plan tampering.
- Recorded pinned In-Formation-Space and Navigable-Compute source revisions without adding runtime dependencies.

### Research boundary

This planner is exact over the supplied finite Ground, observer projections, task-output mapping and declared costs. It does not infer task truth, authenticate measurements, execute external acquisition, or claim that a derived coordinate contains more source information than its inputs. The twelve-offer cap bounds exhaustive subset enumeration.


## 2026-12-15 — Stage 6: active discrimination of Ground hypotheses

### Cross-repository examination

- VL-64 already contains bounded action-trace synthesis and active action-conditioned Ground discrimination. Its learner constructs candidate finite machines from resettable action/output traces; unobserved transitions remain conjectural. Its planner chooses a short action word by predicted output partition and declared cost.
- E-CPU reinforces the separation of proposed work, actual observation, receiver authority, committed operation, and result delivery. Its continuous-session and DAG work suggests a later persistence adapter, not coupling the first planner to remote execution.
- In-Formation-Space and Navigable-Compute supply task-shaped measurement/acquisition ideas. Intelligent Emulation's existing measurement module selects passive observer coordinates; active Ground discrimination selects interventions that distinguish candidate dynamics.
- Structural Vision and VL-Math motivate observer-relative equivalence and explicit unknown/conflict semantics. Candidate prediction is deliberately kept outside the evidence-bearing FiniteSystemGround type.

### Implemented

- Added intelligent_emulation/active_ground.py with complete deterministic finite GroundHypothesis candidates and canonical digests.
- Added exact bounded action-word search, ranking partitions by class count, worst-case survivor count, squared class-size sum, declared cost, word length, and lexical order.
- Added content-addressed probe plans bound to the exact candidate family.
- Added ActiveGroundSession to apply externally supplied observations, eliminate inconsistent candidates, reject stale/tampered plans, and retain observations even when all candidates are contradicted.
- The session has no host callback or action execution path. A survivor is not promoted to an equivalent or verified Ground.
- Added tests for discrimination, refinement, contradiction, stale-plan rejection, tampering, unresolved discrimination, and malformed candidate contracts.
- Added docs/ACTIVE_GROUND_DISCRIMINATION.md.

### Verification

Pending CI on research/active-ground-discrimination. Next: connect trace-derived candidates and the microVM/6502 cross-realizer family without collapsing conjectured transitions into observed evidence.


### CI and integration result

- The first post-merge CI attempt exposed a malformed literal newline in the package export import. The Cell-0 source scanner caught it before the Python test stage; the import was repaired and the package export list checked.
- Added a pull-request trigger to Cell-0 Pulse and included the active Ground test module in the core test command, so subsequent emulation changes receive the same validation before merge.
- Main workflow run 49636778775 succeeded: **110 core/research tests**, 16 legacy scanner/organism tests, 84 live runtime capabilities, zero Python parse errors, 12/12 documentation JSON files valid, and no public documentation leaks.
- The active Ground capability is merged on main. The run includes compilation and the new eight-test active-discrimination suite.
