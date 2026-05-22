"""Receipt-gated runtime for RAI emulation offload edges.

The topology says which task/backend edges are ready. This module takes the next
step: execute deterministic local proof adapters for those ready edges and bind
each result with input/output digests. It still avoids spawning external
processes; wider CPU/GPU/FPGA execution should enter only after it can return
the same receipt contract.
"""

from __future__ import annotations

import importlib.util
import json
import math
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, Mapping

from rai.chaotic_arx_chunk_map import navigate_sha256_arx_chunk_map, verify_sha256_arx_chunk_map
from rai.coordinate_memory import store_coordinate_artifact, verify_coordinate_memory_index
from rai.ground_transform_receipt import canonical_json, digest_payload, jsonable


SCHEMA = "rai.emulation_offload_runtime.v1"
RECEIPT_SCHEMA = "rai.emulation_offload_receipt.v1"
BACKEND_EXECUTION_SCHEMA = "rai.emulation_backend_execution.v1"
PROCESS_ISOLATION = "python_subprocess_json_stdout"


def _workspace_root() -> Path:
    """Return the Intelligent Emulation workspace root inferred from this file."""
    # Math: module path workspace/RAI/rai/emulation_offload_runtime.py maps to
    # the shared workspace by deleting the suffix RAI/rai/module.py.
    return Path(__file__).resolve().parents[2]


def _read_json(path: Path) -> dict[str, Any] | None:
    """Read a JSON object from disk if it exists and parses."""
    # Math: bytes -> JSON is a partial projection; failure is represented as
    # absence so a missing proof never becomes inferred success.
    if not path.is_file():
        return None
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    return value if isinstance(value, dict) else None


def _load_module_from_path(module_name: str, path: Path, *, prepend_paths: tuple[Path, ...] = ()) -> Any:
    """Load one backend module from a concrete file path."""
    # Math: loading is a partial function L:(name,path,sys.path)->module. The
    # path tuple is a finite basis extension for resolving local imports.
    active_path = Path(path).resolve()
    if not active_path.is_file():
        raise FileNotFoundError(str(active_path))
    added: list[str] = []
    for item in reversed(tuple(Path(p).resolve() for p in prepend_paths)):
        text = str(item)
        if text not in sys.path:
            sys.path.insert(0, text)
            added.append(text)
    try:
        spec = importlib.util.spec_from_file_location(str(module_name), active_path)
        if spec is None or spec.loader is None:
            raise ImportError(f"cannot load module spec for {active_path}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        for text in added:
            if text in sys.path:
                sys.path.remove(text)


def _runtime_without_digest(runtime: Mapping[str, Any]) -> dict[str, Any]:
    """Remove self-referential and coordinate-memory fields before hashing."""
    # Math: H(R without H(R)) names the runtime coordinate without requiring a
    # cryptographic fixed point; index/store receipts are derived later.
    return {
        str(key): value
        for key, value in runtime.items()
        if str(key) not in {"runtime_digest", "runtime_store", "index_verification"}
    }


def _receipt_without_digest(receipt: Mapping[str, Any]) -> dict[str, Any]:
    """Remove the self-reference before hashing a dispatch receipt."""
    # Math: H(r without H(r)) is the receipt identity for one task/backend edge.
    return {str(key): value for key, value in receipt.items() if str(key) != "receipt_digest"}


def _edge_by_task(topology: Mapping[str, Any], task_id: str) -> dict[str, Any]:
    """Return a topology edge by task id, or an absent edge marker."""
    # Math: edge lookup is projection pi_task(E) over the finite relation
    # E subset Tasks x Backends.
    edges = topology.get("edges") if isinstance(topology.get("edges"), list) else []
    for edge in edges:
        if isinstance(edge, Mapping) and str(edge.get("task_id", "")) == str(task_id):
            return dict(edge)
    return {
        "task_id": str(task_id),
        "ready": False,
        "preferred_backend": "",
        "available_backends": [],
        "math": "missing topology edge",
        "payload_contract": {},
    }


def _ready_edges(topology: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Return ready topology edges in deterministic order."""
    # Math: ready_edges = {e in E | ready(e)=true}, ordered by task id for a
    # repeatable finite dispatch schedule.
    edges = topology.get("edges") if isinstance(topology.get("edges"), list) else []
    ready = [dict(edge) for edge in edges if isinstance(edge, Mapping) and bool(edge.get("ready"))]
    ready.sort(key=lambda edge: str(edge.get("task_id", "")))
    return ready


def _byte_profile(data: bytes) -> dict[str, Any]:
    """Return a finite entropy profile for a byte payload."""
    # Math: Shannon entropy H(X)=-sum_b p(b)log2(p(b)) over byte frequencies;
    # density H/8 is the normalized byte uncertainty.
    total = len(data)
    counts: dict[int, int] = {}
    for byte in data:
        counts[int(byte)] = counts.get(int(byte), 0) + 1
    entropy = 0.0
    if total:
        for count in counts.values():
            p = float(count) / float(total)
            entropy -= p * math.log2(p)
    return {
        "byte_length": total,
        "unique_byte_count": len(counts),
        "shannon_entropy_bits_per_byte": entropy,
        "normalized_entropy": entropy / 8.0 if total else 0.0,
        "byte_histogram_head": [{"byte": key, "count": counts[key]} for key in sorted(counts)[:16]],
    }


def _backend_execution_digest(execution: Mapping[str, Any]) -> str:
    """Return the digest of a backend execution without self-reference."""
    # Math: backend_digest=H(execution without backend_digest) names one
    # substrate call and its proof predicate.
    return digest_payload(
        {str(key): value for key, value in execution.items() if str(key) != "backend_execution_digest"},
        size=24,
    )


def _text_tail(text: str, *, limit: int = 512) -> str:
    """Return the bounded suffix of process text."""
    # Math: tail(s,n) is a lossy projection that bounds receipt size while
    # preserving the most recent failure evidence.
    value = str(text or "")
    return value[-int(limit) :] if len(value) > int(limit) else value


def _failed_backend_execution(
    *,
    backend_id: str,
    adapter_id: str,
    error: Exception,
    execution_isolation: str = "in_process",
    details: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Return an explicit failed backend execution coordinate."""
    # Math: backend failure remains an element of the receipt algebra with
    # verified=false; it is never collapsed into absence or success.
    execution: dict[str, Any] = {
        "schema": BACKEND_EXECUTION_SCHEMA,
        "backend_id": str(backend_id),
        "adapter_id": str(adapter_id),
        "execution_isolation": str(execution_isolation),
        "verified": False,
        "error_type": type(error).__name__,
        "error": str(error),
    }
    if details:
        execution["failure_details"] = dict(details)
    execution["backend_execution_digest"] = _backend_execution_digest(execution)
    return jsonable(execution)


def _invoke_byte_channel_reservoir_backend_in_process() -> dict[str, Any]:
    """Invoke the Byte Channel reservoir interpreter on a small LFSR ground."""
    # Math: a Galois LFSR transition is s_(t+1)=(s_t>>1) XOR (poly if LSB=1).
    # The ByteModel proof compares learned next-state bytes to the physical step.
    backend_id = "byte_channel_reservoir"
    adapter_id = "byte_channel.reservoir_lfsr_probe"
    try:
        workspace = _workspace_root()
        module = _load_module_from_path(
            "rai_backend_byte_channel_reservoir",
            workspace / "Byte Channel" / "reservoir_byte_interpreter.py",
        )
        lfsr = module.GaloisLFSR(width=8, seed=0x5A)
        for _ in range(16):
            lfsr.step()
        history = list(lfsr.history)
        model = module.SubstrateByteModel()
        model.train(history)
        start = history[-2]
        expected = history[-1]
        predicted = model.predict(start)
        navigated = model.navigate(start, 1)[-1]
        stats = model.stats()
        verified = bool(predicted == expected and navigated == expected and float(stats.get("determinism_ratio", 0.0)) >= 1.0)
        execution: dict[str, Any] = {
            "schema": BACKEND_EXECUTION_SCHEMA,
            "backend_id": backend_id,
            "adapter_id": adapter_id,
            "execution_isolation": "in_process",
            "verified": verified,
            "input": {
                "width": 8,
                "seed": 0x5A,
                "training_transition_count": max(0, len(history) - 1),
            },
            "output": {
                "start_state_hex": start.hex(),
                "expected_state_hex": expected.hex(),
                "predicted_state_hex": predicted.hex(),
                "navigated_state_hex": navigated.hex(),
                "stats": stats,
            },
            "predicate": "learned_next_state == physical_next_state && determinism_ratio == 1",
            "math": "s_(t+1)=(s_t>>1) XOR feedback_poly over GF(2)^8; ByteModel learns observed transition map",
        }
        execution["backend_execution_digest"] = _backend_execution_digest(execution)
        return jsonable(execution)
    except Exception as exc:
        return _failed_backend_execution(backend_id=backend_id, adapter_id=adapter_id, error=exc)


def _invoke_chaotic_cpu_backend_in_process() -> dict[str, Any]:
    """Invoke the Chaotic CPU register substrate on a tiny ARX-style law."""
    # Math: ARX probe computes rot_r((x+k+w) mod 2^32,7) XOR y, matching the
    # modular ring operations exposed by ChaoticRegister.
    backend_id = "chaotic_cpu_emulator"
    adapter_id = "chaotic_cpu.register_arx_probe"
    try:
        workspace = _workspace_root()
        module = _load_module_from_path(
            "rai_backend_chaotic_cpu",
            workspace / "Chaotic CPU" / "chaotic_cpu_emulator.py",
            prepend_paths=(workspace / "General Bit Predict", workspace / "VL_Continuity"),
        )
        x0 = 0x6A09E667
        k_word = 0x428A2F98
        w_word = 0x00000001
        y_word = 0xBB67AE85
        reg = module.ChaoticRegister("A", 32, x0)
        reg.add(k_word)
        reg.add(w_word)
        reg.rot_r(7)
        reg.xor(y_word)
        expected = ((((x0 + k_word + w_word) & 0xFFFFFFFF) >> 7) | (((x0 + k_word + w_word) & 0xFFFFFFFF) << 25)) & 0xFFFFFFFF
        expected ^= y_word
        expected &= 0xFFFFFFFF
        observed = int(reg.get()) & 0xFFFFFFFF
        execution: dict[str, Any] = {
            "schema": BACKEND_EXECUTION_SCHEMA,
            "backend_id": backend_id,
            "adapter_id": adapter_id,
            "execution_isolation": "in_process",
            "verified": observed == expected,
            "input": {
                "x0": x0,
                "k_word": k_word,
                "w_word": w_word,
                "y_word": y_word,
            },
            "output": {
                "observed": observed,
                "expected": expected,
            },
            "predicate": "ChaoticRegister ARX-style modular ring result equals closed-form arithmetic",
            "math": "rot_r((x+k+w) mod 2^32,7) XOR y",
        }
        execution["backend_execution_digest"] = _backend_execution_digest(execution)
        return jsonable(execution)
    except Exception as exc:
        return _failed_backend_execution(backend_id=backend_id, adapter_id=adapter_id, error=exc)


def _invoke_a_infra_byte_task_backend_in_process(root: Path, topology: Mapping[str, Any]) -> dict[str, Any]:
    """Invoke A_Infra's byte-task runtime on a digest-bound RAI carrier."""
    # Math: A_Infra maps a finite task carrier to bytes, classifies its theorem
    # route, and returns proof=true iff representation and subproofs hold.
    backend_id = "a_infra_agent_machine"
    adapter_id = "a_infra.byte_task_runtime.apply_byte_task"
    try:
        workspace = _workspace_root()
        module = _load_module_from_path(
            "rai_backend_a_infra_byte_task_runtime",
            workspace / "A_Infra" / "byte_task_runtime.py",
            prepend_paths=(workspace / "A_Infra", workspace / "General Bit Predict"),
        )
        trace = [bytes([(7 + 3 * t) & 0xFF, (11 + 5 * t) & 0xFF, 42]).hex() for t in range(12)]
        target = 11
        payload = {
            "object": {
                "state_root": str(root),
                "source_offload_digest": topology.get("offload_digest", ""),
                "ready_task_ids": topology.get("ready_task_ids", []),
            },
            "operation_descriptor": {
                "operation": "linear_recurrence",
                "target_timestamp": target,
                "transition_known": True,
            },
            "trace_snapshots": trace,
            "target_cycle": target,
            "expected_snapshot": trace[target],
            "word_bits": 8,
        }
        result = module.apply_byte_task(payload)
        proof = result.get("proof") if isinstance(result.get("proof"), Mapping) else {}
        bit_prediction = result.get("bit_prediction") if isinstance(result.get("bit_prediction"), Mapping) else {}
        bit_proof = bit_prediction.get("proof") if isinstance(bit_prediction.get("proof"), Mapping) else {}
        byte_profile = result.get("byte_profile") if isinstance(result.get("byte_profile"), Mapping) else {}
        frontier = result.get("frontier") if isinstance(result.get("frontier"), Mapping) else {}
        assessment = frontier.get("operation_assessment") if isinstance(frontier.get("operation_assessment"), Mapping) else {}
        execution: dict[str, Any] = {
            "schema": BACKEND_EXECUTION_SCHEMA,
            "backend_id": backend_id,
            "adapter_id": adapter_id,
            "execution_isolation": "in_process",
            "verified": bool(proof.get("proven") and bit_proof.get("proven")),
            "input": {
                "trace_length": len(trace),
                "target_cycle": target,
                "payload_digest": digest_payload(payload, size=24),
            },
            "output": {
                "runtime_digest": result.get("runtime_digest", ""),
                "byte_length": byte_profile.get("byte_length", 0),
                "byte_entropy": byte_profile.get("byte_entropy", 0.0),
                "frontier_route": assessment.get("recommended_route", ""),
                "bit_prediction_proven": bool(bit_proof.get("proven")),
                "byte_accuracy": bit_proof.get("byte_accuracy"),
            },
            "predicate": "apply_byte_task proof.proven && bit_prediction proof.proven",
            "math": "finite task carrier -> canonical bytes; linear trace modeled by byte recurrence over Z/2^8Z",
        }
        execution["backend_execution_digest"] = _backend_execution_digest(execution)
        return jsonable(execution)
    except Exception as exc:
        return _failed_backend_execution(backend_id=backend_id, adapter_id=adapter_id, error=exc)


def _backend_child_env(workspace: Path) -> dict[str, str]:
    """Return the child-process environment for importing workspace modules."""
    # Math: the import basis is B=[workspace/RAI, workspace] plus the inherited
    # PYTHONPATH; prepending B makes the child execute the same local coordinate.
    env = os.environ.copy()
    roots = [str(Path(workspace).resolve() / "RAI"), str(Path(workspace).resolve())]
    inherited = str(env.get("PYTHONPATH", "")).strip()
    env["PYTHONPATH"] = os.pathsep.join([*roots, inherited]) if inherited else os.pathsep.join(roots)
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def _backend_child_result(stdout: str) -> dict[str, Any]:
    """Parse the final JSON object emitted by a backend child process."""
    # Math: stdout is a finite stream; the parent consumes the last JSON object
    # as the child coordinate and treats every parse failure as failed evidence.
    for line in reversed(str(stdout or "").splitlines()):
        if not line.strip():
            continue
        value = json.loads(line)
        if isinstance(value, dict):
            return value
        raise ValueError("backend child emitted a non-object JSON value")
    raise ValueError("backend child emitted no JSON object")


def _process_isolated_backend_execution(
    *,
    kind: str,
    backend_id: str,
    adapter_id: str,
    payload: Mapping[str, Any] | None = None,
    timeout_seconds: int = 20,
) -> dict[str, Any]:
    """Invoke one backend proof in a child Python process and re-digest it."""
    # Math: process isolation factors backend evaluation through
    # parent -> child -> JSON -> parent. The accepted coordinate is
    # H(child_result, process_boundary), so boundary evidence is part of proof.
    workspace = _workspace_root()
    child_code = "\n".join(
        [
            "import json",
            "import sys",
            "from pathlib import Path",
            "workspace = Path(sys.argv[1]).resolve()",
            "kind = sys.argv[2]",
            "payload = json.loads(sys.argv[3])",
            "sys.path.insert(0, str(workspace / 'RAI'))",
            "sys.path.insert(0, str(workspace))",
            "import rai.emulation_offload_runtime as runtime",
            "if kind == 'byte_channel_reservoir':",
            "    result = runtime._invoke_byte_channel_reservoir_backend_in_process()",
            "elif kind == 'chaotic_cpu':",
            "    result = runtime._invoke_chaotic_cpu_backend_in_process()",
            "elif kind == 'a_infra_byte_task':",
            "    result = runtime._invoke_a_infra_byte_task_backend_in_process(Path(payload['state_root']), payload['topology'])",
            "else:",
            "    raise ValueError(f'unknown backend kind: {kind}')",
            "print(json.dumps(result, sort_keys=True))",
        ]
    )
    try:
        child = subprocess.run(
            [
                sys.executable,
                "-c",
                child_code,
                str(workspace),
                str(kind),
                canonical_json(payload or {}),
            ],
            cwd=str(workspace),
            env=_backend_child_env(workspace),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=int(timeout_seconds),
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        return _failed_backend_execution(
            backend_id=backend_id,
            adapter_id=adapter_id,
            error=TimeoutError(f"backend child timed out after {timeout_seconds}s"),
            execution_isolation=PROCESS_ISOLATION,
            details={
                "timeout_seconds": int(timeout_seconds),
                "stdout_tail": _text_tail(exc.stdout or ""),
                "stderr_tail": _text_tail(exc.stderr or ""),
            },
        )
    if int(child.returncode) != 0:
        return _failed_backend_execution(
            backend_id=backend_id,
            adapter_id=adapter_id,
            error=RuntimeError(f"backend child exited with code {child.returncode}"),
            execution_isolation=PROCESS_ISOLATION,
            details={
                "returncode": int(child.returncode),
                "stdout_tail": _text_tail(child.stdout),
                "stderr_tail": _text_tail(child.stderr),
            },
        )
    try:
        execution = _backend_child_result(child.stdout)
        if execution.get("schema") != BACKEND_EXECUTION_SCHEMA:
            raise ValueError("backend child returned the wrong execution schema")
        if str(execution.get("backend_id", "")) != str(backend_id):
            raise ValueError("backend child returned the wrong backend id")
        if str(execution.get("adapter_id", "")) != str(adapter_id):
            raise ValueError("backend child returned the wrong adapter id")
    except Exception as exc:
        return _failed_backend_execution(
            backend_id=backend_id,
            adapter_id=adapter_id,
            error=exc,
            execution_isolation=PROCESS_ISOLATION,
            details={
                "returncode": int(child.returncode),
                "stdout_tail": _text_tail(child.stdout),
                "stderr_tail": _text_tail(child.stderr),
            },
        )
    child_digest = str(execution.get("backend_execution_digest", ""))
    child_isolation = str(execution.get("execution_isolation", "in_process"))
    execution["child_execution_digest"] = child_digest
    execution["child_execution_isolation"] = child_isolation
    execution["execution_isolation"] = PROCESS_ISOLATION
    execution["process_boundary"] = {
        "transport": PROCESS_ISOLATION,
        "returncode": int(child.returncode),
        "timeout_seconds": int(timeout_seconds),
        "workspace_basis": ["workspace/RAI", "workspace"],
    }
    execution["backend_execution_digest"] = _backend_execution_digest(execution)
    return jsonable(execution)


def _invoke_byte_channel_reservoir_backend() -> dict[str, Any]:
    """Invoke the Byte Channel backend across a child-process boundary."""
    # Math: this is pi_process(E_byte), the same LFSR predicate evaluated in a
    # separate process and accepted only after JSON/digest verification.
    return _process_isolated_backend_execution(
        kind="byte_channel_reservoir",
        backend_id="byte_channel_reservoir",
        adapter_id="byte_channel.reservoir_lfsr_probe",
    )


def _invoke_chaotic_cpu_backend() -> dict[str, Any]:
    """Invoke the Chaotic CPU backend across a child-process boundary."""
    # Math: this factors the ARX predicate through a process boundary while
    # preserving the closed-form rot/add/xor equality check.
    return _process_isolated_backend_execution(
        kind="chaotic_cpu",
        backend_id="chaotic_cpu_emulator",
        adapter_id="chaotic_cpu.register_arx_probe",
    )


def _invoke_a_infra_byte_task_backend(root: Path, topology: Mapping[str, Any]) -> dict[str, Any]:
    """Invoke the A_Infra byte-task backend across a child-process boundary."""
    # Math: the task carrier and topology are serialized as canonical JSON, so
    # the child receives the same finite payload algebra the parent digests.
    # Only the fields used by the child backend are transported; this projection
    # pi(T) preserves H(offload_digest, ready_task_ids) while keeping Windows
    # command-line length bounded as coordinate memory grows.
    compact_topology = {
        "offload_digest": topology.get("offload_digest", ""),
        "ready_task_ids": list(topology.get("ready_task_ids", []))
        if isinstance(topology.get("ready_task_ids"), list)
        else [],
    }
    return _process_isolated_backend_execution(
        kind="a_infra_byte_task",
        backend_id="a_infra_agent_machine",
        adapter_id="a_infra.byte_task_runtime.apply_byte_task",
        payload={"state_root": str(Path(root).resolve()), "topology": compact_topology},
    )


def _make_receipt(
    *,
    topology: Mapping[str, Any],
    edge: Mapping[str, Any],
    adapter_id: str,
    input_payload: Mapping[str, Any],
    output_payload: Mapping[str, Any],
    verified: bool,
    predicate: str,
    limitation: str = "",
) -> dict[str, Any]:
    """Build a digest-bound receipt for one dispatch adapter."""
    # Math: receipt r binds task edge e, input digest H(x), output digest H(y),
    # and proof predicate P(x,y) so downstream code consumes only verified y.
    receipt: dict[str, Any] = {
        "schema": RECEIPT_SCHEMA,
        "task_id": str(edge.get("task_id", "")),
        "backend_id": str(edge.get("preferred_backend", "")),
        "available_backends": list(edge.get("available_backends", []))
        if isinstance(edge.get("available_backends"), list)
        else [],
        "adapter_id": str(adapter_id),
        "source_offload_digest": topology.get("offload_digest", ""),
        "input_digest": digest_payload(input_payload, size=24),
        "output_digest": digest_payload(output_payload, size=24),
        "input": dict(input_payload),
        "output": dict(output_payload),
        "payload_contract": edge.get("payload_contract", {}) if isinstance(edge.get("payload_contract"), Mapping) else {},
        "math": str(edge.get("math", "")),
        "verification": {
            "predicate": str(predicate),
            "verified": bool(verified),
        },
        "limitation": str(limitation or edge.get("limitation", "")),
    }
    receipt["receipt_digest"] = digest_payload(_receipt_without_digest(receipt), size=32)
    return jsonable(receipt)


def _dispatch_gf2_curriculum(root: Path, topology: Mapping[str, Any]) -> dict[str, Any]:
    """Verify the GF(2) curriculum edge through the Byte Channel substrate."""
    # Math: CP6b rows prove s_(t+delta)=A^delta*s_t over GF(2)^n; this adapter
    # consumes only exact certified rows as offload output.
    edge = _edge_by_task(topology, "rai.gf2_coordinate_curriculum_rows")
    path = root / "vl_curriculum" / "gf2_coordinate_curriculum.json"
    manifest = _read_json(path) or {}
    cert = manifest.get("certification") if isinstance(manifest.get("certification"), Mapping) else {}
    exact_rate = float(cert.get("exact_match_rate", 0.0))
    row_count = int(manifest.get("row_count", 0))
    input_payload = {
        "manifest_path": str(path),
        "expected_schema": "rai.vl_coordinate_curriculum.v1",
        "source_offload_digest": topology.get("offload_digest", ""),
    }
    output_payload = {
        "curriculum_digest": manifest.get("curriculum_digest", ""),
        "row_count": row_count,
        "exact_match_rate": exact_rate,
        "include_antipodal": bool(manifest.get("include_antipodal", False)),
        "samples": int(manifest.get("samples", row_count)),
        "backend_execution": _invoke_byte_channel_reservoir_backend(),
    }
    backend_execution = output_payload["backend_execution"]
    verified = bool(
        edge.get("ready")
        and manifest.get("schema") == "rai.vl_coordinate_curriculum.v1"
        and row_count > 0
        and exact_rate >= 1.0
        and bool(backend_execution.get("verified"))
    )
    return _make_receipt(
        topology=topology,
        edge=edge,
        adapter_id="rai.local_adapter.gf2_curriculum",
        input_payload=input_payload,
        output_payload=output_payload,
        verified=verified,
        predicate="edge.ready && schema_match && row_count>0 && exact_match_rate==1",
    )


def _dispatch_arx_chunk_navigation(root: Path, topology: Mapping[str, Any]) -> dict[str, Any]:
    """Verify a Chaotic CPU ARX chunk-map navigation edge."""
    # Math: target state is B_(a,t)(sigma_a) where a is the nearest verified
    # anchor; the receipt is valid only when chunk-map verification and observed
    # snapshot equality both hold.
    edge = _edge_by_task(topology, "rai.chaotic_arx_chunk_navigation")
    path = root / "vl_curriculum" / "chaotic_cpu_arx_chunk_map.json"
    manifest = _read_json(path) or {}
    verification = verify_sha256_arx_chunk_map(manifest) if manifest else {"verified": False}
    domain = manifest.get("domain") if isinstance(manifest.get("domain"), Mapping) else {}
    target_cycle = int(domain.get("max_cycle", 0))
    navigation: dict[str, Any] = {}
    if bool(verification.get("verified")):
        navigation = navigate_sha256_arx_chunk_map(manifest, target_cycle=target_cycle)
    input_payload = {
        "manifest_path": str(path),
        "chunk_map_digest": manifest.get("chunk_map_digest", ""),
        "target_cycle": target_cycle,
        "source_offload_digest": topology.get("offload_digest", ""),
    }
    output_payload = {
        "chunk_map_verified": bool(verification.get("verified")),
        "navigation_digest": navigation.get("navigation_digest", ""),
        "source_anchor_cycle": navigation.get("source_anchor_cycle"),
        "navigation_step_count": navigation.get("navigation_step_count"),
        "observed_snapshot_match": navigation.get("observed_snapshot_match"),
        "backend_execution": _invoke_chaotic_cpu_backend(),
    }
    proof = navigation.get("proof") if isinstance(navigation.get("proof"), Mapping) else {}
    backend_execution = output_payload["backend_execution"]
    verified = bool(edge.get("ready") and verification.get("verified") and proof.get("proven") and bool(backend_execution.get("verified")))
    return _make_receipt(
        topology=topology,
        edge=edge,
        adapter_id="rai.local_adapter.chaotic_arx_chunk_navigation",
        input_payload=input_payload,
        output_payload=output_payload,
        verified=verified,
        predicate="edge.ready && verify_chunk_map && nearest_anchor_navigation_proven",
    )


def _dispatch_byte_task_profile(root: Path, topology: Mapping[str, Any]) -> dict[str, Any]:
    """Profile a finite RAI task carrier as bytes."""
    # Math: a task carrier x is encoded by canonical JSON J(x), then profiled as
    # bytes; exactness is H(input)=H(J^-1(J(input))) under the stable codec.
    edge = _edge_by_task(topology, "rai.byte_task_runtime_profile")
    carrier = {
        "state_root": str(root),
        "source_offload_digest": topology.get("offload_digest", ""),
        "ready_task_ids": topology.get("ready_task_ids", []),
        "backend_count": topology.get("backend_count", 0),
    }
    encoded = canonical_json(carrier).encode("utf-8")
    profile = _byte_profile(encoded)
    input_payload = {
        "carrier_digest": digest_payload(carrier, size=24),
        "codec": "canonical_json_utf8",
        "source_offload_digest": topology.get("offload_digest", ""),
    }
    output_payload = {
        "byte_profile": profile,
        "payload_digest": digest_payload({"bytes_hex": encoded.hex()}, size=24),
        "backend_execution": _invoke_a_infra_byte_task_backend(root, topology),
    }
    backend_execution = output_payload["backend_execution"]
    verified = bool(
        edge.get("ready")
        and int(profile["byte_length"]) > 0
        and output_payload["payload_digest"]
        and bool(backend_execution.get("verified"))
    )
    return _make_receipt(
        topology=topology,
        edge=edge,
        adapter_id="rai.local_adapter.byte_task_profile",
        input_payload=input_payload,
        output_payload=output_payload,
        verified=verified,
        predicate="edge.ready && canonical_json_utf8_bytes_exist && output_digest_bound",
    )


_DISPATCHERS: dict[str, Callable[[Path, Mapping[str, Any]], dict[str, Any]]] = {
    "rai.gf2_coordinate_curriculum_rows": _dispatch_gf2_curriculum,
    "rai.chaotic_arx_chunk_navigation": _dispatch_arx_chunk_navigation,
    "rai.byte_task_runtime_profile": _dispatch_byte_task_profile,
}


def build_emulation_offload_runtime(
    state_root: Path,
    *,
    topology: Mapping[str, Any] | None = None,
    max_edges: int | None = None,
) -> dict[str, Any]:
    """Build runtime receipts for implemented ready offload edges."""
    # Math: runtime R is a finite dispatch trace over ready edges; each receipt
    # r_i proves P_i(input_i, backend_i, output_i), and R is verified iff all
    # attempted receipts and process-bound backend coordinates verify.
    root = Path(state_root).resolve()
    active_topology = dict(topology) if topology is not None else (_read_json(root / "emulation_offload" / "topology.json") or {})
    ready = _ready_edges(active_topology)
    if max_edges is not None:
        ready = ready[: max(0, int(max_edges))]
    receipts = []
    skipped = []
    for edge in ready:
        task_id = str(edge.get("task_id", ""))
        dispatcher = _DISPATCHERS.get(task_id)
        if dispatcher is None:
            skipped.append(
                {
                    "task_id": task_id,
                    "reason": "no local receipt adapter implemented yet",
                    "math": edge.get("math", ""),
                }
            )
            continue
        receipts.append(dispatcher(root, active_topology))
    verified_receipts = [item for item in receipts if bool((item.get("verification") or {}).get("verified"))]
    backend_executions = [
        item.get("output", {}).get("backend_execution")
        for item in receipts
        if isinstance(item.get("output"), Mapping) and isinstance(item.get("output", {}).get("backend_execution"), Mapping)
    ]
    verified_backend_executions = [item for item in backend_executions if bool(item.get("verified"))]
    process_isolated_backend_executions = [
        item for item in backend_executions if str(item.get("execution_isolation", "")) == PROCESS_ISOLATION
    ]
    verified_process_isolated_backend_executions = [
        item for item in process_isolated_backend_executions if bool(item.get("verified"))
    ]
    runtime: dict[str, Any] = {
        "schema": SCHEMA,
        "state_root": str(root),
        "source_offload_digest": active_topology.get("offload_digest", ""),
        "execution_model": "process_isolated_backend_module_calls",
        "ready_edge_count": len(ready),
        "implemented_edge_count": len(receipts),
        "verified_receipt_count": len(verified_receipts),
        "backend_execution_count": len(backend_executions),
        "verified_backend_execution_count": len(verified_backend_executions),
        "process_isolated_backend_execution_count": len(process_isolated_backend_executions),
        "verified_process_isolated_backend_execution_count": len(verified_process_isolated_backend_executions),
        "skipped_edges": skipped,
        "receipts": receipts,
        "proof": {
            "identity": "runtime_digest = H(runtime without runtime_digest)",
            "all_attempted_receipts_verified": bool(receipts) and len(verified_receipts) == len(receipts),
            "all_backend_executions_verified": bool(backend_executions)
            and len(verified_backend_executions) == len(backend_executions),
            "all_backend_executions_process_isolated": bool(backend_executions)
            and len(process_isolated_backend_executions) == len(backend_executions),
            "all_process_isolated_backend_executions_verified": bool(process_isolated_backend_executions)
            and len(verified_process_isolated_backend_executions) == len(process_isolated_backend_executions),
            "ready_edge_coverage": float(len(receipts)) / float(len(ready)) if ready else 0.0,
            "unimplemented_ready_edges": len(skipped),
            "receipt_gate_required": True,
        },
        "limitations": [
            "This scheduler isolates local backend modules in child Python processes; it is not yet an external CPU/GPU/FPGA fabric.",
            "Unimplemented ready edges are skipped and recorded instead of treated as successful.",
            "Downstream consumers should trust only receipts whose verification.verified field is true.",
        ],
    }
    runtime["passed"] = bool(
        runtime["proof"]["all_attempted_receipts_verified"]
        and runtime["proof"]["all_backend_executions_verified"]
        and runtime["proof"]["all_backend_executions_process_isolated"]
        and runtime["proof"]["all_process_isolated_backend_executions_verified"]
        and len(skipped) == 0
    )
    runtime["runtime_digest"] = digest_payload(_runtime_without_digest(runtime), size=32)
    return jsonable(runtime)


def write_emulation_offload_runtime(
    state_root: Path,
    *,
    topology: Mapping[str, Any] | None = None,
    max_edges: int | None = None,
) -> dict[str, Any]:
    """Write runtime receipts and index the runtime coordinate."""
    # Math: persisting R stores the finite dispatch trace by runtime_digest and
    # verifies coordinate memory so later policy cycles can reuse the receipts.
    root = Path(state_root).resolve()
    out_dir = root / "emulation_offload"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "runtime_receipts.json"
    runtime = build_emulation_offload_runtime(root, topology=topology, max_edges=max_edges)
    runtime["manifest_path"] = str(path)
    runtime["runtime_digest"] = digest_payload(_runtime_without_digest(runtime), size=32)
    path.write_text(json.dumps(jsonable(runtime), indent=2, sort_keys=True), encoding="utf-8")
    store = store_coordinate_artifact(
        root,
        runtime,
        family="emulation_offload_runtime",
        source="rai.emulation_offload_runtime.write_emulation_offload_runtime",
        verified=bool(runtime.get("passed")),
    )
    index_verification = verify_coordinate_memory_index(root)
    runtime["runtime_store"] = store
    runtime["index_verification"] = index_verification
    runtime["passed"] = bool(runtime.get("passed") and index_verification.get("verified"))
    path.write_text(json.dumps(jsonable(runtime), indent=2, sort_keys=True), encoding="utf-8")
    return jsonable(runtime)


__all__ = [
    "BACKEND_EXECUTION_SCHEMA",
    "PROCESS_ISOLATION",
    "RECEIPT_SCHEMA",
    "SCHEMA",
    "build_emulation_offload_runtime",
    "write_emulation_offload_runtime",
]
