# Ten-stage programme — process log

## 2026-12-21 — Programme kickoff

### Repository and branch state
- Repository: `Kier73/Intelligent-Emulation`
- Default branch: `main`
- PR #47 merged: independent semantic transition validation.
- PR #48 merged: selected external 6502 bus-trace validation.
- PR #49 inspected and merged after confirming all required workflow jobs succeeded and the PR became mergeable/clean.
- PR #49 merge commit: `604396582d53f6a57736085ed0a8d5ef1051d112`.

### PR #49 measured scope
- 17,972 supported semantic matches against the pinned SingleStepTests corpus.
- 20,000 exact ordered bus-trace matches across ten selected opcode files.
- 2,028 decimal-mode ADC/SBC cases excluded only from the binary semantic predictor comparison.
- 8-bit and full-state adapter workflow jobs succeeded.
- This is bounded evidence for the selected corpus, not full 6502 conformance.

### Architecture audit
Confirmed existing implementation foundations in:
- execution kernel and chained receipts;
- finite Grounds, four-valued evidence and relational execution;
- observer quotient and cross-model correspondence;
- observation/model/verification interchange;
- receipt-bound traces and trace-to-Ground conversion;
- held-out byte-law discovery and active hypothesis discrimination;
- microVM and bounded 6502 correspondence;
- Structural Vision, FileVisor recovery, E-CPU checkpoint, VL-K, VL-64, vDNA/GTN/GTNS and I_Star adapters;
- structural memory, range-first sensing and observer quorum.

### Programme adjustment
The ten stages are not ten empty work packages. Several already have meaningful implementations. The execution plan now focuses on closing their explicit gaps and joining them through common evidence contracts.

### Work initiated
- Stage 2: add a typed TransitionEvidenceBundle joining initial observations, candidate model, prediction, optional observed outcome, event digests and independent verification.
- Add round-trip, tamper/link and immutability tests.
- Publish the ten-stage execution programme and keep this process log as the durable record.

### Next
1. Run Stage 2 CI and fix any interface or test failures.
2. Integrate the new bundle into 6502 and microVM adapters.
3. Expand Stage 1 indexed addressing and RMW bus operations using pinned independent vectors.
4. Build Stage 3 cross-lane and operation-conditioned discovery experiments.
5. Evaluate Stage 4 predictors on shared leakage-resistant splits.


## 2026-12-21 — Ten-stage implementation progression

### Merged increments
- PR #50 — `TransitionEvidenceBundle` and ten-stage programme documentation merged. CI passed.
- PR #52 — bounded cross-lane affine/XOR law discovery merged. Training, validation and holdout boundaries are explicit; CI passed.
- PR #53 — indexed addressing and read-modify-write bus micro-operations merged. The pinned external campaign now reports 17,972 semantic matches and 50,000 exact ordered bus-trace matches across 25 selected opcode files. The fifteen added opcode files are bus-only. CI passed.
- PR #54 — validation-gated selective contextual byte prediction merged. Unsupported lanes abstain rather than silently falling back to persistence. CI passed.
- PR #55 — FileVisor/E-CPU recovery continuity gate merged. It evaluates live preconditions but does not restore, publish, execute or authorize either runtime. CI passed.

### Cross-repository audit
Inspected current integration anchors in FileVisor, E-CPU, Structural Vision, VL-64, R-CPU, VL-K, vDNA-Lang and Virtual Layer Observer. Confirmed the existing Intelligent Emulation adapter layer already imports several of these representations; avoid duplicating their schemas. The next emphasis is explicit composition and evidence-preserving handoffs.

### Current Stage 9/10 increment
- Added `plan_cross_lane_probe` to choose a byte input that separates competing lane-law hypotheses. The plan contains predictions and partitions only; it explicitly records that no probe was executed.
- Added `discovery_memory.py` to store discovered relations as hypotheses and promote only with low validation/holdout residual plus a subject-bound independent witness.
- Added tests for no-witness retention, successful promotion, residual-blocked promotion, contradictory witnesses and probe discrimination.
- Added these tests to Cell-0 Pulse. This increment is awaiting CI and review.

### Next
1. Validate and merge the active Stage 9/10 increment if all checks pass.
2. Extend Stage 3 from pairwise to multi-source/carry-conditioned byte relations.
3. Continue Stage 1 indexed-store, stack, JSR/RTS/RTI, interrupt and BRK bus sequences.
4. Strengthen Stage 5 compositional operation contracts and Stage 7 cross-ISA correspondence.
5. Integrate TransitionEvidenceBundle across the 6502, microVM and remote-observation adapters.


## 2026-12-21 — Stage 7 cross-ISA evidence bridge

- PR #57 merged optional caller-supplied context evidence references into `verify_cross_isa_quorum`.
- The resulting VerificationRecord can link transition inputs, model, observed output and event receipts, allowing TransitionEvidenceBundle to validate the same claim context.
- The verifier explicitly marks context references as not authenticated by the cross-ISA parity check.
- Integration tests passed for supported parity, refuted parity, missing context references and malformed/duplicate digests.


## 2026-12-21 — Stage 5 compositional transition evidence

- PR #58 merged `ComposedTransitionBundle` and `compose_transition_bundles`; CI passed.
- Composition requires at least two observed steps, exact previous-output/next-input observation digest continuity, and a stable target identity and revision.
- Each step retains its own claim, model, operation, event receipts, scope and verifier reference.
- Per-step evidence validation and opt-in strict mode require every verification outcome to be SUPPORTED when requested.
- Tests cover continuity gaps, target/revision mismatches, missing outcomes, refuted steps and evidence-map completeness.


## 2026-12-21 — Stage 3 multi-source law discovery

- Added `MultiLaneRelation` and `discover_multi_lane_relations` for two-source modular addition, subtraction and XOR relations.
- Candidate source pairs and target lanes are explicit; a candidate-triple budget is checked before search.
- Parameters are fitted on the training prefix only, with validation and holdout suffixes independently scored.
- Extended the structural-memory bridge to retain multi-lane candidates as hypotheses and promote only with exact-subject witnesses plus acceptable suffix residual.
- Added tests for addition, XOR, holdout refutation, search budget and memory retention. Awaiting CI.


## 2026-12-21 — Stage 3 two-source relation expansion

- Added `MultiLaneRelation` and `discover_multi_lane_relations` for addition, directional subtraction and XOR over two source byte lanes.
- Preserved source-lane order because subtraction is directional; source pairs are not silently canonicalized.
- Candidate triples are bounded before search, and the training/validation/holdout split remains strict.
- Extended structural-memory retention to accept both pairwise and two-source discovery reports.
- Added tests for directional source order, modular addition, XOR, holdout refutation, candidate budgets and hypothesis retention. Awaiting CI.


## 2026-12-21 — Stage 1 and Stage 3 expansion merged

- PR #59 merged stack, JSR/RTS/RTI, BRK and implied-operation bus micro-operations.
- The pinned external campaign now reports **102,000 exact ordered bus-trace matches across 51 selected opcode files**.
- The semantic predictor campaign remains **17,972 supported matches**; 2,028 decimal-mode ADC/SBC cases remain explicitly excluded from the binary predictor comparison. The 41 additional opcode files are bus-only.
- PR #60 merged two-source modular addition, directional subtraction and XOR relation discovery. Candidate triples are bounded before search; training, validation and holdout remain separate.
- The structural-memory adapter now accepts both pairwise and two-source discovery reports.
- All required CI checks passed for both PRs.


## 2026-12-21 — Stage 9 active probing for multi-source laws

- Added `MultiLaneProbePlan` and `plan_multi_lane_probe`.
- Candidate relations must share the same ordered source lanes and target lane; source order is retained for directional subtraction.
- The planner searches only caller-supplied byte pairs within an explicit probe budget and maximizes pairwise disagreement among candidate predictions.
- Plans carry predicted partitions and an explicit `not-executed` status.
- Added tests for discriminating and non-discriminating domains, lane-order mismatch and probe budgets. Awaiting CI.


## 2026-12-21 — Stage 4 held-out risk/coverage audit

- Added `selective_evaluation.py` with fixed-policy evaluation over the post-fit held-out suffix.
- Reports accepted coverage, selective risk/accuracy, full-width accuracy, persistence accuracy and per-lane counts.
- Each policy receives an independent predictor copy; only observed held-out targets advance the copy.
- The held-out suffix is not used to tune thresholds or calibrate probabilities.
- Added tests for coverage/risk accounting, zero-coverage abstention, baseline comparisons and predictor-state isolation. Awaiting CI.


## 2026-12-21 — Stages 1, 4 and 9 further expanded

### Stage 1: decimal arithmetic and indexed RMW
- PR #62 merged absolute, zero-page-indexed and absolute-indexed INC/DEC and ASL/LSR/ROL/ROR bus operations.
- The external bus campaign now reports **134,000 exact ordered traces across 67 opcode files**.
- PR #65 merged NMOS decimal ADC/SBC in the emulator and semantic predictor.
- The semantic campaign now reports **20,000 exact matches**, zero unsupported cases and zero decimal-mode skips across its ten selected opcode files.
- All required CI checks passed.

### Stage 4: held-out selective risk/coverage
- PR #64 merged the fixed-policy held-out evaluator.
- The synthetic regression fixture measured 6 accepted predictions out of 28 possible lane predictions, with 2 errors: empirical selective risk 1/3 and coverage 6/28.
- A stricter policy abstained on all predictions. This is a finite fixture result, not a generalization guarantee.
- All required CI checks passed.

### Stage 9: multi-source active probes
- PR #63 merged bounded active input selection for competing two-source byte laws.
- Source-lane order is preserved for directional subtraction.
- Probe plans report predicted partitions and remain explicitly unexecuted until an external observer supplies the actual observation.
- All required CI checks passed.


## 2026-12-21 — Stage 4 General Bit Predict audit and evidence gates (PR #67)

- Replaced the unsafe composite-modulus divide-by-power-of-two fallback in `gauss_elim_mod` with unit-pivot-only elimination. Non-unit-pivot systems abstain; this avoids false coefficient solutions but is incomplete.
- Added `fit_verified_orbit_key`, a shared prefix-fit/disjoint-suffix-validation contract.
- Refactored TraceCompressor, geometric ISA/GPU and Holographic Heap to retain only exact holdout-verified recurrence keys.
- Expanded geometric ISA recurrence identity to include the full coefficient vector and modulus, not just the first two coefficients.
- Set geometric ISA's window to twelve observations (ten fit plus two validation) to support recurrence orders up to five.
- Required twelve regular-lattice GPU thread observations; mapped actual thread IDs to sequence indices and rejected irregular training lattices.
- Added observed-window/extrapolation/abstention status methods and last-observed fallbacks.
- Removed synthetic-zero treatment for missing temporal memory addresses.
- Made holonomy correction opt-in and documented spectral chaos flags as heuristics, not proofs.
- Corrected recurrence complexity statements to O(log N); made benchmark scripts portable.
- CI: 17 General Bit Predict tests and 81 8-bit tests passed; CPU bridge, lane-evidence and pulse checks passed.
- Remaining mathematical limitation: complete solving over composite rings needs Smith normal form or prime-power/CRT treatment.
