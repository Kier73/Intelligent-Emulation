from __future__ import annotations

"""Generate a fresh exact-route Cell-0 pulse receipt.

The pulse is intentionally cheap and deterministic: it calls the live
AgentMachineAPI modular vector-add capability and publishes a public-safe
receipt that Cell-0 can bind into its proof/artifact indexes.
"""

import argparse
import hashlib
import json
import tempfile
from pathlib import Path
from typing import Any, Mapping, Sequence

from agent_machine_api import AgentMachineAPI
from system_capability_atlas import canonical_json, digest_payload, jsonable, project_root_from_workspace, utc_now, write_json


SCHEMA = "intelligent_emulation.cell0.exact_route_pulse.v1"
DEFAULT_OUTPUT = Path("A_Infra") / "distribution" / "cell_surface" / "public" / "receipts" / "cell0_exact_route_pulse.json"
DEFAULT_BYTE_TASK_OUTPUT = (
    Path("A_Infra") / "distribution" / "cell_surface" / "public" / "receipts" / "cell0_byte_task_runtime_pulse.json"
)
DEFAULT_PAYLOAD: Mapping[str, Any] = {
    "left": [65535, 1, 12345],
    "right": [2, 65535, 54321],
    "bits": 16,
}
DEFAULT_BYTE_TASK_PAYLOAD: Mapping[str, Any] = {
    "object": {
        "kind": "cell0-byte-task-pulse",
        "operation": "finite_state_machine",
        "values": [1, 2, 3],
    },
    "operation_descriptor": {
        "operation": "finite_state_machine",
        "finite_state_count": 3,
        "transition_known": True,
        "target_timestamp": 42,
    },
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


def byte_task_shadow_profile(payload: Mapping[str, Any]) -> Mapping[str, Any]:
    # Math: byte-task representation maps a finite carrier x to a byte vector
    # b(x). For object payloads, b=canonical_json(object).encode("utf-8").
    if "object" in payload:
        data = canonical_json(payload["object"]).encode("utf-8")
    elif "text" in payload:
        data = str(payload["text"]).encode("utf-8")
    else:
        data = canonical_json(payload).encode("utf-8")
    return {
        "byte_length": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "blake2b24": hashlib.blake2b(data, digest_size=24).hexdigest(),
    }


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


def build_cell0_byte_task_runtime_pulse(
    workspace: str | Path,
    *,
    payload: Mapping[str, Any] | None = None,
) -> Mapping[str, Any]:
    # Math: byte-task pulse = API(byte canvas, operation descriptor) plus an
    # independent byte-profile shadow, exact_verified iff profile/proof match.
    project_root = project_root_from_workspace(workspace)
    a_infra = project_root / "A_Infra"
    active_payload = dict(payload or DEFAULT_BYTE_TASK_PAYLOAD)
    shadow = byte_task_shadow_profile(active_payload)
    with tempfile.TemporaryDirectory(prefix="cell0_byte_task_pulse_") as tempdir:
        api = AgentMachineAPI(root=a_infra.resolve(), state_root=Path(tempdir))
        response = api.call("compute.byte_task_runtime", active_payload)
    public_response = public_receipt_projection(response)
    result = public_response.get("result", {}) if isinstance(public_response.get("result"), Mapping) else {}
    byte_profile = result.get("byte_profile", {}) if isinstance(result.get("byte_profile"), Mapping) else {}
    receipt = public_response.get("receipt", {}) if isinstance(public_response.get("receipt"), Mapping) else {}
    proof = receipt.get("proof", {}) if isinstance(receipt.get("proof"), Mapping) else {}
    exact_projection = receipt.get("exact_projection", {}) if isinstance(receipt.get("exact_projection"), Mapping) else {}
    navigated_projection = receipt.get("navigated_projection", {}) if isinstance(receipt.get("navigated_projection"), Mapping) else {}
    exact_shadow_match = (
        int(byte_profile.get("byte_length") or -1) == int(shadow["byte_length"])
        and str(byte_profile.get("sha256") or "") == str(shadow["sha256"])
        and str(byte_profile.get("blake2b24") or "") == str(shadow["blake2b24"])
    )
    projection_match = exact_projection == navigated_projection
    proof_proven = bool(proof.get("proven")) and bool(proof.get("digest_match"))
    frontier_executable = str(exact_projection.get("frontier_status") or "") == "executable"
    claim_class = "exact_verified" if exact_shadow_match and projection_match and proof_proven and frontier_executable else "blocked"
    payload_basis = {
        "schema": SCHEMA,
        "generated_at": utc_now(),
        "capability_id": "compute.byte_task_runtime",
        "governing_math": "finite carrier x -> byte canvas b(x); runtime digest binds b(x), frontier, and subproofs",
        "payload": active_payload,
        "shadow_byte_profile": shadow,
        "exact_shadow_match": exact_shadow_match,
        "projection_match": projection_match,
        "frontier_executable": frontier_executable,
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


def write_cell0_byte_task_runtime_pulse(
    workspace: str | Path,
    *,
    output_path: str | Path | None = None,
    payload: Mapping[str, Any] | None = None,
) -> Mapping[str, Any]:
    # Math: writing materializes the byte-task pulse coordinate for Cell-0
    # proof/artifact indexing by descriptor and file digest.
    project_root = project_root_from_workspace(workspace)
    target = Path(output_path) if output_path else project_root / DEFAULT_BYTE_TASK_OUTPUT
    pulse = build_cell0_byte_task_runtime_pulse(project_root, payload=payload)
    write_json(target, pulse)
    return pulse


def main(argv: Sequence[str] | None = None) -> int:
    # Math: CLI maps finite argv into one or more public-safe route pulse files.
    parser = argparse.ArgumentParser(description="Generate a fresh Cell-0 exact-route pulse receipt.")
    parser.add_argument("--workspace", default=".", help="Project root or A_Infra directory.")
    parser.add_argument("--output", default="", help="Optional output JSON path.")
    parser.add_argument(
        "--pulse",
        choices=("vector_add_mod_width", "byte_task_runtime", "all"),
        default="vector_add_mod_width",
        help="Which Cell-0 pulse to generate.",
    )
    args = parser.parse_args(argv)
    if args.pulse == "all":
        vector = write_cell0_exact_route_pulse(args.workspace)
        byte_task = write_cell0_byte_task_runtime_pulse(args.workspace)
        payload = {
            "pulses": {
                "vector_add_mod_width": {"route_pulse_digest": vector["route_pulse_digest"], "claim_class": vector["claim_class"]},
                "byte_task_runtime": {"route_pulse_digest": byte_task["route_pulse_digest"], "claim_class": byte_task["claim_class"]},
            }
        }
    elif args.pulse == "byte_task_runtime":
        pulse = write_cell0_byte_task_runtime_pulse(args.workspace, output_path=args.output or None)
        payload = {"route_pulse_digest": pulse["route_pulse_digest"], "claim_class": pulse["claim_class"]}
    else:
        pulse = write_cell0_exact_route_pulse(args.workspace, output_path=args.output or None)
        payload = {"route_pulse_digest": pulse["route_pulse_digest"], "claim_class": pulse["claim_class"]}
    print(json.dumps(jsonable(payload), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
