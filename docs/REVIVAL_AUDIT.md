# Intelligent Emulation revival — source audit

**Audit date:** 2026-12-15  
**Working branch:** `revival/intelligent-emulation-v2`  
**Base branch:** `main`  
**Merged core:** PR #1, squash commit `40ffff69a267baca840e10eb98f22baa85b959a8`  
**Trace-storage follow-up:** `revival/trace-page-deltas`

## Executive finding

This repository is not a small abandoned prototype. The latest published capability inventory describes 634 files, including 353 Python files and 224 Markdown files, across 25 top-level subsystems. It contains several distinct emulation approaches: CPU instruction emulators, byte recurrence daemons, geometric/Feistel projections, VM and hypervisor models, byte-latent transformer scaffolds, RAI continuity machinery, and an agent-facing API.

The problem is not a lack of ideas. It is that several different theories of emulation were accumulated without a common distinction between target, Ground, observer, candidate model, realizer and evidence. The v2 kernel is a useful bounded execution substrate, but it is not the complete architecture. The research architecture now gives the older ideas a shared conceptual frame and a path to selective promotion.

## Inventory observations

The initial committed `docs/system/capability_atlas.json` was generated at 2026-12-15 09:53 UTC. Its scan reported:

- 634 total files and 609 indexed source/document surfaces.
- 353 Python files, 224 Markdown files, 37 JSON files and 6 JSONL files.
- Four Python parse failures.
- The initial live runtime probe reported `status: failed`, `ImportError`, and zero discovered capabilities.

The four parse failures were:

- `Intelligent Emulator/vl_master.py`
- `Procedural Architecture Generation/models/codon_io.py`
- `Procedural Architecture Generation/models/procedural_blt.py`
- `Procedural Architecture Generation/utils/hardware_math.py`

The three Procedural Architecture files began with a UTF-8 BOM that the source scanner did not accept. `vl_master.py` contained an f-string expression with backslash escapes rejected by the configured parser. Those source-level issues have been repaired on this branch.

## Existing emulation families

| Area | Existing contribution | Current limitation / integration direction |
|---|---|---|
| `8bit Predict/` | 6502 state traces, per-byte recurrence fitting, S³ projections and Feistel experiments | Prediction scoring previously counted hold-last fallback bytes as predictions; now separated from modeled-lane accuracy. |
| `VL_Continuity/BLM_D.py` | Exact matrix evaluation over Z/256Z, GF(2⁸) operations, sliding signatures and tower analysis | Singular modular recovery used real least-squares and checked only one equation; replaced with exact, unique-solution modular recovery. |
| `VL_Continuity/VL_D.md` | Formal daemon and meta-orbit vocabulary | Several claims need explicit domains, singular cases and held-out validation conditions before becoming runtime guarantees. |
| `General Bit Predict/` | General recurrence extraction, ISA adapters, atlas and geometric navigation | Best adapter layer for future generalization; should not be imported wholesale into the kernel. |
| `A_Infra/vl_OS Full/` | VM, process, hypervisor and application-level demonstrations | Useful concrete system targets; require independent reference comparison and bounded resource contracts. |
| `Procedural Architecture Generation/` | Byte-latent transformer, codonic encoder/decoder and systolic layers | Research scaffolds, not yet a universal interpreter or proof of hardware equivalence. |
| `Intelligent Emulator/` | Neural/manifold training and recursive refinement experiments | Some orchestration imports and model assumptions remain coupled to the old workspace layout. |
| `RAI/` | Byte substrate, state coordinates, checkpoint and continuity concepts | Strong source of receipt/recovery adapters after the v2 kernel stabilizes. |

## Automatic workflow and legacy organism audit

Two GitHub Actions workflows exist:

- `.github/workflows/organism_loop.yml`
- `.github/workflows/cell_pulse.yml`

The revised Organism Loop workflow still runs on a six-hour schedule and can be manually dispatched. It retains `contents: write` only because it publishes the static Cell-0 surface. Scheduled execution now:

1. Compiles and tests the v2 emulation core.
2. Runs the legacy scanner and organism boundary tests.
3. Scans public targets.
4. Regenerates the Cell-0 public descriptors.
5. Validates JSON and runs a public-surface leak scan.
6. Commits only the generated `docs/` and `A_Infra/distribution/cell_surface/` outputs.

The legacy economic organism cycle is now an explicit manual opt-in (`run_legacy_organism`, default false). The scheduled path does not run it. The Cell-0 Pulse workflow is read-only, runs under Python 3.14, and requires the live runtime capability probe, parser checks, actual tests, JSON validation and leak scan to succeed. Failure suppression was removed.

The legacy `A_Infra/organism_loop.py` still has important limits:

- Strategy state is not yet rehydrated across process restarts, so persistent adaptation is not established.
- Payment files are untrusted claims. Without an explicitly injected verifier, they are recorded as `payment_claimed`, not `payment_received`.
- Verified closure now requires a positive amount, unique payment ID, generated artifact, matching published proof digest and verifier-issued receipt digest.
- Ledger corruption now fails closed rather than silently skipping malformed rows. Appends are flushed to disk before in-memory history advances.
- The scheduled workflow's public publication path is guarded by a leak scan. The manual economic cycle remains an experiment, not part of the v2 execution runtime.

The initial workflow did not enforce these boundaries: it could treat any payment JSON as closure, silently tolerate malformed ledger content, and suppress failures. Those semantics have been corrected or isolated.

## Runtime discovery

`A_Infra/agent_machine_api.py` wraps a recovered bytecode module named `agent_machine_api_impl.cpython-314.pyc`. The original workflow used Python 3.11, which could not load that implementation. The revised workflows use Python 3.14. CI now discovers 84 live AgentMachineAPI capabilities; Cell-0 reports `status: ok` with the same count.

## Changes made on this branch

1. Added `intelligent_emulation.kernel`: bounded transition execution, atomic invariant gates, immutable system contracts and cached contract digests.
2. Added digest-bound execution receipts, including an explicit digest of each operation's inputs.
3. Added `intelligent_emulation.byte_language`: conservative byte-lane law discovery with exact held-out verification.
4. Repaired the four identified Python parse failures.
5. Replaced approximate singular modular recurrence fitting in `VL_Continuity/BLM_D.py` with exact modular equation checks and unique-solution admission.
6. Corrected the 8-bit predictor's byte-accuracy calculation so fallback bytes do not count as successful model predictions.
7. Bounded exhaustive second-order byte-law discovery to a configurable maximum of 128 lanes per call by default.
8. Repaired repeated-root and zero-root GF(2⁸) daemon evaluation and added degenerate-case tests.
9. Added a reference-backed 8-bit microVM with structured instructions, byte-addressed fetch/decode, variable-width instructions and 16-bit byte-offset branches.
10. Added a full-state adapter around the existing 6502 emulator; all 64 KiB of memory participates in state commitments and instruction receipts.
11. Added a data-only Emulation Genome schema, safe allow-listed primitive compiler and portable microVM example. The same machine runs through Python-handler and Genome implementations.
12. Added deterministic memory-mapped I/O ports, replayable input/output queues and matching declarative Genome I/O primitives.
13. Added fixed-width 6502 and microVM observation capture, JSONL trace export, receipt-chain verification, observation digests and a trace-root commitment.
14. Added cross-run trace comparison, deterministic replay checks and first-divergence byte-offset reporting.
15. Connected 6502 trace snapshots directly to byte-language discovery; the integration test models more than 65,000 of 65,560 byte lanes in a short trace.
16. Reworked Cell-0 Pulse CI to use Python 3.14, require live runtime discovery, run actual tests and fail on parser/JSON/leak errors.
17. Reworked the scheduled Organism Loop so the economic organism is manual opt-in, added a publication leak scan, and tested the legacy automation boundaries.
18. Corrected legacy payment closure, ledger corruption handling, append durability and claim idempotency.
19. Added the audit, architecture, byte-language research and progress documents.
20. Added adaptive page-delta trace storage with verified reconstruction, full/delta comparison equivalence and a dedicated trace-format specification.
21. Deep-froze validated TraceBundle headers, frames, nested receipts and page-delta entries so verification cannot be invalidated by caller mutation.
21. Deep-froze validated TraceBundle headers, frames, nested receipts and page-delta entries so verification cannot be invalidated by caller mutation.

## Validation achieved on this branch

The post-merge main-branch Cell-0 Pulse run (`49597664191`) reports:

- **47 v2, byte-law, microVM, 6502, Genome and trace tests passed.**
- **16 legacy scanner/organism tests passed**, including payment-claim idempotency, proof-linked verification, claim upgrades and corrupt-ledger fail-closed behavior.
- 84 live AgentMachineAPI capabilities discovered.
- Cell-0 runtime status `ok` with 84 capabilities.
- Zero Python parse errors across the tracked source inventory.
- 12/12 checked documentation JSON files valid.
- Public documentation leak scan clean.

The merged trace implementation confirms page-delta storage: the first frame is full, later frames store changed 256-byte pages, and reconstruction reproduces the exact 65,560-byte 6502 observations. Tampered page deltas and malformed receipt field types are rejected. Full and page-delta representations compare as semantically equivalent when their reconstructed traces match. The v2 kernel is still a bounded execution framework, not a sandbox or a universal emulator.

## Not yet established

- The 6502 adapter wraps the repository's existing emulator; it does not independently prove the correctness of the complete 6502 implementation.
- The v2 runtime is not yet integrated with 65816/RV32 targets, the broader VM/hypervisor suite, RAI, Structural Vision or FileVisor.
- The Genome is a deliberately small, allow-listed operation language, not a universal system description.
- Cross-byte dependencies, state-conditioned laws, variable-width unknown streams and multimodal observations remain future research.
- The legacy economic organism still lacks durable strategy-state recovery and a production payment-provider verifier.
- The revised scheduled workflow is now present on `main`; its next scheduled run will exercise the publication gate.


## Stage 10 — Concept-first research architecture

The user clarified that the original concepts and goals take precedence over the existing implementation. The repository should be freely refactored, reorganized and rebuilt; old code is retained only where it is functional or preserves unique research value.

Added:

- `docs/RESEARCH_ARCHITECTURE.md`: separates target, Ground, candidate model, observer family, realizer, evidence, correspondence, execution and recovery. Defines a family of model classes rather than a universal CPU/byte algorithm.
- `docs/LEGACY_RESEARCH_MAP.md`: maps historical subsystems to their original ambitions, limitations, and retain/adapt/rebuild/quarantine dispositions. Maps newer Structural Vision, VL-Math, VLD, In-Formation-Space, E-CPU, Navigable-Compute, FileVisor, V.I.P and R-CPU resources to the intended architecture.
- `intelligent_emulation/model.py`: first dependency-light finite Ground implementation with four-valued transition evidence, open-/closed-world semantics, multiple observers, observer partitions and finite transition-congruence checks.
- `intelligent_emulation/adapters.py`: a strict bridge that compiles only complete deterministic closed-world Grounds into the v2 kernel and refuses incomplete, nondeterministic or conflicting models.
- `tests/test_model.py` and `examples/finite_ground_observer.json`.
- The v2 architecture document and README now explicitly identify v2 as a bounded implementation inside the wider programme.

The transition-congruence checker is deliberately conservative: it does not turn missing edges into false edges, and it only emits a mismatch witness when both compared transition rows are complete and conflict-free.

CI run `49602949399` passed after adding the Ground-to-realizer adapter:
- 57 core, adapter, Genome, trace and Ground tests.
- 16 legacy scanner/organism tests.
- 84 runtime capabilities.
- Zero Python parse errors.
- 12/12 checked JSON files valid.
- Public-surface leak scan clean.

This stage is a conceptual reorganization and a small executable proof-of-interface. It is not yet a general symbolic, probabilistic or learned transition engine.


## Stage 12 — Relational finite Ground runtime

Added `intelligent_emulation/relational.py` as a separate realizer for partial and nondeterministic finite Grounds. It distinguishes deterministic, nondeterministic, disabled, indeterminate and conflicted transitions. Supported nondeterministic successors are preserved as separate branches. Unknown or conflicting evidence prevents branch commitment, while receipts bind each step to the Ground digest and predecessor receipt.

The deterministic kernel adapter remains intentionally stricter: it accepts only complete deterministic closed-world Grounds.

Validation: workflow `49603579044` passed 60 core/adapter/model tests, 16 legacy tests, 84 runtime capabilities, zero parse errors, 12/12 checked JSON files and the leak scan.
