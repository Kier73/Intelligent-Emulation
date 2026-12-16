from __future__ import annotations

"""Universal task translation layer for host, agent, web, browser, and kernel envelopes."""

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping


SCHEMA = "intelligent_emulation.translation_layer.v1"


def utc_now() -> str:
    # Math: timestamps label translation packets without affecting capability
    # output equality.
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def jsonable(value: Any) -> Any:
    # Math: translation input is projected into JSON so every envelope can be
    # routed and hashed independent of its origin.
    if isinstance(value, Mapping):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(item) for item in value]
    if isinstance(value, bytes):
        return value.hex()
    if isinstance(value, Path):
        return str(value)
    return value


def canonical_json(value: Any) -> str:
    # Math: canonical JSON is the routing normal form for heterogeneous task
    # envelopes.
    return json.dumps(jsonable(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=repr)


def digest_payload(value: Any, *, size: int = 16) -> str:
    # Math: digest(x)=BLAKE2b(J(x)) gives each translated envelope a stable
    # coordinate.
    return hashlib.blake2b(canonical_json(value).encode("utf-8"), digest_size=size).hexdigest()


def _mapping(value: Any) -> dict[str, Any]:
    # Math: envelope substructures are valid only if they are finite maps.
    return dict(value) if isinstance(value, Mapping) else {}


def _origin(payload: Mapping[str, Any]) -> str:
    # Math: origin classification is a finite partition over known envelope
    # shapes, with explicit origin taking priority.
    explicit = str(payload.get("origin") or payload.get("source_kind") or "").lower()
    if explicit:
        return explicit
    source_label = str(payload.get("source", "")).lower()
    if source_label in {"agent", "host", "web", "browser", "kernel", "wasm", "wat", "code", "source_code"}:
        return source_label
    if payload.get("wat") or payload.get("wasm_text"):
        return "wasm"
    if isinstance(payload.get("http"), Mapping) or payload.get("method") or payload.get("path"):
        return "web"
    if isinstance(payload.get("browser_event"), Mapping):
        return "browser"
    if payload.get("syscall") or isinstance(payload.get("kernel"), Mapping):
        return "kernel"
    if payload.get("capability_id") or isinstance(payload.get("task"), Mapping):
        return "agent"
    if payload.get("source_code") or payload.get("code") or payload.get("language"):
        return "host"
    return "agent"


def _payload_from_http(payload: Mapping[str, Any]) -> dict[str, Any]:
    # Math: HTTP envelopes normalize method/path/body into the same task object
    # an agent would send directly.
    http = _mapping(payload.get("http"))
    method = str(http.get("method", payload.get("method", "POST"))).upper()
    path = str(http.get("path", payload.get("path", "")))
    body = _mapping(http.get("body", payload.get("body", {})))
    return {"method": method, "path": path, "body": body}


def _syscall_route(name: str) -> tuple[str, dict[str, Any]]:
    # Math: kernel syscall labels collapse onto modeled OS capabilities.
    key = str(name).lower().replace("-", "_")
    if key in {"getpid", "sys_getpid", "pid"}:
        return "os.syscall_getpid", {}
    if key in {"boot", "reboot", "kernel_boot"}:
        return "os.boot_proof", {}
    if key in {"demo", "os_demo"}:
        return "os.demo_report", {}
    raise ValueError(f"unsupported translated kernel syscall: {name}")


def _task_route(task: Mapping[str, Any], constraints: Mapping[str, Any]) -> tuple[str, dict[str, Any]]:
    # Math: generic tasks route to recursive self-offload so the node can pick
    # direct, sharded, graph, or GPU-process execution internally.
    return "self.offload_execute", {"task": dict(task), "constraints": dict(constraints)}


def translate_task_envelope(payload: Mapping[str, Any]) -> dict[str, Any]:
    # Math: translation maps any supported host/web/agent/browser/kernel/WAT
    # envelope into a normalized route and payload over AgentMachineAPI.
    origin = _origin(payload)
    constraints = _mapping(payload.get("constraints"))
    route = ""
    route_payload: dict[str, Any] = {}
    normalized: dict[str, Any] = {"origin": origin, "input_digest": digest_payload(payload)}

    if origin == "wasm" or payload.get("wat") or payload.get("wasm_text"):
        wat = str(payload.get("wat", payload.get("wasm_text", "")))
        args = payload.get("args", payload.get("arguments", []))
        export_name = str(payload.get("export", payload.get("function", "")))
        route = "wasm.invoke" if args or export_name else "wasm.compile"
        route_payload = {"wat": wat, "args": list(args) if isinstance(args, list) else [], "export": export_name}
        normalized.update({"kind": "wasm_text", "export": export_name})
    elif payload.get("capability_id"):
        route = str(payload["capability_id"])
        route_payload = _mapping(payload.get("payload", payload.get("inputs", {})))
        normalized.update({"kind": "direct_capability"})
    elif origin == "web":
        http = _payload_from_http(payload)
        path = http["path"]
        body = http["body"]
        if path.startswith("/v1/call/"):
            route = path.rsplit("/", 1)[-1]
            route_payload = body
        elif path.endswith("/wasm/invoke") or path.endswith("/wasm/compile"):
            route = "wasm.invoke" if path.endswith("/wasm/invoke") else "wasm.compile"
            route_payload = body
        else:
            route, route_payload = _task_route(_mapping(body.get("task", body)), constraints)
        normalized.update({"kind": "http_request", "http": http})
    elif origin == "browser":
        event = _mapping(payload.get("browser_event"))
        body = _mapping(event.get("body", event.get("payload", {})))
        if event.get("wat") or body.get("wat"):
            route = "wasm.invoke"
            route_payload = {
                "wat": str(event.get("wat", body.get("wat", ""))),
                "args": list(event.get("args", body.get("args", []))),
                "export": str(event.get("export", body.get("export", ""))),
            }
        else:
            route, route_payload = _task_route(_mapping(body.get("task", body)), constraints)
        normalized.update({"kind": "browser_event", "event_type": event.get("type", "")})
    elif origin == "kernel":
        kernel = _mapping(payload.get("kernel"))
        route, route_payload = _syscall_route(str(payload.get("syscall", kernel.get("syscall", "getpid"))))
        normalized.update({"kind": "kernel_event", "syscall": payload.get("syscall", kernel.get("syscall", ""))})
    elif payload.get("source_code") or payload.get("code") or payload.get("language"):
        source = str(payload.get("source_code", payload.get("code", "")))
        language = str(payload.get("language", "python")).lower()
        if language in {"wat", "wasm", "webassembly"}:
            route = "wasm.invoke" if payload.get("args") else "wasm.compile"
            route_payload = {"wat": source, "args": list(payload.get("args", [])), "export": str(payload.get("export", ""))}
        else:
            route = "emulation.compile_source"
            route_payload = {"source": source}
        normalized.update({"kind": "source_code", "language": language})
    elif isinstance(payload.get("task"), Mapping) and payload.get("task"):
        route, route_payload = _task_route(_mapping(payload.get("task")), constraints)
        normalized.update({"kind": "agent_task", "task": route_payload["task"]})
    else:
        route, route_payload = _task_route(_mapping(payload), constraints)
        normalized.update({"kind": "generic_task"})

    plan = {
        "schema": SCHEMA,
        "kind": "translation_plan",
        "status": "modeled",
        "created_at": utc_now(),
        "origin": origin,
        "normalized": normalized,
        "route": route,
        "route_payload": route_payload,
        "constraints": dict(constraints),
    }
    # The translation plan is an intention identity, not an execution event.
    # Keep wall-clock creation time as provenance, but exclude it from the
    # deterministic identity so identical intentions can be deduplicated,
    # compared, and resumed across workers.
    identity_basis = {key: value for key, value in plan.items() if key != "created_at"}
    plan["plan_digest"] = digest_payload(identity_basis, size=24)
    return plan


def execute_translated_task(api: Any, payload: Mapping[str, Any]) -> dict[str, Any]:
    # Math: execution applies the translation route by recursively invoking the
    # node's own capability dispatcher.
    plan = translate_task_envelope(payload)
    route = str(plan["route"])
    route_payload = _mapping(plan.get("route_payload"))
    response = api.call(route, route_payload)
    result = {
        "schema": SCHEMA,
        "kind": "translation_execution",
        "status": response.get("status", "failed"),
        "plan": plan,
        "response": response,
        "route": route,
        "route_payload_digest": digest_payload(route_payload),
        "response_digest": digest_payload(response),
    }
    result["execution_digest"] = digest_payload(result, size=24)
    return result
