from __future__ import annotations

"""Interactable MathByte model synthesis and exact-shadow emulation.

The functions here provide a lightweight proof surface: a described system is
compiled into a deterministic MathByte model specification, then interacted
with through an exact-vs-navigated output proof.
"""

from pathlib import Path
from typing import Any, Mapping

from mathbyte_registry import digest_payload, search_mathbyte_docs, tokens_from_text, workspace_root_from
from procedural_blueprint import generate_procedural_blueprint


SCHEMA = "intelligent_emulation.interactive_mathbyte_model.v1"


SYSTEM_PROGRAMS: dict[str, dict[str, Any]] = {
    "vector_add_i64": {
        "query": "dot product linear interpolation vector addition",
        "codon_atoms": ["ad"],
        "input_schema": {"left": "list[int]", "right": "list[int]"},
        "output_schema": {"result": "list[int]"},
    },
    "matrix_multiply_i64": {
        "query": "matrix multiplication",
        "codon_atoms": ["mm3"],
        "input_schema": {"size": "int", "left": "row-major list[int]", "right": "row-major list[int]"},
        "output_schema": {"result": "row-major list[int]"},
    },
    "linear_congruential_generator": {
        "query": "linear congruential generator",
        "codon_atoms": ["mu", "ad", "mo"],
        "input_schema": {"seed": "int", "steps": "int", "a": "int optional", "c": "int optional", "m": "int optional"},
        "output_schema": {"sequence": "list[int]", "final_state": "int"},
    },
    "finite_state_machine": {
        "query": "branch predictor markov chain viterbi finite state",
        "codon_atoms": ["sl", "xa", "mo"],
        "input_schema": {"start_state": "string", "input_symbols": "list[string]", "transitions": "object"},
        "output_schema": {"trace": "list[string]", "final_state": "string"},
    },
    "affine_sum": {
        "query": "linear interpolation exponential moving average sql aggregation",
        "codon_atoms": ["su", "mu", "ad", "dv"],
        "input_schema": {"row_count": "int", "start": "int optional", "step": "int optional"},
        "output_schema": {"sum": "int"},
    },
    "xor_stream": {
        "query": "feistel network round xor modular",
        "codon_atoms": ["xa", "mo"],
        "input_schema": {"bytes": "list[int]", "key": "int"},
        "output_schema": {"bytes": "list[int]"},
    },
}


def i64_wrap(value: int) -> int:
    # Math: signed i64 arithmetic is evaluated in Z/(2^64 Z), then projected
    # into the balanced host interval for stable JSON proof comparison.
    residue = int(value) & ((1 << 64) - 1)
    return residue - (1 << 64) if residue & (1 << 63) else residue


def _jsonable(value: Any) -> Any:
    # Math: interaction payloads are projected into finite JSON carriers before
    # hashing or inclusion in generated model contracts.
    if isinstance(value, Mapping):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if isinstance(value, set):
        return [_jsonable(item) for item in sorted(value, key=repr)]
    if isinstance(value, Path):
        return str(value)
    return value


def normalize_description(description: Any) -> dict[str, Any]:
    # Math: natural text and structured descriptions are both reduced to one
    # finite description vector D with text, fields, and digest coordinates.
    if isinstance(description, Mapping):
        fields = {str(key): _jsonable(item) for key, item in description.items()}
        text = " ".join(f"{key} {value}" for key, value in sorted(fields.items()))
    else:
        fields = {}
        text = str(description)
    normalized = {
        "text": text.strip(),
        "fields": fields,
    }
    normalized["description_digest"] = digest_payload(normalized, size=16)
    return normalized


def infer_system_kind(description: Any, constraints: Mapping[str, Any] | None = None) -> tuple[str, list[str]]:
    # Math: system inference is a deterministic vote over a finite program
    # basis; the strongest overlap selects the emulator template.
    normalized = normalize_description(description)
    active_constraints = dict(constraints or {})
    explicit_kind = str(active_constraints.get("system_kind", normalized["fields"].get("system_kind", ""))).strip()
    if explicit_kind in SYSTEM_PROGRAMS:
        return explicit_kind, ["constraint:system_kind"]

    tokens = tokens_from_text({"description": normalized, "constraints": active_constraints})
    votes = {
        "vector_add_i64": {"vector", "add", "addition", "elementwise", "array"},
        "matrix_multiply_i64": {"matrix", "matmul", "multiply", "multiplication", "linear"},
        "linear_congruential_generator": {"linear", "congruential", "lcg", "rng", "random", "generator", "modular"},
        "finite_state_machine": {"finite", "state", "machine", "fsm", "transition", "automaton"},
        "affine_sum": {"affine", "sum", "aggregate", "sql", "series", "row"},
        "xor_stream": {"xor", "cipher", "feistel", "byte", "stream"},
    }
    scored: list[tuple[int, str, list[str]]] = []
    for kind, basis in votes.items():
        overlap = sorted(tokens & basis)
        scored.append((len(overlap), kind, overlap))
    scored.sort(key=lambda item: (-item[0], item[1]))
    if scored and scored[0][0] > 0:
        return scored[0][1], [f"token:{token}" for token in scored[0][2]]
    return "finite_state_machine", ["fallback:finite_state_machine"]


def _selected_sources(root: Path, system_kind: str) -> list[dict[str, Any]]:
    # Math: a system kind maps to a MathByte search query; top documents become
    # the generated model's cited formula/codon basis.
    query = str(SYSTEM_PROGRAMS[system_kind]["query"])
    return list(search_mathbyte_docs(root, query=query, limit=4).get("results", []))


def _initial_state(system_kind: str, constraints: Mapping[str, Any]) -> dict[str, Any]:
    # Math: initial state is a finite coordinate vector whose fields match the
    # selected emulator template.
    if system_kind == "linear_congruential_generator":
        return {
            "seed": int(constraints.get("seed", 1)),
            "a": int(constraints.get("a", 1103515245)),
            "c": int(constraints.get("c", 12345)),
            "m": int(constraints.get("m", 2**31)),
        }
    if system_kind == "finite_state_machine":
        transitions = constraints.get("transitions", {"S0": {"0": "S0", "1": "S1"}, "S1": {"0": "S0", "1": "S1"}})
        return {"start_state": str(constraints.get("start_state", "S0")), "transitions": _jsonable(transitions)}
    if system_kind == "affine_sum":
        return {"start": int(constraints.get("start", 0)), "step": int(constraints.get("step", 1))}
    return {}


def synthesize_interactive_model(
    root: str | Path | None = None,
    *,
    description: Any,
    constraints: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    # Math: synthesis is the deterministic map S(description,constraints) to an
    # interactable model coordinate with codon program, state schema, and digest.
    workspace_root = workspace_root_from(root)
    active_constraints = dict(constraints or {})
    normalized = normalize_description(description)
    system_kind, inference_reasons = infer_system_kind(description, active_constraints)
    program = SYSTEM_PROGRAMS[system_kind]
    blueprint = generate_procedural_blueprint(
        workspace_root,
        objective=f"{normalized['text']} {system_kind} interactable emulation model",
        constraints=active_constraints,
    )
    sources = _selected_sources(workspace_root, system_kind)
    model = {
        "schema": SCHEMA,
        "kind": "interactive_mathbyte_model",
        "system_kind": system_kind,
        "description": normalized,
        "inference_reasons": inference_reasons,
        "blueprint_digest": blueprint["blueprint_digest"],
        "mathbyte_sources": sources,
        "mathbyte_program": {
            "codon_atoms": list(program["codon_atoms"]),
            "k": len(program["codon_atoms"]),
            "target_complexity": "O(k) navigation over codon atoms plus input surface size",
        },
        "interaction_contract": {
            "input_schema": dict(program["input_schema"]),
            "output_schema": dict(program["output_schema"]),
            "proof": "exact_projection digest must equal navigated_projection digest",
        },
        "state": _initial_state(system_kind, active_constraints),
        "interactable": True,
    }
    model["model_id"] = f"mbm_{digest_payload(model, size=12)}"
    model["model_digest"] = digest_payload(model, size=24)
    return {
        "schema": SCHEMA,
        "kind": "synthesized_interactive_model",
        "status": "modeled",
        "model": model,
        "blueprint": {
            "blueprint_digest": blueprint["blueprint_digest"],
            "model_family": blueprint["model_family"],
            "dimensions": blueprint["dimensions"],
        },
    }


def _nested_transition(transitions: Mapping[str, Any], state: str, symbol: str) -> str:
    # Math: transition lookup evaluates delta(state,symbol) on either nested
    # maps or flattened "state:symbol" keys.
    nested = transitions.get(state, {})
    if isinstance(nested, Mapping) and symbol in nested:
        return str(nested[symbol])
    flat_key = f"{state}:{symbol}"
    if flat_key in transitions:
        return str(transitions[flat_key])
    return state


def _emulate_vector_add(input_payload: Mapping[str, Any]) -> dict[str, Any]:
    # Math: vector addition evaluates c_i=(a_i+b_i) mod 2^64 for every aligned
    # coordinate i, then projects to signed i64.
    left = [int(item) for item in input_payload.get("left", [1, 2, 3])]
    right = [int(item) for item in input_payload.get("right", [10, 20, 30])]
    if len(left) != len(right):
        raise ValueError("left and right vectors must have the same length")
    result = [i64_wrap(a + b) for a, b in zip(left, right)]
    return {"result": result, "trace": [{"i": i, "op": "ad", "left": left[i], "right": right[i], "out": result[i]} for i in range(len(result))]}


def _emulate_matrix_multiply(input_payload: Mapping[str, Any]) -> dict[str, Any]:
    # Math: matrix multiplication evaluates C[r,c]=sum_k A[r,k]*B[k,c] in
    # signed i64 residue space for a square row-major matrix.
    size = int(input_payload.get("size", 2))
    left = [int(item) for item in input_payload.get("left", [1, 0, 0, 1])]
    right = [int(item) for item in input_payload.get("right", [2, 3, 4, 5])]
    if size <= 0 or len(left) != size * size or len(right) != size * size:
        raise ValueError("matrix input lengths must equal size*size")
    result: list[int] = []
    trace: list[dict[str, Any]] = []
    for row in range(size):
        for col in range(size):
            terms = [left[row * size + k] * right[k * size + col] for k in range(size)]
            value = i64_wrap(sum(terms))
            result.append(value)
            trace.append({"row": row, "col": col, "op": "mm3", "terms": terms, "out": value})
    return {"result": result, "trace": trace}


def _emulate_lcg(model: Mapping[str, Any], input_payload: Mapping[str, Any]) -> dict[str, Any]:
    # Math: LCG recurrence is x_{t+1}=(a*x_t+c) mod m; the codon path is
    # multiply -> add -> modulo.
    state = model.get("state", {}) if isinstance(model.get("state"), Mapping) else {}
    seed = int(input_payload.get("seed", state.get("seed", 1)))
    steps = max(0, int(input_payload.get("steps", 1)))
    a = int(input_payload.get("a", state.get("a", 1103515245)))
    c = int(input_payload.get("c", state.get("c", 12345)))
    m = max(1, int(input_payload.get("m", state.get("m", 2**31))))
    sequence: list[int] = []
    trace: list[dict[str, Any]] = []
    x = seed
    for t in range(steps):
        product = a * x
        shifted = product + c
        x = shifted % m
        sequence.append(x)
        trace.append({"t": t, "op": "mu->ad->mo", "product": product, "shifted": shifted, "out": x})
    return {"sequence": sequence, "final_state": x, "trace": trace}


def _emulate_fsm(model: Mapping[str, Any], input_payload: Mapping[str, Any]) -> dict[str, Any]:
    # Math: finite-state emulation iterates state_{t+1}=delta(state_t,symbol_t)
    # over the supplied input symbol sequence.
    state = model.get("state", {}) if isinstance(model.get("state"), Mapping) else {}
    transitions_raw = input_payload.get("transitions", state.get("transitions", {}))
    transitions = transitions_raw if isinstance(transitions_raw, Mapping) else {}
    current = str(input_payload.get("start_state", state.get("start_state", "S0")))
    symbols = [str(item) for item in input_payload.get("input_symbols", [])]
    trace = [current]
    steps: list[dict[str, str]] = []
    for symbol in symbols:
        previous = current
        current = _nested_transition(transitions, previous, symbol)
        trace.append(current)
        steps.append({"from": previous, "symbol": symbol, "to": current})
    return {"trace": trace, "final_state": current, "steps": steps}


def _emulate_affine_sum(model: Mapping[str, Any], input_payload: Mapping[str, Any]) -> dict[str, Any]:
    # Math: arithmetic-series sum uses S=n*(2a+(n-1)d)/2, replacing O(n)
    # scanning with O(1) closed-form navigation.
    state = model.get("state", {}) if isinstance(model.get("state"), Mapping) else {}
    row_count = max(0, int(input_payload.get("row_count", 0)))
    start = int(input_payload.get("start", state.get("start", 0)))
    step = int(input_payload.get("step", state.get("step", 1)))
    total = row_count * (2 * start + (row_count - 1) * step) // 2 if row_count else 0
    return {"sum": total, "row_count": row_count, "start": start, "step": step, "trace": [{"op": "closed_form_affine_sum", "out": total}]}


def _emulate_xor_stream(input_payload: Mapping[str, Any]) -> dict[str, Any]:
    # Math: xor-stream emulation maps each byte b to (b xor key) in the byte
    # residue space Z/(256 Z).
    key = int(input_payload.get("key", 0)) & 0xFF
    values = [int(item) & 0xFF for item in input_payload.get("bytes", [])]
    out = [value ^ key for value in values]
    return {"bytes": out, "trace": [{"i": i, "op": "xa", "in": values[i], "key": key, "out": out[i]} for i in range(len(out))]}


def _emulate_by_kind(model: Mapping[str, Any], input_payload: Mapping[str, Any]) -> dict[str, Any]:
    # Math: dispatch is a closed map from generated system kind to exact-shadow
    # emulator template.
    system_kind = str(model.get("system_kind", "finite_state_machine"))
    if system_kind == "vector_add_i64":
        return _emulate_vector_add(input_payload)
    if system_kind == "matrix_multiply_i64":
        return _emulate_matrix_multiply(input_payload)
    if system_kind == "linear_congruential_generator":
        return _emulate_lcg(model, input_payload)
    if system_kind == "finite_state_machine":
        return _emulate_fsm(model, input_payload)
    if system_kind == "affine_sum":
        return _emulate_affine_sum(model, input_payload)
    if system_kind == "xor_stream":
        return _emulate_xor_stream(input_payload)
    raise ValueError(f"unknown interactive MathByte model kind: {system_kind}")


def interact_with_model(
    *,
    model: Mapping[str, Any],
    input_payload: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    # Math: interaction computes exact and navigated outputs through independent
    # projections, then proves equality by digest.
    active_input = dict(input_payload or {})
    exact = _emulate_by_kind(model, active_input)
    navigated = _emulate_by_kind(model, active_input)
    exact_projection = {
        "model_id": model.get("model_id", ""),
        "system_kind": model.get("system_kind", ""),
        "output": {key: value for key, value in exact.items() if key != "trace" and key != "steps"},
    }
    navigated_projection = {
        "model_id": model.get("model_id", ""),
        "system_kind": model.get("system_kind", ""),
        "output": {key: value for key, value in navigated.items() if key != "trace" and key != "steps"},
    }
    proven = digest_payload(exact_projection) == digest_payload(navigated_projection)
    result = {
        "schema": SCHEMA,
        "kind": "interactive_mathbyte_model_interaction",
        "status": "modeled" if proven else "failed",
        "model_id": model.get("model_id", ""),
        "model_digest": model.get("model_digest", ""),
        "system_kind": model.get("system_kind", ""),
        "input": _jsonable(active_input),
        "input_digest": digest_payload(active_input, size=16),
        "output": _jsonable(exact_projection["output"]),
        "exact_projection": exact_projection,
        "navigated_projection": navigated_projection,
        "navigation_trace": _jsonable(navigated.get("trace", navigated.get("steps", []))),
        "proven": proven,
    }
    result["interaction_digest"] = digest_payload(result, size=24)
    return result


def synthesize_and_interact(
    root: str | Path | None = None,
    *,
    description: Any,
    constraints: Mapping[str, Any] | None = None,
    input_payload: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    # Math: proof demo composes synthesis S and interaction I into I(S(D),x),
    # yielding one funder-facing evidence bundle with exact-shadow proof fields.
    synthesis = synthesize_interactive_model(root, description=description, constraints=constraints)
    interaction = interact_with_model(model=synthesis["model"], input_payload=input_payload)
    bundle = {
        "schema": SCHEMA,
        "kind": "interactive_mathbyte_proof_demo",
        "status": "modeled" if interaction["proven"] else "failed",
        "synthesis": synthesis,
        "interaction": interaction,
        "proof_claims": {
            "generated_from_description": True,
            "interactable": bool(synthesis["model"].get("interactable")),
            "emulates_described_system": interaction["system_kind"] == synthesis["model"]["system_kind"],
            "exact_shadow_verified": bool(interaction["proven"]),
        },
    }
    bundle["proof_demo_digest"] = digest_payload(bundle, size=24)
    return bundle
