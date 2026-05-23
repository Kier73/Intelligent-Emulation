# C_AGI Virtual Layer Operator

`C_AGI` is the first autonomous control plane for this workspace. It is not a
claim that AGI is solved; it is a runnable operator loop designed to keep
building toward that goal through evidence, compression, tool use, and
self-refinement.

The loop is deliberately simple and replayable:

1. observe the workspace and convert files into shape signatures
2. score pending tasks by value, novelty, evidence gap, and estimated energy
3. act through bounded local tools and Virtual Layer package integrations
4. persist every task, observation, action, and cycle in JSONL ledgers
5. create the next frontier from weak evidence and compression pressure

## Quick Start

From `C:\Users\kross\Downloads\Virtual Layer 1.0`:

```powershell
$env:PYTHONPATH="C_AGI;src"
python -m c_agi.cli bootstrap --goal "Build the Virtual Layer autonomous operator"
python -m c_agi.cli cycle --max-actions 4
python -m c_agi.cli status
```

Or run the bootstrap and several cycles together:

```powershell
$env:PYTHONPATH="C_AGI;src"
python -m c_agi.cli run --goal "Build the Virtual Layer autonomous operator" --cycles 3 --max-actions 4
```

## State Layout

Runtime state is written under `C_AGI/state` by default:

- `tasks.jsonl`: append-only task graph
- `observations.jsonl`: shape signatures and metrics
- `actions.jsonl`: tool/action receipts
- `cycles.jsonl`: selected tasks, actions, and next tasks
- `compressed_context.md`: compact human/operator context snapshot
- `code_synthesis/*.proposal.json`: scoped patch proposals
- `code_synthesis/*.proof.json`: acceptance-test proof receipts
- `operator_status.json`: latest status projection
- `patch_application/*.plan.json`: explicit patch operation plans
- `patch_application/*.implementation.json`: applied patch verification receipts
- `patch_application/*.diff`: unified diff artifacts
- `operation_planning/*.operation_plan.json`: proposal-to-operation planner receipts

The scheduler uses semantic task fingerprints to keep repeated frontier tasks
from crowding out new work. A bounded code-synthesis proof promotes its proposal
into a `patch_job`, separating proposal verification from file mutation.
When the pending frontier reaches zero, C_AGI seeds a new frontier from a compact
projection of recent evidence instead of going idle.

Patch jobs only mutate files when the task payload contains explicit operations,
such as `replace_once`, `append_once`, or `create`. Each operation is checked
against its preimage before writing, then the configured acceptance tests run.

## Design Boundary

This package favors bounded autonomy: it can inspect the workspace, run the
existing Virtual Layer foundation suite when available, write compressed context,
and create follow-up tasks. Internet and shell hooks are implemented as explicit
tools for future scheduling, but the default autonomous cycle starts with local
evidence so every step remains cheap and replayable.
## Operation Planning

Bounded proposals can be promoted into explicit patch operations. The planner
starts with conservative text operations whose preconditions are checked before
writing, then patch application records a diff and reruns acceptance tests.
