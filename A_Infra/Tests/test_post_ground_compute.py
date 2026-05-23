from __future__ import annotations

import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
A_INFRA = ROOT / "A_Infra"
sys.path.insert(0, str(A_INFRA))

from agent_machine_api import AgentMachineAPI
from post_ground_compute import navigate_post_ground
from virtual_layer_service import ServiceSettings, service_manifest


def test_post_ground_repeated_add_replaces_sequential_ticks(tmp_path: Path) -> None:
    # Math: f(x)=x+3 over Z/2^64Z has f^t(7)=7+3t, so a paid ground at
    # t=32 can navigate to t=10^12 without replaying the remaining ticks.
    target = 1_000_000_000_000
    summary = navigate_post_ground(
        {
            "operation": "repeated_add_mod",
            "bits": 64,
            "initial": 7,
            "increment": 3,
            "ground_timestamp": 32,
            "target_timestamp": target,
        },
        state_root=tmp_path / "post_ground",
    )

    assert summary["status"] == "modeled"
    assert summary["result"] == (7 + 3 * target) % (1 << 64)
    assert summary["proof"]["proven"] is True
    assert summary["proof"]["algebraic_identity"] is True
    assert summary["economics"]["hardware_steps_paid"] == 32
    assert summary["economics"]["hardware_steps_replaced"] == target - 32
    assert summary["economics"]["navigation_steps"] < 100
    assert summary["event_chain"]["verified"] is True


def test_post_ground_affine_law_matches_exact_small_target(tmp_path: Path) -> None:
    # Math: a nontrivial affine law f(x)=7x+11 mod 97 is checked both by
    # exact iteration for small t and by composition identity for f^t.
    summary = navigate_post_ground(
        {
            "operation": "affine_mod",
            "modulus": 97,
            "initial": 5,
            "multiplier": 7,
            "increment": 11,
            "ground_timestamp": 4,
            "target_timestamp": 40,
            "max_exact_verification_steps": 100,
        },
        state_root=tmp_path / "post_ground_affine",
    )

    exact = 5
    for _ in range(40):
        exact = (7 * exact + 11) % 97

    assert summary["result"] == exact
    assert summary["proof"]["exact_target_checked"] is True
    assert summary["proof"]["exact_target_match"] is True
    assert summary["proof"]["proven"] is True


def test_agent_api_and_service_manifest_expose_post_ground_navigation(tmp_path: Path) -> None:
    # Math: the theorem surface becomes agent-usable only when discovery,
    # receipt projection, and service routing all expose the same capability id.
    api = AgentMachineAPI(root=A_INFRA, state_root=tmp_path / "agent_state")
    ids = {item["capability_id"] for item in api.discover()["capabilities"]}
    capability_ids = {item.summary()["capability_id"] for item in api.capabilities()}

    response = api.call(
        "compute.post_ground_navigate",
        {
            "operation": "repeated_add_mod",
            "bits": 32,
            "initial": [1, 2, 3],
            "increment": [5, 8, 13],
            "ground_timestamp": 8,
            "target_timestamp": 1024,
        },
    )
    manifest = service_manifest(ServiceSettings(root=A_INFRA, state_root=tmp_path / "service_state"))

    assert "compute.post_ground_navigate" in ids
    assert "compute.post_ground_navigate" in capability_ids
    assert response["status"] == "modeled"
    assert response["receipt"]["proof"]["proven"] is True
    assert response["result"]["result"] == [(1 + 1024 * 5) % (1 << 32), (2 + 1024 * 8) % (1 << 32), (3 + 1024 * 13) % (1 << 32)]
    assert response["result"]["economics"]["hardware_steps_replaced"] == 1016
    assert manifest["routes"]["post_ground_navigate"] == "/v1/call/compute.post_ground_navigate"
