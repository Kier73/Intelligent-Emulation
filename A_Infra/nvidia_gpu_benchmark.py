from __future__ import annotations

"""NVIDIA GPU benchmark and telemetry capture for the Virtual Layer.

The benchmark compares exact host/VL outputs with CUDA outputs on the local
GPU, then persists a trace suitable for later emulation work.
"""

import argparse
import json
import math
import shutil
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence


SCHEMA = "intelligent_emulation.nvidia_gpu_benchmark.v1"


def jsonable(value: Any) -> Any:
    # Math: jsonable is a projection from runtime objects into finite JSON
    # coordinates so digest(J(x)) is stable across equivalent values.
    if isinstance(value, Mapping):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(item) for item in value]
    if isinstance(value, set):
        return [jsonable(item) for item in sorted(value, key=repr)]
    if isinstance(value, bytes):
        return value.hex()
    if isinstance(value, Path):
        return str(value)
    return value


def canonical_json(value: Any) -> str:
    # Math: canonical JSON J(x) orders object keys and removes whitespace,
    # creating one byte representation for one proof state.
    return json.dumps(jsonable(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=repr)


def digest_payload(value: Any, *, size: int = 16) -> str:
    # Math: BLAKE2b(J(x)) compresses finite evidence into a fixed address.
    import hashlib

    return hashlib.blake2b(canonical_json(value).encode("utf-8"), digest_size=size).hexdigest()


def utc_now() -> str:
    # Math: timestamps are metadata coordinates; functional digests below do
    # not depend on them.
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _run_id(profile: str) -> str:
    # Math: run ids combine wall time with a short entropy coordinate so logs
    # from repeated benchmark passes do not collide.
    basis = {"profile": profile, "time_ns": time.time_ns()}
    return f"{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}_{digest_payload(basis, size=4)}"


def _parse_float(value: Any, default: float = 0.0) -> float:
    # Math: telemetry strings are parsed into numeric coordinates, with unknown
    # values mapped to the neutral default.
    try:
        text = str(value).strip().replace("[Not Supported]", "").replace("N/A", "")
        return float(text) if text else default
    except (TypeError, ValueError):
        return default


def _parse_int(value: Any, default: int = 0) -> int:
    # Math: integer telemetry uses round(float(x)) because nvidia-smi may emit
    # MiB values with decimal notation on some driver versions.
    return int(round(_parse_float(value, float(default))))


def _nvidia_smi_query(fields: Sequence[str]) -> list[dict[str, str]]:
    # Math: one nvidia-smi sample maps a finite ordered field vector into a
    # dictionary row; missing nvidia-smi maps to an empty support set.
    if shutil.which("nvidia-smi") is None:
        return []
    cmd = [
        "nvidia-smi",
        f"--query-gpu={','.join(fields)}",
        "--format=csv,noheader,nounits",
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=5, check=False)
    except (OSError, subprocess.SubprocessError):
        return []
    rows: list[dict[str, str]] = []
    for line in proc.stdout.splitlines():
        parts = [part.strip() for part in line.split(",")]
        if len(parts) < len(fields):
            continue
        rows.append({field: parts[index] for index, field in enumerate(fields)})
    return rows


def cuda_available() -> bool:
    # Math: CUDA availability is the conjunction of importable CuPy and at
    # least one device coordinate.
    try:
        import cupy as cp  # type: ignore

        return int(cp.cuda.runtime.getDeviceCount()) > 0
    except Exception:
        return False


def hardware_snapshot() -> dict[str, Any]:
    # Math: hardware state is sampled as a finite coordinate vector used by the
    # benchmark to bind results to the observed machine.
    fields = (
        "name",
        "driver_version",
        "memory.total",
        "power.limit",
        "temperature.gpu",
        "utilization.gpu",
        "power.draw",
    )
    smi_rows = _nvidia_smi_query(fields)
    gpu = smi_rows[0] if smi_rows else {}
    snapshot: dict[str, Any] = {
        "schema": SCHEMA,
        "captured_at": utc_now(),
        "nvidia_smi_available": bool(smi_rows),
        "name": gpu.get("name", ""),
        "driver_version": gpu.get("driver_version", ""),
        "memory_total_mib": _parse_int(gpu.get("memory.total", 0)),
        "power_limit_w": _parse_float(gpu.get("power.limit", 0)),
        "temperature_c": _parse_int(gpu.get("temperature.gpu", 0)),
        "utilization_gpu_pct": _parse_int(gpu.get("utilization.gpu", 0)),
        "power_draw_w": _parse_float(gpu.get("power.draw", 0)),
        "cuda_available": False,
        "cupy": {},
        "torch": {},
    }
    try:
        import cupy as cp  # type: ignore

        device = cp.cuda.Device(0)
        attrs = device.attributes
        snapshot["cuda_available"] = int(cp.cuda.runtime.getDeviceCount()) > 0
        snapshot["cupy"] = {
            "version": cp.__version__,
            "device_count": int(cp.cuda.runtime.getDeviceCount()),
            "compute_capability": list(device.compute_capability),
            "total_global_mem": int(attrs.get("TotalGlobalMem", 0)),
            "multiprocessor_count": int(attrs.get("MultiProcessorCount", 0)),
        }
    except Exception as exc:
        snapshot["cupy"] = {"available": False, "error": str(exc)}
    try:
        import torch  # type: ignore

        snapshot["torch"] = {
            "version": str(torch.__version__),
            "cuda_available": bool(torch.cuda.is_available()),
        }
    except Exception as exc:
        snapshot["torch"] = {"available": False, "error": str(exc)}
    return snapshot


def gpu_memory_total_bytes(snapshot: Mapping[str, Any]) -> int:
    # Math: total memory is the maximum trusted observation from CUDA attributes
    # and nvidia-smi MiB telemetry.
    cupy = snapshot.get("cupy", {}) if isinstance(snapshot.get("cupy", {}), Mapping) else {}
    from_cupy = int(cupy.get("total_global_mem", 0) or 0)
    from_smi = int(snapshot.get("memory_total_mib", 0) or 0) * 1024 * 1024
    return max(from_cupy, from_smi)


class TelemetrySampler:
    """Background nvidia-smi sampler."""

    def __init__(self, *, interval_s: float = 0.1) -> None:
        # Math: the sampler records a discrete trace T={s_0..s_n} of GPU state
        # coordinates at approximately fixed time intervals.
        self.interval_s = max(0.05, float(interval_s))
        self.samples: list[dict[str, Any]] = []
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> "TelemetrySampler":
        # Math: starting creates one producer over the trace sequence; repeated
        # starts are idempotent while the producer is alive.
        if self._thread and self._thread.is_alive():
            return self
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return self

    def stop(self) -> list[dict[str, Any]]:
        # Math: stopping closes the trace interval and returns the finite
        # sequence observed so far.
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2)
        return list(self.samples)

    def _run(self) -> None:
        # Math: each loop appends one telemetry sample; time is metadata while
        # power/utilization/memory are observed coordinates.
        fields = (
            "timestamp",
            "power.draw",
            "utilization.gpu",
            "memory.used",
            "memory.total",
            "temperature.gpu",
        )
        while not self._stop.is_set():
            rows = _nvidia_smi_query(fields)
            if rows:
                row = rows[0]
                self.samples.append(
                    {
                        "timestamp": row.get("timestamp", utc_now()),
                        "power_draw_w": _parse_float(row.get("power.draw", 0)),
                        "utilization_gpu_pct": _parse_int(row.get("utilization.gpu", 0)),
                        "memory_used_mib": _parse_int(row.get("memory.used", 0)),
                        "memory_total_mib": _parse_int(row.get("memory.total", 0)),
                        "temperature_c": _parse_int(row.get("temperature.gpu", 0)),
                    }
                )
            self._stop.wait(self.interval_s)


def summarize_trace(samples: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    # Math: trace summary reduces T to extrema and averages, preserving the
    # coordinates needed for power/utilization comparison.
    count = len(samples)
    powers = [_parse_float(item.get("power_draw_w", 0)) for item in samples]
    utils = [_parse_int(item.get("utilization_gpu_pct", 0)) for item in samples]
    mems = [_parse_int(item.get("memory_used_mib", 0)) for item in samples]
    summary = {
        "sample_count": count,
        "max_power_w": max(powers) if powers else 0.0,
        "avg_power_w": (sum(powers) / count) if powers else 0.0,
        "max_utilization_gpu_pct": max(utils) if utils else 0,
        "avg_utilization_gpu_pct": (sum(utils) / count) if utils else 0.0,
        "max_memory_used_mib": max(mems) if mems else 0,
    }
    summary["trace_digest"] = digest_payload(samples, size=16)
    return summary


def _host_vector_add(left: Sequence[int], right: Sequence[int]) -> list[int]:
    # Math: vector add computes c_i=a_i+b_i over every shared index i.
    return [int(a) + int(b) for a, b in zip(left, right)]


def _host_matmul(left: Sequence[Sequence[int]], right: Sequence[Sequence[int]]) -> list[list[int]]:
    # Math: matrix multiply computes C_ij=sum_k A_ik*B_kj over the inner axis.
    rows = len(left)
    inner = len(right)
    cols = len(right[0]) if right else 0
    return [[sum(int(left[i][k]) * int(right[k][j]) for k in range(inner)) for j in range(cols)] for i in range(rows)]


def _gpu_vector_add(left: Sequence[int], right: Sequence[int], *, repeats: int) -> dict[str, Any]:
    # Math: the CUDA kernel materializes c_i=a_i+b_i in parallel for each
    # address i, then elapsed_ms/repeat estimates one dense pass.
    import cupy as cp  # type: ignore

    kernel = cp.RawKernel(
        r'''
        extern "C" __global__
        void vadd_i64(const long long* a, const long long* b, long long* c, unsigned long long n) {
            unsigned long long i = blockDim.x * blockIdx.x + threadIdx.x;
            if (i < n) { c[i] = a[i] + b[i]; }
        }
        ''',
        "vadd_i64",
    )
    a = cp.asarray(left, dtype=cp.int64)
    b = cp.asarray(right, dtype=cp.int64)
    out = cp.empty_like(a)
    n = int(a.size)
    block = 256
    grid = (max(1, math.ceil(n / block)),)
    kernel(grid, (block,), (a, b, out, n))
    cp.cuda.Stream.null.synchronize()
    start = cp.cuda.Event()
    end = cp.cuda.Event()
    start.record()
    for _ in range(max(1, int(repeats))):
        kernel(grid, (block,), (a, b, out, n))
    end.record()
    end.synchronize()
    elapsed_ms = float(cp.cuda.get_elapsed_time(start, end))
    result = cp.asnumpy(out).astype("int64").tolist()
    return {
        "result": [int(item) for item in result],
        "kernel_ms_per_repeat": elapsed_ms / max(1, int(repeats)),
        "repeats": int(repeats),
    }


def _gpu_matmul(left: Sequence[Sequence[int]], right: Sequence[Sequence[int]], *, repeats: int) -> dict[str, Any]:
    # Math: each CUDA thread owns one C_ij and computes the inner product
    # sum_k A_ik*B_kj for square int64 matrices.
    import cupy as cp  # type: ignore

    kernel = cp.RawKernel(
        r'''
        extern "C" __global__
        void matmul_i64(const long long* a, const long long* b, long long* c, unsigned int n) {
            unsigned int row = blockDim.y * blockIdx.y + threadIdx.y;
            unsigned int col = blockDim.x * blockIdx.x + threadIdx.x;
            if (row >= n || col >= n) { return; }
            long long acc = 0;
            for (unsigned int k = 0; k < n; ++k) {
                acc += a[row * n + k] * b[k * n + col];
            }
            c[row * n + col] = acc;
        }
        ''',
        "matmul_i64",
    )
    a = cp.asarray(left, dtype=cp.int64)
    b = cp.asarray(right, dtype=cp.int64)
    n = int(a.shape[0])
    out = cp.empty((n, n), dtype=cp.int64)
    block = (16, 16)
    grid = (max(1, math.ceil(n / block[0])), max(1, math.ceil(n / block[1])))
    kernel(grid, block, (a, b, out, n))
    cp.cuda.Stream.null.synchronize()
    start = cp.cuda.Event()
    end = cp.cuda.Event()
    start.record()
    for _ in range(max(1, int(repeats))):
        kernel(grid, block, (a, b, out, n))
    end.record()
    end.synchronize()
    elapsed_ms = float(cp.cuda.get_elapsed_time(start, end))
    result = cp.asnumpy(out).astype("int64").tolist()
    return {
        "result": [[int(item) for item in row] for row in result],
        "kernel_ms_per_repeat": elapsed_ms / max(1, int(repeats)),
        "repeats": int(repeats),
    }


def _gpu_trace_probe(*, matrix_size: int, repeats: int) -> dict[str, Any]:
    # Math: the probe repeatedly evaluates C=A@A on fp32 matrices to create a
    # measurable GPU utilization trace independent of correctness workloads.
    import cupy as cp  # type: ignore

    n = int(matrix_size)
    base = cp.arange(n * n, dtype=cp.float32).reshape(n, n) / max(1, n)
    out = base @ base
    cp.cuda.Stream.null.synchronize()
    start = cp.cuda.Event()
    end = cp.cuda.Event()
    start.record()
    for _ in range(max(1, int(repeats))):
        # Math: use the same bounded matrix product each repeat so the trace
        # excites the GPU without recursively amplifying values to infinity.
        out = base @ base
    end.record()
    end.synchronize()
    checksum = float(cp.asnumpy(out[0, 0]))
    elapsed_ms = float(cp.cuda.get_elapsed_time(start, end))
    return {
        "matrix_size": n,
        "repeats": int(repeats),
        "kernel_ms": elapsed_ms,
        "checksum": checksum,
    }


def _profile_config(profile: str) -> dict[str, int]:
    # Math: profile parameters bound finite benchmark sizes while keeping the
    # proof workload larger than the smoke workload.
    if str(profile).lower() == "smoke":
        return {"vector_n": 4096, "vector_repeats": 32, "mat_n": 8, "mat_repeats": 16, "probe_n": 256, "probe_repeats": 8}
    # Math: vector_n is capped at the current emulated VRAM window; larger
    # direct dense GPU comparisons belong in the navigation-advantage benchmark.
    return {"vector_n": 32768, "vector_repeats": 128, "mat_n": 16, "mat_repeats": 64, "probe_n": 512, "probe_repeats": 64}


def run_nvidia_gpu_benchmark(
    workspace: str | Path | None = None,
    *,
    state_root: str | Path | None = None,
    output_root: str | Path | None = None,
    profile: str = "proof",
) -> dict[str, Any]:
    # Math: each workload emits exact, VL, and CUDA projections; a pass is
    # exact == navigated == materialized for the compared finite coordinates.
    del state_root
    root = Path(workspace or Path.cwd()).resolve()
    active_profile = str(profile or "proof").lower()
    run_id = _run_id(active_profile)
    out_root = Path(output_root or (root / ".." / ".benchmarks" / "nvidia_gpu")).resolve()
    run_dir = out_root / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    event_log_path = run_dir / "events.jsonl"
    events: list[dict[str, Any]] = []
    performance_rows: list[dict[str, Any]] = []
    hardware = hardware_snapshot()

    if not cuda_available():
        summary = {
            "schema": SCHEMA,
            "run_id": run_id,
            "status": "failed",
            "profile": active_profile,
            "hardware": hardware,
            "passed_count": 0,
            "failed_count": 1,
            "events": [],
            "performance_rows": [],
            "error": "CUDA/CuPy GPU is not available",
        }
        summary["evidence_digest"] = digest_payload({"status": summary["status"], "error": summary["error"]}, size=32)
        summary["summary_path"] = str(run_dir / "summary.json")
        summary_text = json.dumps(summary, indent=2, sort_keys=True)
        (run_dir / "summary.json").write_text(summary_text, encoding="utf-8")
        (out_root / "latest_summary.json").write_text(summary_text, encoding="utf-8")
        return summary

    from agent_machine_api import AgentMachineAPI

    api = AgentMachineAPI(root=root, state_root=run_dir / "agent_state")
    config = _profile_config(active_profile)

    left = [i - 17 for i in range(config["vector_n"])]
    right = [17 - i for i in range(config["vector_n"])]
    exact = _host_vector_add(left, right)
    vl_started = time.perf_counter()
    vl_result = api.call("emulation.vector_add_i64", {"left": left, "right": right})["result"]["result"]
    vl_elapsed = time.perf_counter() - vl_started
    sampler = TelemetrySampler(interval_s=0.08).start()
    gpu = _gpu_vector_add(left, right, repeats=config["vector_repeats"])
    trace = sampler.stop()
    event = {
        "event": "vector_add_i64",
        "passed": exact == vl_result == gpu["result"],
        "vl_elapsed_s": vl_elapsed,
        "gpu_kernel_ms_per_repeat": gpu["kernel_ms_per_repeat"],
        "trace": summarize_trace(trace),
        "output_digest": digest_payload(exact, size=16),
    }
    events.append(event)
    performance_rows.append(
        {
            "workload": "vector_add_i64",
            "vl_elapsed_s": vl_elapsed,
            "gpu_kernel_ms_per_repeat": gpu["kernel_ms_per_repeat"],
            "vl_to_gpu_kernel_ratio": (vl_elapsed * 1000.0) / max(gpu["kernel_ms_per_repeat"], 1e-12),
            "match": event["passed"],
        }
    )

    n = config["mat_n"]
    matrix_a = [[(i * 3 + j) % 17 - 8 for j in range(n)] for i in range(n)]
    matrix_b = [[(i - j * 5) % 19 - 9 for j in range(n)] for i in range(n)]
    exact_matrix = _host_matmul(matrix_a, matrix_b)
    exact_matrix_flat = [item for row in exact_matrix for item in row]
    vl_started = time.perf_counter()
    # Math: the agent API accepts row-major matrix coordinates plus the square
    # size, while the CUDA helper keeps the 2-D form for local clarity.
    vl_matrix = api.call(
        "emulation.matmul_i64",
        {
            "size": n,
            "left": [item for row in matrix_a for item in row],
            "right": [item for row in matrix_b for item in row],
        },
    )["result"]["result"]
    vl_elapsed = time.perf_counter() - vl_started
    sampler = TelemetrySampler(interval_s=0.08).start()
    gpu_matrix = _gpu_matmul(matrix_a, matrix_b, repeats=config["mat_repeats"])
    trace = sampler.stop()
    event = {
        "event": "matmul_i64",
        "passed": exact_matrix_flat == vl_matrix == [item for row in gpu_matrix["result"] for item in row],
        "vl_elapsed_s": vl_elapsed,
        "gpu_kernel_ms_per_repeat": gpu_matrix["kernel_ms_per_repeat"],
        "trace": summarize_trace(trace),
        "output_digest": digest_payload(exact_matrix_flat, size=16),
    }
    events.append(event)
    performance_rows.append(
        {
            "workload": "matmul_i64",
            "vl_elapsed_s": vl_elapsed,
            "gpu_kernel_ms_per_repeat": gpu_matrix["kernel_ms_per_repeat"],
            "vl_to_gpu_kernel_ratio": (vl_elapsed * 1000.0) / max(gpu_matrix["kernel_ms_per_repeat"], 1e-12),
            "match": event["passed"],
        }
    )

    sampler = TelemetrySampler(interval_s=0.08).start()
    probe = _gpu_trace_probe(matrix_size=config["probe_n"], repeats=config["probe_repeats"])
    trace = sampler.stop()
    event = {
        "event": "float32_trace_probe",
        "passed": math.isfinite(float(probe["checksum"])),
        "probe": probe,
        "trace": summarize_trace(trace),
        "output_digest": digest_payload(probe, size=16),
    }
    events.append(event)

    with event_log_path.open("w", encoding="utf-8") as handle:
        for item in events:
            handle.write(canonical_json(item) + "\n")

    passed_count = sum(1 for item in events if item.get("passed"))
    failed_count = len(events) - passed_count
    functional_evidence = [
        {"event": item["event"], "passed": item["passed"], "output_digest": item.get("output_digest", "")}
        for item in events
    ]
    summary = {
        "schema": SCHEMA,
        "run_id": run_id,
        "status": "passed" if failed_count == 0 else "failed",
        "profile": active_profile,
        "workspace": str(root),
        "run_dir": str(run_dir),
        "summary_path": str(run_dir / "summary.json"),
        "event_log_path": str(event_log_path),
        "hardware": hardware,
        "events": events,
        "performance_rows": performance_rows,
        "passed_count": passed_count,
        "failed_count": failed_count,
        "evidence_digest": digest_payload(functional_evidence, size=32),
    }
    summary_text = json.dumps(summary, indent=2, sort_keys=True)
    (run_dir / "summary.json").write_text(summary_text, encoding="utf-8")
    (out_root / "latest_summary.json").write_text(summary_text, encoding="utf-8")
    return summary


def main(argv: Sequence[str] | None = None) -> int:
    # Math: the CLI is a deterministic projection from argv into one benchmark
    # invocation and one JSON summary.
    parser = argparse.ArgumentParser(description="Benchmark VL workloads against the local NVIDIA GPU")
    parser.add_argument("--workspace", default=str(Path(__file__).resolve().parent))
    parser.add_argument("--profile", default="proof", choices=("proof", "smoke"))
    parser.add_argument("--output-root", default=None)
    args = parser.parse_args(argv)
    summary = run_nvidia_gpu_benchmark(args.workspace, profile=args.profile, output_root=args.output_root)
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if int(summary.get("failed_count", 1)) == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
