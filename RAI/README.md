# RAI — Recursive Artificial Intelligence

RAI is **Recursive Artificial Intelligence** built from **Virtual Layer** dynamics:
confirmed **grounds** (reference bytes + laws, plus `A_Infra` post-ground receipts),
**navigable** synthetic and fabric coordinates, **navigation confidence** as the
operational bottleneck, and **proof-scale** VL GPU fabric when you opt into
datacenter-class workloads (outcomes are always receipted, including OOM).

The objective is the **full path** where the system **improves its operation**
using the **Intelligent Emulation** architecture—not a reduced demo loop.

See **`SUPERINTELLIGENCE.md`** for theory alignment (VL compressed theory, scarcity
compression), checkpoint ladder **CP0–CP7**, and CLI **`evolve`**.

## Layout

| Module | Role |
|--------|------|
| `rai/registry.py` | Operation specs, versioned registry |
| `rai/reference_ops.py` | Deterministic `Ref(op, input) -> output` |
| `rai/byte_codec.py` | 36-byte rows: `op_u16be`, `sample_u16be`, input(16), output(16) |
| `rai/synthetic_factory.py` | Seeded deterministic dataset shards |
| `rai/context_table.py` | Exact `(context -> next byte)` table + greedy decode (default learner) |
| `rai/ngram_model.py` | Optional Laplace n-gram (experimental) |
| `rai/verifier.py` | Held-out exact match + certification record |
| `rai/trainer.py` | Shards → train table on all rows → certify on held-out split |
| `rai/router.py` | Table path with reference fallback |
| `rai/factory_loop.py` | Gated expansion cycle (registry + train + certify) |
| `rai/checkpoints.py` | **CP0–CP7** suite: registry → shards → train → **VL ground ops** → optional fabric proof → confidence → optional CP7 |
| `rai/vl_ground_operations.py` | All VL **post-ground** navigations (`affine_mod`, `repeated_add_mod`, `lcg`) + **universal compute frontier** |
| `rai/cp7_translation.py` | **CP7** (experimental): local corpus manifest + scarcity + consensus + external verifier hook |
| `rai/recursive_policy.py` | **Pre-recursion autonomy**: `next_cycle_plan.json` (training, proof, registry, external fetch intents) |
| `rai/recursive_loop.py` | Evolution cycle: policy → external bytes → suite → **post-recursion** registry persist |
| `rai/registry_state.py` | Persisted **self-modifying registry** (whitelisted ops, e.g. `rotate_left_lane`) |
| `rai/agent_geometry.py` | **Channel plane** `inbox.jsonl` + sync to `guidance/instructions.json` |
| `rai/external_channel.py` | URL → bytes + receipts when `RAI_ALLOW_EXTERNAL_FETCH=1` |
| `rai/channel_commands.py` | `process_channel_inbox`: structured packets → `guidance/instructions.json` |
| `rai/distill_external.py` | Receipt bytes → 36-byte rows + manifest + certification (declared codecs) |
| `rai/post_ground_bridge.py` | CP3 receipt: compact bridge summary + full `vl_ground_operations` suite payload |
| `rai/datacenter_honest.py` | Proof-profile VL GPU fabric probe; receipted failure / optional smoke fallback |
| `rai/navigation_confidence.py` | Operational confidence metrics |
| `rai/scarce_registry.py` | Scarcity-budgeted registry (MathByte 84 pattern) |

## Row format

Each row is **36 bytes**: operation index, sample index (for reproducible splits
and reporting), 16-byte input lane, 16-byte output lane. The default **context
width** is 20 so the first predicted output byte sees the full `op || sample ||
input` prefix.

## North-star dashboard

Aggregate **VL GPU fabric** (smoke vs proof profiles), **RAI certification**, sibling
**8/16/32/64-bit** predictor trees, and **multi-lane** (table + n-gram) consensus
samples into one JSON report plus a strictly derived **`si_shaped_index`**
(a dashboard coordinate, not a claim of SI).

```bash
python -m rai.cli north-star --out .rai_runs/north_star --samples 400
```

```bash
python -m rai.cli channel human --state .rai_state/evolve --text "note"
python -m rai.cli channel merge --state .rai_state/evolve --json "{\"training_distribution\":{\"samples_multiplier\":1.1}}"
python -m rai.cli channel fetch --state .rai_state/evolve --url https://example.com --max-bytes 8192
python -m rai.cli channel proof --state .rai_state/evolve --fabric --min-cert-rate 0.995
python -m rai.cli distill --state .rai_state/evolve --receipt deadbeef --codec identity_lanes_v1
python -m rai.cli policy --state .rai_state/evolve
python -m rai.cli evolve --state .rai_state/evolve --samples 400
python -m rai.cli evolve --state .rai_state/evolve --cp7-experimental   # needs state/cp7/corpus_manifest.json + spans
python -m rai.cli evolve --state .rai_state/evolve --fabric-proof   # proof-profile VL GPU fabric; may OOM (receipted)
```

## Quick start

```bash
cd RAI
pip install -e .
rai train --samples 8000 --out .rai_runs/default
rai factory --cycles 2 --out .rai_runs/factory
```

Or without install:

```bash
cd RAI
python -m rai.cli train --samples 8000 --out .rai_runs/default
```

## Design rules

1. **No `op_id` in training without a passing reference + invariants** in registry.
2. **Datasets are content-addressed** manifests over immutable shards.
3. **Expansion** only through explicit registration (`registry.register`); the
   factory loop never invents new semantics without a reference.

## Relation to Intelligent Emulation

This package is the **evolution kernel** in the same workspace as `A_Infra`: it
runs **VL ground operations** (post-ground + frontier), trains and certifies on
byte rows, and can call **proof-profile** fabric codepaths—so RAI compounds against
the same Intelligent Emulation surfaces (MathByte, multi-bit predictors, x402),
not a forked toy stack.
