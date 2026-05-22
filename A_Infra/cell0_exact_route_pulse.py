from __future__ import annotations

"""Generate a fresh exact-route Cell-0 pulse receipt.

The pulse is intentionally cheap and deterministic: it calls the live
AgentMachineAPI modular vector-add capability and publishes a public-safe
receipt that Cell-0 can bind into its proof/artifact indexes.
"""

import argparse
import json
import tempfile
from pathlib import Path
from typing import Any, Mapping, Sequence

from agent_machine_api import AgentMachineAPI
from system_capability_atlas import digest_payload, jsonable, project_root_from_workspace, utc_now, write_json


SCHEMA = "intelligent_emulation.cell0.exact_route_pulse.v1"
DEFAULT_OUTPUT = Path("A_Infra") / "distribution" / "cell_surface" / "public" / "receipts" / "cell0_exact_route_pulse.json"
DEFAULT_PAYLOAD: Mapping[str, Any] = {
    "left": [65535, 1, 12345],
    "right": [2, 65535, 54321],
    "bits": 16,
}


def expected_mod_vector(payload: Mapping[str, Any]) -> list[int]:
    # Math: fixed-width vector addition is the ring law
    # c_i=(a_i+b_i) mod 2^bits in Z/(2^bits)Z.
    bits = int(payload.get("bits", 0))
    if bits <= 0:
        raise ValueError("bits must be positive")
    modulus = 1 << bits
    left = list(payload.get("left", ()))
    right = list(payload.get("right", ()))
    if len(left) != len(right):
        raise ValueError("left and right must have equal length")
    return [(int(a) + int(b)) % modulus for a, b in zip(left, right)]


def public_receipt_projection(response: Mapping[str, Any]) -> Mapping[str, Any]:
    # Math: public receipt projection removes local storage coordinates while
    # preserving capability, result, proof, and digest fields.
    receipt = response.get("receipt", {}) if isinstance(response.get("receipt"), Mapping) else {}
    projected = {
        "schema": response.get("schema", ""),
        "status": response.get("status", ""),
        "capability_id": response.get("capability_id", receipt.get("capability_id", "")),
        "result": response.get("result", receipt.get("result", {})),
        "receipt": {
            key: value
            for key, value in receipt.items()
            if key
            in {
                "schema",
                "capability_id",
                "created_at",
                "payload",
                "result",
                "proof",
                "proof_kind",
                "receipt_digest",
                "exact_projection",
                "navigated_projection",
            }
        },
    }
    return projected


def build_cell0_exact_route_pulse(
    workspace: str | Path,
    *,
    payload: Mapping[str, Any] | None = None,
) -> Mapping[str, Any]:
    # Math: route pulse = API(capability, payload) plus an independent modular
    # shadow check, yielding exact_verified iff proof and shadow both hold.
    project_root = project_root_from_workspace(workspace)
    a_infra = project_root / "A_Infra"
    active_payload = dict(payload or DEFAULT_PAYLOAD)
    expected = expected_mod_vector(active_payload)
    with tempfile.TemporaryDirectory(prefix="cell0_route_pulse_") as tempdir:
        api = AgentMachineAPI(root=a_infra.resolve(), state_root=Path(tempdir))
        response = api.call("emulation.vector_add_mod_width", active_payload)
    public_response = public_receipt_projection(response)
    result = public_response.get("result", {})
    actual = result.get("result", []) if isinstance(result, Mapping) else []
    receipt = public_response.get("receipt", {}) if isinstance(public_response.get("receipt"), Mapping) else {}
    proof = receipt.get("proof", {}) if isinstance(receipt.get("proof"), Mapping) else {}
    exact_shadow_match = list(actual) == expected
    proof_proven = bool(proof.get("proven")) and bool(proof.get("digest_match"))
    claim_class = "exact_verified" if exact_shadow_match and proof_proven else "blocked"
    payload_basis = {
        "schema": SCHEMA,
        "generated_at": utc_now(),
        "capability_id": "emulation.vector_add_mod_width",
        "governing_math": "c_i=(a_i+b_i) mod 2^bits over Z/(2^bits)Z",
        "payload": active_payload,
        "expected_result": expected,
        "exact_shadow_match": exact_shadow_match,
        "claim_class": claim_class,
        "public_response": public_response,
    }
    return {**payload_basis, "route_pulse_digest": digest_payload(payload_basis, size=32)}


def write_cell0_exact_route_pulse(
    workspace: str | Path,
    *,
    output_path: str | Path | None = None,
    payload: Mapping[str, Any] | None = None,
) -> Mapping[str, Any]:
    # Math: writing materializes the pulse coordinate so Cell-0 proof indexes
    # can bind the route pulse by raw file digest.
    project_root = project_root_from_workspace(workspace)
    target = Path(output_path) if output_path else project_root / DEFAULT_OUTPUT
    pulse = build_cell0_exact_route_pulse(project_root, payload=payload)
    write_json(target, pulse)
    return pulse


def main(argv: Sequence[str] | None = None) -> int:
    # Math: CLI maps finite argv into one public-safe exact-route pulse file.
    parser = argparse.ArgumentParser(description="Generate a fresh Cell-0 exact-route pulse receipt.")
    parser.add_argument("--workspace", default=".", help="Project root or A_Infra directory.")
    parser.add_argument("--output", default="", help="Optional output JSON path.")
    args = parser.parse_args(argv)
    pulse = write_cell0_exact_route_pulse(args.workspace, output_path=args.output or None)
    print(json.dumps(jsonable({"route_pulse_digest": pulse["route_pulse_digest"], "claim_class": pulse["claim_class"]}), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
