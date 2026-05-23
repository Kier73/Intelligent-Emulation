from __future__ import annotations

from pathlib import Path

from agent_machine_api import AgentMachineAPI


A_INFRA = Path(__file__).resolve().parents[1]


def _api(tmp_path: Path) -> AgentMachineAPI:
    # Math: each test receives an isolated receipt coordinate so proof writes
    # cannot depend on prior local runs.
    return AgentMachineAPI(root=A_INFRA, state_root=tmp_path / "agent_machine_state")


def test_discover_exposes_emulation_and_os(tmp_path: Path) -> None:
    api = _api(tmp_path)
    result = api.discover()
    capability_ids = {item["capability_id"] for item in result["capabilities"]}
    assert result["status"] == "modeled"
    assert "emulation.vector_add_i64" in capability_ids
    assert "os.boot_proof" in capability_ids


def test_vector_add_receipt_proves_exact_shadow(tmp_path: Path) -> None:
    api = _api(tmp_path)
    result = api.call("emulation.vector_add_i64", {"left": [1, -2, 3], "right": [10, 20, -30]})
    assert result["status"] == "modeled"
    assert result["receipt"]["proof"]["proven"] is True
    assert result["receipt"]["proof"]["digest_match"] is True
    assert result["result"]["result"] == [11, 18, -27]
    assert Path(result["receipt_path"]).exists()


def test_vector_add_bigint_and_mod_width_are_explicit(tmp_path: Path) -> None:
    # Math: bigint lane uses c=a+b in Z; width lane uses c=(a+b) mod 2^b.
    api = _api(tmp_path)
    huge = 10**42

    bigint = api.call("emulation.vector_add_bigint", {"left": [huge, -huge], "right": [7, huge + 3]})
    modular = api.call("emulation.vector_add_mod_width", {"left": [(1 << 64) - 1], "right": [2], "bits": 64})

    assert bigint["status"] == "modeled"
    assert bigint["receipt"]["proof"]["proven"] is True
    assert bigint["result"]["result"] == [huge + 7, 3]
    assert modular["status"] == "modeled"
    assert modular["receipt"]["proof"]["proven"] is True
    assert modular["result"]["result"] == [1]


def test_matmul_receipt_uses_non_overlapping_vram_layout(tmp_path: Path) -> None:
    # Math: N=8 makes each matrix occupy 512 bytes, so fixed 0x100-spaced
    # buffers would overlap. The API must derive disjoint A/B/C intervals.
    api = _api(tmp_path)
    size = 8
    left = [(row + col) % 11 for row in range(size) for col in range(size)]
    right = [(row * col + 1) % 13 for row in range(size) for col in range(size)]

    result = api.call("emulation.matmul_i64", {"size": size, "left": left, "right": right})

    expected = []
    for row in range(size):
        for col in range(size):
            expected.append(sum(left[row * size + k] * right[k * size + col] for k in range(size)))
    assert result["status"] == "modeled"
    assert result["receipt"]["proof"]["proven"] is True
    assert result["result"]["result"] == expected


def test_os_boot_receipt_proves_cached_digest(tmp_path: Path) -> None:
    api = _api(tmp_path)
    result = api.call("os.boot_proof")
    assert result["status"] == "modeled"
    assert result["receipt"]["proof"]["digest_match"] is True
    assert result["result"]["cached"]["method"] == "cached"
    assert Path(result["receipt_path"]).exists()


def test_os_sql_receipt_proves_affine_sum(tmp_path: Path) -> None:
    api = _api(tmp_path)
    result = api.call("os.sql_aggregation", {"row_count": 32, "column": "salary"})
    assert result["status"] == "modeled"
    assert result["result"]["match"] is True
    assert result["receipt"]["proof"]["proven"] is True
