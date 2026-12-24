"""Portable, data-only Emulation Genome and safe primitive interpreter.

A Genome contains JSON data, not executable Python. Its operation plans are
interpreted by a small allow-listed primitive set and compiled into the
kernel's trusted Operation adapters. No eval, dynamic import or source
execution is involved.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass
from functools import cached_property
from typing import Any, Mapping, Sequence

from .kernel import EmulationFault, Invariant, Operation, SystemDefinition, digest


SCHEMA = "intelligent_emulation.genome.v1"
PRIMITIVES = {
    "set_input", "set_literal", "add", "xor", "increment",
    "write_indexed", "read_indexed", "read_memory_mapped", "write_memory_mapped",
    "branch_if_zero", "set_true", "copy", "bit_and", "bit_or", "bit_xor", "bit_not",
}
INVARIANTS = {
    "mapping_keys_exact", "all_int_range", "list_length", "int_range",
    "bool", "equals", "cursor_within_length",
}


def _freeze(value: Any) -> Any:
    if isinstance(value, Mapping):
        from types import MappingProxyType
        return MappingProxyType({key: _freeze(item) for key, item in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(item) for item in value)
    return copy.deepcopy(value)


def _thaw(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {key: _thaw(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_thaw(item) for item in value]
    return copy.deepcopy(value)


@dataclass(frozen=True)
class EmulationGenome:
    system_id: str
    version: str
    initial_state: Mapping[str, Any]
    operations: Sequence[Mapping[str, Any]]
    invariants: Sequence[Mapping[str, Any]]
    schema: str = SCHEMA

    def __post_init__(self) -> None:
        if self.schema != SCHEMA:
            raise EmulationFault(f"unsupported genome schema: {self.schema}")
        if not self.system_id.strip() or not self.version.strip():
            raise EmulationFault("genome system_id and version must be non-empty")
        if not isinstance(self.initial_state, Mapping):
            raise EmulationFault("genome initial_state must be a mapping")

        operations = tuple(_freeze(item) for item in self.operations)
        operation_ids = []
        for operation in operations:
            if not isinstance(operation, Mapping):
                raise EmulationFault("each genome operation must be a mapping")
            operation_id = operation.get("id")
            steps = operation.get("steps")
            if not isinstance(operation_id, str) or not operation_id:
                raise EmulationFault("genome operation id must be non-empty")
            if not isinstance(steps, tuple) or not steps:
                raise EmulationFault(f"operation {operation_id!r} must contain steps")
            for step in steps:
                if not isinstance(step, Mapping) or step.get("op") not in PRIMITIVES:
                    raise EmulationFault(f"operation {operation_id!r} uses an unknown primitive")
            operation_ids.append(operation_id)
        if len(operation_ids) != len(set(operation_ids)):
            raise EmulationFault("genome operation identifiers must be unique")

        invariants = tuple(_freeze(item) for item in self.invariants)
        invariant_ids = []
        for invariant in invariants:
            if not isinstance(invariant, Mapping):
                raise EmulationFault("each genome invariant must be a mapping")
            invariant_id = invariant.get("id")
            kind = invariant.get("kind")
            if not isinstance(invariant_id, str) or not invariant_id:
                raise EmulationFault("genome invariant id must be non-empty")
            if kind not in INVARIANTS:
                raise EmulationFault(f"unknown genome invariant kind: {kind!r}")
            invariant_ids.append(invariant_id)
        if len(invariant_ids) != len(set(invariant_ids)):
            raise EmulationFault("genome invariant identifiers must be unique")

        object.__setattr__(self, "initial_state", _freeze(self.initial_state))
        object.__setattr__(self, "operations", operations)
        object.__setattr__(self, "invariants", invariants)
        # Validate that the complete document is canonical JSON.
        digest(self.to_dict())

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "system_id": self.system_id,
            "version": self.version,
            "initial_state": _thaw(self.initial_state),
            "operations": _thaw(self.operations),
            "invariants": _thaw(self.invariants),
        }

    @classmethod
    def from_dict(cls, document: Mapping[str, Any]) -> "EmulationGenome":
        if not isinstance(document, Mapping):
            raise EmulationFault("genome document must be a mapping")
        return cls(
            schema=str(document.get("schema", "")),
            system_id=str(document.get("system_id", "")),
            version=str(document.get("version", "")),
            initial_state=document.get("initial_state", {}),
            operations=document.get("operations", ()),
            invariants=document.get("invariants", ()),
        )

    @cached_property
    def genome_digest(self) -> str:
        return digest(self.to_dict())


def _resolve_path(path: Any, inputs: Mapping[str, Any]) -> tuple[str | int, ...]:
    if not isinstance(path, (list, tuple)) or not path:
        raise EmulationFault("path must be a non-empty list")
    resolved: list[str | int] = []
    for segment in path:
        if isinstance(segment, Mapping):
            if set(segment) != {"input"} or not isinstance(segment["input"], str):
                raise EmulationFault("dynamic path segments must be {'input': name}")
            key = segment["input"]
            if key not in inputs:
                raise EmulationFault(f"missing path input: {key}")
            value = inputs[key]
            if isinstance(value, bool) or not isinstance(value, (str, int)):
                raise EmulationFault(f"path input {key!r} must be a string or integer")
            resolved.append(value)
        elif isinstance(segment, bool) or not isinstance(segment, (str, int)):
            raise EmulationFault("path segments must be strings, integers, or input references")
        else:
            resolved.append(segment)
    return tuple(resolved)


def _get_path(state: Mapping[str, Any], path: tuple[str | int, ...]) -> Any:
    value: Any = state
    for segment in path:
        if isinstance(value, Mapping):
            value = value[segment]
        elif isinstance(value, (list, tuple)):
            value = value[segment]
        else:
            raise EmulationFault(f"path cannot descend through {type(value).__name__}")
    return value


def _set_path(state: dict[str, Any], path: tuple[str | int, ...], value: Any) -> None:
    parent: Any = state
    for segment in path[:-1]:
        parent = parent[segment]
    final = path[-1]
    parent[final] = copy.deepcopy(value)


def _read_source(source: Any, state: Mapping[str, Any], inputs: Mapping[str, Any]) -> Any:
    if isinstance(source, Mapping):
        if set(source) == {"input"}:
            key = source["input"]
            if key not in inputs:
                raise EmulationFault(f"missing operation input: {key}")
            return inputs[key]
        if set(source) == {"literal"}:
            return copy.deepcopy(source["literal"])
    return _get_path(state, _resolve_path(source, inputs))


def _integer(value: Any, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise EmulationFault(f"{name} must be an integer")
    return value


def _apply_primitive(state: dict[str, Any], inputs: Mapping[str, Any],
                     step: Mapping[str, Any]) -> None:
    op = step["op"]
    if op == "set_input":
        key = step.get("input")
        if key not in inputs:
            raise EmulationFault(f"missing operation input: {key}")
        _set_path(state, _resolve_path(step.get("target"), inputs), inputs[key])
    elif op == "set_literal":
        _set_path(state, _resolve_path(step.get("target"), inputs), step.get("value"))
    elif op in {"add", "xor"}:
        left = _integer(_read_source(step.get("left"), state, inputs), "left operand")
        right = _integer(_read_source(step.get("right"), state, inputs), "right operand")
        value = left + right if op == "add" else left ^ right
        modulus = step.get("modulus")
        if modulus is not None:
            modulus = _integer(modulus, "modulus")
            if modulus <= 0:
                raise EmulationFault("modulus must be positive")
            value %= modulus
        _set_path(state, _resolve_path(step.get("target"), inputs), value)
    elif op == "increment":
        path = _resolve_path(step.get("target"), inputs)
        current = _integer(_get_path(state, path), "increment target")
        amount_value = inputs.get(step["amount_input"]) if "amount_input" in step else step.get("amount", 1)
        amount = _integer(amount_value, "increment amount")
        value = current + amount
        modulus = step.get("modulus")
        if modulus is not None:
            modulus = _integer(modulus, "modulus")
            if modulus <= 0:
                raise EmulationFault("modulus must be positive")
            value %= modulus
        _set_path(state, path, value)
    elif op == "write_indexed":
        collection = _get_path(state, _resolve_path(step.get("collection"), inputs))
        index_key = step.get("index_input")
        index = _integer(inputs.get(index_key), "index")
        value = _read_source(step.get("value"), state, inputs)
        if not isinstance(collection, list) or not 0 <= index < len(collection):
            raise EmulationFault("indexed write is outside the target list")
        collection[index] = copy.deepcopy(value)
    elif op == "read_indexed":
        collection = _get_path(state, _resolve_path(step.get("collection"), inputs))
        index_key = step.get("index_input")
        index = _integer(inputs.get(index_key), "index")
        if not isinstance(collection, (list, tuple)) or not 0 <= index < len(collection):
            raise EmulationFault("indexed read is outside the source list")
        _set_path(state, _resolve_path(step.get("target"), inputs), collection[index])
    elif op in {"read_memory_mapped", "write_memory_mapped"}:
        address_key = step.get("address_input", "address")
        address = _integer(inputs.get(address_key), "memory-mapped address")
        ports = step.get("ports", {})
        if not isinstance(ports, Mapping):
            raise EmulationFault("memory-mapped ports must be a mapping")
        input_port = _integer(ports.get("input", 12), "input port")
        output_port = _integer(ports.get("output", 13), "output port")
        ready_port = _integer(ports.get("input_ready", 14), "input-ready port")
        output_count_port = _integer(ports.get("output_count", 15), "output-count port")
        memory = _get_path(state, _resolve_path(step.get("memory"), inputs))
        if not isinstance(memory, list):
            raise EmulationFault("memory-mapped memory must be a list")
        if op == "write_memory_mapped":
            value = _read_source(step.get("value"), state, inputs)
            output = _get_path(state, _resolve_path(step.get("output_queue"), inputs))
            if address == output_port:
                if not isinstance(output, list):
                    raise EmulationFault("output queue must be a list")
                output.append(copy.deepcopy(value))
            elif address >= input_port:
                raise EmulationFault(f"memory-mapped port {address} is not writable")
            elif 0 <= address < len(memory):
                memory[address] = copy.deepcopy(value)
            else:
                raise EmulationFault("memory-mapped write is outside RAM")
        else:
            input_queue = _get_path(state, _resolve_path(step.get("input_queue"), inputs))
            output_queue = _get_path(state, _resolve_path(step.get("output_queue"), inputs))
            cursor_path = _resolve_path(step.get("input_cursor"), inputs)
            cursor = _integer(_get_path(state, cursor_path), "input cursor")
            if not isinstance(input_queue, list) or not isinstance(output_queue, list):
                raise EmulationFault("I/O queues must be lists")
            if address == input_port:
                if cursor >= len(input_queue):
                    raise EmulationFault("I/O input queue is exhausted")
                value = input_queue[cursor]
                _set_path(state, cursor_path, cursor + 1)
            elif address == output_port:
                raise EmulationFault("I/O output port is write-only")
            elif address == ready_port:
                value = int(cursor < len(input_queue))
            elif address == output_count_port:
                value = len(output_queue) & 0xFF
            elif 0 <= address < len(memory):
                value = memory[address]
            else:
                raise EmulationFault(f"reserved memory-mapped address: {address}")
            _set_path(state, _resolve_path(step.get("target"), inputs), value)
    elif op == "branch_if_zero":
        target_path = _resolve_path(step.get("target"), inputs)
        condition = _integer(_read_source(step.get("condition"), state, inputs), "branch condition")
        if condition == 0:
            target_key = step.get("target_input")
            target = _integer(inputs.get(target_key), "branch target")
            _set_path(state, target_path, target)
        else:
            current = _integer(_get_path(state, target_path), "branch pc")
            increment_value = (
                inputs.get(step["else_increment_input"])
                if "else_increment_input" in step else step.get("else_increment", 1)
            )
            increment = _integer(increment_value, "branch increment")
            _set_path(state, target_path, current + increment)
    elif op == "copy":
        value = _read_source(step.get("value"), state, inputs)
        _set_path(state, _resolve_path(step.get("target"), inputs), value)
    elif op in {"bit_and", "bit_or", "bit_xor"}:
        left = _integer(_read_source(step.get("left"), state, inputs), "left bit")
        right = _integer(_read_source(step.get("right"), state, inputs), "right bit")
        if left not in (0, 1) or right not in (0, 1):
            raise EmulationFault("Boolean operands must be integer bits")
        value = (left & right if op == "bit_and" else
                 left | right if op == "bit_or" else left ^ right)
        _set_path(state, _resolve_path(step.get("target"), inputs), value)
    elif op == "bit_not":
        value = _integer(_read_source(step.get("value"), state, inputs), "Boolean operand")
        if value not in (0, 1):
            raise EmulationFault("Boolean operand must be integer bit 0 or 1")
        _set_path(state, _resolve_path(step.get("target"), inputs), 1 - value)
    elif op == "set_true":
        _set_path(state, _resolve_path(step.get("target"), inputs), True)
    else:
        raise EmulationFault(f"unsupported primitive: {op}")


def _evaluate_invariant(state: Mapping[str, Any], spec: Mapping[str, Any]) -> bool:
    try:
        value = _get_path(state, _resolve_path(spec.get("path"), {}))
        kind = spec["kind"]
        if kind == "mapping_keys_exact":
            return isinstance(value, Mapping) and set(value) == set(spec.get("expected", []))
        if kind == "all_int_range":
            low, high = int(spec["minimum"]), int(spec["maximum"])
            values = value.values() if isinstance(value, Mapping) else value
            return isinstance(value, (Mapping, list, tuple)) and all(
                isinstance(item, int) and not isinstance(item, bool) and low <= item <= high
                for item in values
            )
        if kind == "list_length":
            return isinstance(value, (list, tuple)) and len(value) == int(spec["length"])
        if kind == "int_range":
            return (
                isinstance(value, int) and not isinstance(value, bool)
                and int(spec["minimum"]) <= value <= int(spec["maximum"])
            )
        if kind == "bool":
            return isinstance(value, bool)
        if kind == "equals":
            return value == spec.get("expected")
        if kind == "cursor_within_length":
            cursor = _integer(value, "cursor")
            collection = _get_path(state, _resolve_path(spec.get("collection_path"), {}))
            return isinstance(collection, (list, tuple)) and 0 <= cursor <= len(collection)
    except (KeyError, IndexError, TypeError, ValueError, EmulationFault):
        return False
    return False


def compile_genome(genome: EmulationGenome) -> SystemDefinition:
    """Compile a data-only Genome into the kernel's allow-listed operations."""
    document = genome.to_dict()
    operations: dict[str, Operation] = {}
    for operation_spec in document["operations"]:
        operation_id = operation_spec["id"]
        steps = tuple(copy.deepcopy(operation_spec["steps"]))

        def handler(state: dict[str, Any], inputs: dict[str, Any],
                    plan: tuple[Mapping[str, Any], ...] = steps) -> Mapping[str, Any]:
            for step in plan:
                _apply_primitive(state, inputs, step)
            return state

        operations[operation_id] = Operation(
            operation_id,
            handler,
            str(operation_spec.get("description", "")),
        )

    invariants = tuple(
        Invariant(
            str(spec["id"]),
            lambda state, spec=copy.deepcopy(dict(spec)): _evaluate_invariant(state, spec),
            str(spec.get("description", "")),
        )
        for spec in document["invariants"]
    )
    return SystemDefinition(
        system_id=genome.system_id,
        version=genome.version,
        initial_state=genome.initial_state,
        operations=operations,
        invariants=invariants,
        implementation_digest=genome.genome_digest,
    )
