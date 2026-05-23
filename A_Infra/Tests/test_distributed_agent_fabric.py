from __future__ import annotations

"""Tests for the distributed agent compute frame.

Math: a valid frame assigns work by deterministic node scores, executes child
capabilities, and aggregates receipt digests into one proof coordinate.
"""

import sys
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent_machine_api import AgentMachineAPI
from distributed_agent_fabric import build_distributed_agent_plan, load_node_registry, read_frame_events, run_distributed_agent_frame
from virtual_layer_service import ServiceSettings, service_manifest


def test_distributed_plan_shards_vector_add_across_capable_nodes() -> None:
    """Vector shards should become deterministic work assignments."""
    # Math: length 5 with shard width 2 yields ceil(5/2)=3 work items.
    payload = {
        "objective": "test distributed vector add",
        "operation": "vector_add",
        "inputs": {"left": [1, 2, 3, 4, 5], "right": [10, 20, 30, 40, 50]},
        "max_shard_items": 2,
        "nodes": [
            {
                "node_id": "slow",
                "capabilities": ["emulation.vector_add_i64"],
                "capacity_units": 1,
                "latency_ms": 20,
                "trust_weight": 1.0,
            },
            {
                "node_id": "fast",
                "capabilities": ["emulation.vector_add_i64"],
                "capacity_units": 4,
                "latency_ms": 1,
                "trust_weight": 1.0,
            },
        ],
    }

    plan = build_distributed_agent_plan(payload)

    assert len(plan["work_items"]) == 3
    assert {assignment["node_id"] for assignment in plan["assignments"]} == {"fast"}
    assert plan["reduce"]["expected_output"] == [11, 22, 33, 44, 55]
    assert plan["plan_digest"]


def test_distributed_frame_executes_and_persists_receipt_chain(tmp_path: Path) -> None:
    """A live frame should execute shards through AgentMachineAPI receipts."""
    # Math: two width-2 shards concatenate to the exact i64 vector sum.
    api = AgentMachineAPI(root=ROOT, state_root=tmp_path / "agent_state")
    summary = run_distributed_agent_frame(
        api,
        {
            "objective": "live sharded vector add",
            "operation": "vector_add",
            "inputs": {"left": [1, 2, 3, 4], "right": [10, 20, 30, 40]},
            "max_shard_items": 2,
            "nodes": [
                {
                    "node_id": "local_a",
                    "endpoint": "local",
                    "capacity_units": 2,
                },
                {
                    "node_id": "local_b",
                    "endpoint": "local",
                    "capacity_units": 2,
                },
            ],
        },
        state_root=tmp_path / "frame_state",
    )
    events = read_frame_events(tmp_path / "frame_state")

    assert summary["status"] == "modeled"
    assert summary["output"] == [11, 22, 33, 44]
    assert summary["aggregate_proof"]["all_proven"] is True
    assert summary["aggregate_proof"]["proven_count"] == 2
    assert summary["event"]["event_digest"]
    assert events["event_count"] == 1
    assert events["chain_valid"] is True


def test_distributed_frame_loads_node_registry(tmp_path: Path) -> None:
    """Persisted node registries should seed agent frame formation."""
    # Math: registry nodes form the candidate vector; because this registry has
    # one vector-capable node, every shard's argmax assignment is that node.
    registry_path = tmp_path / "agent_nodes.json"
    registry_secret = "registry-secret-value"
    registry_path.write_text(
        json.dumps(
            {
                "schema": "test.agent_node_registry.v1",
                "nodes": [
                    {
                        "node_id": "registry_worker",
                        "endpoint": "local",
                        "capabilities": ["emulation.vector_add_i64"],
                        "capacity_units": 5,
                        "metadata": {"registry_secret": registry_secret},
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    api = AgentMachineAPI(root=ROOT, state_root=tmp_path / "agent_state")
    summary = run_distributed_agent_frame(
        api,
        {
            "objective": "registry-backed vector add",
            "operation": "vector_add",
            "inputs": {"left": [3, 6, 9], "right": [30, 60, 90]},
            "max_shard_items": 2,
            "node_registry_path": str(registry_path),
        },
    )

    assert load_node_registry(registry_path)[0].node_id == "registry_worker"
    assert summary["status"] == "modeled"
    assert summary["output"] == [33, 66, 99]
    assert {assignment["node_id"] for assignment in summary["plan"]["assignments"]} == {"registry_worker"}
    assert registry_secret not in json.dumps(summary, sort_keys=True)
    assert summary["plan"]["nodes"][0]["metadata"]["registry_secret"]["redacted"] is True


def test_distributed_frame_resolves_dependent_work_references(tmp_path: Path) -> None:
    """Later work should be able to consume earlier child outputs."""
    # Math: first child computes [1,2]+[3,4]=[4,6], second child adds
    # [10,20], so the final explicit-task output is [14,26].
    api = AgentMachineAPI(root=ROOT, state_root=tmp_path / "agent_state")
    summary = run_distributed_agent_frame(
        api,
        {
            "objective": "dependent vector pipeline",
            "nodes": [
                {
                    "node_id": "local_worker",
                    "endpoint": "local",
                    "capabilities": ["emulation.vector_add_i64"],
                    "capacity_units": 1,
                }
            ],
            "tasks": [
                {
                    "work_id": "first",
                    "capability_id": "emulation.vector_add_i64",
                    "payload": {"left": [1, 2], "right": [3, 4]},
                },
                {
                    "work_id": "second",
                    "capability_id": "emulation.vector_add_i64",
                    "depends_on": ["first"],
                    "payload": {"left": {"$from": "first", "path": "result.result"}, "right": [10, 20]},
                },
            ],
        },
    )

    assert summary["status"] == "modeled"
    assert summary["output"]["result"] == [14, 26]
    assert summary["aggregate_proof"]["all_proven"] is True


def test_distributed_frame_can_dispatch_to_http_node(tmp_path: Path) -> None:
    """HTTP endpoints should participate as remote agent nodes."""
    # Math: the remote test node computes the same vector sum as a local node,
    # then returns a proven receipt for the parent frame to fold.
    received: list[dict[str, object]] = []
    secret = "Bearer test-remote-secret"

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802 - stdlib handler hook.
            # Math: discovery returns the singleton capability basis for the
            # remote node so the planner can score it without manual caps.
            if self.path != "/v1/discover":
                self.send_error(404)
                return
            response = {
                "schema": "test.remote.discover.v1",
                "capabilities": [{"capability_id": "emulation.vector_add_i64"}],
            }
            encoded = json.dumps(response).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def do_POST(self) -> None:  # noqa: N802 - stdlib handler hook.
            # Math: request bytes are decoded into one JSON payload coordinate.
            length = int(self.headers.get("Content-Length", "0"))
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            received.append({"path": self.path, "payload": payload, "authorization": self.headers.get("Authorization", "")})
            left = [int(value) for value in payload["left"]]
            right = [int(value) for value in payload["right"]]
            output = [a + b for a, b in zip(left, right)]
            response = {
                "status": "modeled",
                "result": {"result": output},
                "receipt": {
                    "receipt_digest": "remote-vector-receipt",
                    "proof": {"proven": True, "digest_match": True},
                },
            }
            encoded = json.dumps(response).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def log_message(self, format: str, *args: object) -> None:
            # Math: suppressing logs is an output projection that leaves the
            # request/response proof path unchanged.
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        api = AgentMachineAPI(root=ROOT, state_root=tmp_path / "agent_state")
        summary = run_distributed_agent_frame(
            api,
            {
                "objective": "remote vector shard",
                "operation": "vector_add",
                "inputs": {"left": [2, 4, 6, 8], "right": [10, 20, 30, 40]},
                "max_shard_items": 2,
                "max_workers": 2,
                "nodes": [
                    {
                        "node_id": "remote_worker",
                        "endpoint": f"http://127.0.0.1:{server.server_port}",
                        "capacity_units": 8,
                        "metadata": {"authorization": secret},
                    }
                ],
            },
        )
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)

    assert summary["status"] == "modeled"
    assert summary["output"] == [12, 24, 36, 48]
    assert summary["aggregate_proof"]["all_proven"] is True
    assert summary["aggregate_proof"]["wave_count"] == 1
    assert summary["aggregate_proof"]["max_workers"] == 2
    assert len(received) == 2
    assert all(str(item["path"]).endswith("/v1/call/emulation.vector_add_i64") for item in received)
    assert {item["authorization"] for item in received} == {secret}
    assert secret not in json.dumps(summary, sort_keys=True)
    assert summary["plan"]["nodes"][0]["metadata"]["authorization"]["redacted"] is True


def test_agent_api_and_service_manifest_expose_distributed_frame(tmp_path: Path) -> None:
    """The distributed frame should be discoverable and callable by agents."""
    # Math: the parent receipt is proven iff every child receipt is proven and
    # the frame reduction matches the exact vector-add output.
    api = AgentMachineAPI(root=ROOT, state_root=tmp_path / "agent_state")
    ids = {item["capability_id"] for item in api.discover()["capabilities"]}
    capability_ids = {item.summary()["capability_id"] for item in api.capabilities()}
    assert "fabric.distributed_agent_frame" in ids
    assert "fabric.distributed_agent_frame" in capability_ids

    secret = "local-api-key-secret"
    result = api.call(
        "fabric.distributed_agent_frame",
        {
            "objective": "api sharded vector add",
            "operation": "vector_add",
            "inputs": {"left": [5, 6], "right": [7, 8]},
            "max_shard_items": 1,
            "nodes": [{"node_id": "local_secure", "endpoint": "local", "metadata": {"api_key": secret}}],
            "state_root": str(tmp_path / "api_frame_state"),
        },
    )
    settings = ServiceSettings(root=ROOT, state_root=tmp_path / "service_state")
    manifest = service_manifest(settings)

    assert result["status"] == "modeled"
    assert result["receipt"]["proof"]["proven"] is True
    assert result["result"]["output"] == [12, 14]
    assert result["result"]["aggregate_proof"]["work_count"] == 2
    assert secret not in json.dumps(result, sort_keys=True)
    assert manifest["routes"]["distributed_agent_frame"] == "/v1/call/fabric.distributed_agent_frame"
