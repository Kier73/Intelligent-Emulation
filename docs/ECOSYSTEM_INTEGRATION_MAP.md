# Ecosystem integration map for Intelligent Emulation

**Status:** working architecture for the next integration stage  
**Baseline:** `main` at `50405621a3053d04f11797647bd8b1d4fa8f1f9c` (2026-12-15)  
**Purpose:** identify what the wider Virtual Layer projects contribute, how those contributions should meet Intelligent Emulation, and which boundaries must remain explicit.

## 1. Executive direction

Intelligent Emulation should become the ecosystem's **model formation, execution, and correspondence laboratory**.

It should not absorb every sibling repository into one package. Its job is to provide a common discipline through which different representations and computational theories can be:

1. admitted as versioned observations or declared specifications;
2. expressed as one or more candidate Grounds and model classes;
3. realized by independent interpreters or execution substrates;
4. compared against independent evidence under explicit scope;
5. refined without erasing uncertainty, contradictions, provenance, or prior hypotheses;
6. retained as reusable, portable artifacts.

The integration unit is therefore a **capability with a contract and evidence**, not a copied directory or a shared dependency.

The conceptual chain is:

```text
intention
  -> acquisition plan
  -> source / signal / model observation
  -> structural observers
  -> versioned Ground + evidence
  -> candidate model family
  -> one or more realizers
  -> execution / navigation
  -> independent comparison
  -> verified receipt + recovery point
  -> revised intention or next experiment
```

A Ground is not the target; a model is not evidence; a realizer is not an oracle; a digest is not authority; and a successful bounded experiment is not a universal theorem.

## 2. Existing Intelligent Emulation foundation

The current main branch already has a meaningful, tested foundation. It should be extended rather than replaced.

| Capability | Current home | What it establishes |
|---|---|---|
| Atomic execution kernel | `intelligent_emulation/kernel.py` | Versioned system contracts, state revisions, invariant-gated commits, bounded execution, chained receipts. |
| Portable declarative system | `intelligent_emulation/genome.py` | Data-only Genome schema, allow-listed operations and invariants, no dynamic source execution. |
| Finite Ground and evidence | `intelligent_emulation/model.py` | Support/refutation/unknown/conflict distinctions and row-scoped completeness. |
| Relational execution | `intelligent_emulation/relational.py` | Multiple supported successors without flattening unknown or conflicting rows. |
| Observer algebra | `intelligent_emulation/observer_quotient.py` | Observer-relative state equivalence and transition congruence. |
| Cross-model comparison | `intelligent_emulation/correspondence.py` | Finite correspondence checks across differently named state/action spaces. |
| Active experiment selection | `intelligent_emulation/active_ground.py` | Bounded distinguishing probes for finite deterministic candidate families. |
| Trace evidence | `intelligent_emulation/trace.py`, `trace_ground.py` | Digest-checked trace lineage, replay comparison, and evidence-aware Ground construction. |
| Executable reference target | `intelligent_emulation/microvm.py` | Small bounded VM with independent reference interpreter and per-transition comparison. |
| Cross-abstraction bridge | `microvm_correspondence.py`, `microvm_6502_correspondence.py` | Structured/bytecode and bounded MOS 6502 macro-step correspondence. |

The current core is intentionally conservative. It does not claim arbitrary inference, sandbox untrusted Python, infer completeness from finite captures, or turn model predictions into observed transitions. Preserve those refusals as architectural strengths.

## 3. Ecosystem capability map

The roles below are proposed integration roles based on the repositories' current published descriptions and exposed project directions. They are not claims that every capability is already integrated or independently validated by Intelligent Emulation.

| Repository | Distinctive contribution | Integration role in Intelligent Emulation |
|---|---|---|
| **The Virtual Layer** | Hardware-agnostic representation and navigation; external information as memory; information motion as observable time; intention-conditioned state-space navigation. | Governing problem statement and top-level navigation contract. Keep its broad thesis separate from claims demonstrated by individual adapters. |
| **E-CPU** | Computational Grounds, structural memory, receiver-owned authority, persistent objects, authenticated vantage and recovery/commit separation. | Ground authority, durable execution, provenance and recovery adapter. Import evidence and authority labels without letting a model authorize effects. |
| **R-CPU** | Measured physical signal substrates, channel uncertainty, signal-state representation, reversible Triplet experiments and receiver admission. | Physical-observation and signal-realizer adapter. Preserve calibration, uncertainty and refusal results as first-class evidence. |
| **VL-K** | Small native computational nucleus, exact scalar Grounds, affine instruction evaluation, C11/WASM realizers. | Low-overhead exact realizer for qualified instruction and scalar models; useful cross-platform backend. |
| **VL-I** | Description-native model exploration, source-admitted model topology, exact layer execution and independent mathematical parity. | Neural/model-architecture Ground and realizer adapter. Distinguish source fidelity, layer parity, token-level execution and generative capability. |
| **VL-64** | Compact byte-oriented runtime, observed Grounds, modular affine navigation, composition and cycle detection. | Constrained byte Ground compiler and small-footprint navigation backend. Useful as an independently bounded reference. |
| **Virtual-Ground-Interpreter** | Typed task expressions, signal-valued state on finite `Z/8Z`, observer-coordinate changes and three-valued guards. | Typed signal/operation IR adapter; a natural testbed for observer covariance and three-valued semantics. |
| **vDNA-Lang** | Immutable data-only Genome IR, multi-substrate ribosomes, exact integer arithmetic and cross-realizer execution. | External Genome import/export and cross-substrate realization. Compare semantics across C, WASM, WGSL, RTL, Python and formal references where evidence exists. |
| **VLD-Genomic-Algebra** | Structured genomic tensor packaging, algebraic seals, bounded integer representations and model-weight translation. | Neural tensor / structured-byte observation format and integrity adapter. Do not impose its zero-float profile on unrelated targets. |
| **Virtual-Layer-Observer** | Observe, read, translate and explore across web, Signal8, model, multimodal and binary surfaces; uncertainty and sheaf-conflict preservation. | Multi-source acquisition and observer orchestration. Convert observations into source-linked evidence, not unqualified semantic truth. |
| **V.I.P** | Intention-conditioned procedural geometric model synthesis, append-only reflection, hypothesis/certification separation and changing Ground/Intention revisions. | Candidate-model generation and intention/reflection interface. All generated models enter as hypotheses until an independent proof gate admits them. |
| **FileVisor** | Headless I/O over remote address spaces, virtual resource handles, streamed reads, retained observations and resumable verified sessions. | Remote source adapter and checkpoint/revalidation provider. A checkpoint records verified lineage; it must not imply that remote bytes were silently copied or remain available. |
| **Structural-Vision** | Modality-aware observation units, relations, shared structural representations, prediction residuals, uncertainty and active attention. | Primary observer family for web, images, documents, tables, video and byte streams. Preserve modality-specific geometry and source links. |
| **Algosolve** | Geometry- and invariant-aware solver routing, exact algebraic reductions, native kernels and independently checked witnesses. | Solver/decision realizer and counterexample-witness verifier for supported problem classes. Route by declared problem structure, not opaque confidence. |
| **I_Star** | Exact non-Abelian binary icosahedral algebra, control-plane composition, reversible rollback and associative monoid lifting. | Specialized exact algebraic control and composition realizer. Use only where the target's operation semantics admit the relevant algebra. |
| **S.A.V.C.E** | Physical-wave and substrate experiments, event-driven mismatch gating, fixed-point/zero-float execution and hardware-oriented proofs. | Sensor/physical proof and low-level implementation adapter. Keep physical measurements, simulation, and compiled hardware claims distinct. |
| **In-Formation-Space** | Open-ended collaborative exploration, portable information-flow artifacts, explicit uncertainty and durable lineage. | Research memory and experiment interchange. Every promoted artifact should carry its origin, assumptions, status and next falsifiable question. |
| **Navigable-Compute** | Intention-shaped proof routes, qualified execution lanes, proof envelopes, cost-aware routing and coalescent discoveries. | Route planner over admitted model/realizer/proof combinations. Record full costs and preserve the proof dependencies behind a selected route. |
| **Virtual-Layer-Dynamics** | Consolidation of E-CPU, VGI, virtual processor and IFS concepts into Grounds, runtimes, neural model access and persistent computation. | Major upstream source of reusable runtime and system contracts. Prefer its stable interfaces over recreating overlapping services here. |
| **P-NP** | Representation-sensitive complexity experiments, obstruction atlases and explicit accounting for complete uniform computation. | Complexity and resource-accounting research partner. Never infer a complexity-class result from a faster finite benchmark or a restricted language. |
| **VL-Math** | Mathematical operations, theorem development and structural/observer algebra. | Formal semantics and theorem-to-utility source. Promote only claims with stated domains, hypotheses, proof artifacts and executable consequences. |

## 4. Proposed layered architecture

### Layer A — Intention and acquisition

**Inputs:** task intention, target identity, source revision, permissions, cost ceiling, freshness requirements.

**Sources:** The Virtual Layer, In-Formation-Space, V.I.P, Navigable-Compute, FileVisor.

The acquisition planner chooses what must be observed, at what resolution, and at what cost. It must be able to return *insufficient evidence* rather than forcing a complete capture. FileVisor-backed observations should remain streamed unless a user or contract explicitly requests retained artifacts.

### Layer B — Observers and evidence

**Sources:** Structural-Vision, Virtual-Layer-Observer, R-CPU, VL-I, VL-64, VLD-Genomic-Algebra.

An observer declares its input domain, projection, units, provenance, uncertainty, and scope. Different observers may see different aspects of the same target. Their outputs are evidence records, not automatically a single merged truth.

A shared observation envelope should carry at least:
- target and source revision;
- observer identity, version and configuration digest;
- source span / byte range / region / time interval;
- raw observation digest and optional retained artifact reference;
- normalized observation value and declared units;
- uncertainty and calibration metadata where applicable;
- claim status: observed, inferred, predicted, verified, contradicted, or unknown;
- acquisition authority and freshness;
- parent evidence and transformation lineage.

### Layer C — Ground and candidate model formation

**Sources:** E-CPU, Virtual-Ground-Interpreter, vDNA-Lang, VL-Math, V.I.P, In-Formation-Space.

The existing `FiniteSystemGround` remains one Ground class, not the universal Ground. Introduce typed Ground adapters for finite deterministic, finite relational, byte-law, algebraic, signal, structural, neural and remote-resource descriptions.

Model families must remain plural. A byte recurrence, a symbolic transition relation, a geometric orbit, a trained neural model and a physical channel model are not interchangeable. Each model declares:
- its domain and admitted inputs;
- state and transition representation;
- assumptions and invariants;
- whether it is exact, bounded, approximate, stochastic, partial or heuristic;
- the evidence that fitted it;
- the evidence reserved for independent validation;
- known failure modes and resource envelope.

V.I.P or learned synthesis may propose candidate models, but cannot write its own predictions into the target Ground as observations.

### Layer D — Realization and execution

**Sources:** VL-K, VL-64, vDNA-Lang, I_Star, R-CPU, VL-I, Algosolve, existing microVM/6502 adapters.

A model may have several realizers. Realizers should be replaceable behind a semantic contract:
- Python reference;
- data-only Genome interpreter;
- bytecode / microVM;
- native C / WASM;
- exact algebraic navigator;
- neural layer executor;
- physical signal pipeline;
- external or remote interpreter.

Execution must declare limits before work begins. A realizer's internal success is not evidence of target equivalence. It creates a result to be compared.

### Layer E — Verification, correspondence and theorem promotion

**Sources:** VL-Math, SAVCE, Algosolve, P-NP, Navigable-Compute, VL-64, I_Star.

The existing receipt and correspondence model is the anchor. Extend it with typed proof envelopes that distinguish:
- identity/integrity checks;
- invariant preservation;
- held-out prediction;
- independent realizer agreement;
- finite correspondence or bisimulation-like checks;
- algebraic theorem application;
- resource/cost measurements;
- physical calibration and uncertainty bounds;
- formal proof and its exact assumptions.

A theorem-backed optimization should become a utility only after its preconditions can be checked at runtime and a reference path remains available. Report measured speedup separately from proof status.

### Layer F — Persistence, recovery and continuation

**Sources:** E-CPU, FileVisor, RAI, Virtual-Layer-Dynamics, In-Formation-Space.

Persist intent revisions, Ground revisions, evidence catalogues, model digests, realizer identity, committed operations, delivered outputs and resumable positions. Preserve the distinction between:
- replaying a committed result;
- redelivering an undelivered result;
- re-reading a source;
- revalidating a changed source;
- recomputing an uncommitted operation.

Recovery must never repeat a committed external effect merely because delivery failed. A resumed model must know which source evidence is still valid and which must be reacquired.

## 5. Cross-cutting invariants

These are integration constraints, not optional style preferences.

1. **Evidence provenance:** every accepted claim points to the observation, source, transformation and version that support it.
2. **No epistemic promotion by convenience:** fitted, predicted, generated, cached or replayed data does not become observed merely because it is available.
3. **Partiality is explicit:** unknown rows, unobserved regions, incomplete source reads and unresolved model families remain unknown.
4. **Contradictions survive:** conflicting evidence is retained and made inspectable; it is not averaged away or overwritten.
5. **Observer-relative equivalence:** two states equal under one observer may differ under another or after an action.
6. **Authority is orthogonal:** proof of a transition does not grant permission to perform it; receiver-owned admission remains external to model inference.
7. **Integrity is not authenticity:** a digest binds bytes; it does not authenticate the observer or authorize a source.
8. **Exactness is local:** zero-float, fixed-point, modular, finite-state or algebraic guarantees apply only to the declared representation and domain.
9. **Resource accounting is complete:** include acquisition, model construction, proof, compilation, execution, persistence and recovery costs.
10. **Independent references remain independent:** adapters must not compare an implementation against a reference that simply calls the same implementation.
11. **Source authority is preserved:** remote source bytes remain authoritative; derived structure links back to exact source spans and revisions.
12. **No broad legacy deletion:** quarantine or replace only after unique concepts, tests, receipts and provenance have been preserved.

## 6. Recommended integration sequence

### Stage 1 — Establish a shared interchange envelope

Define versioned, data-only schemas for:
- `ObservationEnvelope`;
- `GroundEnvelope`;
- `ModelEnvelope`;
- `RealizerDescriptor`;
- `ExecutionReceipt`;
- `CorrespondenceReport`;
- `RecoveryCheckpoint`.

Reuse the existing kernel and trace digest primitives where semantics match. Do not force every external project's native schema to change; write adapters at the boundary.

**Acceptance:** round-trip fixtures from at least three distinct repositories; canonical serialization; schema-version rejection; provenance preserved; no hypothesis silently promoted to evidence.

### Stage 2 — Bring in independent model classes

Prioritize:
1. VL-64 affine/cycle and byte Ground adapters;
2. VGI signal-valued task IR and three-valued guards;
3. vDNA-Lang data-only Genome import;
4. Structural-Vision observation projection;
5. R-CPU measured-signal observations.

**Acceptance:** one target represented by two distinct model classes and at least two independent realizers, with explicit limits and a correspondence report.

### Stage 3 — Add intention-shaped acquisition and active discrimination

Compose passive observer selection with active finite-hypothesis probes. Use Navigable-Compute's route-cost ideas without treating its route score as semantic proof. FileVisor should supply range reads and source revalidation rather than bulk materialization.

**Acceptance:** planner chooses a discriminating observation under a declared budget; it can return unresolved; observations are independently supplied and append-only.

### Stage 4 — Promote mathematical operations into executable utilities

Mine VL-Math, I_Star, SAVCE, Algosolve and VL-64 for operations with explicit preconditions. For each candidate:
- state the theorem or empirical law;
- encode the domain and preconditions;
- implement a slow/reference route;
- implement the optimized route;
- compare outputs on exhaustive small domains and generated boundary cases;
- emit a proof/benchmark receipt;
- refuse optimization when assumptions fail.

**Acceptance:** at least one useful operation has independently checked semantics, bounded resource claims and a measurable advantage on a declared workload.

### Stage 5 — Durable execution and recovery

Bridge E-CPU and FileVisor's commit/delivery and source-revalidation distinctions into Intelligent Emulation traces and checkpoints.

**Acceptance:** restart after commit but before delivery returns the prior result without repeating the operation; source revision changes trigger revalidation; checkpoint integrity and authority are independently checked.

### Stage 6 — Consolidate interfaces, not implementations

After the adapters prove useful, select stable contracts for Virtual-Layer-Dynamics integration. Keep specialized engines in their home repositories unless moving them materially improves correctness, reproducibility or operational cost.

**Acceptance:** documented dependency direction, versioned adapter contracts, no circular imports, and a minimal core that can run without optional ecosystem dependencies.

## 7. First concrete experiments

1. **One microVM, many descriptions:** represent the existing microVM as a finite Ground, Genome, VL-64 byte Ground and VGI-style typed operation model. Compare each against the existing independent reference and 6502 macro-step adapter.
2. **One stream, multiple observers:** feed the same captured byte/document/image-derived fixture to Structural-Vision-style structural observations and byte observers. Measure which observer distinctions are task-sufficient; do not collapse their outputs.
3. **One physical signal, two models:** use R-CPU's simulated and measured channel observations to form a bounded signal Ground and a separate statistical candidate. Verify refusal under uncertainty and preserve calibration lineage.
4. **One theorem, two realizers:** select a VL-Math or I_Star exact composition law; implement a simple reference and an optimized navigator; compare exhaustively on a small domain before benchmarking.
5. **One interrupted remote task:** model FileVisor's source revision, range observations, operation commit and delivery state. Verify restart, revalidation and no duplicate effect.

## 8. What should not happen

- Do not import all 20 repositories as runtime dependencies.
- Do not replace the Ground/evidence architecture with one universal neural or geometric model.
- Do not let a synthesizer certify its own candidate.
- Do not equate a matching finite trace with future equivalence.
- Do not use hash chains as substitutes for identity, signatures or receiver authority.
- Do not require every subsystem to use zero floating point; require exact arithmetic only where the model's proof contract demands it.
- Do not silently materialize FileVisor sources or confuse a checkpoint with retained source data.
- Do not declare complexity-class consequences from empirical acceleration.
- Do not delete old experiments merely because their implementations are superseded.

## 9. Immediate next build

The next implementation should be a small **interoperability layer**, not a large rewrite:

1. define immutable `ObservationEnvelope` and `ModelEnvelope` data classes with canonical digests;
2. define an adapter protocol that returns source-linked evidence and explicit unsupported/unknown outcomes;
3. add one VL-64 affine Ground adapter and one VGI signal-task adapter;
4. test that predictions remain hypotheses until independently observed;
5. add a correspondence fixture showing two distinct model classes realizing the same bounded target;
6. record the route, cost, proof scope and unresolved obligations in a durable integration receipt.

This gives the ecosystem a shared seam while leaving each repository free to develop its own mathematics and realizers.


## 10. Current semantic-transition integration (2026-12-21)

The latest 8-bit build turns several cross-repository ideas into one tested
prediction lifecycle:

- **In-Formation-Space / Structural Vision:** the shared exact structural
  evidence package is consumed by `structural_lane_evidence.py` and
  held-out lane analysis. Its finite-window rank and innovation witnesses
  describe observed byte-lane dependence without claiming future invariance.
- **VL-Math:** the transition evidence ledger preserves neither,
  support-only, refutation-only and conflict states. A model disagreement is
  kept distinct from evidence about the actual target.
- **Virtual Ground Interpreter:** semantic execution is admitted only from a
  trusted source projection. Unsupported operations and observed refutations
  invalidate that trust rather than silently promoting predictions to facts.
- **E-CPU / FileVisor:** the full-state adapter binds the prediction to the
  complete source-state and program digests, verifies the static program image,
  and retains out-of-projection writes. Recovery must resume from the same
  verified source frontier, not from a guessed local copy.
- **VL-64 / R-CPU / VL-K / VL-I / vDNA-Lang / VLD-Genomic Algebra:** these
  remain the natural next realizer families for transferring the same
  source-bound transition contract beyond the current 6502 instruction set.
- **V.I.P / SAVCE / i_star / Navigable-Compute:** these are the next
  observation-selection and navigation targets. The current work establishes
  a reliable transition substrate on which to test when additional state
  should be observed, retained or discarded.

The new memory-transform workload combines carry-dependent arithmetic,
read-modify-write operations and branches. It exposed an unsafe composition
policy in which semantic results could be propagated from an ungrounded
source. The revised trust-gated policy reached 100% composed changed-lane
accuracy across 12 linear, Fibonacci, scatter and memory-transform variants.
See [the benchmark report](SEMANTIC_TRANSITION_BENCHMARK.md) for provenance,
per-variant metrics and limits.
