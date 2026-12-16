# Intelligent Emulation Revival — VL-era intention audit

**Branch:** `revival/vl-era-intention-audit`  
**Baseline:** `main` at `3377cda8a1f31de5a1a9252dacd83b3c7b8600a7`  
**Audit date:** 2026-12-16  
**Status:** inventory and architecture audit in progress; no runtime behavior changed by this document.

## Governing rule

Preserve the intention of every script; reconsider the representation, execution model, evidence model, memory model, and recovery model used to achieve it.

This is not a rewrite based on age. The repository contains useful work at many abstraction levels. Newer Virtual Layer research should be treated as a source of stronger primitives and compositions, not as a mandate to replace working code indiscriminately.

## Baseline inventory

The default-branch tree at the baseline commit contains 725 tracked files, including 416 Python files. The Python inventory is distributed as follows:

| Area | Python files | First audit question |
|---|---:|---|
| A_Infra | 114 | Can the infrastructure be compiled from typed intentions, capability grounds, and recoverable operation graphs? |
| RAI | 82 | Can autonomy become evidence-bounded, intention-relative, and resumable rather than loop-centric? |
| VL_Dev Folder | 66 | Which prototypes contain reusable operators, and which are superseded implementations? |
| intelligent_emulation | 33 | Can the emerging kernel become the common typed contract for the rest of the repository? |
| tests | 30 | Do tests establish invariants, recovery properties, and cross-implementation correspondence? |
| General Bit Predict | 13 | Can predictors become observers and action selectors with explicit uncertainty and ground? |
| Intelligent Emulator | 12 | Can manifold, hypervisor, and refinement ideas become a qualified architecture family? |
| 8bit Predict | 11 | Can byte-level prediction compose with active sensing and structural observation? |
| Remaining CPU-width, channel, continuity, procedural, API, use-case and x402 areas | 45 | Can width/device-specific code become registered host realizers over a shared intention protocol? |

This is a path-level inventory, not a claim that all 416 scripts have been semantically reviewed. Every Python file, plus non-Python workflows, manifests, tests, and operational entrypoints, remains in scope.

## Newer research with immediate leverage

The following source projects were inspected at repository-tree and selected source/documentation level. Their ideas are candidates for adaptation; runtime equivalence and hosted workflow success must be separately qualified.

### E-CPU: internet as a native computational environment

Relevant milestones include INTERNET-005/006/007, native online DAGs, partial frontiers, intention ingress, observer-path joins, and navigable computation recovery.

Useful invariants to import:
- A finite intention is durable independently of the worker process.
- The computation DAG is native state, not a shadow scheduler.
- Each node has exact identity, typed dependencies, and an admitted operator.
- Only the next ready frontier is executed per quantum.
- A worker may repeat a pure observation after a crash, but accepted semantic effects are not repeated.
- Checkpoints bind the DAG snapshot, prior digest, revision, and exact Git blob identity.
- An online observation is not evidence of physical network carrier attestation.
- A manifest cannot grant itself new execution authority.

This directly informs A_Infra operation graphs, task translation, autonomous scanning, byte runtimes, RAI handoff, and all long-running experiments.

### Structural Vision: active observation, not passive feature extraction

Relevant capabilities include structural memory, shared structural state, model grounds, finite observers, affine and polynomial observer refinement, nonlinear observer cuts, attention, acquisition, and explicit data grounds.

Useful invariants to import:
- Distinguish represented structure from the evidence of a particular observation.
- Preserve partial observations as partial; never silently promote a prefix into a complete source.
- Choose observations relative to a declared intention and its unresolved distinctions.
- Separate candidate models from confirmed observations.
- Treat a model/decoder as a qualified realizer, not an intrinsic property of the bytes.
- Retain structural memory and revision identity without forcing full materialization.

This is relevant to byte/bit prediction, image and text interpretation, model ingestion, atlas generation, and the older manifold and feature systems.

### VL-64: universal byte grounds and intention-driven execution

The universal byte-ground contract distinguishes byte representation, typed interpretation, prediction, realization, and independent verification. Goal-directed navigation selects only host-installed, qualified pure operators. Missing or incomparable costs are not treated as zero.

This provides a route to unify the width-specific CPU emulators, byte channel, GPU/FPGA prototypes, generic bit predictors, and external data adapters without claiming that arbitrary bytes are executable semantics.

### VL-I and In-Formation-Space: adaptive observer and relational cognition

The newer work contributes adaptive observer navigation, future observer quotients, retained trajectory grounds, nonlinear observer refinement, intention state spaces, multifield grounds, structural construction memory, causal reconstruction, intention transit, and proof-attention.

Important design implications:
- Keep alternative explanations as alternatives; do not flatten AND/OR structure.
- Distinguish proposed transitions from observed or elaborated transitions.
- Preserve causal order, local clock coordinates, scheduler order, and wall time as separate domains.
- Allocate observation by expected frontier reduction under explicit cost and admissibility.
- Use relational and multifield descriptions where a single scalar feature loses the distinctions needed for action.

### VL-K and Virtual Ground Interpreter

Kernel intention ABIs, driven/composite/dependency grounds, structural files, coordinate grounds, invariant ledgers, and versioned ground migration are relevant to making the old code modular without erasing its operational lineage.

## Current kernel: existing foundations to preserve and deepen

The `intelligent_emulation/` package already contains 33 Python files and 30 directly corresponding tests. Its existing design is a useful starting point, not a reason to stop at adapter-level integration.

| Existing module | Existing intention | VL-era enhancement direction |
|---|---|---|
| `kernel.py`, `model.py`, `interchange.py` | Canonical state, typed models, evidence interchange | Stable cross-repository intention/ground/operation ABI; schema evolution and explicit trust scopes |
| `active_ground.py` | Distinguish finite candidate transition models with bounded probes | Observer-family and nonlinear/multifield hypothesis support; adaptive probe frontier; preserve candidate/observation boundary |
| `range_first_sensing.py` | Plan exact byte ranges for regions and trajectories | Feed plans from Structural Vision attention and VL-64 intentions; add evidence-aware adaptive refinement and cost accounting |
| `observer_quorum.py` | Evaluate independent observer receipts and select admissible inquiry | Add explicit temporal provenance and observer-family correspondence; ensure transport identity and independent modality are not conflated |
| `structural_memory.py` | Retain structural state | Integrate versioned grounds, partial-ground migration, and recoverable in-transit memory |
| `trace.py`, `trace_ground.py` | Record and ground execution traces | E-CPU DAG node identities, event lineage, causal clocks, and replay-versus-reobserve semantics |
| `recovery_adapter.py`, `ecpu_checkpoint_adapter.py` | Bridge recovery/checkpoint formats | Adopt navigable computation checkpoint envelope, exact ready frontier, and idempotent delivery ledger semantics |
| `structural_vision_adapter.py`, `external_ground_adapters.py` | Import external observation grounds | Shared observer ABI, partial-ground completeness, source revision, and provenance-preserving translation |
| `byte_language.py`, `genome.py`, `vdna*`, `gtn*`, `relational.py` | Encode and compose operations/structures | Intention-compiled operation grammar with typed relational composition and qualified realizers |
| `microvm.py`, `cpu6502_adapter.py`, correspondence modules | Execute and compare emulated CPU behavior | Architecture-family grounds, differential observer receipts, reversible instruction semantics where applicable |
| `measurement.py`, `observer_quotient.py` | Measure and quotient observable behavior | Intention-relative sufficiency, nonlinear observer refinement, temporal and cost-domain correctness |

## Cross-repository composition hypotheses

These are build hypotheses, not yet verified results.

1. **Intention-compiled emulation:** translate a requested result into a typed operation DAG; bind every node to an installed realizer, a Ground precondition, a bounded cost, and a verifier.
2. **Observation-first execution:** use Structural Vision / VL-I to determine what must be observed before selecting a CPU, byte, model, or network operator.
3. **Range-first remote emulation:** let FileVisor or an E-CPU internet operator supply only the byte regions required by the active observer; retain revision-pinned observation receipts rather than downloading whole sources.
4. **Architecture-family emulation:** use VL-I architecture survey and VL-64 architecture grounds to represent families of machines and select a qualified emulator/decoder based on observed behavior.
5. **Recovery-native experiments:** store the operation DAG, evidence catalogue, temporal provenance, and execution ledger in one versioned checkpoint envelope; distinguish replaying a committed result from repeating an uncommitted pure observation.
6. **Relational instruction formation:** use byte language, vDNA, GTN/GTNS, R-CPU and the Virtual Layer's role/relation composition as candidate instruction-forming systems, but require typed preconditions, bounded execution, and independent result evidence.
7. **Predictive observer fleet:** specialize predictors for different distinctions, then join their outputs only through explicit observer identity, fault-domain, modality, and source-revision contracts.
8. **Adaptive resource allocation:** rank admissible probes by intention-relative frontier gain and comparable measured cost; never let an estimated score become evidence or execution authority.

## Audit protocol: every script gets an intention record

For each executable file, workflow, and operational entrypoint, record:

- **Identity:** path, revision, entrypoint, imports, callers, workflow triggers.
- **Intention:** the problem it was meant to solve, inferred from code/tests/docs and marked uncertain when not explicit.
- **Inputs and outputs:** schemas, side effects, persistent state, external services.
- **Current invariants:** behavior actually enforced by implementation and tests.
- **Evidence:** tests, fixtures, experiment reports, live workflow receipts; distinguish each.
- **VL correspondences:** specific newer modules or experiments that can strengthen it.
- **Opportunity class:** preserve, adapt, compose, consolidate, supersede, or retire (retirement requires evidence that no unique intention remains).
- **Proposed change:** smallest useful change, expected benefit, failure modes, migration path.
- **Acceptance:** focused tests, regression tests, replay/recovery tests, and where relevant live qualification.

No script is to be rewritten solely because it is old, stylistically inconsistent, or duplicated in name. Similar-looking implementations may encode different assumptions or operating domains.

## Execution sequence

### Stage 1 — exhaustive intention inventory
- Enumerate all Python files and all non-Python execution surfaces.
- Build import/call/workflow dependency graph.
- Inspect each script and its tests, not just directory names.
- Produce a per-script intention ledger and confidence score.
- Identify orphaned, duplicated, shadowed, and workflow-only code.

### Stage 2 — contract and invariant convergence
- Define a common intention, Ground, observation, operator, capability, result, receipt, temporal frame, and checkpoint vocabulary.
- Identify which existing modules already satisfy each contract.
- Add adapters only where translation is needed; avoid a parallel duplicate kernel.
- Establish schema compatibility and version migration tests.

### Stage 3 — vertical slices
Prioritize by reuse and leverage:
1. A_Infra operation graph + task translation + byte task runtime.
2. RAI continuity, handoff, checkpoints, and recursive policy.
3. CPU-width and byte predictors, with architecture-family grounds.
4. General Bit Predict, geometric ISA, holonomy, and reservoir/channel experiments.
5. Intelligent Emulator manifold, hypervisor, and recursive refinement.
6. VL continuity, C_AGI, CHIP, CPU/GPU and procedural architecture prototypes.
7. External service, funding, x402 and agent-market systems, with strict capability/evidence boundaries.

### Stage 4 — validation and convergence
- Run focused tests before and after each change.
- Run the full test suite after coherent integration groups.
- Add property-based, differential, metamorphic, and crash/restart tests where suitable.
- Preserve benchmark baselines and report measured gains rather than assumed gains.
- Compare behavior across independent implementations where possible.
- Keep uncertain or unverified claims explicitly marked.

## Safety and trust boundaries

- A source manifest expresses intention; it does not authorize new operators.
- A Ground is not a proof of the truth of every interpretation attached to it.
- A local replay is not independent verification of a remote source.
- A digest is an integrity identifier, not an authenticated signature.
- A prediction is not an observation; an observation is not execution authority.
- An adapter is not a claim of semantic equivalence.
- A checkpoint restores declared state, not original network connections or unavailable external resources.
- External side effects require explicit capabilities, idempotency/reconciliation, and separate authorization.

## Immediate next work

1. Complete source-level review of the current kernel modules and their tests.
2. Inspect the full A_Infra and RAI entrypoint graph, prioritizing operation graph, task translation, byte runtime, post-ground compute, continuity and checkpoint modules.
3. Build the per-script intention ledger from the full repository inventory.
4. Implement the first cross-cutting vertical slice only after the relevant contracts and existing tests are understood.

**This document is an audit charter and initial map. It does not claim that the full repository has already been reviewed or that the proposed enhancements have been implemented.**
