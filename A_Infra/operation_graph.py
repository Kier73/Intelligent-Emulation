from __future__ import annotations

"""Operation graph execution for Virtual Layer agents.

Agents can submit a small directed acyclic graph of capability calls. Each node
receives a JSON payload, optionally with references to prior node outputs. The
executor resolves references, invokes AgentMachineAPI, and folds receipt digests
into one aggregate proof coordinate.
"""

from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence

from agent_machine_api import AgentMachineAPI, digest_payload, jsonable


SCHEMA = "intelligent_emulation.operation_graph.v1"


@dataclass(frozen=True)
class GraphNode:
    """One capability call in an operation graph."""

    node_id: str
    capability_id: str
    payload: Mapping[str, Any] = field(default_factory=dict)
    depends_on: tuple[str, ...] = ()


def _value_at_path(value: Any, path: str) -> Any:
    # Math: path resolution walks a finite sequence of object/list coordinates.
    current = value
    if not path:
        return current
    for part in path.split("."):
        if isinstance(current, Mapping):
            current = current[part]
        elif isinstance(current, Sequence) and not isinstance(current, (str, bytes, bytearray)):
            current = current[int(part)]
        else:
            raise KeyError(f"cannot resolve path segment {part!r}")
    return current


def resolve_references(value: Any, node_outputs: Mapping[str, Any]) -> Any:
    # Math: reference resolution is a recursive substitution over finite JSON
    # carriers. {"$from": n, "path": p} maps to output[n][p].
    if isinstance(value, Mapping):
        if "$from" in value:
            source = str(value["$from"])
            path = str(value.get("path", ""))
            if source not in node_outputs:
                raise KeyError(f"unknown graph reference: {source}")
            return resolve_references(_value_at_path(node_outputs[source], path), node_outputs)
        return {str(key): resolve_references(item, node_outputs) for key, item in value.items()}
    if isinstance(value, list):
        return [resolve_references(item, node_outputs) for item in value]
    if isinstance(value, tuple):
        return tuple(resolve_references(item, node_outputs) for item in value)
    return value


def topological_nodes(nodes: Sequence[GraphNode]) -> tuple[GraphNode, ...]:
    # Math: topological scheduling repeatedly selects zero-residual nodes from
    # the dependency graph. If none exist, a cycle or missing edge is present.
    remaining = {node.node_id: node for node in nodes}
    emitted: list[GraphNode] = []
    resolved: set[str] = set()
    while remaining:
        ready = sorted(
            [node for node in remaining.values() if set(node.depends_on).issubset(resolved)],
            key=lambda node: node.node_id,
        )
        if not ready:
            unresolved = {node_id: list(node.depends_on) for node_id, node in remaining.items()}
            raise ValueError(f"operation graph has unresolved dependencies or a cycle: {unresolved}")
        for node in ready:
            emitted.append(node)
            resolved.add(node.node_id)
            remaining.pop(node.node_id)
    return tuple(emitted)


def execute_operation_graph(api: AgentMachineAPI, nodes: Sequence[GraphNode], *, stop_on_failure: bool = True) -> dict[str, Any]:
    # Math: graph execution maps topologically sorted nodes N_i to capability
    # results R_i, then folds receipt digests into graph_digest.
    if not nodes:
        raise ValueError("operation graph must contain at least one node")
    if len({node.node_id for node in nodes}) != len(nodes):
        raise ValueError("operation graph node ids must be unique")
    ordered = topological_nodes(nodes)
    outputs: dict[str, Any] = {}
    step_results: list[dict[str, Any]] = []
    halted = False
    for node in ordered:
        payload = resolve_references(node.payload, outputs)
        result = api.call(node.capability_id, payload if isinstance(payload, Mapping) else {"value": payload})
        outputs[node.node_id] = result
        step = {
            "node_id": node.node_id,
            "capability_id": node.capability_id,
            "depends_on": list(node.depends_on),
            "payload": jsonable(payload),
            "status": result.get("status", "unknown"),
            "response": result,
        }
        step_results.append(step)
        if stop_on_failure and result.get("status") == "failed":
            halted = True
            break
    receipt_digests = [
        str(step["response"].get("receipt", {}).get("receipt_digest", ""))
        for step in step_results
        if isinstance(step.get("response"), Mapping)
    ]
    proven_count = sum(
        1
        for step in step_results
        if bool(step["response"].get("receipt", {}).get("proof", {}).get("proven"))
    )
    aggregate = {
        "node_count": len(nodes),
        "executed_count": len(step_results),
        "proven_count": proven_count,
        "halted": halted,
        "all_executed": len(step_results) == len(nodes),
        "all_proven": bool(step_results) and len(step_results) == len(nodes) and proven_count == len(step_results),
        "receipt_digests": receipt_digests,
        "graph_digest": digest_payload({"nodes": [node.__dict__ for node in ordered], "receipt_digests": receipt_digests}),
    }
    return {
        "schema": SCHEMA,
        "kind": "operation_graph_result",
        "status": "modeled" if aggregate["all_proven"] else "failed",
        "aggregate_proof": aggregate,
        "steps": step_results,
    }


def graph_nodes_from_payload(payload: Mapping[str, Any]) -> tuple[GraphNode, ...]:
    # Math: incoming JSON nodes are normalized to GraphNode coordinates.
    raw_nodes = payload.get("nodes", ())
    if not isinstance(raw_nodes, Sequence) or isinstance(raw_nodes, (str, bytes, bytearray)):
        raise ValueError("nodes must be a list")
    nodes: list[GraphNode] = []
    for index, raw in enumerate(raw_nodes):
        if not isinstance(raw, Mapping):
            raise ValueError(f"node {index} must be an object")
        node_id = str(raw.get("id", raw.get("node_id", f"node_{index}")))
        capability_id = str(raw.get("capability_id", ""))
        if not capability_id:
            raise ValueError(f"node {node_id} missing capability_id")
        depends_raw = raw.get("depends_on", ())
        if isinstance(depends_raw, str):
            depends = (depends_raw,)
        elif isinstance(depends_raw, Sequence):
            depends = tuple(str(item) for item in depends_raw)
        else:
            raise ValueError(f"node {node_id} depends_on must be a list or string")
        payload_value = raw.get("payload", {})
        if not isinstance(payload_value, Mapping):
            raise ValueError(f"node {node_id} payload must be an object")
        nodes.append(GraphNode(node_id=node_id, capability_id=capability_id, payload=dict(payload_value), depends_on=depends))
    return tuple(nodes)
