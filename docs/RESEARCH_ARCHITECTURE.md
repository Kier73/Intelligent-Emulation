# Intelligent Emulation — research architecture

**Status:** target architecture and implementation boundary  
**Revision:** 2026-12-15

## Purpose

Intelligent Emulation develops operational models of systems at the abstraction level that best exposes their behaviour. It should be able to work from a specification, implementation, byte stream, trace, remote resource, physical signal, or partial set of observations.

The objective is not to claim that every system can be inferred or accelerated. The objective is to make the path from evidence to a useful executable model general, composable, measurable, and honest about uncertainty.

The project is therefore a research driver with an executable core. Existing code is retained only when it contributes a useful capability or a testable hypothesis.

## Central distinction: target, ground, model, realizer

These are four different things and must not be collapsed.

- **Target:** the system being investigated. It may be software, hardware, a protocol, a physical process, a data format, or an abstract machine.
- **Ground:** the versioned statement of what is currently known about the target: its declared state universe or state-space language, actions, transition evidence, observations, invariants, source scope, and resource boundaries.
- **Model:** a candidate operational explanation of some declared part of the target. It may be exact, bounded, approximate, heuristic, incomplete, or contradicted.
- **Realizer:** an implementation that executes or evaluates a model: a Python reference interpreter, bytecode VM, symbolic engine, WASM module, native implementation, hardware fabric, or external process.

A model is not the target. A model's output is not automatically evidence that the target would produce the same output. A realizer is not automatically a trusted oracle.

## Research cycle

```text
target/source
    |
    v
acquire observations + provenance
    |
    v
form or refine a Ground
    |
    v
construct candidate model(s)
    |
    v
select a realizer and explicit execution contract
    |
    v
execute / predict / navigate
    |
    v
compare with independent evidence
    |
    +---- agreement ----> strengthen only within tested scope
    |
    +---- divergence ---> counterexample + model refinement
    |
    +---- insufficient -> preserve unknown / request a discriminating observation
```

The cycle must support branching hypotheses. A failed model is useful evidence; it must not be silently overwritten by the model that happens to fit the latest sample.

## Core conceptual objects

### 1. Ground

A Ground is a versioned, content-addressed contract. At minimum it identifies:

- target identity and revision;
- state-space description, including whether the state set is finite, bounded, symbolic, or partially known;
- action or intervention alphabet;
- transition semantics and their domain;
- observation families and their scopes;
- invariants and assumptions;
- evidence attached to each claim;
- resource and authority boundaries.

A Ground may be incomplete. Completeness must be declared per domain; it must not be inferred from a finite capture.

### 2. Observer family

An observer is a projection of system state into information relevant to a task. Multiple observers may coexist:

- a byte observer sees addresses, lanes, fields, instruction boundaries, and memory changes;
- a structural observer sees relations, features, regions, and transition signatures;
- a visual observer sees pixel or region observations;
- a protocol observer sees messages, sessions, and causal order;
- a physical observer sees sampled signals and calibrated features.

Observers are not interchangeable. Their equivalence relations can be composed, refined, or coarsened. The same target can have multiple useful observer quotients for different intentions.

### 3. Evidence

Positive and negative evidence are accumulated independently. The four states are:

| Support | Refutation | Meaning |
|---|---|---|
| no | no | neither / unknown |
| yes | no | supported |
| no | yes | refuted |
| yes | yes | conflict |

Evidence is not authority and is not authorization. A supported transition is not permission to cause a real-world effect. Authority, freshness, resource admission, and commit ownership remain separate.

### 4. Transition model

The model must not assume all systems are deterministic functions. It should be able to represent:

- deterministic transitions;
- nondeterministic relations;
- partial transitions;
- probabilistic or distributional transitions;
- unknown or conflicting transition evidence;
- time-dependent or context-dependent actions.

The first executable general model in `intelligent_emulation/model.py` is deliberately narrower: a finite state/action universe with explicit edge evidence and observer projections. `intelligent_emulation/adapters.py` compiles only complete, deterministic, closed-world Grounds into the current execution kernel; it refuses incomplete, nondeterministic and conflicting models instead of silently flattening them. `intelligent_emulation/relational.py` provides a finite relational runtime that preserves multiple supported successors as separate branches. It refuses to branch as if the result were complete when transitions are unknown or conflicting. This is a foundation for quotient testing and realizer composition, not the final general transition language.

### 5. Observer quotient and congruence

Two states may look identical to an observer now and still behave differently after an action. Therefore, current observational equality is not sufficient to merge states.

For a deterministic transition function, a partition is transition-stable when:

[
s sim_O s' implies F(s,a) sim_O F(s',a)
]

for every admitted action (a). For a nondeterministic system, the successor classes must satisfy the declared relational equivalence (the finite reference checker currently compares sets of supported successor observer classes).

If the transition evidence is incomplete, the result is indeterminate; an apparent mismatch cannot become a counterexample until both compared rows are complete. If evidence conflicts, the conflict is retained. A finite checker proves only the finite declared instance.

This is the first concrete bridge between Structural Vision's observer contracts, VL-Math's observer quotient/refinement algebra, and In-Formation-Space's transition-congruence checker.

### 6. Active hypothesis discrimination

A finite family of candidate transition models may be consistent with current observations while predicting different future outputs. In this case the next useful operation is not another passive projection: it is an action sequence chosen to separate the candidates.

`intelligent_emulation.active_ground` represents complete deterministic candidates separately from evidence-bearing Grounds, ranks bounded action words by exact output-partition quality and declared cost, and binds each proposed probe to the candidate digests. An externally supplied observation eliminates inconsistent candidates. If every candidate is eliminated, the contradiction is retained. One remaining candidate is still a hypothesis, not a proof of target equivalence.

The first version assumes a shared resettable initial state and a finite deterministic candidate family. Intervention-aware adaptive policies, hypothesis-set revision, and checkpoint/recovery are separate next stages; they should draw on In-Formation-Space's intervention-aware attention, VL-Dynamics' inquiry planners and revision ledger, and E-CPU's navigable computation checkpoints.

### 7. Model correspondence

Two models at different abstraction levels should be compared through explicit maps and commuting obligations, not embedding similarity alone.

A correspondence candidate declares:
- source and target Ground digests;
- a mapping between states, actions, observations, or traces;
- the relation expected to be preserved;
- the invariants expected to survive;
- a finite or formal witness domain;
- replayable counterexamples and proof results.

Similarity may route a search. It does not establish equivalence. The existing Structural Equivalence Protocol remains a useful seed, but its witness obligations need to be brought into executable contracts.

### 8. Realizer and execution

A realizer declares its implementation identity, version, semantics, capabilities, and evidence tier. Execution records:
- exact model and realizer digests;
- inputs and initial state;
- resource budget and measured use;
- outputs and observed transitions;
- invariant results;
- independent comparison results;
- stop reason and failure scope.

The existing kernel and Emulation Genome are useful for bounded deterministic execution. They are not yet a general sandbox or a complete system description language.

### 9. Evidence, receipts, and recovery

Use the E-CPU recovery work as a reference for the distinction between:
- operation intent;
- operation commit;
- result delivery;
- retry identity;
- source revalidation;
- replaying an already committed operation versus executing it again.

A receipt chain proves integrity relative to its root; it does not authenticate the producer by itself. A checkpoint must bind the model, realizer, evidence catalogue, dependencies, and pending execution frontier.

## Architectural layers

| Layer | Responsibility | Candidate source material |
|---|---|---|
| Acquisition | Read bytes, traces, files, pixels, signals, protocols | FileVisor, Structural Vision, legacy adapters |
| Ground construction | Identity, source scope, state/action/observer declarations | Structural Vision contracts |
| Structural discovery | Segmentation, feature discovery, candidate relations and laws | General Bit Predict, VL_Continuity, In-Formation-Space |
| Model construction | Transition systems, algebraic laws, symbolic models, learned models | Emulation Genome, VL-Math, Math Exploration |
| Realization | Interpreters, VMs, native/WASM/hardware adapters | v2 kernel, microVM, CPU adapters, E-CPU |
| Observation and comparison | Quotients, congruence, differential traces, independent oracles | Structural Vision, In-Formation-Space, Navigable-Compute |
| Refinement | Counterexample-guided model revision, observer refinement | VL-Math, In-Formation-Space, RAI |
| Persistence and recovery | Receipts, checkpoints, lineage, replay | E-CPU, FileVisor, trace subsystem |

These are logical boundaries, not mandatory packages or process boundaries. A small finite model may use only a subset.

## Model classes to support

Do not force every target into a CPU/byte recurrence. The architecture should admit multiple model classes behind a common Ground and evidence interface:

1. **Finite transition systems:** explicit states and actions; useful for protocols, controllers, small VMs, and observer quotient experiments.
2. **Symbolic transition systems:** state variables, guards, assignments, invariants, and bounded symbolic exploration.
3. **Algebraic dynamical systems:** affine maps, modular recurrences, matrix actions, finite groups, and proven closed-form navigation.
4. **Program/ISA emulators:** fetch/decode/execute semantics, memory, registers, I/O, interrupts, and instruction traces.
5. **Data/byte languages:** grammar, boundaries, typed fields, cross-lane dependencies, stateful decoders, and learned candidate operators.
6. **Signal and physical models:** sampled input, calibration, latent state, uncertainty, and substrate-specific realizers.
7. **Learned world models:** neural or statistical transition proposals with calibrated uncertainty and independent validation.

A model class may provide exact, bounded, heuristic, or unknown results. Those labels must survive composition.

## What "emulate any system" means operationally

It means the framework can attempt to construct and compare models across different target classes and abstraction levels. It does not mean every system is inferable from finite observations, every future state is predictable, or every computation has a faster closed form.

The practical target is an extensible model/observer/realizer protocol. New system families should enter through adapters and model classes, not through one universal algorithm that pretends every problem has the same structure.

## Promotion criteria

A legacy experiment or new subsystem is promoted into the supported core only when it has:

1. a precise input and output contract;
2. explicit domain, scope, and resource limits;
3. an independent reference or formal witness;
4. held-out or adversarial tests;
5. reproducible results and provenance;
6. a clear failure and uncertainty representation;
7. no hidden side effects or unbounded execution.

A useful conceptual result can remain in research status without being promoted.

## Immediate implementation sequence

1. Establish the Ground/evidence/observer quotient foundation (finite reference model now added).
2. Add a general observer and transition contract that can represent partial, nondeterministic, and contextual dynamics.
3. Adapt the existing microVM and 6502 experiments to produce Ground and observation receipts.
4. Add model correspondence with commuting witnesses and counterexample output.
5. Promote exact algebraic navigation classes from General Bit Predict and Math Exploration behind model-class interfaces.
6. Add E-CPU-style execution DAG and recovery adapters.
7. Introduce learned and multimodal candidate models only after acquisition and evaluation contracts are stable.

## Explicit non-goals

- No claim of universal prediction or universal speedup.
- No assumption that a digest authenticates its producer.
- No treating observer similarity as semantic equivalence.
- No treating missing evidence as negative evidence.
- No executing arbitrary untrusted source through the trusted kernel.
- No making the Virtual Layer itself synonymous with one emulator, byte model, CPU, or neural architecture.


## 9. Executable finite Ground correspondence

`intelligent_emulation.correspondence` turns the model-correspondence requirement into a finite, executable contract. A candidate supplies two Ground revisions, a relation between their states, and an explicit source-action to target-action map. The state relation is genuinely relational: it need not be one-to-one, and several source actions may map to the same target action.

For every related state pair and mapped action, the verifier checks both directions of successor matching. Every supported successor on either side must have a supported successor on the other side that is related by the declared state relation. This is a strong-bisimulation-style obligation over the finite declared scope; it is not inferred from equal byte layouts, labels, or embeddings.

Optional observer IDs add an exact observation-preservation obligation for every related pair. Missing observations remain unknown. Incomplete transition rows make the relevant obligation indeterminate rather than turning a visible mismatch into a counterexample. Conflicting evidence remains conflicted. Complete mismatches produce structured witnesses.

The default claim covers only the explicitly listed state pairs and action pairs. `require_total_coverage=True` additionally requires every state in both Grounds to participate in the relation. The report binds both Ground digests and the correspondence digest; its report digest detects later alteration but, like the other local hash receipts, does not authenticate who produced it.

This first checker is intentionally finite and exact. It does not yet perform automatic correspondence discovery, approximate metric matching, temporal stuttering refinement, action splitting, probabilistic coupling, or symbolic proof. Those should be separate relation types with their own proof obligations rather than weakening this exact checker.


## 10. Verified trace corpora as Ground evidence

`intelligent_emulation.trace_ground.ground_from_traces` converts one or more verified JSONL execution traces into a finite Ground. It first uses the trace loader, so receipt digests, receipt-chain continuity, observation digests, fixed widths, and trace roots are checked before any transition evidence is admitted.

The converter identifies states by the execution receipts' before/after state digests. It identifies actions by operation ID **and** input digest, preventing parameterized calls from being collapsed into one action. It deduplicates repeated observed edges and combines multiple traces only when system identity, version, contract digest, and observation width agree.

Most importantly, the resulting Ground is always open-world. Recorded transitions are supported; absent transitions remain unknown. A finite trace is evidence of what happened, not proof that nothing else could happen. Therefore, running the exact correspondence checker against a single trace-derived Ground may correctly return indeterminate even when comparing the Ground with itself. To obtain an equivalence result, the evidence domain must be completed by an explicit source contract or other independent evidence.

This creates a practical bridge from microVM/6502 trace artifacts into observer-relative Grounds and then into cross-abstraction correspondence. It does not infer hidden transitions or authenticate trace producers.


## 11. Row-scoped completeness

Finite Grounds now support both global and row-scoped completeness. The existing `closed_world=True` remains a concise declaration that every state/action row is complete within the finite universe. Alternatively, `complete_rows` lists selected `(state, action)` pairs whose successor sets are complete while all other rows remain open-world.

For a complete row, an absent edge is refuted. For an incomplete row, an absent edge remains unknown. Explicit positive, negative, and conflicting edge evidence always takes precedence over absence defaults. Observer-congruence checking and relational execution consume this same row-level rule, so a partially complete Ground can certify some obligations while leaving others indeterminate.

The deterministic kernel adapter may compile a Ground whose every row is complete, even if completeness was declared row-by-row rather than globally. It still refuses any nondeterministic or conflicting row.

Trace-derived Grounds accept an optional list of explicitly declared complete rows. This declaration must come from an independent finite contract or exhaustive enumeration—not from the mere fact that a trace was verified. This allows a corpus to combine observed traces with a selectively complete specification without converting all unobserved behaviour into false edges.


## 12. State-scoped action correspondence and realizer experiments

A global action map applies every mapped action to every related state pair. This is appropriate for conventional labelled transition systems with a uniform action alphabet, but it is too coarse for instruction streams, protocol phases, and state-dependent interfaces where only a subset of actions is relevant at a particular state.

`GroundCorrespondence` therefore also accepts `scoped_action_map`, whose entries bind a source state, target state, source action and target action. A correspondence must declare either a global action map or a state-scoped map, never both. The verifier checks only the explicitly scoped obligations and reports that scope in its result. This supports program-counter-relative instruction correspondence without pretending every opcode is enabled at every machine state.

### First cross-realizer experiment

`compare_microvm_realizers` compares the structured-instruction microVM with its byte-addressed bytecode realizer. It:

1. Encodes instruction-index branch targets as byte offsets for the bytecode image.
2. Executes both realizers under the same finite system contract.
3. Verifies each receipt/observation trace through the trace loader.
4. Checks each kernel observation against the separately written reference interpreter for that representation.
5. Normalizes byte PCs into instruction ordinals and derives shared state identities from the complete normalized machine observation.
6. Constructs two finite Grounds with explicit state-scoped opcode obligations and checks their correspondence.
7. Returns both trace roots, Ground digests, reference-check counts, state coverage and any mismatch witnesses.

The experiment currently requires both runs to halt within the supplied step bound. It supports the present microVM instruction set, including relocated conditional branches and memory-mapped I/O. A supplied alternate bytecode image can be used to test whether the verifier finds a semantic divergence.

Completeness is deliberately narrow: only concrete observed state/opcode rows in this fixed-program experiment are marked complete, after the respective kernel run has been checked against its reference interpreter. This is not a proof of global ISA completeness, and the two kernel realizer paths still share the execution kernel. The independent reference interpreters reduce shared implementation risk but do not constitute a formal proof of correctness.


## 13. Cross-abstraction bridge: microVM to MOS 6502

`microvm_6502_correspondence.py` introduces a small compiler from a declared microVM subset to MOS 6502 machine code. The supported operations are immediate register loads, 8-bit addition, XOR, loads/stores over the microVM's 16-byte RAM, conditional zero branches, and halt.

The compiler maps the microVM register file to four zero-page bytes and its RAM to a separate 16-byte zero-page region. It maps each microVM instruction to a short 6502 block. The comparison runner captures the 6502's full receipt-bound trace but only projects states at compiled block boundaries. Its semantic projection retains the microVM registers, RAM, instruction-index PC and halted flag, while deliberately abstracting away the 6502 accumulator scratch value, status flags, stack pointer, cycle count, instruction count, code storage and internal micro-steps.

The microVM's separately implemented reference interpreter supplies the expected semantic state after each abstract instruction. The 6502 macro-boundary projections are compared against those states, then represented as finite Grounds and checked with state-scoped action correspondence. A deliberately altered 6502 immediate operand should produce a transition mismatch witness.

This is a genuine cross-ISA experiment, but the current compiler is intentionally a small subset. It does not yet support interrupts, stack semantics, general 6502 addressing modes, external I/O, arbitrary memory maps, or all microVM instructions. The projection is a program-specific abstraction contract, not an assertion that the full 6502 and microVM state spaces are equivalent.


## 14. Exact observer-relative Ground minimization

observer_quotient.minimize_observer_ground constructs the coarsest future-observation quotient for a selected observer over a finite deterministic Ground. It begins with classes grouped by current observer output, then repeatedly refines each class by the classes reached under every declared action. States are merged only when both present observations and all future action-labelled observations agree.

Admission is intentionally strict:
- every state/action row must be explicitly complete, globally or row-by-row;
- every row must have exactly one supported successor;
- conflicts, unknown edges, disabled rows and nondeterministic successor sets are refused;
- every source state must have a value for the selected observer.

The result is a new closed-world quotient Ground, a source-state-to-class mapping, representative states, refinement-round count, and a many-to-one source correspondence. The correspondence verifier independently checks observation preservation and both-direction successor matching over the complete declared state/action scope. The result can replay its construction and correspondence through verify(source).

This capability adapts the exact finite future-observation quotient developed in Structural Vision, specifically src/structural_vision/quotient.py and src/structural_vision/finite_observer.py at Structural Vision commit 2d725811cf7b5b518cf500de58539accdfdddd8f. The Intelligent Emulation adapter uses its own Ground and four-valued evidence contracts; it does not add a runtime dependency on Structural Vision.

The quotient is observer-relative. It retains only the selected observer projection, because another observer may distinguish states that this observer intentionally merges. A different projection produces a different quotient. This is exact finite minimization, not approximate latent clustering.


## 15. Task sufficiency, derived coordinates and adaptive measurement

The measurement module separates four operations that must not be conflated:

1. A source observer provides a projection over Ground states.
2. Multiple source observers can be composed into a joint observation.
3. A composer can derive a new coordinate (currently tuple and binary XOR) from already acquired values.
4. A task-sufficiency checker determines whether the current observation fibers uniquely determine a named task result.

A task is sufficient when every pair of states with the same selected observation has the same required result. A concrete pair with equal observations and different task results is retained as a counterexample. This check does not require a complete transition model; it is a statement about the supplied task-output mapping and observation fibers.

Task sufficiency is not transition congruence. assess_composed_observer returns both the task-sufficiency report and the selected observer's transition-congruence report. A derived coordinate may exactly answer one task while remaining unsafe as a reusable state for continued navigation. Conversely, a richer joint source observation may be transition-congruent and suitable for repeated transitions.

plan_observer_acquisition enumerates every subset of up to twelve offered observer projections. It chooses the lowest declared cost, then fewest added observers, then lexical observer IDs, subject to an optional total-cost budget. The planner reports the exact subset checks, fiber counts and counterexamples. It plans over already supplied finite projections; it does not itself read a sensor or acquire external evidence.

This adapts the compositional measurement experiment in In-Formation-Space experiments/compositional-measurement-formation (DCP-002) at commit 2d16ac0dafa9612e61256dd8daa9a745e4d09f99. Its cost-aware exact subset search also draws on the verified adaptive policy direction in Navigable-Compute navigable_compute/adaptive_attention.py and adaptive_attention_verify.py at commit f217cf73daf0ad9b54d39002690d52cfce92195f. No runtime dependency on either repository is introduced.


## 16. Instruction-semantic transitions and compositional prediction

The 8-bit research layer now carries a bounded instruction-semantic predictor
alongside its contextual byte-recurrence models. A semantic prediction is a
partial transition proposal over registers, processor status, PC and memory
writes; unsupported instructions return an explicit refusal. The base
263-byte observation contains A/X/Y/SP, PC, P and zero-page RAM. The core
MOS 6502 adapter can additionally supply the complete 64 KiB memory image,
bound to the source-state and program digests.

The composition rule is source-trust gated:

- At an observed source state, a supported semantic instruction computes the
  complete next 263-byte projection: declared writes are applied and all
  non-written fields remain unchanged.
- Recurrence agreement is recorded. Active recurrence disagreement is retained
  as an explicit model conflict, but the tested deterministic semantic
  transition takes precedence while its source remains trusted.
- If an instruction is unsupported, the system falls back to recurrence and
  invalidates semantic source trust for later open-loop steps. Semantic
  overrides are not silently re-admitted without a new observation.
- Effects outside the 263-byte projection remain represented as
  out-of-snapshot writes.

The composed state advances the next open-loop step, while recurrence-only
and composed accuracy remain separately reported. This is a first executable
example of a specialist-model ensemble with explicit source provenance,
model coverage and model disagreement.

Transition evidence has a stricter admission rule than sequence forecasting.
A next-state forecast can be scored after the synthetic rollout has drifted
from the actual execution. It cannot, however, refute a transition law at an
actual source state it was not given. The four-valued evidence ledger therefore
records support/refutation only when the predicted source snapshot exactly
matches the acquired pre-instruction snapshot. Repeated claims retain
support-only, refutation-only, neither or conflict states.

This connects several existing ecosystem invariants:

- In-Formation-Space's shared exact structural evidence engine supplies
  finite-window rank and innovation witnesses for byte-lane dependencies.
- Structural Vision's observer-relative future quotient motivates treating
  repeated projected states with different outcomes as evidence of omitted
  state, not noise to average away.
- VL-Math OperationalLTS supplies the support/refutation distinction and
  explicit conflict preservation.
- E-CPU and FileVisor recovery principles require the source revision,
  observation scope and execution frontier to remain bound to any resumed
  prediction.

The current semantic subset includes immediate and observed-memory loads,
arithmetic/logic/compare, selected register operations, zero-page and bounded
absolute memory updates, conditional branches, selected jumps, flags, NOP and
STA/STX/STY forms. It is not a complete 6502 ISA model, cycle-accurate bus
model, interrupt model or proof of equivalence. Decimal-mode arithmetic,
stack-dependent operations, device mappings, self-modifying code and several
addressing forms remain outside scope. The reference emulator tests establish
agreement only for the declared supported subset.

Promotion beyond this research layer still requires independent realizer
comparison, held-out/adversarial evaluation, source-complete state contracts
and durable verification receipts.
