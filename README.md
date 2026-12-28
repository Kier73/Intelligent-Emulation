# Intelligent Emulation

**Intelligent Emulation** is being revived as a focused system-emulation driver for the Virtual Layer.

Its central task is to construct operational models of systems at their natural abstraction level, execute those models, compare behaviour with observations or independent references, and refine the model while preserving evidence.

The project contains several generations of experiments. The supported execution core lives in `intelligent_emulation/`; the older CPU, byte-daemon, geometric, BLT, RAI, and Cell-0 work remains available as research material and adapter candidates. The original research ambition takes precedence over preserving historical implementation choices.

## Current direction

1. **Describe** a system: state, operations, boundaries, observations, and invariants.
2. **Execute** a bounded model under an explicit contract.
3. **Record** each accepted or rejected transition in a digest-bound receipt chain.
4. **Compare** predicted behaviour against held-out observations or an independent implementation.
5. **Refine** the model only when evidence identifies a missing distinction.

The first kernel is intentionally small and deterministic. A tiny 8-bit virtual machine now runs through it in structured-instruction and byte-addressed bytecode forms, with deterministic memory-mapped I/O and instruction-by-instruction comparison against independent reference interpreters. This is a bounded demonstration, not a claim that arbitrary unknown systems can be emulated automatically. The kernel does not execute untrusted Python handlers in a sandbox.

## Quick start

```python
from intelligent_emulation import (
    Invariant, Operation, SystemDefinition, run_program,
)

counter = SystemDefinition(
    system_id="counter",
    version="1",
    initial_state={"value": 0},
    operations={
        "add": Operation(
            "add",
            lambda state, args: {
                "value": state["value"] + int(args["amount"])
            },
        )
    },
    invariants=(
        Invariant("nonnegative", lambda state: state["value"] >= 0),
    ),
)

final_state, receipts = run_program(
    counter,
    [("add", {"amount": 4}), ("add", {"amount": 6})],
)

assert final_state.data["value"] == 10
assert all(receipt.committed for receipt in receipts)
```

## Bit-prediction research

`intelligent_emulation.bit_prediction` discovers constant, periodic and uniquely identified GF(2) recurrence laws over one-bit traces. `intelligent_emulation.boolean_flow` discovers exact scalar observable recurrences from fully declared coupled Boolean transition maps, including nonlinear ANFs, and exhaustively verifies the finite source domain before admission. Models must predict a held-out suffix exactly; recurrence coefficients are solved exactly and distant coordinates use packed companion-matrix exponentiation. See [the bit-prediction Ground](docs/BIT_PREDICTION_GROUND.md). A bit forecast remains a model prediction, not an acquired observation or proof of whole-machine equivalence.

## Byte-language research

`intelligent_emulation.byte_language` currently discovers constant, affine, periodic, and second-order recurrence laws independently for each byte lane. A candidate must fit a training prefix and predict a held-out suffix exactly before it is exposed as a model.

The legacy `8bit Predict/byte_daemon_predict.py` now reserves a disjoint suffix for its confidence score; the regression tests guard against in-sample confidence inflation. A held-out match is evidence about the observed trace. It is not a proof of indefinite future behaviour, and independent byte lanes do not yet capture cross-byte carry, shared control state, or variable-width transitions.

## Repository map

- `intelligent_emulation/` — bounded execution kernel, exact bit-trace predictor, byte-trace model, observer-relative finite Grounds with row-scoped completeness, deterministic and relational runtimes, finite cross-abstraction correspondence proofs, state-scoped action mappings, verified trace-to-Ground conversion, and a first cross-ISA microVM/6502 bridge, plus exact observer-relative finite Ground minimization, task-sufficiency analysis, cost-aware observer acquisition planning, and active discrimination of finite Ground hypotheses.
- `intelligent_emulation/microvm.py` — bytecode and structured-instruction VM with an independent reference interpreter. `microvm_correspondence.py` compares its two realizers; `microvm_6502_correspondence.py` compiles a bounded subset to MOS 6502 and checks macro-step correspondence.
- `intelligent_emulation/cpu6502_adapter.py` — adapter for the repository's existing 6502 emulator, with full 64 KiB state receipts.
- `intelligent_emulation/genome.py` and `examples/microvm8_genome.json` — portable data-only system description and allow-listed primitive compiler.
- `intelligent_emulation/trace.py` — receipt- and observation-digest-verified JSONL traces, page-delta compression and deterministic replay comparison. `trace_ground.py` converts compatible verified trace corpora into open-world finite Grounds.
- `intelligent_emulation/interchange.py` — immutable, provenance-bound observation, candidate-model and scope-limited verification envelopes; predictions cannot be represented as acquired observations.
- `intelligent_emulation/external_ground_adapters.py` — dependency-free import of VGI Signal8 Ground declarations and independently replayed VL-64 affine byte Grounds.
- `intelligent_emulation/structural_vision_adapter.py` — source-byte-bound import of Structural Vision's read-only observation graph, retaining feature/latent provenance and heuristic boundaries.
- `intelligent_emulation/rea_evidence_adapter.py` — data-only import of REA format-2 Evidence records, binding the record digest and optional caller-supplied target bytes while preserving source confidence, authority, limitations and unresolved Evidence links.
- `intelligent_emulation/recovery_adapter.py` — verifies and normalizes FileVisor v2 recovery envelopes, preserving operation commit/publication separation and explicit restore prerequisites.
- `intelligent_emulation/ecpu_checkpoint_adapter.py` — imports E-CPU's route-aware navigable computation checkpoints while preserving non-authoritative route results, retry identity and DAG restore prerequisites.
- `intelligent_emulation/vlk_k1_adapter.py` — imports the VL-K K1 four-register u32 model, evaluates affine blocks independently, and verifies externally supplied native results.
- `intelligent_emulation/vdna_adapter.py` — decodes the vDNA-Lang `.vdnat` representation and validates the v0.1 binary strand envelope without overstating ECC, syndrome or execution verification.
- `intelligent_emulation/gtn_adapter.py` — independently verifies VLD GenomicTensor v1.0 framing, seals, locus ranges and payload guards, then imports a source-linked hypothesis.
- `intelligent_emulation/vdna2_adapter.py` — parses VLD vDNA-Lang v2.0 bytecode, enforces its static invariants, executes a bounded integer reference VM, and verifies supplied native result records.
- `intelligent_emulation/gtns_adapter.py` + `vdna_orf_adapter.py` — verify The Virtual Layer's GTNS v2.2 triple-sealed wrapper, decode embedded Stage-1 vDNA text, execute a bounded ORF opcode subset, and compare supplied native results.
- `intelligent_emulation/vl_capsule_adapter.py` — imports The Virtual Layer's GTNS/vDNA Key State Capsules, verifies canonical identity and state invariants, and optionally binds raw vDNA strand bytes.
- `intelligent_emulation/istar8_adapter.py` — validates I_Star's packed eight-lane non-Abelian holonomy descriptor, computes fail-closed trap state, and binds its schema family to Key State Capsules.
- `intelligent_emulation/structural_memory.py` — implements Stage-40-inspired hypothesis gates, four-valued witness accumulation, copy-on-write revisions, raw-pixel rejection, and a fixed 256-byte audit WAL.
- `intelligent_emulation/range_first_sensing.py` — converts visual intentions into exact coalesced byte-range plans for FileVisor-style remote streams, reproducing Stage-38 ROI budgets without materializing source bytes.
- `intelligent_emulation/observer_quorum.py` — validates three-way independent observer joins, directed VGI morphisms, E-CPU high-water, non-borrowable preconditions, conflict-driven inquiry and cross-ISA result parity.
- `docs/TRACE_FORMAT.md` — trace encoding, reconstruction and integrity contract.
- `tests/` — tests for the v2 kernel, byte-law discovery, microVM equivalence, observer quotients, Ground compilation, and cross-abstraction correspondence.
- `VL_Continuity/` — byte daemon, recurrence and geometric continuity research.
- `8bit Predict/` — 6502 byte-state prediction experiments, including leakage-resistant contextual rollout, deterministic store prediction, and a bounded semantic transition predictor for register/status/PC/memory effects, conflict-aware recurrence composition, source-bound four-valued evidence, and a full-state 64 KiB adapter.
- `General Bit Predict/` — generalized recurrence, ISA and atlas experiments.
- `A_Infra/` — agent-facing runtime, receipts, Cell-0 surface and legacy organism automation.
- `Intelligent Emulator/` — earlier neural/manifold emulation experiments.
- `Procedural Architecture Generation/` — codonic I/O and byte-latent model scaffolding.
- `RAI/` — recursive continuity, byte substrate and verification experiments.

See [deterministic semantic store prediction](docs/SEMANTIC_STORE_PREDICTION.md), [semantic transition prediction](docs/SEMANTIC_TRANSITION_PREDICTION.md), [nine-variant semantic benchmark](docs/SEMANTIC_TRANSITION_BENCHMARK.md), [the semantic-transition process log](docs/PROCESS_LOG_SEMANTIC_TRANSITION_PREDICTION.md), [the semantic-store process log](docs/PROCESS_LOG_SEMANTIC_STORE_PREDICTION.md), [the revival audit](docs/REVIVAL_AUDIT.md), [research architecture](docs/RESEARCH_ARCHITECTURE.md), [ecosystem integration map](docs/ECOSYSTEM_INTEGRATION_MAP.md), [interchange envelope format](docs/INTERCHANGE_FORMAT.md), [Structural Vision adapter contract](docs/STRUCTURAL_VISION_ADAPTER.md), [FileVisor recovery adapter](docs/FILEVISOR_RECOVERY_ADAPTER.md), [E-CPU navigable checkpoint adapter](docs/ECPU_NAVIGABLE_CHECKPOINT_ADAPTER.md), [VL-K K1 adapter](docs/VLK_K1_ADAPTER.md), [vDNA strand adapter](docs/VDNA_STRAND_ADAPTER.md), [GTN container adapter](docs/GTN_CONTAINER_ADAPTER.md), [vDNA2 bytecode adapter](docs/VDNA2_BYTECODE_ADAPTER.md), [GTNS + vDNA ORF adapter](docs/GTNS_VDNA_ORF_ADAPTER.md), [Key State Capsule adapter](docs/VL_KEY_STATE_CAPSULE_ADAPTER.md), [IStar8 adapter](docs/ISTAR8_ADAPTER.md), [structural memory](docs/STRUCTURAL_MEMORY.md), [range-first sensing](docs/RANGE_FIRST_SENSING.md), [observer quorum](docs/OBSERVER_QUORUM.md), [ten-stage execution programme](docs/TEN_STAGE_EXECUTION_PROGRAMME.md), [ten-stage process log](docs/PROCESS_LOG_TEN_STAGE_EXECUTION.md), [recovery continuity gate](docs/RECOVERY_CONTINUITY_GATE.md), [active cross-lane experiments and memory](docs/ACTIVE_CROSS_LANE_EXPERIMENTS_AND_MEMORY.md), [cross-ISA transition evidence](docs/CROSS_ISA_TRANSITION_EVIDENCE.md), [composed transition evidence](docs/COMPOSED_TRANSITION_EVIDENCE.md), [selective risk and coverage](docs/SELECTIVE_RISK_COVERAGE.md), [transition evidence bundles](intelligent_emulation/transition_evidence.py), [legacy research map](docs/LEGACY_RESEARCH_MAP.md), [v2 architecture](docs/INTELLIGENT_EMULATION_V2.md), and [byte-language research plan](docs/BYTE_LANGUAGE_RESEARCH.md), and [25-peer byte n-gram model bridge](docs/BYTE_NGRAM_MODEL_BRIDGE.md).

## Development

The v2 core has no third-party runtime dependency. Run:

```bash
python -m pytest tests/test_bit_prediction.py tests/test_boolean_flow.py tests/test_emulation_v2.py tests/test_legacy_byte_orbit.py tests/test_microvm.py -q
python -m compileall -q intelligent_emulation
```

The legacy research areas have their own dependencies and should be tested in isolated environments before they are promoted into the core.


### Verified polynomial model import

`polynomial_model_adapter.py` imports TEMP's
`tempsynth.verified-polynomial-model.v1` data envelope as a portable
`EmulationGenome`. The initial admitted subset is deliberately narrow:
affine polynomial transitions over `GF(2)), with an explicit source-address
fingerprint, training-observation digests, and a challenge-bound held-out
verification receipt.

The adapter verifies the model and receipt fingerprints, requires the claim to
be adjudicated `verified`, and compiles each coordinate into the trusted
`set_literal` / `xor` primitive set with state-domain and dimension
invariants. It never executes source-supplied code. Higher-degree and other
finite-field models are refused until their operation semantics and invariants
have independent tests.

This creates a first typed handoff from Structural Vision's algebraic model
construction, through TEMP's evidence gate, into Intelligent Emulation's
portable execution model.


### 25-peer byte n-gram prior bridge

`byte_ngram_adapter.py` independently loads the canonical 25-peer CPU byte
n-gram release from In-Formation-Space. Its cold-start workflow verifies the
release manifest, model file hashes, trainer/source provenance and content
fingerprints, then checks probability and scoring parity against TEMP's pinned
reference implementation.

The adapter is a statistical prior, not an exact byte-lane recurrence, an
invariant, or a verified observation. CI scores the held-out
Intelligent-Emulation README and source/test files without asserting that
text-trained probabilities transfer to arbitrary binary traces.
