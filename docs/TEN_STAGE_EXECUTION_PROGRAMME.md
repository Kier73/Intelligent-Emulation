# Ten-stage execution programme

**Repository:** `Kier73/Intelligent-Emulation`  
**Status:** active programme; stages are cumulative, not a linear rewrite  
**Revision:** 2026-12-21

## Governing objective

Build a general, evidence-governed computational modelling environment. It should acquire observations, form bounded Grounds and candidate models, execute models through declared realizers, compare predictions with independent evidence, discover reusable transition laws, and preserve verified discoveries for later composition.

The programme does **not** assume universal inferability, universal prediction, or universal speedup. A model is never the target; a prediction is never an observation; a digest is not authentication; and finite agreement is never promoted beyond its declared domain.

## Current implementation progress

- **Stage 1:** PRs #49, #53, #59, #62 and #65 merged. The pinned external campaign reports 20,000 exact semantic matches across ten selected opcode files and 134,000 exact ordered bus-trace matches across 67 selected opcode files. Fifty-seven added files are bus-only and do not inflate semantic-predictor accuracy.
- **Stage 2:** PR #50 merged. `TransitionEvidenceBundle` links observations, candidate model, prediction, optional outcome, event receipts and independent verification.
- **Stage 3:** PRs #52, #60 and #63 merged. Pairwise affine-mod-256 and XOR cross-lane laws are fitted on a training prefix and scored on separate validation/holdout suffixes. Bounded two-source relations are retained as candidates, and an active discriminating-probe planner selects source-byte pairs that distinguish competing laws.
- **Stage 4:** PRs #54, #64 and #67 merged. Contextual prediction has held-out risk/coverage evaluation; General Bit Predict now uses conservative modular solving, shared prefix/holdout recurrence fitting, explicit abstention/fallback statuses, and observed-versus-extrapolated result scopes across trace, ISA, GPU and Holographic Heap paths.
- **Stage 6:** PR #55 merged. FileVisor and E-CPU checkpoints can be composed into a live-precondition gate; the gate never restores or authorizes a runtime.
- **Stages 5, 7 and 8:** substantial existing foundations are present in the compositional kernel/microVM correspondence, cross-ISA observer quorum, and typed ecosystem adapters/interchange contracts.
- **Stages 9 and 10:** active finite-hypothesis discrimination and append-only structural memory already exist. PR #63 adds bounded multi-source active probes; cross-lane candidate discovery remains connected to probe planning and promotion-gated structural memory.

## Existing foundation discovered during programme kickoff

The repository already contains substantial parts of the intended architecture:

- `intelligent_emulation/kernel.py`: bounded deterministic execution, invariant gates, chained receipts.
- `model.py`, `relational.py`, `observer_quotient.py`, `correspondence.py`: finite Grounds, four-valued evidence, relational successors, observer congruence, and cross-model correspondence.
- `interchange.py`: source-linked observation envelopes, candidate model envelopes, and scope-limited verification records.
- `trace.py`, `trace_ground.py`: receipt-bound trace serialization, page-delta compression, replay comparison, and Ground construction.
- `byte_language.py`, `active_ground.py`, `measurement.py`: held-out byte-law discovery, active finite-hypothesis discrimination, observer composition and cost-aware acquisition.
- `microvm.py`, `microvm_correspondence.py`, `microvm_6502_correspondence.py`: structured and bytecode VM realizers, independent reference execution, and bounded 6502 correspondence.
- `cpu6502_adapter.py`, `structural_vision_adapter.py`, `recovery_adapter.py`, `ecpu_checkpoint_adapter.py`, plus VGI, VL-64, VL-K, vDNA, GTN, GTNS, I_Star and capsule adapters: cross-repository integration seams.
- `structural_memory.py`, `range_first_sensing.py`, `observer_quorum.py`: gated structural memory, range-first acquisition planning, and independent observer joins.

The programme therefore prioritizes **gap closure, integration, and independent evaluation** over duplicating these modules.

## Stage 1 — Cycle-faithful emulation

**Purpose:** Establish a grounded, observable reference system at instruction and bus-operation granularity.

**Current evidence:** PRs #47, #48, #49, #53, #59, #62 and #65 established and expanded the pinned SingleStepTests campaigns. The semantic campaign covers ten opcode files and reports 20,000 exact matches, including NMOS decimal-mode ADC/SBC, with zero unsupported cases and zero decimal skips. The bus campaign covers 67 opcode files with 134,000 exact ordered trace matches; 57 files are bus-only. This remains a selected campaign, not complete 6502 conformance.

**Remaining work:**
1. Expand indexed zero-page and indexed-indirect dummy reads.
2. Add absolute-indexed and indirect-indexed wrong-page reads, including unconditional store dummy reads.
3. Expand memory RMW old-value/final-value write sequences.
4. Add remaining implied, stack, JSR/RTS/RTI, interrupt and BRK bus sequences.
5. Add NMOS decimal ADC/SBC semantics as a separate explicitly profiled operation.
6. Add variant profiles (NMOS 6502, 2A03, 65C02) rather than silently mixing semantics.
7. Grow opcode-vector coverage and report exact tested domains.

**Gate:** Every promoted opcode/addressing-mode profile has independent final-state and ordered bus-trace agreement over a pinned, reproducible corpus. No claim of full conformance until the full declared profile is covered.

## Stage 2 — Universal transition evidence

**Purpose:** Give every predicted transition a portable, source-linked evidence record.

**Existing base:** `interchange.py` separates ObservationEnvelope, ModelEnvelope and VerificationRecord; `trace.py` binds observations to execution receipts.

**Programme addition:** PR #50 added `transition_evidence.py` and the public `TransitionEvidenceBundle`. It binds:
- target and revision;
- operation and inputs;
- initial observation digest;
- model digest and predicted output;
- optional observed outcome;
- event/receipt digests;
- declared scope and assumptions;
- optional independent verification record.

Its claim digest excludes later observations and verifier output, avoiding circularity. Its bundle digest includes the completed evidence links. Validation checks that the supplied envelopes match the references and that the verifier binds the required evidence.

**Remaining work:**
1. Add adapters from 6502, microVM, FileVisor and E-CPU receipts.
2. Add JSONL bundle streaming and append-only bundle catalogues.
3. Add stable operation and event identity rules.
4. Add evidence freshness and source-revalidation policies.
5. Add a compact binary representation only after the data contract stabilizes.

**Gate:** A consumer can validate a transition bundle without trusting the producer's in-memory objects, and cannot mistake a prediction for an acquired observation.

## Stage 3 — Automatic transition-law discovery

**Purpose:** Extract generalizable candidate laws from observations, not merely fit isolated traces.

**Existing base:** `byte_language.py` discovers constant, affine, periodic and second-order recurrence laws with exact held-out checks. `active_ground.py` chooses bounded probes that discriminate finite deterministic hypotheses.

**Programme addition:** PR #52 added pairwise affine-mod-256 and XOR candidate laws. PR #56 added `plan_cross_lane_probe` for discriminating input selection. PR #60 added two-source modular addition, directional subtraction and XOR laws with an explicit candidate-triple budget; the memory adapter retains these as hypotheses until independently supported.

**Remaining work:**
1. Move from pairwise byte lanes toward multi-source relations, carry dependencies and shared latent control.
2. Discover operation-conditioned laws, not only time-indexed trace recurrences.
3. Generate symbolic candidate rules with explicit domains and preconditions.
4. Use boundary-focused and adversarial test generation.
5. Minimize counterexamples and preserve them as regression fixtures.
6. Track model complexity, evidence count and holdout performance.
7. Retain competing hypotheses rather than overwriting them.

**Gate:** A discovered law predicts an independent holdout and survives generated boundary cases; every claim records its finite scope and unresolved alternatives.

## Stage 4 — Transition-aware bit prediction

**Purpose:** Join bit-local prediction with structural, contextual and temporal evidence.

**Existing base:** `8bit Predict/`, `General Bit Predict/`, contextual byte predictors, semantic transition predictors, held-out evaluation and the lane-evidence adapters.

**Programme addition:** PR #54 added `predict_selective_next`; PR #64 added a held-out risk/coverage evaluator comparing fixed policies against full-width and persistence baselines. In the synthetic regression fixture, the default policy accepted 6 of 28 lane predictions, with 2 errors (empirical selective risk 1/3); a stricter policy abstained on all lanes. PR #67 audited the General Bit Predict stack and introduced:

- A unit-pivot-only modular solver. Non-unit-pivot systems over composite rings now abstain rather than using invalid integer division. This is sound but incomplete; Smith normal form or a prime-power/CRT solver remains future work.
- A shared `fit_verified_orbit_key` contract: fit on a prefix, validate on a disjoint suffix, retain a key only on exact agreement.
- Full recurrence-order support through order five where at least ten fit observations plus two held-out observations are available.
- Evidence-aware TraceCompressor, geometric ISA, geometric GPU and Holographic Heap paths. Unsupported lanes use last-observed fallbacks with explicit statuses; missing addresses are not silently converted to zero.
- GPU thread-ID lattice validation and explicit mapping from actual thread IDs to recurrence sequence indices.
- Observed-window versus beyond-holdout status reporting. Recurrence evaluation is O(log N), not O(1).
- Holonomy correction disabled by default and retained only as an opt-in heuristic; spectral flags are not treated as proofs of chaos.

The new General Bit Predict suite passed 17 tests; the 8-bit suite passed 81 tests, with cross-repository lane-evidence, pulse and CPU bridge checks green. These are regression results, not a broad benchmark claim.

**Remaining work:**
1. Complete a mathematically complete modular linear solver for non-unit pivots, preferably through Smith normal form or prime-power decomposition with CRT.
2. Build one evaluation interface for bit-local, byte-contextual, recurrence and structural predictors.
3. Feed verified transition events as contextual evidence without leaking target outputs.
4. Add calibration, selective prediction and abstention across identical held-out splits.
5. Evaluate on real execution traces and shifted distributions, not only generated recurrence fixtures.
6. Measure accuracy, latency, memory, throughput and energy proxies.
7. Explore sparse event-driven updates and rolling-cache/structural-memory separation.

**Gate:** Improvements beat simple baselines on held-out and shifted distributions at a measured cost; unsupported bits remain explicitly unknown.

## Stage 5 — Compositional execution

**Purpose:** Compose verified primitive operations into larger programs while preserving intermediate observability.

**Existing base:** bounded kernel, Emulation Genome, microVM, relational runtime, observer quotients and correspondence witnesses.

**Programme addition:** `composition.py` composes observed TransitionEvidenceBundles into a contiguous sequence, requiring exact observation-digest continuity and stable target identity/revision. Each step can be validated independently; an optional strict mode requires every step's verifier outcome to be `SUPPORTED`. A linked chain is not silently treated as a verified chain.

**Remaining work:**
1. Define an operation descriptor with state schema, preconditions, effects, observations and invariants.
2. Add composition rules for compatible operation domains.
3. Propagate invariants and evidence scope through sequences.
4. Preserve event order and intermediate observation boundaries.
5. Compare composed execution with direct reference execution.
6. Add partial-order/dependency representation where operations commute.
7. Add explicit reversibility contracts and inverse witnesses where available.

**Gate:** Composition preserves the declared semantics, event ordering and proof obligations; invalid or under-specified compositions fail closed.

## Stage 6 — Recovery-aware execution

**Purpose:** Resume from verified work without conflating operation replay with source re-reading or result delivery.

**Existing base:** `recovery_adapter.py`, `ecpu_checkpoint_adapter.py`, trace receipts, and FileVisor/E-CPU checkpoint contracts.

**Programme addition:** PR #55 added `RecoveryContinuityGate`, joining FileVisor and E-CPU checkpoint projections into a single list of live restore preconditions. It distinguishes incomplete, blocked and ready-for-native-restore states, while always leaving authority and actual restoration to the native runtimes.

**Remaining work:**
1. Normalize operation identity, idempotency keys and commit states.
2. Separate attempted, committed, published and acknowledged events.
3. Bind checkpoints to model, realizer, source revisions, evidence catalogue and dependency DAG.
4. Resume only from compatible checkpoints.
5. Revalidate remote observations when source freshness is uncertain.
6. Test crashes between every commit/publication boundary.
7. Verify exactly-once effect claims only where the underlying substrate supports them.

**Gate:** Crash/restart tests demonstrate safe recovery; stale or incompatible evidence is revalidated or rejected, never silently trusted.

## Stage 7 — Cross-architecture emulation

**Purpose:** Separate generic execution and evidence machinery from ISA-specific semantics.

**Existing base:** 8-, 16-, 32-, 64-, 256- and 2048-bit research areas, CPU adapters, microVM and bounded microVM-to-6502 correspondence. The observer quorum also checks bit-exact decision-witness parity across x86_64/SHA-NI, AArch64/QEMU, RISC-V/QEMU and WASM32/Wasmtime.

**Programme addition:** Cross-ISA verification can now carry caller-supplied context evidence digests into its VerificationRecord. A TransitionEvidenceBundle can validate those links while the verifier explicitly marks that it did not authenticate or fetch the context artifacts.

**Remaining work:**
1. Define an architecture adapter protocol for state, instruction, events, memory and profile identity.
2. Start with the existing 65816 and RV32I adapters as contrasting targets.
3. Add independent reference realizers and exact bounded fixtures.
4. Normalize only the shared concepts; preserve ISA-specific flags, memory models and exception behaviour.
5. Compare operation laws across architectures.
6. Measure portability cost and identify abstractions that leak architecture details.

**Gate:** A second architecture uses the common evidence/runtime layer without importing 6502 assumptions; cross-ISA equivalence is claimed only for an explicit mapped subset.

## Stage 8 — Virtual Layer representation and interoperability

**Purpose:** Establish a common data model for state, relations, observations, transformations, invariants and evidence.

**Existing base:** ecosystem adapters and the observation/model/verification interchange envelopes.

**Working abstraction:**
`V = (S, R, O, T, I, E)`
where S is state, R relationships, O observations, T transformations, I invariants, and E evidence.

This is an engineering schema proposal, not a mathematical theorem.

**Remaining work:**
1. Define canonical identifiers, schema evolution and version negotiation.
2. Map existing adapter outputs into the shared representation.
3. Preserve modality-specific geometry and source locators.
4. Add loss reports when translating between abstractions.
5. Verify round trips and cross-repository correspondence.
6. Keep authority and side-effect permissions separate from model/evidence exchange.

**Gate:** Independent adapters can exchange and round-trip declared information without silently dropping semantic distinctions, provenance or uncertainty.

## Stage 9 — Autonomous experimental discovery

**Purpose:** Generate discriminating experiments, not merely execute supplied tests.

**Existing base:** `active_ground.py`, `measurement.py`, observer quorum and Cell-0's orchestration environment.

**Programme addition:** PR #56 added `plan_cross_lane_probe`; PR #63 added `plan_multi_lane_probe` for ordered source-byte pairs. Both select bounded inputs that distinguish supplied candidate laws, report predicted partitions, and explicitly mark probes as not executed.

**Remaining work:**
1. Build a hypothesis registry with immutable revisions.
2. Generate candidate experiments from unresolved model boundaries.
3. Rank experiments by expected discrimination, information gain and cost.
4. Require external/independent observations for promotion.
5. Automatically minimize counterexamples.
6. Preserve failed hypotheses and conflicting evidence.
7. Feed verified discoveries back into model libraries and test generation.

**Gate:** The system produces reproducible new discoveries that improve held-out performance or reduce experiment cost, not merely more hypotheses.

## Stage 10 — Evidence-governed computational laboratory

**Purpose:** Integrate acquisition, modeling, execution, verification, discovery and recovery into a continuously improving research environment.

**Existing base:** the v2 kernel, Ground/evidence modules, adapters, active experiments, structural memory and repository automation.

**Programme addition:** `discovery_memory.py` connects cross-lane discovery to `StructuralMemoryStore`. Candidate laws enter as hypotheses; promotion requires low validation/holdout residual and a subject-bound independent verification witness. Contradictory witnesses remain conflicts.

**Remaining work:**
1. Create a versioned registry of targets, Grounds, models, realizers, experiments and verification records.
2. Track dependency graphs and evidence freshness.
3. Require independent promotion gates and regression checks.
4. Add rollback and reproducible environment capture.
5. Measure verified discoveries per unit cost.
6. Add cross-repository orchestration only through typed, bounded interfaces.
7. Publish experiment reports with assumptions, failures and counterexamples.
8. Keep autonomous proposal separate from autonomous promotion or external side effects.

**Gate:** Each improvement is reproducible, independently assessed, reversible, and measurably useful compared with the prior registry revision.

## Programme-wide scorecard

Track at minimum:
- semantic and event-trace agreement;
- opcode/addressing/profile coverage;
- held-out and distribution-shift generalization;
- counterexample discovery and minimization;
- predictor latency, memory and throughput;
- recovery correctness under injected crashes;
- cross-architecture reuse and translation loss;
- evidence freshness and provenance completeness;
- verified discoveries per unit compute.

## Promotion vocabulary

Every artifact must be labeled as one of:
- **Observed:** acquired from a named source/observer.
- **Derived:** computed from stated observations and assumptions.
- **Hypothesized:** proposed but not yet independently established.
- **Verified (scoped):** passed a named independent method within a declared domain.
- **Refuted:** contradicted by evidence in the declared domain.
- **Conflicted:** both supporting and refuting evidence exist.
- **Unknown:** required evidence is absent.

Do not silently upgrade one status to another.

## Execution policy

Work in small, independently reviewable increments. Prefer a new adapter over invasive rewrites. Merge only after the relevant tests and required CI checks pass. Keep research experiments isolated until their interfaces and evidence boundaries are stable. When a stage is already substantially implemented, improve its weakest measured boundary rather than rewriting it.
