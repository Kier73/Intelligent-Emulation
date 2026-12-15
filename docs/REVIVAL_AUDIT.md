# Intelligent Emulation revival — source audit

**Audit date:** 2026-12-15  
**Working branch:** `revival/intelligent-emulation-v2`  
**Base branch:** `main`

## Executive finding

This repository is not a small abandoned prototype. The latest published capability inventory describes 634 files, including 353 Python files and 224 Markdown files, across 25 top-level subsystems. It contains several distinct emulation approaches: CPU instruction emulators, byte recurrence daemons, geometric/Feistel projections, VM and hypervisor models, byte-latent transformer scaffolds, RAI continuity machinery, and an agent-facing API.

The problem is not a lack of ideas. It is that these ideas are not yet organized around one narrow, executable contract. The new v2 core is therefore additive: it creates a clean execution and evidence boundary without deleting the older experiments.

## Inventory observations

The latest committed `docs/system/capability_atlas.json` was generated at 2026-12-15 09:53 UTC. Its scan reports:

- 634 total files and 609 indexed source/document surfaces.
- 353 Python files, 224 Markdown files, 37 JSON files and 6 JSONL files.
- Four Python parse failures.
- The live runtime capability probe reports `status: failed`, `error: ImportError`, and zero discovered capabilities.

The four Python parse failures were identified as:

- `Intelligent Emulator/vl_master.py`
- `Procedural Architecture Generation/models/codon_io.py`
- `Procedural Architecture Generation/models/procedural_blt.py`
- `Procedural Architecture Generation/utils/hardware_math.py`

The three Procedural Architecture files began with a UTF-8 BOM that the source scanner did not accept. `vl_master.py` contained an f-string expression with backslash escapes that is rejected by the Python 3.11 parser. Those source-level issues have been repaired on this branch. The generated capability atlas has not yet been regenerated to confirm the new count.

## Existing emulation families

| Area | Existing contribution | Current limitation / integration direction |
|---|---|---|
| `8bit Predict/` | 6502 state traces, per-byte recurrence fitting, S³ projections and Feistel experiments | Prediction scoring previously counted hold-last fallback bytes as predictions; now separated from modeled-lane accuracy. |
| `VL_Continuity/BLM_D.py` | Exact matrix evaluation over Z/256Z, GF(2⁸) operations, sliding signatures and tower analysis | Singular modular recovery used real least-squares and checked only one equation; replaced with exact, unique-solution modular recovery. |
| `VL_Continuity/VL_D.md` | Formal daemon and meta-orbit vocabulary | Several claims need explicit domains, singular cases, and held-out validation conditions before becoming runtime guarantees. |
| `General Bit Predict/` | General recurrence extraction, ISA adapters, atlas and geometric navigation | Best adapter layer for future generalization; should not be imported wholesale into the kernel. |
| `A_Infra/vl_OS Full/` | VM, process, hypervisor and application-level demonstrations | Useful concrete system targets; require independent reference comparison and bounded resource contracts. |
| `Procedural Architecture Generation/` | Byte-latent transformer, codonic encoder/decoder and systolic layers | Research scaffolds, not yet a universal interpreter or proof of hardware equivalence. |
| `Intelligent Emulator/` | Neural/manifold training and recursive refinement experiments | Some orchestration imports and model assumptions are coupled to the old workspace layout. |
| `RAI/` | Byte substrate, state coordinates, checkpoint and continuity concepts | Strong source of receipt/recovery adapters after the v2 kernel stabilizes. |

## Automatic workflow audit

Two GitHub Actions workflows exist:

- `.github/workflows/organism_loop.yml`
- `.github/workflows/cell_pulse.yml`

The Organism Loop workflow runs every six hours and can also be manually dispatched. It has `contents: write` permission, runs the scanner, runs one legacy organism cycle, regenerates Cell-0 descriptors, copies the public surface into `docs/`, and commits the resulting changes to `main`.

The inspected 2026-12-15 run completed successfully, but its own output reported:

- zero artifacts generated;
- zero proofs published;
- no metabolic closure;
- one strategy mutation;
- runtime capability count zero.

The workflow labels the organism step “dry”, but the current `OrganismLoop.run_cycle` still appends a ledger event and applies an in-memory strategy mutation. It does not fetch candidate URLs: when `test_content` is absent, the production branch explicitly skips generation. The strategy is recreated for every process run, so its price/target mutation is not persistent adaptation across scheduled cycles.

The payment-event path reads every JSON file in the payment directory and marks metabolic closure when a `payment_received` event is seen. It does not currently bind that event to a verified artifact proof or deduplicate already-processed evidence. These are not appropriate semantics for the new emulation engine.

The workflow also suppresses failures with `|| true` in the organism, Cell-0 generation, copy, and push steps. Its JSON validation counts successfully parsed files but does not fail when files are malformed. The companion Cell-0 Pulse workflow suppresses its only test command with `|| true`.

**Decision:** preserve the scheduled observation/publication lane, but make the legacy organism cycle an explicit manual experiment. New emulation execution must never inherit the organism's unbounded or economically oriented control loop.

## Runtime discovery failure

`A_Infra/agent_machine_api.py` is a source wrapper around a recovered bytecode module named `agent_machine_api_impl.cpython-314.pyc`. The scheduled workflow currently sets up Python 3.11. This version mismatch was confirmed as the cause: the legacy workflow used Python 3.11 while the recovered implementation is CPython 3.14 bytecode. Under Python 3.14, the new CI probe loads `AgentMachineAPI` and discovers 84 live capabilities; Cell-0 reports `status: ok` and the same count.

## Changes made on this branch

1. Added `intelligent_emulation.kernel`: a bounded transition executor with atomic invariant gates and chained receipts.
2. Added `intelligent_emulation.byte_language`: conservative byte-lane law discovery with exact held-out verification.
3. Added tests for execution, invariant rejection, step bounds, affine/periodic traces and second-order recurrence recovery.
4. Repaired the four identified Python parse failures.
5. Replaced approximate singular modular recurrence fitting in `VL_Continuity/BLM_D.py` with exact modular equation checks and unique-solution admission.
6. Corrected the 8-bit predictor's byte-accuracy calculation so fallback bytes do not count as successful model predictions.
7. Bounded exhaustive second-order byte-law discovery to a configurable maximum of 128 lanes per call by default.
8. Repaired repeated-root and zero-root GF(2⁸) daemon evaluation and added degenerate-case tests.
9. Added a reference-backed 8-bit microVM with instruction-by-instruction state digest comparison, invariant rejection and step-budget tests.
10. Added a full-state adapter around the existing 6502 emulator; all 64 KiB of memory participates in the state digest and instruction receipts.
11. Added a data-only Emulation Genome schema, safe primitive compiler and portable microVM example that can run in structured and bytecode modes.
12. Added deterministic memory-mapped I/O ports, replayable input/output queues, declarative Genome I/O primitives and input-digest-bound execution receipts.
13. Added fixed-width 6502 and microVM observation capture, JSONL trace export, receipt-chain verification and trace-root/observation integrity checks.
14. Added cross-run trace comparison, deterministic replay checks and first-divergence byte-offset reporting.
15. Reworked Cell-0 Pulse CI to run under Python 3.14, probe the recovered API, require a live capability basis, compile the repaired source files, and run actual tests without suppressing failures.
16. Reworked the scheduled Organism Loop so the legacy economic organism is manual opt-in; scheduled runs retain observation and Cell-0 publication, and malformed JSON/runtime discovery failures now fail the job.
17. Added this audit and the v2 architecture/research documents.

## Validation achieved on this branch

The Cell-0 Pulse workflow has passed on the revival branch under Python 3.14. The latest completed source-inventory run reported:

- 12 v2 and legacy byte-law tests passed.
- 11 existing scanner and organism-loop tests passed.
- 84 live AgentMachineAPI capabilities discovered.
- Cell-0 runtime status `ok` with 84 capabilities.
- Zero Python parse errors across the tracked source inventory.
- 12/12 checked documentation JSON files valid.
- Public documentation leak scan clean.

The reference-backed microVM now includes a byte-addressed instruction stream and independent raw-byte reference interpreter. The latest completed Genome run reports **27 v2/byte-law/microVM/6502/Genome tests passed** and 11 scanner/organism tests passed, alongside the 84-capability runtime probe, zero Python parse errors, 12/12 JSON validation and clean leak scan. The Genome tests confirm that the same microVM executes through both Python-handler and declarative-Genome systems, in structured and bytecode forms.

## Not yet established

- The v2 runtime is not yet integrated with the legacy 6502/65816/RV32 targets, the VM/hypervisor suite, RAI, Structural Vision or FileVisor.
- The kernel is not yet a sandbox and does not yet interpret a declarative Emulation Genome.
- Cross-byte dependencies, state-conditioned laws, variable-width streams and multimodal observation remain future research stages.
- The branch has not been merged into `main`; the revised scheduled workflow becomes active on `main` only after promotion.
