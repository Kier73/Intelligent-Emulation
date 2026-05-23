from __future__ import annotations

"""Deterministic distributed compute frame for AgentMachineAPI agents.

The frame treats agent nodes as proof-bearing compute coordinates. A request is
normalized into work items, each item is assigned by a deterministic score, and
child capability receipts are folded into one aggregate frame proof.
"""

import json
import concurrent.futures
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from self_offload import canonical_json, digest_payload, i64_wrap, jsonable


SCHEMA = "intelligent_emulation.distributed_agent_fabric.v1"
DEFAULT_MAX_SHARD_ITEMS = 1024
SENSITIVE_KEY_PARTS = ("authorization", "api_key", "bearer", "token", "secret", "payment_signature")


@dataclass(frozen=True)
class AgentNode:
    """One logical or physical agent compute node."""

    node_id: str
    endpoint: str = "local"
    capabilities: tuple[str, ...] = ()
    capacity_units: int = 1
    latency_ms: float = 1.0
    trust_weight: float = 1.0
    metadata: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class WorkItem:
    """One capability call in the distributed frame."""

    work_id: str
    capability_id: str
    payload: Mapping[str, Any] = field(default_factory=dict)
    depends_on: tuple[str, ...] = ()
    merge_key: str = ""


def utc_now() -> str:
    # Math: timestamps are non-proof labels; digest equality is carried by
    # canonical payload coordinates and receipt digests.
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _event_path(state_root: str | Path) -> Path:
    # Math: a state root plus a fixed suffix selects one append-only event
    # sequence for all distributed frame proofs in that local coordinate.
    return Path(state_root).resolve() / "distributed_agent_fabric" / "frame_events.jsonl"


def _read_event_rows(path: Path) -> list[dict[str, Any]]:
    # Math: JSONL rows are folded into an ordered vector E_0..E_n; malformed
    # rows are skipped because they cannot participate in the digest chain.
    rows: list[dict[str, Any]] = []
    if not path.exists():
        return rows
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            raw = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(raw, Mapping):
            rows.append(dict(raw))
    return rows


def redact_sensitive(value: Any) -> Any:
    # Math: redaction is a recursive projection R(x) that preserves public
    # structure while mapping secret-bearing coordinates to presence markers.
    if isinstance(value, Mapping):
        result: dict[str, Any] = {}
        for key, item in value.items():
            key_text = str(key)
            if any(part in key_text.lower() for part in SENSITIVE_KEY_PARTS):
                result[key_text] = {"redacted": True, "present": bool(item)}
            else:
                result[key_text] = redact_sensitive(item)
        return result
    if isinstance(value, (list, tuple)):
        return [redact_sensitive(item) for item in value]
    return jsonable(value)


def _node_to_dict(node: AgentNode, *, redact_metadata: bool = True) -> dict[str, Any]:
    # Math: dataclass fields are projected into canonical JSON carriers so
    # equivalent node coordinates have identical score and plan digests.
    metadata = redact_sensitive(node.metadata) if redact_metadata else jsonable(node.metadata)
    return {
        "node_id": node.node_id,
        "endpoint": node.endpoint,
        "capabilities": list(node.capabilities),
        "capacity_units": int(node.capacity_units),
        "latency_ms": float(node.latency_ms),
        "trust_weight": float(node.trust_weight),
        "metadata": metadata,
    }


def _work_to_dict(work: WorkItem) -> dict[str, Any]:
    # Math: a work item is the tuple (id, capability, payload, deps, merge)
    # used by scoring, dispatch, and frame digest construction.
    return {
        "work_id": work.work_id,
        "capability_id": work.capability_id,
        "payload": jsonable(work.payload),
        "depends_on": list(work.depends_on),
        "merge_key": work.merge_key,
    }


def node_from_mapping(raw: Mapping[str, Any], *, index: int = 0) -> AgentNode:
    # Math: external node descriptors are normalized to one AgentNode vector
    # with bounded positive capacity and non-negative latency/trust weights.
    raw_caps = raw.get("capabilities", raw.get("capability_ids", ()))
    if isinstance(raw_caps, str):
        capabilities = tuple(item.strip() for item in raw_caps.split(",") if item.strip())
    elif isinstance(raw_caps, Sequence) and not isinstance(raw_caps, (bytes, bytearray)):
        capabilities = tuple(str(item) for item in raw_caps)
    else:
        capabilities = ()
    return AgentNode(
        node_id=str(raw.get("node_id", raw.get("id", f"node_{index}"))),
        endpoint=str(raw.get("endpoint", "local")),
        capabilities=capabilities,
        capacity_units=max(1, int(raw.get("capacity_units", raw.get("capacity", 1)))),
        latency_ms=max(0.0, float(raw.get("latency_ms", raw.get("latency", 1.0)))),
        trust_weight=max(0.0, float(raw.get("trust_weight", raw.get("trust", 1.0)))),
        metadata=dict(raw.get("metadata", {})) if isinstance(raw.get("metadata", {}), Mapping) else {},
    )


def local_node_from_discovery(discovery: Mapping[str, Any], *, node_id: str = "local") -> AgentNode:
    # Math: discovery capability ids form the basis vector for the local node;
    # the capacity proxy is max(1, floor(capability_count/8)).
    capabilities = tuple(
        str(item.get("capability_id", ""))
        for item in discovery.get("capabilities", ())
        if isinstance(item, Mapping) and item.get("capability_id")
    )
    capacity_units = max(1, len(capabilities) // 8)
    return AgentNode(
        node_id=node_id,
        endpoint="local",
        capabilities=capabilities,
        capacity_units=capacity_units,
        latency_ms=0.5,
        trust_weight=1.0,
        metadata={"source": "AgentMachineAPI.discover", "capability_count": len(capabilities)},
    )


def _registry_node_records(raw_registry: Any) -> tuple[Mapping[str, Any], ...]:
    # Math: a registry is projected to an ordered node descriptor vector; both
    # object form {"nodes": [...]} and bare list form carry the same sequence.
    if isinstance(raw_registry, Mapping):
        raw_nodes = raw_registry.get("nodes", raw_registry.get("agent_nodes", ()))
    else:
        raw_nodes = raw_registry
    if isinstance(raw_nodes, Mapping):
        raw_nodes = list(raw_nodes.values())
    if not isinstance(raw_nodes, Sequence) or isinstance(raw_nodes, (str, bytes, bytearray)):
        return ()
    return tuple(item for item in raw_nodes if isinstance(item, Mapping))


def load_node_registry(registry: str | Path | Mapping[str, Any] | Sequence[Any]) -> tuple[AgentNode, ...]:
    # Math: persisted registries are finite node vectors; loading is a pure
    # normalization from JSON/list coordinates into AgentNode coordinates.
    raw_registry: Any = registry
    if isinstance(registry, (str, Path)):
        raw_registry = json.loads(Path(registry).expanduser().read_text(encoding="utf-8"))
    return tuple(node_from_mapping(raw, index=index) for index, raw in enumerate(_registry_node_records(raw_registry)))


def _dedupe_nodes(nodes: Sequence[AgentNode]) -> tuple[AgentNode, ...]:
    # Math: node_id is the coordinate key; later descriptors replace earlier
    # descriptors while first appearance preserves a deterministic order basis.
    ordered_ids: list[str] = []
    by_id: dict[str, AgentNode] = {}
    for node in nodes:
        if node.node_id not in by_id:
            ordered_ids.append(node.node_id)
        by_id[node.node_id] = node
    return tuple(by_id[node_id] for node_id in ordered_ids)


def _hydrate_node(node: AgentNode, discovery: Mapping[str, Any] | None) -> AgentNode:
    # Math: empty local/remote capability bases are expanded from discovery so
    # score(node, work) can be computed in the same finite capability space.
    if not node.capabilities and node.endpoint in {"local", "local://agent-machine"} and discovery is not None:
        discovered = local_node_from_discovery(discovery, node_id=node.node_id)
        metadata = dict(node.metadata)
        metadata["local_discovery"] = "AgentMachineAPI.discover"
        metadata["local_capability_count"] = len(discovered.capabilities)
        node = AgentNode(
            node_id=node.node_id,
            endpoint=node.endpoint,
            capabilities=discovered.capabilities,
            capacity_units=node.capacity_units,
            latency_ms=node.latency_ms,
            trust_weight=node.trust_weight,
            metadata=metadata,
        )
    return _discover_remote_node(node)


def work_from_mapping(raw: Mapping[str, Any], *, index: int = 0) -> WorkItem:
    # Math: a JSON work object is normalized to a finite capability-call tuple
    # with dependencies as an ordered tuple for deterministic scheduling.
    depends_raw = raw.get("depends_on", ())
    if isinstance(depends_raw, str):
        depends_on = (depends_raw,)
    elif isinstance(depends_raw, Sequence) and not isinstance(depends_raw, (bytes, bytearray)):
        depends_on = tuple(str(item) for item in depends_raw)
    else:
        depends_on = ()
    payload = raw.get("payload", {})
    if not isinstance(payload, Mapping):
        payload = {"value": payload}
    return WorkItem(
        work_id=str(raw.get("work_id", raw.get("id", f"work_{index}"))),
        capability_id=str(raw.get("capability_id", raw.get("capability", ""))),
        payload=dict(payload),
        depends_on=depends_on,
        merge_key=str(raw.get("merge_key", raw.get("merge", ""))),
    )


def _exact_vector_add(left: Sequence[int], right: Sequence[int]) -> list[int]:
    # Math: exact vector addition computes C_i=(A_i+B_i) mod 2^64 and projects
    # each residue into the signed i64 JSON interval.
    if len(left) != len(right):
        raise ValueError("left and right vectors must have the same length")
    return [i64_wrap(int(a) + int(b)) for a, b in zip(left, right)]


def _vector_work_items(left: Sequence[int], right: Sequence[int], *, shard_size: int) -> tuple[WorkItem, ...]:
    # Math: the length-N vector is partitioned into half-open intervals
    # [s_i,e_i) of width <= shard_size; concatenation restores the original
    # order because starts are strictly increasing.
    if len(left) != len(right):
        raise ValueError("left and right vectors must have the same length")
    active = max(1, int(shard_size))
    items: list[WorkItem] = []
    for shard_index, start in enumerate(range(0, len(left), active)):
        end = min(len(left), start + active)
        items.append(
            WorkItem(
                work_id=f"vector_shard_{shard_index:04d}",
                capability_id="emulation.vector_add_i64",
                payload={
                    "left": [int(value) for value in left[start:end]],
                    "right": [int(value) for value in right[start:end]],
                    "range": {"start": start, "end": end},
                },
                merge_key="vector_output",
            )
        )
    return tuple(items)


def _operation_to_work(payload: Mapping[str, Any], *, max_shard_items: int) -> tuple[tuple[WorkItem, ...], dict[str, Any]]:
    # Math: high-level operations are lowered to capability calls; vector add
    # admits a shard decomposition, while all other operations remain singletons.
    task = payload.get("task", {})
    task_map = dict(task) if isinstance(task, Mapping) else {}
    inputs = payload.get("inputs", task_map.get("inputs", payload))
    inputs_map = dict(inputs) if isinstance(inputs, Mapping) else {}
    operation = str(payload.get("operation", task_map.get("operation", ""))).lower().replace("-", "_").replace(".", "_")
    if operation in {"", "vector_add", "gpu_vector_add", "vector_add_i64"} and (
        "left" in inputs_map or "vector_a" in inputs_map
    ):
        left = [int(value) for value in inputs_map.get("left", inputs_map.get("vector_a", ()))]
        right = [int(value) for value in inputs_map.get("right", inputs_map.get("vector_b", ()))]
        works = _vector_work_items(left, right, shard_size=max_shard_items)
        reduce = {
            "kind": "concat_vector_outputs",
            "expected_output": _exact_vector_add(left, right),
            "expected_length": len(left),
        }
        return works, reduce
    capability_id = str(payload.get("capability_id", payload.get("capability", operation)))
    if not capability_id:
        raise ValueError("distributed frame payload must provide tasks, vector inputs, or capability_id")
    raw_payload = payload.get("payload", inputs_map if inputs_map else {})
    work_payload = dict(raw_payload) if isinstance(raw_payload, Mapping) else {"value": raw_payload}
    return (
        WorkItem(work_id="work_0000", capability_id=capability_id, payload=work_payload, merge_key="direct_result"),
    ), {"kind": "single_result"}


def _nodes_from_payload(payload: Mapping[str, Any], discovery: Mapping[str, Any] | None) -> tuple[AgentNode, ...]:
    # Math: node sources concatenate as registry nodes followed by inline nodes;
    # dedupe then treats inline descriptors as higher-precedence coordinates.
    nodes: list[AgentNode] = []
    raw_registry = payload.get("node_registry", payload.get("registry", ()))
    if raw_registry:
        nodes.extend(load_node_registry(raw_registry))
    registry_path = str(payload.get("node_registry_path", payload.get("registry_path", ""))).strip()
    if registry_path:
        nodes.extend(load_node_registry(registry_path))
    raw_nodes = payload.get("nodes", ())
    if isinstance(raw_nodes, Sequence) and not isinstance(raw_nodes, (str, bytes, bytearray)) and raw_nodes:
        for index, raw in enumerate(raw_nodes):
            if not isinstance(raw, Mapping):
                continue
            nodes.append(node_from_mapping(raw, index=index))
    if nodes:
        return _dedupe_nodes([_hydrate_node(node, discovery) for node in nodes])
    if discovery is None:
        raise ValueError("discovery is required when nodes are omitted")
    return (local_node_from_discovery(discovery),)


def _works_from_payload(payload: Mapping[str, Any], *, max_shard_items: int) -> tuple[tuple[WorkItem, ...], dict[str, Any]]:
    # Math: explicit work vectors are already in capability space; otherwise a
    # task/operation coordinate is lowered into one or more work items.
    raw_tasks = payload.get("tasks", payload.get("work_items", ()))
    if isinstance(raw_tasks, Sequence) and not isinstance(raw_tasks, (str, bytes, bytearray)) and raw_tasks:
        works = tuple(work_from_mapping(raw, index=index) for index, raw in enumerate(raw_tasks) if isinstance(raw, Mapping))
        if not works:
            raise ValueError("tasks did not contain any work objects")
        return works, {"kind": "explicit_tasks"}
    return _operation_to_work(payload, max_shard_items=max_shard_items)


def score_node_for_work(node: AgentNode, work: WorkItem) -> dict[str, Any]:
    # Math: score = support * capacity * trust / (1 + latency + payload_cost).
    # Unsupported nodes get score -1 so argmax never selects them when a valid
    # capability carrier exists.
    supports = work.capability_id in node.capabilities or "*" in node.capabilities
    payload_bytes = len(canonical_json(work.payload).encode("utf-8"))
    latency_units = float(node.latency_ms) / 1000.0
    payload_units = payload_bytes / 65536.0
    numerator = float(node.capacity_units) * float(node.trust_weight)
    denominator = 1.0 + latency_units + payload_units
    score = (numerator / denominator) if supports else -1.0
    return {
        "node_id": node.node_id,
        "work_id": work.work_id,
        "supports_capability": supports,
        "capacity_units": node.capacity_units,
        "trust_weight": node.trust_weight,
        "latency_ms": node.latency_ms,
        "payload_bytes": payload_bytes,
        "score": score,
    }


def assign_work_items(nodes: Sequence[AgentNode], works: Sequence[WorkItem]) -> tuple[dict[str, Any], ...]:
    # Math: assignment is an argmax over deterministic node scores for each
    # work item, with node_id as a stable tie breaker.
    if not nodes:
        raise ValueError("distributed frame requires at least one node")
    assignments: list[dict[str, Any]] = []
    for work in works:
        scored = [score_node_for_work(node, work) for node in nodes]
        supported = [item for item in scored if item["supports_capability"]]
        if not supported:
            raise ValueError(f"no node supports capability {work.capability_id!r}")
        chosen = sorted(supported, key=lambda item: (-float(item["score"]), str(item["node_id"])))[0]
        assignments.append(
            {
                "work_id": work.work_id,
                "node_id": chosen["node_id"],
                "capability_id": work.capability_id,
                "score": chosen,
                "all_scores": scored,
            }
        )
    return tuple(assignments)


def _topological_work_order(works: Sequence[WorkItem]) -> tuple[WorkItem, ...]:
    # Math: repeatedly emit zero-residual dependency nodes; failure to emit
    # means the finite dependency graph contains a cycle or missing edge.
    remaining = {work.work_id: work for work in works}
    emitted: list[WorkItem] = []
    resolved: set[str] = set()
    while remaining:
        ready = sorted(
            [work for work in remaining.values() if set(work.depends_on).issubset(resolved)],
            key=lambda item: item.work_id,
        )
        if not ready:
            unresolved = {work_id: list(work.depends_on) for work_id, work in remaining.items()}
            raise ValueError(f"distributed frame has unresolved dependencies or a cycle: {unresolved}")
        for work in ready:
            emitted.append(work)
            resolved.add(work.work_id)
            remaining.pop(work.work_id)
    return tuple(emitted)


def _topological_work_waves(works: Sequence[WorkItem]) -> tuple[tuple[WorkItem, ...], ...]:
    # Math: each wave W_k contains zero-residual nodes after resolving all
    # earlier waves; items in one wave have no dependency path between them.
    remaining = {work.work_id: work for work in works}
    resolved: set[str] = set()
    waves: list[tuple[WorkItem, ...]] = []
    while remaining:
        ready = tuple(
            sorted(
                [work for work in remaining.values() if set(work.depends_on).issubset(resolved)],
                key=lambda item: item.work_id,
            )
        )
        if not ready:
            unresolved = {work_id: list(work.depends_on) for work_id, work in remaining.items()}
            raise ValueError(f"distributed frame has unresolved dependencies or a cycle: {unresolved}")
        waves.append(ready)
        for work in ready:
            resolved.add(work.work_id)
            remaining.pop(work.work_id)
    return tuple(waves)


def _value_at_path(value: Any, path: str) -> Any:
    # Math: path lookup walks a finite object/list coordinate sequence to select
    # a scalar or subtree from prior work output.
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


def resolve_work_references(value: Any, outputs: Mapping[str, Any]) -> Any:
    # Math: {"$from": work_id, "path": p} is a substitution operator from the
    # already-computed output map into the current payload tree.
    if isinstance(value, Mapping):
        if "$from" in value:
            source = str(value["$from"])
            path = str(value.get("path", ""))
            if source not in outputs:
                raise KeyError(f"unknown distributed work reference: {source}")
            return resolve_work_references(_value_at_path(outputs[source], path), outputs)
        return {str(key): resolve_work_references(item, outputs) for key, item in value.items()}
    if isinstance(value, list):
        return [resolve_work_references(item, outputs) for item in value]
    if isinstance(value, tuple):
        return tuple(resolve_work_references(item, outputs) for item in value)
    return value


def build_distributed_agent_plan(
    payload: Mapping[str, Any],
    *,
    discovery: Mapping[str, Any] | None = None,
    include_private_metadata: bool = False,
) -> dict[str, Any]:
    # Math: planning maps (nodes, task, constraints) to an assignment matrix A
    # where A[work_id]=argmax_node score(node, work).
    constraints = dict(payload.get("constraints", {})) if isinstance(payload.get("constraints", {}), Mapping) else {}
    max_shard_items = max(1, int(payload.get("max_shard_items", constraints.get("max_shard_items", DEFAULT_MAX_SHARD_ITEMS))))
    max_workers = max(1, int(payload.get("max_workers", constraints.get("max_workers", 1))))
    nodes = _nodes_from_payload(payload, discovery)
    works, reduce = _works_from_payload(payload, max_shard_items=max_shard_items)
    ordered_works = _topological_work_order(works)
    assignments = assign_work_items(nodes, ordered_works)
    objective = str(payload.get("objective", "distributed agent compute frame"))
    public_nodes = [_node_to_dict(node, redact_metadata=True) for node in nodes]
    private_nodes = [_node_to_dict(node, redact_metadata=False) for node in nodes]
    basis = {
        "schema": SCHEMA,
        "kind": "distributed_agent_plan",
        "objective": objective,
        "constraints": {**jsonable(constraints), "max_shard_items": max_shard_items, "max_workers": max_workers},
        "nodes": private_nodes if include_private_metadata else public_nodes,
        "work_items": [_work_to_dict(work) for work in ordered_works],
        "assignments": list(assignments),
        "reduce": jsonable(reduce),
    }
    public_basis = {**basis, "nodes": public_nodes}
    plan = dict(basis)
    plan["plan_digest"] = digest_payload(public_basis, size=24)
    return plan


def _node_by_id(nodes: Sequence[AgentNode]) -> dict[str, AgentNode]:
    # Math: node ids are unique coordinates; converting to a map makes dispatch
    # an O(1) lookup per assigned work item.
    result: dict[str, AgentNode] = {}
    for node in nodes:
        if node.node_id in result:
            raise ValueError(f"duplicate node_id {node.node_id!r}")
        result[node.node_id] = node
    return result


def _extract_vector_output(response: Mapping[str, Any]) -> list[int]:
    # Math: vector child calls expose C either directly as a list or nested
    # under result/output; all carriers are projected to signed integers.
    raw = response.get("result")
    if isinstance(raw, Mapping):
        raw = raw.get("output", raw.get("result", raw.get("values", ())))
    if not isinstance(raw, Sequence) or isinstance(raw, (str, bytes, bytearray)):
        raise ValueError("child response does not contain a vector result")
    return [int(value) for value in raw]


def _execute_assigned_work(
    api: Any,
    *,
    work: WorkItem,
    assignment: Mapping[str, Any],
    node: AgentNode,
    outputs: Mapping[str, Any],
) -> dict[str, Any]:
    # Math: one dispatch maps (work, node, prior outputs) to one child response
    # and preserves the exact payload coordinate used for that call.
    active_payload = resolve_work_references(work.payload, outputs)
    try:
        if node.endpoint in {"local", "local://agent-machine"}:
            response = api.call(work.capability_id, active_payload if isinstance(active_payload, Mapping) else {"value": active_payload})
        elif node.endpoint.startswith(("http://", "https://")):
            response = _call_remote_node(node, work, active_payload)
        else:
            response = {
                "status": "failed",
                "result": {"error": "unsupported endpoint scheme", "endpoint": node.endpoint},
                "receipt": {"proof": {"proven": False}, "receipt_digest": ""},
            }
    except Exception as exc:
        response = {
            "status": "failed",
            "result": {"error": f"{type(exc).__name__}: {exc}", "endpoint": node.endpoint},
            "receipt": {"proof": {"proven": False}, "receipt_digest": ""},
        }
    return {
        "work_id": work.work_id,
        "capability_id": work.capability_id,
        "node_id": node.node_id,
        "endpoint": node.endpoint,
        "merge_key": work.merge_key,
        "payload": jsonable(active_payload),
        "response": response,
    }


def _remote_capability_url(endpoint: str, capability_id: str) -> str:
    # Math: an HTTP node endpoint plus a capability id forms one remote call
    # coordinate on the standard /v1/call/{capability_id} service surface.
    base = str(endpoint).rstrip("/")
    return f"{base}/v1/call/{quote(str(capability_id), safe='')}"


def _remote_headers(node: AgentNode) -> dict[str, str]:
    # Math: headers are a finite metadata projection; explicit authorization
    # dominates API-key shorthand so the caller controls the exact credential.
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    authorization = str(node.metadata.get("authorization", "")).strip()
    api_key = str(node.metadata.get("api_key", "")).strip()
    if authorization:
        headers["Authorization"] = authorization
    elif api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    return headers


def _call_remote_node(node: AgentNode, work: WorkItem, payload: Any) -> dict[str, Any]:
    # Math: remote dispatch preserves the same capability-call tuple as local
    # dispatch; the returned JSON receipt is folded by the parent frame.
    body = canonical_json(payload).encode("utf-8")
    timeout_s = max(1.0, float(node.metadata.get("timeout_s", 30.0)))
    request = Request(
        _remote_capability_url(node.endpoint, work.capability_id),
        data=body,
        headers=_remote_headers(node),
        method="POST",
    )
    try:
        with urlopen(request, timeout=timeout_s) as response:  # nosec B310 - endpoint is caller-provided agent fabric config.
            raw = response.read().decode("utf-8")
        parsed = json.loads(raw) if raw else {}
        if isinstance(parsed, Mapping):
            return dict(parsed)
        return {"status": "failed", "result": {"error": "remote response was not a JSON object"}, "receipt": {"proof": {"proven": False}, "receipt_digest": ""}}
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
        return {
            "status": "failed",
            "result": {"error": f"{type(exc).__name__}: {exc}", "endpoint": node.endpoint},
            "receipt": {"proof": {"proven": False}, "receipt_digest": ""},
        }


def _remote_discover_url(endpoint: str) -> str:
    # Math: endpoint discovery projects a remote base URL into the standard
    # capability-basis route used by AgentMachine-compatible services.
    return f"{str(endpoint).rstrip('/')}/v1/discover"


def _discover_remote_node(node: AgentNode) -> AgentNode:
    # Math: remote discovery replaces an empty capability basis with the finite
    # capability ids advertised by the remote node, preserving node identity.
    if node.capabilities or not node.endpoint.startswith(("http://", "https://")):
        return node
    timeout_s = max(1.0, float(node.metadata.get("timeout_s", 30.0)))
    request = Request(_remote_discover_url(node.endpoint), headers=_remote_headers(node), method="GET")
    try:
        with urlopen(request, timeout=timeout_s) as response:  # nosec B310 - endpoint is caller-provided agent fabric config.
            parsed = json.loads(response.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError):
        return node
    capabilities = tuple(
        str(item.get("capability_id", ""))
        for item in parsed.get("capabilities", ())
        if isinstance(item, Mapping) and item.get("capability_id")
    ) if isinstance(parsed, Mapping) else ()
    if not capabilities:
        return node
    metadata = dict(node.metadata)
    metadata["remote_discovery"] = _remote_discover_url(node.endpoint)
    metadata["remote_capability_count"] = len(capabilities)
    return AgentNode(
        node_id=node.node_id,
        endpoint=node.endpoint,
        capabilities=capabilities,
        capacity_units=node.capacity_units,
        latency_ms=node.latency_ms,
        trust_weight=node.trust_weight,
        metadata=metadata,
    )


def _merge_outputs(reduce: Mapping[str, Any], steps: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    # Math: reduction folds ordered child outputs into the parent frame result;
    # vector concatenation is valid when concatenated shards equal C_expected.
    kind = str(reduce.get("kind", "single_result"))
    if kind == "concat_vector_outputs":
        output: list[int] = []
        for step in steps:
            if str(step.get("merge_key", "")) == "vector_output":
                output.extend(_extract_vector_output(step["response"]))
        expected = [int(value) for value in reduce.get("expected_output", ())]
        return {
            "kind": kind,
            "output": output,
            "expected_output": expected,
            "exact_match": output == expected,
        }
    if steps:
        return {"kind": kind, "output": steps[-1].get("response", {}).get("result"), "exact_match": True}
    return {"kind": kind, "output": None, "exact_match": False}


def append_frame_event(state_root: str | Path, *, plan: Mapping[str, Any], aggregate: Mapping[str, Any]) -> dict[str, Any]:
    # Math: each frame event commits to the previous event digest, plan digest,
    # and aggregate digest, creating a replayable receipt chain.
    path = _event_path(state_root)
    rows = _read_event_rows(path)
    previous_digest = str(rows[-1].get("event_digest", "")) if rows else ""
    event_basis = {
        "schema": SCHEMA,
        "kind": "distributed_frame_event",
        "created_at": utc_now(),
        "sequence": len(rows),
        "plan_digest": str(plan.get("plan_digest", "")),
        "aggregate_digest": digest_payload(aggregate, size=24),
        "previous_event_digest": previous_digest,
    }
    event = dict(event_basis)
    event["event_digest"] = digest_payload(event_basis, size=24)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(canonical_json(event) + "\n")
    event["event_path"] = str(path)
    return event


def read_frame_events(state_root: str | Path, *, limit: int = 10) -> dict[str, Any]:
    # Math: verification recomputes each event digest and previous pointer so
    # the JSONL suffix can be trusted as one finite proof chain.
    path = _event_path(state_root)
    rows = _read_event_rows(path)
    chain_valid = True
    previous = ""
    for row in rows:
        if str(row.get("previous_event_digest", "")) != previous:
            chain_valid = False
            break
        basis = {str(key): value for key, value in row.items() if str(key) not in {"event_digest", "event_path"}}
        if str(row.get("event_digest", "")) != digest_payload(basis, size=24):
            chain_valid = False
            break
        previous = str(row.get("event_digest", ""))
    active_limit = max(0, int(limit))
    return {
        "schema": SCHEMA,
        "kind": "distributed_frame_events",
        "event_path": str(path),
        "event_count": len(rows),
        "chain_valid": chain_valid,
        "events": rows[-active_limit:] if active_limit else [],
        "trace_digest": digest_payload({"rows": rows, "chain_valid": chain_valid}, size=24),
    }


def execute_distributed_agent_plan(api: Any, plan: Mapping[str, Any]) -> dict[str, Any]:
    # Math: execution evaluates work items in topological order, invokes the
    # assigned node, and folds child receipt digests into one frame digest.
    nodes = tuple(node_from_mapping(raw, index=index) for index, raw in enumerate(plan.get("nodes", ())) if isinstance(raw, Mapping))
    works = tuple(work_from_mapping(raw, index=index) for index, raw in enumerate(plan.get("work_items", ())) if isinstance(raw, Mapping))
    assignments = {str(raw.get("work_id", "")): dict(raw) for raw in plan.get("assignments", ()) if isinstance(raw, Mapping)}
    node_map = _node_by_id(nodes)
    waves = _topological_work_waves(works)
    constraints = dict(plan.get("constraints", {})) if isinstance(plan.get("constraints", {}), Mapping) else {}
    max_workers = max(1, int(constraints.get("max_workers", 1)))
    outputs: dict[str, Any] = {}
    steps: list[dict[str, Any]] = []
    for wave in waves:
        wave_steps: dict[str, dict[str, Any]] = {}
        if max_workers > 1 and len(wave) > 1:
            with concurrent.futures.ThreadPoolExecutor(max_workers=min(max_workers, len(wave))) as executor:
                future_to_work: dict[concurrent.futures.Future[dict[str, Any]], WorkItem] = {}
                for work in wave:
                    assignment = assignments.get(work.work_id)
                    if not assignment:
                        raise ValueError(f"missing assignment for work {work.work_id!r}")
                    node = node_map[str(assignment["node_id"])]
                    future = executor.submit(_execute_assigned_work, api, work=work, assignment=assignment, node=node, outputs=dict(outputs))
                    future_to_work[future] = work
                for future in concurrent.futures.as_completed(future_to_work):
                    work = future_to_work[future]
                    try:
                        wave_steps[work.work_id] = future.result()
                    except Exception as exc:
                        wave_steps[work.work_id] = {
                            "work_id": work.work_id,
                            "capability_id": work.capability_id,
                            "node_id": str(assignments.get(work.work_id, {}).get("node_id", "")),
                            "endpoint": "",
                            "merge_key": work.merge_key,
                            "payload": jsonable(work.payload),
                            "response": {
                                "status": "failed",
                                "result": {"error": f"{type(exc).__name__}: {exc}"},
                                "receipt": {"proof": {"proven": False}, "receipt_digest": ""},
                            },
                        }
        else:
            for work in wave:
                assignment = assignments.get(work.work_id)
                if not assignment:
                    raise ValueError(f"missing assignment for work {work.work_id!r}")
                node = node_map[str(assignment["node_id"])]
                wave_steps[work.work_id] = _execute_assigned_work(api, work=work, assignment=assignment, node=node, outputs=outputs)
        for work in wave:
            step = wave_steps[work.work_id]
            outputs[work.work_id] = step["response"]
            steps.append(step)
    receipt_digests = [
        str(step["response"].get("receipt", {}).get("receipt_digest", ""))
        for step in steps
        if isinstance(step.get("response"), Mapping)
    ]
    proven_count = sum(
        1
        for step in steps
        if bool(step["response"].get("receipt", {}).get("proof", {}).get("proven"))
    )
    merge = _merge_outputs(dict(plan.get("reduce", {})), steps)
    aggregate = {
        "node_count": len(nodes),
        "work_count": len(works),
        "wave_count": len(waves),
        "max_workers": max_workers,
        "executed_count": len(steps),
        "proven_count": proven_count,
        "all_executed": len(steps) == len(works),
        "all_proven": bool(steps) and len(steps) == len(works) and proven_count == len(steps) and bool(merge.get("exact_match")),
        "receipt_digests": receipt_digests,
        "merge_digest": digest_payload(merge, size=24),
    }
    aggregate["frame_digest"] = digest_payload(
        {"plan_digest": plan.get("plan_digest", ""), "receipt_digests": receipt_digests, "merge": merge},
        size=24,
    )
    return {
        "schema": SCHEMA,
        "kind": "distributed_agent_frame_result",
        "status": "modeled" if aggregate["all_proven"] else "failed",
        "plan": redact_sensitive(plan),
        "steps": steps,
        "merge": merge,
        "output": merge.get("output"),
        "aggregate_proof": aggregate,
    }


def run_distributed_agent_frame(
    api: Any,
    payload: Mapping[str, Any],
    *,
    state_root: str | Path | None = None,
) -> dict[str, Any]:
    # Math: the complete frame is compose(plan, execute, persist); discovery
    # supplies the local capability basis before node/work assignment.
    active_payload = dict(payload or {})
    discovery = api.discover()
    plan = build_distributed_agent_plan(active_payload, discovery=discovery, include_private_metadata=True)
    result = execute_distributed_agent_plan(api, plan)
    active_state_root = state_root or active_payload.get("state_root")
    if active_state_root:
        event = append_frame_event(active_state_root, plan=plan, aggregate=result["aggregate_proof"])
        result["event"] = event
    return result
