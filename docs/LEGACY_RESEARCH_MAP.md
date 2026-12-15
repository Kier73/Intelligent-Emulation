# Legacy research map and disposition

**Audit date:** 2026-12-15  
**Purpose:** organize the repository by the capability each historical experiment was trying to establish.

This is a conceptual and source-level triage, not a claim that every listed subsystem has been exhaustively executed. The repository contains hundreds of files and several overlapping generations of experiments. The correct unit of preservation is the useful idea plus its evidence, not the directory or original implementation.

## Disposition vocabulary

- **Retain as a reference:** useful working implementation, preserved as an oracle or regression fixture.
- **Adapt:** useful mathematics or code, but its interface or assumptions need revision.
- **Rebuild:** important concept whose current implementation is too conceptual, fragile, or coupled to unrelated scaffolding.
- **Quarantine:** preserve for research history, but do not make it a dependency of the supported runtime.
- **Retire:** remove only after proving it is redundant and preserving any unique evidence. No broad deletion is authorized by this map.

## Repository-level finding

The historical repository has several different answers to "what is an emulator?":

- an instruction-set interpreter that reproduces a known CPU;
- a byte-lane predictor that extrapolates observed state;
- an algebraic orbit navigator that attempts to replace sequential execution;
- a neural model trained on execution traces;
- a structural/geometric embedding of states and operations;
- a synthesizer that attempts to turn program descriptions into hardware fabrics;
- an agent/organism that discovers and invokes capabilities.

These are not one algorithm. They are different model classes, observers, realizers, and orchestration layers. The revival should make those differences explicit and allow them to cooperate.

## Historical subsystem map

| Area | Original ambition / useful contribution | Main limitation to address | Disposition |
|---|---|---|---|
| `8bit Predict/` | 6502 instruction execution, memory/register snapshots, byte recurrence prediction, linear/Fibonacci/scatter experiments | Per-byte independent fits miss shared control, carries, instruction boundaries and conditional writes. S³ proximity and Feistel round trips do not establish CPU semantic equivalence. | Retain the 6502 implementation as a reference target; adapt trace acquisition; rebuild prediction as a structured multi-lane model. |
| `16bit Predict/` | 65816 state prediction and wider instruction-level dynamics | Must establish real adapter fidelity, width semantics, bank/address modes, and independent oracle coverage before promotion. | Adapt as a later ISA target. |
| `32bit Predict/` | RV32I emulation/prediction with Unicorn-backed reference | Separate ISA correctness from prediction quality; pin reference versions and instruction coverage. | Retain oracle adapter; rebuild common ISA interface. |
| `64bit Predict/` | x86-64 Unicorn execution and qword prediction | x86 state and memory semantics are much richer than one qword recurrence; syscall, exception and concurrency scope must be explicit. | Retain as a reference adapter; stage coverage by declared instruction subset. |
| `256bit predict/` | EVM-style 256-bit arithmetic and execution | Distinguish arithmetic width from machine semantics, gas, storage, call context and transaction effects. | Adapt as a domain-specific virtual machine model. |
| `2048bit predict/` | Very wide arithmetic and thermal/physical x86 hypotheses | The label does not itself identify a grounded machine model; physical interpretation needs independent measurements and calibration. | Quarantine as exploratory model class. |
| `General Bit Predict/` | Generalized modular recurrences, orbit keys, geometric ISA, bifurcation, holonomy, holographic heap, atlas execution | Some modular solvers use invalid pivot fallbacks; extrapolation claims need full recurrence checks, uniqueness and held-out evaluation. Complexity claims must count model discovery and memory. | Preserve exact algebraic primitives; rebuild around explicit law domains, witnesses, and costs. |
| `VL_Continuity/` | Byte language model, S³/Feistel coordinates, temporal daemons, living map, branchable observer | Geometric distance is a retrieval or routing feature, not semantic equality; finite ground recovery does not prove arbitrary future states. | Adapt coordinate and branching ideas as observer adapters; separate geometry from semantics. |
| `Intelligent Emulator/` | Dynamic Hardware Synthesis, neural byte models, manifold construction, recursive refinement and self-reification | Strong conceptual coupling to working-directory imports and A_Infra; generated/synthetic traces can be mistaken for independent evidence; CKA or similarity is not behavioural equivalence. | Rebuild as optional model-learning and synthesis backends with isolated dependencies and independent validation. |
| `Procedural Architecture Generation/` | Codonic I/O and procedural byte-latent architecture generation | Research vocabulary and source generation need a precise executable contract, bounded search, deterministic artifacts and independent checks. | Rebuild selectively after the Ground and model correspondence interfaces exist. |
| `Math Exploration/` | Algorithm/logic factory, theorem-class index, structural equivalence witnesses and replayable receipts | Strong foundation, but each theorem lane must state exact assumptions, proof scope, and whether evidence is formal or bounded empirical. | Adapt as the exact-law library and correspondence witness registry. |
| `RAI/` | Recursive continuity, byte substrate, world-model aperture, operation registry, proof receipts, checkpoint ladder | Broad autonomy and self-modification exceed the narrow emulation engine; model proposals, training data and trusted operations need separate admission. | Preserve as a research client and optional refinement orchestrator; do not couple its autonomy loop to the core. |
| `A_Infra/` | AgentMachineAPI, capability atlas, virtual-layer service, byte task runtime, cell surface and scheduled organism | Product/API discovery and economic automation are not emulation semantics. Some runtime surfaces rely on recovered bytecode and external service policy. | Keep agent/product orchestration at the boundary; isolate automatic action from model execution. |
| `VL_Dev Folder/` | CPU/GPU full prototypes, C_AGI synthesis and chip/WASM bridges | Several implementations are parallel full-stack experiments; capabilities and dependencies differ. | Mine for reusable realizer adapters after isolated test and interface audit. |
| `Byte Channel/` | Reservoir byte interpretation, living atlas projection and compressed theory | Needs exact mapping from observed carrier to inferred state and clear uncertainty. | Adapt as an acquisition and latent-state research lane. |
| `Chaotic CPU/` | Chaotic recurrence and CPU-like computational dynamics | Distinguish deterministic chaos, pseudo-randomness, noise, and observer limitations; prove each transition law independently. | Keep as a dedicated model class, not the default explanation of all traces. |
| `MathByte Structure Docs/` | Broad library of operations and algorithms expressed as byte-native structures | A catalogue of equations is not yet a typed executable language or proof library. Some entries need formal review and reference vectors. | Rebuild as a versioned operation registry with type, domain, semantics, cost and proof fields. |
| `Use Case/` | Application of lattice and physical models | Domain-specific assumptions and calibration should be explicit. | Keep as application experiments using the common Ground protocol. |

## Newer repository resources to adopt

The newer repositories provide several capabilities that the historical code was attempting to develop independently.

### Structural Vision

Use its versioned SourceRef, RepresentationRef, GroundSpec, ObserverIntention, ResourceVector, RealizerSpec and ObservationReceipt concepts as the reference contract vocabulary.

Particularly important: source scope distinguishes complete objects, verified ranges, observed ranges, partial captures and synthetic fixtures. A partial capture must not be promoted to a complete target description.

Its finite, affine, weighted and polynomial observers are candidate observer backends. The polynomial Koopman observer is especially interesting because it constructs an exact finite feature-space realization over a declared finite field without enumerating the entire state space, subject to explicit budgets.

### VL-Math and Virtual-Layer-Dynamics

Use the observer algebra, products, coarsenings, quotients, refinement, time-varying observers, and four-valued evidence algebra.

The key architectural consequence is that an observer is a first-class abstraction, not merely a function used to print state. Observer equivalence and transition congruence become testable mathematical properties.

### In-Formation-Space

Use transition congruence, model recovery independent verification, intervention/transition conformance, hypothesis revision, heterogeneous evidence accumulation and GTN Forge lineage.

The transition-congruence rule is especially important: states that currently look the same cannot be merged unless their future transitions remain equivalent under the relevant actions. The new finite Ground module is a first local implementation of this idea.

### E-CPU

Use execution receipts, immutable operation identity, computation DAGs, checkpoint composition, reliable-channel cursors, recovery lineage, and the distinction between a committed operation and delivery of its result.

An emulation driver must be able to resume analysis or execution without confusing replay of a receipt with re-execution of an operation.

### Navigable-Compute

Use observer-native finite algebra and verified quotient representations as a possible compiled realizer for suitable finite grounds. It is not a universal replacement for a general interpreter; it is a specialized backend when its admitted algebra and proof obligations fit.

### FileVisor

Use remote source handles, revision pins, bounded reads, observation receipts and resumable interpretation. This allows emulation to work on remote information without requiring every source to be downloaded in full.

### V.I.P and R-CPU

Treat the flat-gauge sheaf and quaternion/vibration work as specialized geometric and physical substrate research. They may provide useful coordinate systems, transport operations or alternative realizers, but their geometry must be connected to observable system behaviour through explicit maps and tests.

## What should become the supported core

The supported core should remain small and dependency-light:

1. canonical Ground and source identity;
2. observer and observation contracts;
3. evidence accumulation with unknown and conflict;
4. transition models with explicit determinism/partiality;
5. observer quotient and correspondence witnesses;
6. bounded execution and independent comparison;
7. trace/receipt and recovery interfaces;
8. model-class and realizer registries.

Everything else can remain an optional backend, adapter, experiment or client.

## Important conceptual corrections

### A byte stream is not automatically a language

Bytes become a candidate language only after boundaries, roles, state dependencies, action semantics and predictive relations are discovered and validated.

### A recurrence is not automatically a system emulator

A recurrence can predict a projection or one state lane. A full emulator must account for all state components that influence future observable behaviour, or declare the missing components outside its scope.

### A geometric embedding is not automatically an equivalence

Nearby coordinates can suggest retrieval or a hypothesis. Equivalence requires a witness that preserves the relevant relations and survives independent replay.

### Synthetic agreement is not independent confirmation

A model trained on traces produced by its own realizer can reproduce the realizer's behaviour. It does not independently establish fidelity to the original target. Keep source traces, training traces, generated traces and independent oracle traces separately identified.

### Exactness is always scoped

An exact finite-state quotient is exact for its declared states, actions, observers and evidence. It says nothing automatically about omitted states, unseen actions, other versions or future external conditions.

## Refactor policy

- Preserve original files and unique experiments until their claims and outputs have been inventoried.
- Do not make the old neural, geometric, hardware, RAI or economic scaffolds mandatory dependencies of the new core.
- Replace working-directory path mutation with package boundaries and explicit adapter registration.
- Keep each model class in an isolated optional package where practical.
- Require independent oracle tests before promoting an emulator backend.
- Keep historical experiment reports, but label their evidence scope and assumptions.
- Consolidate duplicate implementations only after behaviour has been compared and the unique capability has been preserved.
