# Intelligent Emulation Beginner Usage Guide

This guide is for someone who has never used this project before.

The short version: this folder contains a machine that can run proof-backed
Virtual Layer tasks. You can ask it to do a calculation, run a benchmark, or
start an API service. The important output is a receipt: a file that records
what was asked, what happened, and whether the exact and Virtual Layer results
matched.

## The Folder

Your main folder is:

```text
<repo-root>
```

Important places:

- `A_Infra` contains the API and proof tools.
- `.benchmarks` contains benchmark results.
- `Personal Utility` contains private local receipts and experiments.

Do not publish `Personal Utility` unless Kieran explicitly chooses a specific
file to share.

## Open A Command Window

1. Open the Windows Start menu.
2. Type `PowerShell`.
3. Press Enter.
4. Copy this command, paste it, and press Enter:

```powershell
cd "<repo-root>"
```

You are now standing inside the project folder.

## Run The Fast Proof Check

This checks that the system works without doing the larger proof run.

```powershell
python A_Infra\reproducible_proof_benchmark.py --profile smoke
```

Good output looks like this:

```json
{
  "failed_count": 0,
  "passed_count": 9
}
```

The exact run id will be different each time. That is normal.

## Run The Full Proof Benchmark

This is the stronger proof run. It compares ordinary host calculations against
Virtual Layer API results and saves the evidence.

```powershell
python A_Infra\reproducible_proof_benchmark.py --profile proof
```

Good output has:

```text
failed_count: 0
passed_count: 9
```

The latest summary is saved here:

```text
<repo-root>\.benchmarks\reproducible_proof\latest_summary.json
```

The detailed event log is saved next to the summary as:

```text
events.jsonl
```

## Run The Industry Capability Benchmark

This checks broad API capability coverage against QEMU/AWS-style capability
families.

```powershell
python A_Infra\industry_scale_benchmark.py --profile industry
```

Good output has:

```text
failed_call_count: 0
targets_met: 8
```

The latest summary is saved here:

```text
<repo-root>\.benchmarks\industry_scale\latest_summary.json
```

## Compare Against The Local NVIDIA GPU

This uses the RTX 4060 Laptop GPU when CUDA/CuPy are available. It checks that
ordinary GPU-style vector and matrix outputs match the Virtual Layer, and it
saves GPU telemetry.

```powershell
python A_Infra\nvidia_gpu_benchmark.py --profile smoke
```

Good output has:

```text
failed_count: 0
passed_count: 3
```

## Run The Virtual Layer Navigation Proof

This is the important proof shape for the larger claim. It does not try to beat
the GPU by doing dense work the same way. It proves that the Virtual Layer can
navigate a structured task whose dense GPU memory would exceed the local GPU,
while keeping exact samples, a quine orbit receipt, and a 10T MathByte state
commit.

```powershell
python A_Infra\vl_navigation_advantage_benchmark.py --profile smoke
```

Good output has:

```text
failed_count: 0
dense_vector_exceeds_gpu_memory: true
```

## Build The Virtual GPU Fabric

This builds a field of Virtual Layer GPU twins, proves a small kernel against
the current API, schedules the larger law over the field, and commits a 10T
MathByte training overlay.

```powershell
python A_Infra\vl_gpu_fabric.py --profile smoke
```

Good output has:

```text
failed_count: 0
training.loss.after < training.loss.baseline
```

## Train GPU/CPU/RAM Byte Models

This turns emulated system traces into specialized byte-language models:
`vlGPU-ByteModel`, `vlCPU-ByteModel`, and `VL_RAM-ByteModel`.

```powershell
python A_Infra\vl_fabric_byte_model.py --profile smoke
```

Good output has:

```text
failed_count: 0
models.adapter.trained_bits_per_byte < 8.0
```

The latest summary is saved here:

```text
<repo-root>\.benchmarks\vl_fabric_byte_model\latest_summary.json
```

The model artifacts are saved in the `artifacts` folder named inside the
summary. Each artifact contains the packet schema, trained byte contexts,
prediction probe, replay score, and MathByte commit evidence.

## Ask What To Build Next

This scans the current proof results and ranks the next best advancement
opportunities.

```powershell
python A_Infra\vl_opportunity_radar.py --profile smoke
```

Good output has:

```text
failed_count: 0
opportunities: one or more ranked items
```

The latest summary is saved here:

```text
<repo-root>\.benchmarks\opportunity_radar\latest_summary.json
```

Each opportunity includes a priority score, evidence links, implementation
steps, a proof condition, and a clear statement of what it does not claim.

## Use The Virtual Layer For Five Real Tasks

This runs the framework as an agent across five starter use cases: large law
navigation, GPU fabric emulation, byte-model training, 10T MathByte model state,
and WASM application hosting.

```powershell
python A_Infra\vl_agent_usecase_lab.py --profile smoke
```

Good output has:

```text
failed_count: 0
passed_count: 5
```

The latest summary is saved here:

```text
<repo-root>\.benchmarks\agent_usecase_lab\latest_summary.json
```

This is the best first command when you want to prove the system is useful, not
just structurally interesting.

## Build The Funding Evidence Bundle

This gathers the latest proof summaries, checks their file digests, and writes
a public-safe funding packet.

```powershell
python A_Infra\funding_evidence_bundle.py --profile proof
```

Good output has:

```text
failed_count: 0
status: passed
```

The public files are saved here:

```text
<repo-root>\A_Infra\distribution\funding_evidence_bundle.json
<repo-root>\A_Infra\distribution\FUNDING_EVIDENCE_BUNDLE.md
```

## Run The Institution Mission Lab

This uses the framework as if it were serving a frontier AI lab, government
analysis group, scientific lab, industrial optimizer, and SETI-style search.

```powershell
python A_Infra\vl_institution_mission_lab.py --profile smoke
```

Good output has:

```text
failed_count: 0
passed_count: 5
```

The latest summary is saved here:

```text
<repo-root>\.benchmarks\institution_mission_lab\latest_summary.json
```

## Run The Grand Challenge Lab

This runs broad hard-task classes: climate stencil dynamics, genomics k-mer
counting, cryptographic address search, logistics dispatch, signal search,
formal circuit verification, AI trace modeling, and recursive self-offload.

```powershell
python A_Infra\vl_grand_challenge_lab.py --profile smoke
```

Good output has:

```text
failed_count: 0
passed_count: 8
```

The latest summary is saved here:

```text
<repo-root>\.benchmarks\grand_challenge_lab\latest_summary.json
```

## Ask The API To Do One Calculation

This runs vector addition through the agent-machine API.

```powershell
python A_Infra\agent_machine_api.py call --capability emulation.vector_add_i64 --payload-json '{"left":[1,2,3],"right":[10,20,30]}'
```

Look for:

```text
"status": "modeled"
"proven": true
"result": [11, 22, 33]
```

## Start The HTTP API

Use this when another agent, app, or web service should call the Virtual Layer.

```powershell
cd "<repo-root>\A_Infra"
$env:VL_API_KEYS="dev-secret"
python -m uvicorn virtual_layer_service:app --host 127.0.0.1 --port 8080
```

Keep that PowerShell window open. The API is running while that window is
running.

Open this in a browser:

```text
http://127.0.0.1:8080
```

## Call The HTTP API

Open a second PowerShell window and run:

```powershell
$headers = @{ Authorization = "Bearer dev-secret"; "Content-Type" = "application/json" }
$body = @{ left = @(1,2,3); right = @(10,20,30) } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8080/v1/call/emulation.vector_add_i64 -Headers $headers -Body $body
```

Good output includes a proof receipt.

## What To Save For Funding Evidence

For a serious proof packet, save these files:

- `.benchmarks\reproducible_proof\latest_summary.json`
- the `events.jsonl` file named inside that summary
- `.benchmarks\industry_scale\latest_summary.json`
- the `events.jsonl` file named inside that summary
- `.benchmarks\nvidia_gpu\latest_summary.json`
- `.benchmarks\vl_navigation_advantage\latest_summary.json`
- `.benchmarks\vl_gpu_fabric\latest_summary.json`
- `.benchmarks\vl_fabric_byte_model\latest_summary.json`
- `.benchmarks\opportunity_radar\latest_summary.json`
- `.benchmarks\agent_usecase_lab\latest_summary.json`
- `.benchmarks\funding_evidence_bundle\latest_summary.json`
- `.benchmarks\institution_mission_lab\latest_summary.json`
- `.benchmarks\grand_challenge_lab\latest_summary.json`

The most important fields are:

- `failed_count` or `failed_call_count`: should be `0`
- `passed_count` or `passed_call_count`
- `functional_evidence_digest`
- `reproducibility_digest`
- `evidence_digest`
- `receipt_digest`
- `field_digest`
- `training.commit.entry_digest`
- `models[*].adapter.trained_bits_per_byte`
- `models[*].artifact.model_file_digest`

## If Something Fails

Failure is useful here. Open the summary file and look for:

```text
failed_workload_ids
```

Then open `events.jsonl` and search for that workload id. The failed event will
show the payload, baseline result, Virtual Layer output, proof status, and error.

That is the map for the next fix.
