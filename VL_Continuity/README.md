# VL_Continuity

VL_Continuity is a runnable prototype of a self-persisting byte-language
continuity engine. Its durable ground coordinate is:

```text
(branch_id, q0, rotor_axis, theta, chirality, t, payload_digest)
```

That coordinate persists even when no daemon is running. A later process can
rebuild the state at timestamp `t` with:

```text
r(t) = cos(t*theta) + axis*sin(t*theta)
q_t  = r(t) * q0              # left chirality
q_t  = q0 * r(t)              # right chirality
```

## Files

- `vl_geometry.py` - S3 quaternion math, chiral operators, Feistel4 quine, O(1) temporal daemon.
- `vl_map.py` - Living Map JSONL persistence, S3 KD-tree search, JSONL validator, lateral transfer with chirality.
- `vl_blm.py` - dense earned-memory traces plus procedural geodesic retrieval.
- `vl_model_stage.py` - ground model/hardware-emulation stages and generate staged upgrade paths.
- `vl_stage_grounder.py` - digest local bGPT/VL_10T artifacts and write a navigation receipt.
- `vl_observer.py` - observer API/CLI for timestamp scrubbing, branching, and undo.
- `vl_replay.py` - replay and verify a ground receipt.
- `run_demo.py` - smoke demo.
- `tests/test_vl_continuity.py` - verification.

## Run

```powershell
python run_demo.py
python vl_observer.py demo --timestamp 12.5
python vl_replay.py --ground-id <ground_id>
python vl_stage_grounder.py --timestamp 55.5
python -m pytest tests -q
```

The implementation is intentionally falsifiable and local: no claim is made
that it stores literal 500B or 10T parameters. Instead, it implements the
coordinate mechanics for earned dense traces and procedural transform laws.

Every new Living Map row now carries an evidence receipt with byte digest,
Feistel round-trip proof, daemon descriptor, nearest-ground context, replay
formula, and replay command.
