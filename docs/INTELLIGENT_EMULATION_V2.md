# Intelligent Emulation v2 — architecture

## Purpose

Intelligent Emulation is the operational modelling and execution driver within the wider Virtual Layer ecosystem.

The Virtual Layer supplies the space of representations, relations, observations and invariants. Intelligent Emulation supplies a disciplined way to turn a target system into an executable model, run it, and determine exactly where the model agrees with or diverges from the target.

The intended progression is:

```text
observe -> structure -> contract -> execute -> compare -> refine
                 ^                         |
                 |_________________________|
```

## 1. The system contract

An emulation contract names the system and version and declares:

- **State:** the finite data carried between transitions.
- **Operations:** named transformations from prior state and explicit inputs to candidate next state.
- **Invariants:** predicates that must hold before a candidate state can be committed.
- **Observation boundary:** what can be measured, and what remains hidden.
- **Resource boundary:** maximum steps, memory, input size and execution time.
- **Reference boundary:** an independent implementation, captured trace, or declared oracle against which behaviour can be compared.
- **Evidence policy:** which observations are exact, approximate, heuristic, contradictory, or absent.

The first implementation provides state, operation, invariant, step-budget, memory-mapped I/O and trace-observation mechanisms. A general resource-budget schema and richer typed observer declarations remain future work.

## 2. Execution kernel

`intelligent_emulation/kernel.py` provides:

- `SystemDefinition`: versioned system contract.
- `EmulatedState`: revisioned state with a canonical digest.
- `Operation`: a named local transition handler.
- `Invariant`: a named predicate over candidate state.
- `execute_step`: one atomic transition.
- `ExecutionReceipt`: before/candidate/after digests, explicit input digest, invariant outcomes, revision numbers and predecessor receipt digest.
- `run_program`: bounded sequence execution.

A candidate state is committed only when every declared invariant passes. A rejected candidate remains visible through its digest and invariant results, but does not advance the state revision. Receipts form a digest chain so a later process can verify the recorded sequence without rerunning the operation.

The operation handler is ordinary trusted Python code. This kernel is **not** a sandbox. Untrusted programs require a separate isolated interpreter, WASM runtime, VM, or constrained instruction language.

## 3. Emulation Genome — first schema implemented

The first portable system description is now implemented in `intelligent_emulation/genome.py`, with a concrete example at `examples/microvm8_genome.json`. A Genome is data, not a Python module:

```text
Genome = (
  identity, state_schema, operations, relations,
  invariants, observers, boundaries, evidence_policy
)
```

A Genome should be data, not a Python module. A runtime adapter interprets its operations. This allows one execution kernel to host different target systems without coupling the kernel to a particular CPU, byte model, geometric representation or agent framework.

The first schema includes an allow-listed primitive language: set input/literal, add, XOR, increment, indexed read/write, conditional branch and set-true. Invariants are also declarative (integer ranges, byte ranges, exact mapping keys, list lengths, booleans and equality). Dynamic path segments can refer to named operation inputs.

`compile_genome` turns this data into trusted kernel adapters. No `eval`, dynamic import or source execution is permitted. The same microVM program now runs through both the original Python-handler system and the compiled Genome, in both structured-instruction and bytecode forms. The tests compare final states and the independent bytecode reference. This is an initial operation language, not yet a claim of universal system expressiveness.

## 4. Verification and evidence

The system must distinguish:

1. **Representable:** the input can be encoded in the model's carrier.
2. **Modeled:** a candidate rule explains the observations used to construct it.
3. **Held-out verified:** the candidate predicts observations that were not used for fitting.
4. **Reference equivalent:** the emulator and independent reference agree over a stated test domain.
5. **Invariant preserving:** every accepted transition satisfies the contract's invariants.
6. **Complete within scope:** the declared operation and state space has been covered under the stated assumptions.

These statuses must not be collapsed into one generic `proven` boolean. A byte digest proves identity of a byte string, not correctness of the model that produced it.

The existing VL Math four-valued evidence idea is a good future fit: retain support, refutation, neither, and conflict rather than overwriting disagreement with a single confidence score.

## 5. Trace capture and export

`VMRun` can optionally capture one fixed-width byte observation after every committed transition. The 6502 adapter's frame includes registers, PC, cycle and instruction counters, halt state and the complete 64 KiB memory image. The compact microVM frame includes registers, PC, RAM, I/O cursor/counts and digests of the input/output queues.

`trace_to_jsonl` exports observations alongside execution receipts. Each frame has an observation digest, and the header commits to the ordered receipt/observation pairs with a trace-root digest. Large observations use page-delta encoding when changed-page bytes are less than half the full-snapshot cost; the first frame remains a complete snapshot, and later frames store only changed 256-byte pages. `load_trace_jsonl` reconstructs and verifies receipt chains, revision transitions, observation digests and the trace root before exposing snapshots. `compare_trace_bundles` compares reconstructed snapshots independent of storage encoding, confirms deterministic replay or identifies the first divergent transition and differing byte offsets. See `docs/TRACE_FORMAT.md` for the format contract.

The resulting 6502 snapshots can be passed directly to `infer_byte_trace`. This creates a practical bridge from a known executable system to byte-language discovery without treating an unverified learned model as the CPU itself.

## 6. Adapter strategy

Do not merge all historical modules into the kernel. Add thin adapters around proven, bounded components:

- `VL_Continuity/BLM_D.py`: exact modular recurrence and byte-law primitives.
- `intelligent_emulation/cpu6502_adapter.py`: full-state adapter around the existing `8bit Predict/emu6502.py` implementation.
- `General Bit Predict/isa_adapters.py`: instruction-set and state-layout bridges.
- `A_Infra/vl_OS Full/`: process, syscall, VM and hypervisor target systems.
- `RAI/rai/checkpoints.py` and continuity modules: recovery and resumable execution.
- `Virtual Layer / VL-Math` evidence contracts: typed support/refutation and proof receipts.
- `Structural Vision`: observation adapters for image/video-like state.
- `FileVisor`: external resource and streaming observation adapters.

Each adapter must declare the target version, state encoding, transition semantics, reference implementation, resource limits and proof policy. A sibling repository is a source of an adapter, not an implicit runtime dependency.

## 7. First demonstration targets

### A. Tiny virtual machine — implemented first target

`intelligent_emulation/microvm.py` now provides a bounded 8-bit machine with four registers, 16 bytes of memory, a program counter, a halt state, immediate loads, modular addition, XOR, memory load/store, conditional branch and halt. Every instruction executes through the v2 kernel and the machine-state invariant.

A separate reference interpreter implements the ISA directly. Tests compare the final state and every intermediate post-instruction state digest, not just the final output. Additional tests verify invariant rejection for a negative branch target, enforcement of the step budget and input-bound receipts.

The machine now also has a replayable memory-mapped I/O boundary. Addresses 0–11 are RAM; port 12 consumes the next observed input byte; port 13 appends an output byte; port 14 reports whether input remains; and port 15 reports the output count. Input observations, the read cursor and output events are part of machine state and therefore part of each receipt. An exhausted input queue is an explicit fault, never an invented zero byte. The declarative Genome uses matching `read_memory_mapped` and `write_memory_mapped` primitives plus a cursor-within-input invariant.

The same ISA now has a byte-addressed encoding with explicit fetch/decode, variable instruction widths and 16-bit byte-addressed branch targets. A second reference interpreter independently fetches and decodes the byte stream. The test suite compares every post-instruction state digest across both implementations, including control-flow changes.

Optional observation capture emits fixed-width state frames for both microVM representations. These frames can be exported as JSONL with receipt and observation digests, then re-ingested as byte-language snapshots.

This is the first concrete proof that the kernel can host both an abstract instruction representation and a byte-level executable representation. It remains a deliberately small machine; the next target is memory-page delta receipts and a more general device/observer interface.

### B. Existing 6502 adapter — implemented

The repository's existing `CPU6502` is now wrapped as a v2 `SystemDefinition`. The complete 64 KiB memory image is part of the state, not just the seven-register/zero-page convenience snapshot. Each instruction is a bounded kernel transition with an invariant gate and a full-state receipt digest. A small LDA/ADC/STA program is checked against independently constructed expected states after each instruction.

This is a correctness-first adapter. Hashing and serializing the full memory image on each step is intentionally expensive; a later optimized representation may use verified memory-page deltas while retaining a full-state commitment.

### C. Byte trace law discovery

Observe fixed-width state snapshots. Infer candidate per-lane laws, validate on held-out snapshots, and report coverage. Unknown lanes remain unknown rather than being silently filled and scored as predictions. The 6502 adapter now emits fixed-width frames containing the full memory image, and those frames can be passed directly to `infer_byte_trace`.

### D. Cross-representation equivalence

Represent one finite system in two different state encodings. Define an explicit correspondence relation and test whether both representations preserve the same observable transitions and invariants.

## 8. Scope and limits

No finite architecture can emulate every arbitrary system in the strong universal sense without qualifications. Some systems are undecidable, partially observable, nondeterministic, resource-unbounded, or dependent on external state. Intelligent Emulation must make the scope of each claim explicit.

The objective is not to declare universal emulation achieved. It is to build a reusable method for discovering which parts of a target can be represented, executed, predicted, or proven equivalent — and to preserve the unresolved remainder as structured frontier information.


## 10. Beyond the v2 implementation

The v2 kernel is a useful bounded execution substrate, not the final definition of Intelligent Emulation. The wider target architecture separates target, Ground, candidate model, observer family, realizer, and evidence. It also admits nondeterministic, partial, contextual, symbolic, algebraic, program, byte-language, and learned model classes.

The first observer-relative finite Ground implementation now lives in `intelligent_emulation/model.py`. It represents positive, negative, unknown, and conflicting transition evidence; explicit open- versus closed-world assumptions; multiple observer projections; and finite transition-congruence checks. It is intentionally independent of the callable execution kernel.

See [RESEARCH_ARCHITECTURE.md](RESEARCH_ARCHITECTURE.md) for the target architecture and [LEGACY_RESEARCH_MAP.md](LEGACY_RESEARCH_MAP.md) for the disposition of historical subsystems.
