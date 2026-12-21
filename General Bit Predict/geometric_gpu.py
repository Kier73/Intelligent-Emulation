"""
geometric_gpu.py -- Geometric GPU Fabric

Replaces the per-instruction spatial extrapolation of the existing VLGPU
with orbit-key trajectory evaluation from the Universal Emulator.

The existing GPU works like this:
    1. Execute instruction I on k=2 threads
    2. Infer an AffineLaw from the 2 observations
    3. Evaluate the law for the remaining W-k threads
    Cost: O(k*I + W) per instruction

The Geometric GPU works like this:
    1. Observe a regularly indexed set of training threads
    2. Fit each register lane on a prefix and verify a disjoint suffix
    3. Predict only lanes with retained recurrence keys; abstain otherwise

For one supported lane, recurrence evaluation costs O(log T) matrix
multiplications in target thread index T. A batch still scales with the number
of requested threads and modeled lanes. No universal speedup is claimed;
the benchmark fixtures measure this prototype's actual costs.

Architecture:
    GeometricWarpEngine:  Replaces per-instruction extrapolation with
                          orbit-key trajectory prediction
    GeometricGPU:         Wraps the existing VLGPU with geometric
                          evaluation for compatible kernels
    KernelGeometry:       Precomputed geometric metadata for a kernel
"""
from __future__ import annotations

import time
import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

# Import the Universal Emulator pipeline
from general_bit_predict import (
    OrbitKey, GeneralBitDaemon, fit_verified_orbit_key,
)
from geometric_isa import InstructionBlock, GeometricProgram, ProgramLifter
from bifurcation_engine import BifurcationEngine
from holographic_heap import HolographicHeap
from atlas_compiler import AtlasCompiler, UniversalEmulator, ExecutionResult
from living_atlas import LivingAtlas, AtlasQuaternion


# ======================================================================
#  KernelGeometry -- Precomputed geometric metadata for one kernel
# ======================================================================

@dataclass
class KernelGeometry:
    """
    The observed and inferred structure of a kernel's register lanes.

    A kernel's behavior across thread indices is modeled as a spatial sequence:
        register[r](thread_id) = f_r(thread_id)

    where f_r is governed by orbit keys in Z/M*Z.

    For example, a kernel that computes output[tid] = tid * 3 + 5
    has orbit key (c1=0, c2=3) with initial conditions (5, 8).
    The prototype evaluates IDs on the trained regular thread lattice. Values
    beyond the held-out suffix are extrapolations, not independently verified.
    """
    kernel_name: str
    modulus: int
    n_registers: int

    # Per-register spatial keys (None = no holdout-verified recurrence)
    spatial_keys: List[Optional[OrbitKey]]

    # Per-register temporal orbit keys (how each register evolves per cycle)
    temporal_keys: List[Optional[OrbitKey]]

    # The GeometricProgram for spatial extrapolation
    spatial_program: Optional[GeometricProgram] = None

    # Training metadata
    training_threads: int = 0
    training_cycles: int = 0
    compile_time_ms: float = 0.0
    training_thread_start: int = 0
    training_thread_step: int = 1
    fallback_values: List[int] = field(default_factory=list)

    @property
    def spatial_coverage(self) -> float:
        """Fraction of registers with valid spatial orbit keys."""
        valid = sum(1 for k in self.spatial_keys if k is not None)
        return valid / max(1, self.n_registers)

    @property
    def temporal_coverage(self) -> float:
        """Fraction of registers with valid temporal orbit keys."""
        valid = sum(1 for k in self.temporal_keys if k is not None)
        return valid / max(1, self.n_registers)

    def to_dict(self) -> Dict:
        return {
            "kernel": self.kernel_name,
            "modulus": self.modulus,
            "n_registers": self.n_registers,
            "spatial_coverage": f"{self.spatial_coverage:.1%}",
            "temporal_coverage": f"{self.temporal_coverage:.1%}",
            "training_threads": self.training_threads,
            "training_thread_start": self.training_thread_start,
            "training_thread_step": self.training_thread_step,
            "fallback_values": list(self.fallback_values),
            "compile_time_ms": f"{self.compile_time_ms:.2f}",
        }


# ======================================================================
#  GeometricWarpEngine -- Orbit-key warp evaluation
# ======================================================================

class GeometricWarpEngine:
    """
    Evaluates an entire warp's register state via orbit key evaluation
    instead of per-instruction execution or affine extrapolation.

    Workflow:
        1. train(thread_snapshots) -- observe regularly spaced thread IDs
        2. predict_with_status(thread_id) -- return lane values and evidence scope

    Prediction is restricted to the trained thread-index lattice. Results
    inside the observed suffix are distinguished from extrapolations beyond
    the training window; unsupported lanes return last-observed fallbacks.
    """

    MIN_TRAINING_THREADS = 12  # Ten fit observations plus two held-out checks

    def __init__(self, modulus: int):
        if type(modulus) is not int or modulus < 2:
            raise ValueError("modulus must be an integer greater than one")
        self.modulus = modulus
        self._spatial_keys: List[Optional[OrbitKey]] = []
        self._fallback_values: List[int] = []
        self._trained = False
        self._n_registers = 0
        self._thread_base = 0
        self._thread_step = 1
        self._training_threads = 0

    def train(
        self,
        thread_snapshots: Dict[int, List[int]],
    ) -> KernelGeometry:
        """
        Train spatial orbit keys from thread execution snapshots.

        Args:
            thread_snapshots: {thread_id: [reg0, reg1, ..., regN]}
                Mapping from thread index to final register state.

        Returns:
            KernelGeometry with extracted spatial orbit keys.
        """
        t0 = time.perf_counter()

        # The recurrence index is the position on a regular thread-ID lattice.
        tids = sorted(thread_snapshots.keys())
        if len(tids) < self.MIN_TRAINING_THREADS:
            raise ValueError(
                f"Need >= {self.MIN_TRAINING_THREADS} training threads, "
                f"got {len(tids)}"
            )
        if any(type(tid) is not int or tid < 0 for tid in tids):
            raise ValueError("thread IDs must be non-negative integers")
        steps = [right - left for left, right in zip(tids, tids[1:])]
        if not steps or steps[0] <= 0 or any(step != steps[0] for step in steps):
            raise ValueError("training thread IDs must form a regular positive-step lattice")

        self._thread_base = tids[0]
        self._thread_step = steps[0]
        self._training_threads = len(tids)
        self._n_registers = len(thread_snapshots[tids[0]])
        if self._n_registers < 1 or any(
            len(thread_snapshots[tid]) != self._n_registers for tid in tids
        ):
            raise ValueError("all training threads must have one common non-zero register width")
        if any(
            type(value) is not int or not 0 <= value < self.modulus
            for tid in tids for value in thread_snapshots[tid]
        ):
            raise ValueError("register values must be integers within the configured modulus")

        spatial_keys: List[Optional[OrbitKey]] = []
        for reg_idx in range(self._n_registers):
            values = [thread_snapshots[tid][reg_idx] for tid in tids]
            fit = fit_verified_orbit_key(
                values, self.modulus, validation_count=2,
            )
            spatial_keys.append(fit.key)

        self._spatial_keys = spatial_keys
        self._fallback_values = list(thread_snapshots[tids[-1]])
        self._trained = True
        t1 = time.perf_counter()

        return KernelGeometry(
            kernel_name="",
            modulus=self.modulus,
            n_registers=self._n_registers,
            spatial_keys=spatial_keys,
            temporal_keys=[None] * self._n_registers,
            training_threads=len(tids),
            compile_time_ms=(t1 - t0) * 1000,
            training_thread_start=self._thread_base,
            training_thread_step=self._thread_step,
            fallback_values=list(self._fallback_values),
        )

    def predict_with_status(self, thread_id: int) -> Dict[str, Any]:
        if not self._trained:
            raise RuntimeError("Engine must be trained first")
        if type(thread_id) is not int or thread_id < self._thread_base:
            raise ValueError("thread_id must be an integer on the trained thread lattice")
        delta = thread_id - self._thread_base
        if delta % self._thread_step:
            raise ValueError("thread_id is not on the trained thread-index lattice")
        sequence_index = delta // self._thread_step
        values = []
        lane_statuses = []
        for reg_idx, key in enumerate(self._spatial_keys):
            if key is not None:
                values.append(GeneralBitDaemon(key).predict_state(sequence_index))
                lane_statuses.append(
                    "recurrence-verified-within-observed-threads"
                    if sequence_index < self._training_threads
                    else "recurrence-extrapolation-beyond-training-threads"
                )
            else:
                values.append(self._fallback_values[reg_idx])
                lane_statuses.append("abstained-last-observed-fallback")
        return {
            "thread_id": thread_id,
            "sequence_index": sequence_index,
            "values": values,
            "lane_statuses": lane_statuses,
            "training_thread_start": self._thread_base,
            "training_thread_step": self._thread_step,
            "training_threads": self._training_threads,
        }

    def predict(self, thread_id: int) -> List[int]:
        """Return values; use predict_with_status to inspect evidence scope."""
        return self.predict_with_status(thread_id)["values"]

    def predict_batch(self, thread_ids: List[int]) -> Dict[int, List[int]]:
        """Predict register states for multiple threads."""
        return {tid: self.predict(tid) for tid in thread_ids}

    def predict_batch_with_status(self, thread_ids: List[int]) -> Dict[int, Dict[str, Any]]:
        """Predict register states and evidence scope for multiple threads."""
        return {tid: self.predict_with_status(tid) for tid in thread_ids}


# ======================================================================
#  GeometricGPU -- The full Geometric GPU Fabric
# ======================================================================

class GeometricGPU:
    """
    A GPU fabric that uses orbit-key trajectory evaluation instead of
    per-instruction thread execution.

    The GeometricGPU wraps the concept of SIMT execution:
        - Traditional:  Execute each instruction on each thread
        - Codonic:      Execute k threads, infer affine law, evaluate rest
        - Geometric:    Execute k threads, extract orbit keys, evaluate
                        ANY thread at ANY cycle in O(log N)

    This provides:
        1. Predict supported register lanes on the trained thread lattice
        2. Label observed-window values, extrapolations and abstentions
        3. Keep spatial and temporal evidence scopes separate

    Usage:
        gpu = GeometricGPU(modulus=2**256, warp_size=256)
        gpu.train_kernel("my_kernel", {
            tid: [3 * tid, 100 + 3 * tid, 5] for tid in range(12)
        })
        result = gpu.execute(thread_id=1000, kernel="my_kernel")
    """

    def __init__(
        self,
        modulus: int = 2**256,
        warp_size: int = 256,
        atlas: Optional[LivingAtlas] = None,
    ):
        self.modulus = modulus
        self.warp_size = warp_size
        self.atlas = atlas or LivingAtlas()

        # Kernel cache: kernel_name -> (engine, geometry)
        self._kernels: Dict[str, Tuple[GeometricWarpEngine, KernelGeometry]] = {}

        # Execution statistics
        self.total_predictions = 0
        self.total_extrapolated = 0
        self.total_abstained_lanes = 0
        self.total_exact = 0

    def train_kernel(
        self,
        kernel_name: str,
        thread_snapshots: Dict[int, List[int]],
    ) -> KernelGeometry:
        """
        Train the geometric model for a specific kernel.

        The snapshots should map regularly spaced thread IDs to final
        register values. At least twelve training threads are required so a
        disjoint two-thread validation suffix remains after fitting.
        """
        engine = GeometricWarpEngine(self.modulus)
        geometry = engine.train(thread_snapshots)
        geometry.kernel_name = kernel_name

        self._kernels[kernel_name] = (engine, geometry)

        # Register orbit keys in the Living Atlas
        for key in geometry.spatial_keys:
            if key is not None:
                self.atlas.confirm_ground(
                    c1=key.c1, c2=key.c2,
                    modulus=self.modulus,
                    isa_origin=f"gpu:{kernel_name}",
                )

        return geometry

    def execute_with_status(
        self,
        kernel_name: str,
        thread_id: int,
    ) -> Dict[str, Any]:
        """Evaluate one thread and account only actual extrapolation/abstention."""
        if kernel_name not in self._kernels:
            raise KeyError(f"Unknown kernel: {kernel_name}")
        engine, _ = self._kernels[kernel_name]
        result = engine.predict_with_status(thread_id)
        self.total_predictions += 1
        if any(status == "recurrence-extrapolation-beyond-training-threads"
               for status in result["lane_statuses"]):
            self.total_extrapolated += 1
        self.total_abstained_lanes += sum(
            status == "abstained-last-observed-fallback"
            for status in result["lane_statuses"]
        )
        return result

    def execute(
        self,
        kernel_name: str,
        thread_id: int,
    ) -> List[int]:
        """Return values; use execute_with_status to inspect evidence scope."""
        return self.execute_with_status(kernel_name, thread_id)["values"]

    def execute_warp(
        self,
        kernel_name: str,
        warp_start: Optional[int] = None,
    ) -> Dict[int, List[int]]:
        """Execute a warp along the kernel's trained thread-index lattice."""
        if kernel_name not in self._kernels:
            raise KeyError(f"Unknown kernel: {kernel_name}")
        _, geometry = self._kernels[kernel_name]
        if warp_start is None:
            warp_start = geometry.training_thread_start
        thread_ids = [
            warp_start + index * geometry.training_thread_step
            for index in range(self.warp_size)
        ]
        return self.execute_batch(kernel_name, thread_ids)

    def execute_batch_with_status(
        self,
        kernel_name: str,
        thread_ids: List[int],
    ) -> Dict[int, Dict[str, Any]]:
        """Execute multiple threads and retain each lane's evidence status."""
        if kernel_name not in self._kernels:
            raise KeyError(f"Unknown kernel: {kernel_name}")
        engine, _ = self._kernels[kernel_name]
        results = engine.predict_batch_with_status(thread_ids)
        self.total_predictions += len(thread_ids)
        for result in results.values():
            if any(status == "recurrence-extrapolation-beyond-training-threads"
                   for status in result["lane_statuses"]):
                self.total_extrapolated += 1
            self.total_abstained_lanes += sum(
                status == "abstained-last-observed-fallback"
                for status in result["lane_statuses"]
            )
        return results

    def execute_batch(
        self,
        kernel_name: str,
        thread_ids: List[int],
    ) -> Dict[int, List[int]]:
        """Return values for multiple threads; statuses are available separately."""
        results = self.execute_batch_with_status(kernel_name, thread_ids)
        return {thread_id: result["values"] for thread_id, result in results.items()}

    def kernel_geometry(self, kernel_name: str) -> Optional[KernelGeometry]:
        """Get the geometric metadata for a trained kernel."""
        if kernel_name in self._kernels:
            return self._kernels[kernel_name][1]
        return None

    def statistics(self) -> Dict:
        return {
            "total_kernels": len(self._kernels),
            "total_predictions": self.total_predictions,
            "total_extrapolated": self.total_extrapolated,
            "total_abstained_lanes": self.total_abstained_lanes,
            "warp_size": self.warp_size,
            "modulus_bits": self.modulus.bit_length(),
            "atlas_grounds": len(self.atlas.grounds),
        }

    def print_report(self) -> None:
        stats = self.statistics()
        print("\n  =============================================")
        print("  GEOMETRIC GPU FABRIC")
        print("  =============================================")
        print(f"    Modulus:          {stats['modulus_bits']}-bit")
        print(f"    Warp size:       {stats['warp_size']}")
        print(f"    Trained kernels: {stats['total_kernels']}")
        print(f"    Predictions:     {stats['total_predictions']}")
        print(f"    Extrapolated:    {stats['total_extrapolated']}")
        print(f"    Atlas grounds:   {stats['atlas_grounds']}")

        if self._kernels:
            print(f"\n    Kernel Geometries:")
            for name, (_, geom) in self._kernels.items():
                print(
                    f"      {name:<20} "
                    f"regs={geom.n_registers} "
                    f"spatial={geom.spatial_coverage:.0%} "
                    f"train={geom.training_threads}t "
                    f"compile={geom.compile_time_ms:.2f}ms"
                )
        print()


# ======================================================================
#  Self-Test: GPU Fabric with Orbit Key Evaluation
# ======================================================================

if __name__ == "__main__":
    print("\n=== GEOMETRIC GPU FABRIC -- Orbit Key Warp Evaluation ===\n")

    # --- Test 1: Simple linear kernel (output[tid] = tid * 3 + 5) ---
    print("  Test 1: Linear kernel -- output[tid] = tid * 3 + 5")
    print("  " + "-" * 60)

    gpu = GeometricGPU(modulus=2**64, warp_size=256)

    # Math: ten samples bound the recurrence fit for the engine's order-5
    # orbit estimator, giving 2*order observations before extrapolation.
    demo_training_threads = GeometricWarpEngine.MIN_TRAINING_THREADS
    train_data = {}
    for tid in range(demo_training_threads):
        # Simulate: r0 = tid * 3 + 5, r1 = tid * 7, r2 = 42 (constant)
        train_data[tid] = [
            tid * 3 + 5,
            tid * 7,
            42,
        ]

    geom = gpu.train_kernel("linear_kernel", train_data)
    print(f"    Trained on {geom.training_threads} threads")
    print(f"    Spatial coverage: {geom.spatial_coverage:.0%}")
    print(f"    Compile time: {geom.compile_time_ms:.2f}ms")

    # Predict for the full warp (256 threads) + extreme thread IDs
    test_tids = [0, 1, 10, 100, 255, 1000, 10_000, 1_000_000]
    print(f"\n    {'TID':>12}  {'r0':>15}  {'gt_r0':>15}  {'r1':>15}  {'gt_r1':>15}  {'Match':>5}")
    print(f"    {'-'*12}  {'-'*15}  {'-'*15}  {'-'*15}  {'-'*15}  {'-'*5}")

    all_match = True
    for tid in test_tids:
        result = gpu.execute("linear_kernel", tid)
        gt_r0 = tid * 3 + 5
        gt_r1 = tid * 7
        match = result[0] == gt_r0 and result[1] == gt_r1
        if not match:
            all_match = False
        print(
            f"    {tid:>12}  {result[0]:>15}  {gt_r0:>15}  "
            f"{result[1]:>15}  {gt_r1:>15}  "
            f"{'YES' if match else 'NO':>5}"
        )

    print(f"\n    All thread IDs correct: {'YES' if all_match else 'NO'}")

    # --- Test 2: Full warp execution benchmark ---
    print("\n  Test 2: Full warp execution (256 threads)")
    print("  " + "-" * 60)

    t0 = time.perf_counter()
    warp_results = gpu.execute_warp("linear_kernel", warp_start=0)
    t1 = time.perf_counter()
    warp_time = (t1 - t0) * 1000

    # Verify all 256
    warp_correct = sum(
        1 for tid in range(256)
        if warp_results[tid][0] == tid * 3 + 5
    )
    print(f"    256 threads evaluated in {warp_time:.2f}ms")
    print(f"    Correct: {warp_correct}/256")
    print(f"    Per-thread: {warp_time / 256 * 1000:.1f}us")

    # --- Test 3: Extreme scale -- thread ID = 10^18 (exascale GPU) ---
    print("\n  Test 3: Exascale thread IDs (simulating massive GPU grids)")
    print("  " + "-" * 60)

    extreme_tids = [
        (10**6, "1M threads"),
        (10**9, "1B threads"),
        (10**12, "1T threads"),
        (10**15, "1P threads"),
        (10**18, "1 Exascale"),
    ]

    for tid, label in extreme_tids:
        t0 = time.perf_counter()
        result = gpu.execute("linear_kernel", tid)
        t1 = time.perf_counter()

        gt_r0 = tid * 3 + 5
        match = result[0] == gt_r0
        elapsed = (t1 - t0) * 1000

        print(
            f"    {label:<18} tid={tid:<22} "
            f"r0={'MATCH' if match else 'MISS':<5}  "
            f"time={elapsed:.4f}ms"
        )

    # --- Test 4: Multi-kernel training ---
    print("\n  Test 4: Multiple kernel geometries")
    print("  " + "-" * 60)

    # Quadratic kernel: r0 = tid^2 + 1
    quad_data = {}
    for tid in range(demo_training_threads):
        quad_data[tid] = [tid * tid + 1, tid * 2]

    geom_quad = gpu.train_kernel("quadratic_kernel", quad_data)

    # Modular kernel: r0 = (tid * 137 + 42) mod 256
    mod_data = {}
    for tid in range(demo_training_threads):
        mod_data[tid] = [(tid * 137 + 42) % 256, tid % 256]

    geom_mod = gpu.train_kernel("modular_kernel", mod_data)

    # Fibonacci-like kernel: r0 = fib(tid)
    fib_data = {}
    a, b = 0, 1
    for tid in range(demo_training_threads):
        fib_data[tid] = [a, b]
        a, b = b, (a + b) % (2**64)

    geom_fib = gpu.train_kernel("fibonacci_kernel", fib_data)

    gpu.print_report()

    # --- Test 5: Cross-kernel similarity via Atlas ---
    print("  Test 5: Cross-kernel geometric fingerprints")
    print("  " + "-" * 60)

    for name in ["linear_kernel", "quadratic_kernel", "modular_kernel", "fibonacci_kernel"]:
        geom = gpu.kernel_geometry(name)
        keys = [(k.c1, k.c2) if k else "None" for k in geom.spatial_keys]
        print(f"    {name:<22} orbit_keys={keys}")

    print("\n  === Geometric GPU Fabric tests complete ===\n")
