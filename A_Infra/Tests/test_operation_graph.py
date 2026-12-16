from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
A_INFRA = ROOT / "A_Infra"
sys.path.insert(0, str(A_INFRA))

from operation_graph import GraphNode, execute_operation_graph, graph_nodes_from_payload, topological_nodes


class FakeAgentAPI:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []

    def call(self, capability_id: str, payload: dict) -> dict:
        self.calls.append((capability_id, payload))
        return {
            "status": "success",
            "value": payload.get("value", payload),
            "receipt": {
                "receipt_digest": f"digest-{len(self.calls)}",
                "proof": {"proven": True},
            },
        }


def test_topological_order_is_deterministic_and_checks_declared_edges() -> None:
    nodes = (
        GraphNode("z", "cap.z", depends_on=("a",)),
        GraphNode("b", "cap.b"),
        GraphNode("a", "cap.a"),
    )
    assert [node.node_id for node in topological_nodes(nodes)] == ["a", "b", "z"]


def test_payload_references_must_be_declared_dependencies_before_any_call() -> None:
    api = FakeAgentAPI()
    nodes = (
        GraphNode("source", "cap.source"),
        GraphNode("consumer", "cap.consumer", payload={"value": {"$from": "source"}}),
    )

    with pytest.raises(ValueError, match="undeclared dependencies"):
        execute_operation_graph(api, nodes)

    assert api.calls == []


def test_declared_dependency_reference_executes_and_is_bound_into_graph() -> None:
    api = FakeAgentAPI()
    nodes = (
        GraphNode("consumer", "cap.consumer",
                  payload={"value": {"$from": "source", "path": "value"}},
                  depends_on=("source",)),
        GraphNode("source", "cap.source", payload={"value": 42}),
    )

    result = execute_operation_graph(api, nodes)

    assert [capability for capability, _ in api.calls] == ["cap.source", "cap.consumer"]
    assert api.calls[1][1] == {"value": 42}
    assert result["status"] == "modeled"
    assert result["aggregate_proof"]["all_proven"] is True
    assert result["aggregate_proof"]["executed_count"] == 2
    assert result["aggregate_proof"]["graph_digest"]


@pytest.mark.parametrize(
    "nodes, message",
    [
        ((GraphNode("a", "cap.a"), GraphNode("a", "cap.b")), "unique"),
        ((GraphNode("a", "cap.a", depends_on=("missing",)),), "unknown dependencies"),
        ((GraphNode("a", "cap.a", depends_on=("a",)),), "cannot depend on itself"),
        ((GraphNode("a", "cap.a", depends_on=("b",)),
          GraphNode("b", "cap.b", depends_on=("a",))), "cycle"),
        ((GraphNode("a", "cap.a"), GraphNode("b", "cap.b", depends_on=("a", "a"))), "duplicate dependencies"),
    ],
)
def test_invalid_graphs_are_rejected_before_execution(nodes, message: str) -> None:
    api = FakeAgentAPI()
    with pytest.raises(ValueError, match=message):
        execute_operation_graph(api, nodes)
    assert api.calls == []


def test_graph_payload_parser_retains_explicit_dependencies() -> None:
    nodes = graph_nodes_from_payload({
        "nodes": [
            {"id": "read", "capability_id": "bytes.observe", "payload": {}},
            {"id": "interpret", "capability_id": "json.pointer",
             "depends_on": ["read"], "payload": {"value": {"$from": "read"}}},
        ]
    })
    assert nodes[1].depends_on == ("read",)
