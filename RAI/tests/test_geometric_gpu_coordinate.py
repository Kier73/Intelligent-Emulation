from __future__ import annotations

import json
import sys
from pathlib import Path

from rai.geometric_gpu_coordinate import (
    build_geometric_gpu_thread_coordinate,
    load_geometric_gpu_thread_coordinate,
    navigate_geometric_gpu_thread_coordinate,
    save_geometric_gpu_thread_coordinate,
    verify_geometric_gpu_thread_coordinate,
)


def _load_geometric_gpu_fixture():
    # Math: fixture imports expose the existing GeometricGPU spatial recurrence
    # pipeline and one deterministic lattice kernel as the ground truth law.
    root = Path(__file__).resolve().parents[2]
    general = root / "General Bit Predict"
    use_case = root / "Use Case"
    for path in (general, use_case):
        if str(path) not in sys.path:
            sys.path.insert(0, str(path))
    from geometric_gpu import GeometricGPU
    from lattice_kernel import ThermalLatticeKernel

    modulus = 2**64
    kernel = ThermalLatticeKernel(modulus=modulus)
    gpu = GeometricGPU(modulus=modulus, warp_size=256)
    geometry = gpu.train_kernel(kernel.name, kernel.execute_batch(list(range(12))))
    return kernel, geometry


def test_geometric_gpu_thread_coordinate_recovers_and_navigates(tmp_path) -> None:
    # Math: a trained GeometricGPU kernel gives register recurrences over
    # thread_id; the coordinate persists R_i and navigates to R_j.
    kernel, geometry = _load_geometric_gpu_fixture()
    source_thread = 32
    target_thread = 1_000_000

    coordinate = build_geometric_gpu_thread_coordinate(
        kernel_geometry=geometry,
        thread_id=source_thread,
        expected_register_state=kernel.execute(source_thread),
    )

    assert verify_geometric_gpu_thread_coordinate(coordinate)["verified"] is True
    assert coordinate["proof"]["proven"] is True

    path = tmp_path / "gpu_thread_coordinate.json"
    save_geometric_gpu_thread_coordinate(path, coordinate)
    reloaded = load_geometric_gpu_thread_coordinate(path)
    assert verify_geometric_gpu_thread_coordinate(reloaded)["verified"] is True

    read = navigate_geometric_gpu_thread_coordinate(
        reloaded,
        target_thread_id=target_thread,
        expected_register_state=kernel.execute(target_thread),
    )
    assert read["proof"]["proven"] is True
    assert read["register_state"] == kernel.execute(target_thread)


def test_geometric_gpu_thread_coordinate_exposes_tampering() -> None:
    # Math: changing the wrapped register state breaks the inner byte coordinate
    # proof and the outer GPU coordinate digest.
    kernel, geometry = _load_geometric_gpu_fixture()
    coordinate = build_geometric_gpu_thread_coordinate(
        kernel_geometry=geometry,
        thread_id=4,
        expected_register_state=kernel.execute(4),
    )
    tampered = json.loads(json.dumps(coordinate))
    tampered["byte_state_coordinate"]["state_vector"][0] = 0

    verification = verify_geometric_gpu_thread_coordinate(tampered)
    assert verification["verified"] is False
    assert verification["byte_coordinate_verified"] is False
    assert verification["coordinate_digest_match"] is False
