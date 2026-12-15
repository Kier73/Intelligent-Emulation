"""Build partial finite Grounds from verified execution-trace corpora.

A trace proves integrity of its recorded receipt/observation sequence relative to
its root; it does not prove that the sequence exhausts the target's behaviour.
Accordingly, trace-derived Grounds are open-world by construction. Observed
edges are supported, while unobserved edges remain unknown.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence

from .model import Evidence, FiniteSystemGround, ModelError, TransitionEvidence
from .trace import load_trace_jsonl


def _revision_digest(value: object) -> str:
    encoded = json.dumps(
        value, sort_keys=True, separators=(",", ":"),
        ensure_ascii=False, allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def ground_from_traces(
    serialized_traces: Sequence[str],
    *,
    observer_id: str = "verified-trace",
    complete_rows: Sequence[tuple[str, str]] = (),
) -> FiniteSystemGround:
    """Aggregate verified JSONL traces into one open-world finite Ground.

    Traces must share system identity, version, contract digest, and fixed
    observation width. State IDs are the execution receipt's before/after
    state digests. Actions include both operation identity and input digest,
    so differently parameterized calls are not accidentally merged.

    Repeated observed edges are deduplicated. Distinct observed successors
    remain distinct supported edges. Absent edges remain unknown by default:
    a finite trace corpus is not evidence of behavioural completeness.
    Callers may explicitly declare selected (state_digest, action_id) rows
    complete when an independent finite contract establishes their coverage.
    """
    if isinstance(serialized_traces, (str, bytes)) or not isinstance(serialized_traces, Sequence):
        raise ModelError("serialized_traces must be a sequence of trace documents")
    if not serialized_traces:
        raise ModelError("at least one serialized trace is required")
    if type(observer_id) is not str or not observer_id.strip():
        raise ModelError("observer_id must be non-empty text")

    bundles = [load_trace_jsonl(document) for document in serialized_traces]
    first = bundles[0].header
    identity = (
        first.get("system_id"), first.get("system_version"),
        first.get("contract_digest"), first.get("observation_width"),
    )
    if any(
        (bundle.header.get("system_id"), bundle.header.get("system_version"),
         bundle.header.get("contract_digest"), bundle.header.get("observation_width")) != identity
        for bundle in bundles[1:]
    ):
        raise ModelError("trace corpus contains incompatible system or observation contracts")

    system_id, system_version, contract_digest, width = identity
    if any(type(value) is not str or not value for value in (system_id, system_version, contract_digest)):
        raise ModelError("trace identity metadata is incomplete")
    if type(width) is not int or width <= 0:
        raise ModelError("trace observation width is invalid")

    states: list[str] = []
    state_set: set[str] = set()
    actions: list[str] = []
    action_set: set[str] = set()
    transitions: dict[tuple[str, str, str], TransitionEvidence] = {}
    observations: dict[str, dict[str, object]] = {}
    trace_roots: list[str] = []

    def add_state(state_id: object) -> str:
        if type(state_id) is not str or len(state_id) != 64:
            raise ModelError("trace receipt contains an invalid state digest")
        if state_id not in state_set:
            state_set.add(state_id)
            states.append(state_id)
        return state_id

    for bundle in bundles:
        trace_root = bundle.header.get("trace_digest")
        if type(trace_root) is not str or len(trace_root) != 64:
            raise ModelError("verified trace has an invalid trace root")
        trace_roots.append(trace_root)
        for frame in bundle.frames:
            receipt = frame["receipt"]
            before = add_state(receipt.get("before_digest"))
            after = add_state(receipt.get("after_digest"))
            operation_id = receipt.get("operation_id")
            inputs_digest = receipt.get("inputs_digest")
            if type(operation_id) is not str or not operation_id:
                raise ModelError("trace receipt is missing its operation identity")
            if type(inputs_digest) is not str or len(inputs_digest) != 64:
                raise ModelError("trace receipt is missing its input digest")
            action = f"{operation_id}@{inputs_digest}"
            if action not in action_set:
                action_set.add(action)
                actions.append(action)

            edge_key = (before, action, after)
            if edge_key not in transitions:
                transitions[edge_key] = TransitionEvidence(
                    source=before, action=action, target=after,
                    evidence=Evidence(supports=True),
                )

            observation_digest = frame.get("observation_digest")
            if type(observation_digest) is not str or len(observation_digest) != 64:
                raise ModelError("trace frame has an invalid observation digest")
            value = {"observation_digest": observation_digest, "width": width}
            existing = observations.get(after)
            if existing is not None and existing != value:
                raise ModelError(
                    "the same committed state digest has inconsistent observer outputs"
                )
            observations[after] = value

    roots = sorted(set(trace_roots))
    revision = _revision_digest({
        "system_version": system_version,
        "contract_digest": contract_digest,
        "trace_roots": roots,
    })
    return FiniteSystemGround(
        ground_id=f"trace-ground:{system_id}",
        revision=revision,
        states=tuple(states),
        actions=tuple(actions),
        transitions=tuple(transitions.values()),
        observations={observer_id: observations},
        closed_world=False,
        complete_rows=tuple(tuple(row) for row in complete_rows),
    )
