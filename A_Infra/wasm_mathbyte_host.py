from __future__ import annotations

"""Deterministic WAT-to-MathByte compiler and WebAssembly text host.

This is intentionally a bounded WebAssembly Text (WAT) execution layer.  It
supports the integer stack-machine subset already emitted by local VL artifacts:
params, locals, i32 constants, local get/set/tee, arithmetic, bitwise ops,
comparisons, and exported function invocation.
"""

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Any, Mapping, Sequence


SCHEMA = "intelligent_emulation.wasm_mathbyte.v1"

DECLARATIONS = {"export", "param", "result", "local", "type"}

I32_BINOPS = {
    "i32.add": "ad",
    "i32.sub": "su",
    "i32.mul": "mu",
    "i32.div_s": "dv",
    "i32.div_u": "dv",
    "i32.rem_s": "mo",
    "i32.rem_u": "mo",
    "i32.and": "an",
    "i32.or": "or",
    "i32.xor": "xa",
    "i32.shl": "sl",
    "i32.shr_u": "sr",
    "i32.shr_s": "sr",
    "i32.eq": "eq",
    "i32.ne": "ne",
    "i32.lt_s": "lt",
    "i32.lt_u": "lt",
    "i32.gt_s": "gt",
    "i32.gt_u": "gt",
    "i32.le_s": "le",
    "i32.le_u": "le",
    "i32.ge_s": "ge",
    "i32.ge_u": "ge",
}

I32_UNARY = {
    "i32.eqz": "ez",
    "i32.clz": "clz",
    "i32.ctz": "ctz",
    "i32.popcnt": "pc",
}

STRUCTURAL_CODONS = {
    "i32.const": "cn",
    "local.get": "ld",
    "local.set": "st",
    "local.tee": "st",
    "return": "rt",
}


def jsonable(value: Any) -> Any:
    # Math: JSON projection turns WAT parse trees and execution traces into a
    # finite digestible carrier.
    if isinstance(value, Mapping):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(item) for item in value]
    if isinstance(value, bytes):
        return value.hex()
    return value


def canonical_json(value: Any) -> str:
    # Math: canonical JSON is the stable byte representation J(x) for module,
    # function, and invocation digests.
    return json.dumps(jsonable(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=repr)


def digest_payload(value: Any, *, size: int = 16) -> str:
    # Math: digest(x)=BLAKE2b(J(x)) gives each compiled WAT structure a stable
    # content address.
    return hashlib.blake2b(canonical_json(value).encode("utf-8"), digest_size=size).hexdigest()


def i32(value: int) -> int:
    # Math: WebAssembly i32 values are residues in Z/(2^32 Z).
    return int(value) & 0xFFFFFFFF


def i32_signed(value: int) -> int:
    # Math: signed interpretation maps an i32 residue to [-2^31, 2^31-1].
    residue = i32(value)
    return residue - (1 << 32) if residue & (1 << 31) else residue


def _strip_comments(text: str) -> str:
    # Math: comments contribute no executable structure; removing them leaves
    # the WAT expression tree unchanged.
    return re.sub(r";;.*?$", "", text, flags=re.MULTILINE)


def _tokenize_wat(text: str) -> list[str]:
    # Math: tokenization maps the byte string into parentheses, quoted atoms,
    # and bare atoms over the WAT grammar.
    stripped = _strip_comments(text)
    return re.findall(r'"[^"]*"|\(|\)|[^\s()]+', stripped)


def _parse_expr(tokens: Sequence[str], index: int = 0) -> tuple[Any, int]:
    # Math: recursive descent parses one S-expression and returns the remaining
    # token index; parentheses define finite tree boundaries.
    if index >= len(tokens):
        raise ValueError("unexpected end of WAT")
    token = tokens[index]
    if token != "(":
        return token, index + 1
    items: list[Any] = []
    cursor = index + 1
    while cursor < len(tokens) and tokens[cursor] != ")":
        item, cursor = _parse_expr(tokens, cursor)
        items.append(item)
    if cursor >= len(tokens) or tokens[cursor] != ")":
        raise ValueError("unbalanced WAT parentheses")
    return items, cursor + 1


def _parse_wat_tree(text: str) -> Any:
    # Math: a WAT module is one top-level S-expression whose root atom is
    # "module".
    tokens = _tokenize_wat(text)
    if not tokens:
        raise ValueError("empty WAT module")
    expr, cursor = _parse_expr(tokens, 0)
    if cursor != len(tokens):
        raise ValueError("WAT contains extra tokens after module")
    if not isinstance(expr, list) or not expr or expr[0] != "module":
        raise ValueError("WAT root must be a module expression")
    return expr


def _unquote(value: str) -> str:
    # Math: export names are quoted WAT atoms; unquote is an identity on
    # non-quoted atoms.
    text = str(value)
    if len(text) >= 2 and text[0] == '"' and text[-1] == '"':
        return text[1:-1]
    return text


def _flatten_instruction_tokens(items: Sequence[Any]) -> list[str]:
    # Math: nested instruction expressions are flattened in prefix order; this
    # preserves the stack-machine operation sequence for the supported subset.
    tokens: list[str] = []
    for item in items:
        if isinstance(item, list):
            tokens.extend(_flatten_instruction_tokens(item))
        else:
            tokens.append(str(item))
    return tokens


@dataclass(frozen=True)
class WasmFunction:
    """Compiled WAT function structure."""

    name: str
    exports: tuple[str, ...]
    params: tuple[tuple[str, str], ...]
    results: tuple[str, ...]
    locals: tuple[tuple[str, str], ...]
    instructions: tuple[str, ...]

    def summary(self) -> dict[str, Any]:
        # Math: a function summary is the finite tuple used for compilation and
        # execution proof.
        return {
            "name": self.name,
            "exports": list(self.exports),
            "params": [{"name": name, "type": kind} for name, kind in self.params],
            "results": list(self.results),
            "locals": [{"name": name, "type": kind} for name, kind in self.locals],
            "instructions": list(self.instructions),
            "instruction_count": len(self.instructions),
        }


def _parse_function(form: Sequence[Any], ordinal: int) -> WasmFunction:
    # Math: function parsing separates signature declarations from executable
    # instruction atoms.
    items = list(form[1:])
    name = f"$func_{ordinal}"
    if items and isinstance(items[0], str) and items[0].startswith("$"):
        name = str(items.pop(0))
    exports: list[str] = []
    params: list[tuple[str, str]] = []
    results: list[str] = []
    locals_: list[tuple[str, str]] = []
    body_items: list[Any] = []
    unnamed_param_index = 0
    unnamed_local_index = 0
    for item in items:
        if isinstance(item, list) and item:
            head = str(item[0])
            if head == "export" and len(item) >= 2:
                exports.append(_unquote(str(item[1])))
                continue
            if head == "param":
                tail = [str(v) for v in item[1:]]
                if tail and tail[0].startswith("$") and len(tail) >= 2:
                    params.append((tail[0], tail[1]))
                else:
                    for kind in tail:
                        params.append((f"$p{unnamed_param_index}", kind))
                        unnamed_param_index += 1
                continue
            if head == "result":
                results.extend(str(v) for v in item[1:])
                continue
            if head == "local":
                tail = [str(v) for v in item[1:]]
                if tail and tail[0].startswith("$") and len(tail) >= 2:
                    locals_.append((tail[0], tail[1]))
                else:
                    for kind in tail:
                        locals_.append((f"$l{unnamed_local_index}", kind))
                        unnamed_local_index += 1
                continue
        body_items.append(item)
    instructions = tuple(_flatten_instruction_tokens(body_items))
    return WasmFunction(name=name, exports=tuple(exports), params=tuple(params), results=tuple(results), locals=tuple(locals_), instructions=instructions)


def parse_wat_module(wat: str) -> dict[str, Any]:
    # Math: module parsing extracts every function into a structural coordinate
    # and exposes an export map for invocation.
    tree = _parse_wat_tree(wat)
    functions: list[WasmFunction] = []
    for item in tree[1:]:
        if isinstance(item, list) and item and item[0] == "func":
            functions.append(_parse_function(item, len(functions)))
    export_map: dict[str, str] = {}
    for func in functions:
        for export in func.exports:
            export_map[export] = func.name
    module = {
        "schema": SCHEMA,
        "kind": "wat_module_structure",
        "function_count": len(functions),
        "functions": [func.summary() for func in functions],
        "exports": export_map,
    }
    module["module_digest"] = digest_payload(module, size=24)
    return module


def _function_by_export(module: Mapping[str, Any], export_name: str) -> Mapping[str, Any]:
    # Math: invocation resolves an export label to exactly one function
    # structure.
    exports = dict(module.get("exports", {})) if isinstance(module.get("exports"), Mapping) else {}
    function_name = str(exports.get(export_name, export_name))
    for raw in module.get("functions", []):
        if isinstance(raw, Mapping) and str(raw.get("name", "")) == function_name:
            return raw
    raise KeyError(f"unknown WAT export/function: {export_name}")


def _codon_chain_for_instructions(instructions: Sequence[str]) -> list[str]:
    # Math: each supported WASM instruction maps to a MathByte codon, producing
    # an executable structural chain for the function.
    chain: list[str] = []
    for token in instructions:
        if token in I32_BINOPS:
            chain.append(I32_BINOPS[token])
        elif token in I32_UNARY:
            chain.append(I32_UNARY[token])
        elif token in STRUCTURAL_CODONS:
            chain.append(STRUCTURAL_CODONS[token])
    return chain


def compile_wat_to_mathbyte(wat: str) -> dict[str, Any]:
    # Math: WAT compilation maps syntax tree -> function structures -> codon
    # chains, giving code a direct MathByte structural address.
    module = parse_wat_module(wat)
    functions: list[dict[str, Any]] = []
    for raw in module["functions"]:
        instructions = [str(item) for item in raw.get("instructions", [])]
        codons = _codon_chain_for_instructions(instructions)
        entry = dict(raw)
        entry["codon_chain"] = codons
        entry["codon_chain_text"] = ".".join(codons)
        entry["mathbyte_digest"] = digest_payload({"name": raw.get("name", ""), "codons": codons, "instructions": instructions}, size=24)
        functions.append(entry)
    compiled = {
        "schema": SCHEMA,
        "kind": "wat_mathbyte_compilation",
        "status": "modeled",
        "module": {**module, "functions": functions},
        "wat_digest": digest_payload(wat, size=24),
        "instruction_count": sum(int(fn.get("instruction_count", 0)) for fn in functions),
        "export_count": len(module.get("exports", {})),
    }
    compiled["compilation_digest"] = digest_payload(compiled, size=24)
    return compiled


def _pop(stack: list[int]) -> int:
    # Math: stack pop is defined only for non-empty stack states.
    if not stack:
        raise ValueError("WAT stack underflow")
    return stack.pop()


def _div_s(a: int, b: int) -> int:
    # Math: signed integer division truncates toward zero, matching WASM i32.
    if b == 0:
        raise ZeroDivisionError("i32.div_s by zero")
    sa = i32_signed(a)
    sb = i32_signed(b)
    sign = -1 if (sa < 0) ^ (sb < 0) else 1
    return i32(sign * (abs(sa) // abs(sb)))


def _div_u(a: int, b: int) -> int:
    # Math: unsigned division works over natural representatives of i32
    # residues.
    if b == 0:
        raise ZeroDivisionError("i32.div_u by zero")
    return i32(i32(a) // i32(b))


def _rem_s(a: int, b: int) -> int:
    # Math: signed remainder is a - trunc(a/b)*b under i32 signed projection.
    if b == 0:
        raise ZeroDivisionError("i32.rem_s by zero")
    sa = i32_signed(a)
    sb = i32_signed(b)
    sign = -1 if (sa < 0) ^ (sb < 0) else 1
    quotient = sign * (abs(sa) // abs(sb))
    return i32(sa - quotient * sb)


def _shr_s(a: int, b: int) -> int:
    # Math: arithmetic shift preserves the sign bit of the signed i32
    # representative.
    return i32(i32_signed(a) >> (i32(b) & 31))


def _execute_binop(op: str, a: int, b: int) -> int:
    # Math: binary instructions consume two stack coordinates and push one i32
    # residue result.
    if op == "i32.add":
        return i32(a + b)
    if op == "i32.sub":
        return i32(a - b)
    if op == "i32.mul":
        return i32(a * b)
    if op == "i32.div_s":
        return _div_s(a, b)
    if op == "i32.div_u":
        return _div_u(a, b)
    if op == "i32.rem_s":
        return _rem_s(a, b)
    if op == "i32.rem_u":
        if i32(b) == 0:
            raise ZeroDivisionError("i32.rem_u by zero")
        return i32(i32(a) % i32(b))
    if op == "i32.and":
        return i32(a & b)
    if op == "i32.or":
        return i32(a | b)
    if op == "i32.xor":
        return i32(a ^ b)
    if op == "i32.shl":
        return i32(a << (i32(b) & 31))
    if op == "i32.shr_u":
        return i32(i32(a) >> (i32(b) & 31))
    if op == "i32.shr_s":
        return _shr_s(a, b)
    if op == "i32.eq":
        return 1 if i32(a) == i32(b) else 0
    if op == "i32.ne":
        return 1 if i32(a) != i32(b) else 0
    if op == "i32.lt_s":
        return 1 if i32_signed(a) < i32_signed(b) else 0
    if op == "i32.lt_u":
        return 1 if i32(a) < i32(b) else 0
    if op == "i32.gt_s":
        return 1 if i32_signed(a) > i32_signed(b) else 0
    if op == "i32.gt_u":
        return 1 if i32(a) > i32(b) else 0
    if op == "i32.le_s":
        return 1 if i32_signed(a) <= i32_signed(b) else 0
    if op == "i32.le_u":
        return 1 if i32(a) <= i32(b) else 0
    if op == "i32.ge_s":
        return 1 if i32_signed(a) >= i32_signed(b) else 0
    if op == "i32.ge_u":
        return 1 if i32(a) >= i32(b) else 0
    raise ValueError(f"unsupported WAT binary op: {op}")


def _execute_unary(op: str, a: int) -> int:
    # Math: unary instructions consume one i32 stack coordinate.
    if op == "i32.eqz":
        return 1 if i32(a) == 0 else 0
    if op == "i32.clz":
        value = i32(a)
        return 32 if value == 0 else 32 - value.bit_length()
    if op == "i32.ctz":
        value = i32(a)
        if value == 0:
            return 32
        return (value & -value).bit_length() - 1
    if op == "i32.popcnt":
        return i32(a).bit_count()
    raise ValueError(f"unsupported WAT unary op: {op}")


def invoke_compiled_wat(compiled: Mapping[str, Any], *, export_name: str = "", args: Sequence[int] = ()) -> dict[str, Any]:
    # Math: invocation interprets the supported WAT stack machine and records a
    # step trace; the same compiled structure can be replayed deterministically.
    module = compiled.get("module", compiled)
    if not isinstance(module, Mapping):
        raise ValueError("compiled WAT module is missing module structure")
    active_export = export_name or next(iter(dict(module.get("exports", {})).keys()), "")
    func = _function_by_export(module, active_export)
    params = func.get("params", [])
    locals_state: dict[str, int] = {}
    for index, raw_param in enumerate(params):
        if not isinstance(raw_param, Mapping):
            continue
        name = str(raw_param.get("name", f"$p{index}"))
        locals_state[name] = i32(args[index]) if index < len(args) else 0
    for raw_local in func.get("locals", []):
        if isinstance(raw_local, Mapping):
            locals_state.setdefault(str(raw_local.get("name", "")), 0)
    stack: list[int] = []
    trace: list[dict[str, Any]] = []
    instructions = [str(item) for item in func.get("instructions", [])]
    pc = 0
    returned = False
    while pc < len(instructions):
        op = instructions[pc]
        before_depth = len(stack)
        if op == "i32.const":
            pc += 1
            if pc >= len(instructions):
                raise ValueError("i32.const missing immediate")
            stack.append(i32(int(instructions[pc], 0)))
        elif op == "local.get":
            pc += 1
            name = str(instructions[pc])
            stack.append(i32(locals_state.get(name, 0)))
        elif op == "local.set":
            pc += 1
            name = str(instructions[pc])
            locals_state[name] = i32(_pop(stack))
        elif op == "local.tee":
            pc += 1
            name = str(instructions[pc])
            # Math: local.tee writes the current stack top while preserving it;
            # an empty stack has no top coordinate and is invalid.
            if not stack:
                raise ValueError("local.tee requires stack value")
            value = i32(stack[-1])
            locals_state[name] = value
        elif op in I32_BINOPS:
            b = _pop(stack)
            a = _pop(stack)
            stack.append(_execute_binop(op, a, b))
        elif op in I32_UNARY:
            stack.append(_execute_unary(op, _pop(stack)))
        elif op == "drop":
            _pop(stack)
        elif op == "return":
            returned = True
            trace.append({"pc": pc, "op": op, "before_depth": before_depth, "after_depth": len(stack)})
            break
        else:
            raise ValueError(f"unsupported WAT instruction: {op}")
        trace.append({"pc": pc, "op": op, "before_depth": before_depth, "after_depth": len(stack), "stack_top": stack[-1] if stack else None})
        pc += 1
    result = i32(stack[-1] if stack else 0)
    packet = {
        "schema": SCHEMA,
        "kind": "wat_invocation",
        "status": "modeled",
        "module_digest": module.get("module_digest", ""),
        "compilation_digest": compiled.get("compilation_digest", ""),
        "function": func.get("name", ""),
        "export": active_export,
        "args": [i32(int(item)) for item in args],
        "result": result,
        "result_signed": i32_signed(result),
        "returned": returned,
        "locals": locals_state,
        "stack": stack,
        "step_count": len(trace),
        "trace": trace,
    }
    packet["invocation_digest"] = digest_payload(packet, size=24)
    return packet


def compile_and_invoke_wat(wat: str, *, export_name: str = "", args: Sequence[int] = ()) -> dict[str, Any]:
    # Math: compose compilation and invocation into one proof-bearing host call.
    compiled = compile_wat_to_mathbyte(wat)
    invocation = invoke_compiled_wat(compiled, export_name=export_name, args=args)
    return {"schema": SCHEMA, "status": "modeled", "compilation": compiled, "invocation": invocation}
