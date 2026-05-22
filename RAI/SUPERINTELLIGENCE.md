# Building toward superintelligence (operational meaning)

“Superintelligence” is not shipped as a single model weight. In this workspace it
means **engineering a system that can keep compounding competence without
compounding uncheckable error**.

## Five invariants (what we actually build)

1. **Verifiable surface growth**
   Every new capability is an `op_id` with a **reference** cheaper than the
   learner, plus invariants. The learner (table, n-gram, multi-width predictor, or
   VL fabric schedule) is **optional compression** on top of truth—not a replacement.

2. **Receipts over rhetoric**
   Training shards, manifests, certification JSON, and (when wired) VL fabric
   field digests are **evidence objects**. If it is not logged and hash-stable, it
   does not count as progress.

3. **Adaptive compute, bounded risk**
   VL GPU fabric is “adaptive” in the sense of **profiles** (smoke vs proof) and
   host-aware defaults: constrained hosts use smaller fields; large virtual
   coordinates are explicit workloads. **Risk** stays bounded by reference fallback
   and explicit memory gates.

4. **Multi-lane cognition**
   Multiple predictors (context table, n-gram, optional 8/16/32/64-bit stacks)
   compete only under a **router** that measures hit-rate and always preserves a
   correctness floor via the reference.

5. **Corrigibility as architecture**
   Any lane can be disabled, rolled back, or demoted by evidence. Expansion
   (`factory_loop`) adds operations only through **registry.register**, never by
   silently rewriting laws.

## Why this matches “pieces already in the universe”

Models, emulators, and fabric proofs are **substrates**. Superintelligence-shaped
engineering is the **graph** that connects them: data → train → certify → route
→ audit → expand. **RAI** is the **Recursive Artificial Intelligence** control loop
that binds **Virtual Layer** ground receipts and byte-level emulation into one
evolving system; **Intelligent Emulation** supplies the industrial surfaces (VL,
x402, MathByte, multi-bit predictors).

## Non-goals

- Proving consciousness or moral status of software.
- Replacing KYC, law, or human accountability with automation.
- Claiming a closed-form “SI score” that is not a strict function of auditable artifacts.

The code path `rai north-star` emits a **NorthStarReport**: a finite JSON vector
you can trend over time—**not** a proof of SI, but a disciplined dashboard toward
SI-shaped engineering. The scalar `si_shaped_index` is clamped to **[0, 1]** and
is built only from certification rates, table density, and a binary VL fabric probe.

---

## RAI = Recursive Artificial Intelligence (VL dynamics)

The objective is the **full implementation path**: a system that **improves its
operation** using the **architecture of Intelligent Emulation**—not a reduced
toy narrative. Concretely, RAI:

1. Applies **VL ground operations** from `A_Infra` (all post-ground affine-ring
   navigations plus the universal compute frontier report) and records receipts
   under each evolution state (`rai/vl_ground_operations.py`, surfaced via CP3).
2. Fixes **byte grounds** (registry references + invariants), generates
   **deterministic** synthetic coordinates, **trains** compressors, **certifies**
   on held-out rows, and measures **navigation confidence**.
3. Optionally runs **proof-profile VL GPU fabric** at datacenter-class coordinates
   (CP4): real attempts, **receipted outcomes** including OOM and profile
   degradation only when explicitly allowed (`RAI_ALLOW_SMOKE_FALLBACK=1`).
4. Optionally runs the **CP7** translation gate on declared corpora (manifest +
   span files).

## Ground truth (VL compressed theory, compressed)

- A **confirmed ground** under a defined operation opens a **navigable** transform
  space; **deductive** moves collapse sequential work where laws compose (see
  `post_ground_compute` in `A_Infra`).
- The practical bottleneck is not “scale” in the abstract but **confidence in
  navigation**: coherent traversal with receipts (measured in RAI as
  `navigation_confidence`, not vibes).
- **Scarcity compression** (`MathByte Structure Docs/84_Scarcity_Compression.md`):
  an unconstrained operation registry is not general intelligence—it is an
  unbounded search problem. RAI carries a `ScarceRegistry` pattern for future
  budgeted expansion.

## Key checkpoints (machine-gated evolution)

| ID | Gate | Meaning |
|----|------|---------|
| CP0 | Registry laws | Determinism + invariants on synthetic lanes |
| CP1 | Synthetic shards | Deterministic dataset + digests |
| CP2 | Train + certify | Context table + certification JSON |
| CP3 | VL ground operations | Full **post-ground** suite (`repeated_add_mod`, `affine_mod`, `lcg`) + **universal compute frontier** report; skipped if `A_Infra` absent (advisory for suite pass) |
| CP4 | VL GPU fabric (proof) | Proof-profile fabric run; failures and memory limits are **first-class receipts** |
| CP5 | Navigation confidence | Held-out replay metrics under the table |
| CP6 | Factory expansion | New `op_id` only via explicit registry growth |
| **CP7** | Internet-scale translation (gated) | `rai/cp7_translation.py`: local **manifest + span files**, **scarcity** caps, **consensus**, **ExternalVerifier** hook (development verifier default). Enable: `RAI_CP7_EXPERIMENTAL=1` or `rai evolve --cp7-experimental`. Hard gate: `RAI_CP7_REQUIRED=1`. Encodings: `rai_training_rows_v1`, `raw_lanes_v1`. |

Run: `python -m rai.cli evolve --state <dir> [--fabric-proof] [--cp7-experimental] [--no-recursive-policy]`
(Legacy: `--honest-datacenter` / `RAI_RUN_HONEST_DATACENTER=1`; equivalent: `RAI_FABRIC_PROOF=1`.)

## Recursive autonomy (three axes + channel plane)

Each `evolve` cycle (unless `--no-recursive-policy`) runs **pre-recursion autonomy**:
`next_cycle_plan.json` is derived from the last suite + journal, merged with
`guidance/instructions.json` and channel-plane notes, then optional **external
URL→bytes** fetches (receipted; requires `RAI_ALLOW_EXTERNAL_FETCH=1`) under global
`RAI_BUDGET_*` caps. The plan adjusts **training distribution** (sample multipliers,
optional **OOF** second-shard family `oof_b`, `ops_filter`, seed nudges on stagnation),
**proof obligations** (`min_cert_rate`; fabric/CP7 only when `RAI_ALLOW_POLICY_FABRIC` /
`RAI_ALLOW_POLICY_CP7`), and proposes **registry** extensions. **Post-recursion
autonomy** persists whitelisted registry rows (e.g. `rotate_left_lane`) into
`registry_state.json` after a passing suite.

Agents connect via **`rai channel …`** (structured packets) or legacy **`rai channel-send`**; merges land in `guidance/instructions.json`. External bytes are distilled with **`rai distill`** (declared codecs + certification).

- **`rai channel human --state <dir> --text "…"`** — notes → `channel_notes`.
- **`rai channel merge --state <dir> --json '{"training_distribution":{"samples_multiplier":1.1}}'`** (or `--json-file`) — deep-merge into `merge_into_plan`.
- **`rai channel fetch --state <dir> --url https://… --max-bytes N`** — queue fetch (executed when `RAI_ALLOW_EXTERNAL_FETCH=1`).
- **`rai channel proof --state <dir> [--min-cert-rate 0.995] [--fabric] [--cp7] [--cp7-required]`** — merge `proof_obligations` hints.

Each `channel` subcommand appends to the inbox then **applies** `process_channel_inbox` immediately (writes guidance, archives inbox).

**`rai distill --state <dir> --receipt <hex-prefix> --codec identity_lanes_v1`** reads `external_bytes/<stem>.bin` + `.receipt.json`, emits `distilled/<stem>_<codec>/rows.bin` + manifest + `certification.json` (uses `certify(..., only_ops_in_validation=True)` so single-op distill rows do not fail on unused registry ops).

## VL GPU fabric proof-scale (CP4)

By default CP4 is **skipped** on small hosts. With `--fabric-proof`,
`RAI_FABRIC_PROOF=1`, or legacy `RAI_RUN_HONEST_DATACENTER=1`, RAI runs the VL GPU
fabric at **proof** profile. **MemoryError** is recorded as `memory_error` unless
`RAI_ALLOW_SMOKE_FALLBACK=1` (explicit degradation only).
