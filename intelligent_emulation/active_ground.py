"""Active discrimination of finite emulation hypotheses.

Candidate transitions are predictions, not Ground evidence. This module
selects bounded experiments that separate candidate models and records the
actual observation supplied by an independently authorized probe. It never
executes actions or promotes a survivor to a verified Ground.
"""
from __future__ import annotations

import hashlib
import itertools
import json
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Mapping, Sequence

SCHEMA = "intelligent_emulation.ground-hypothesis.v1"
PLAN_SCHEMA = "intelligent_emulation.active-probe-plan.v1"
MAX_HYPOTHESES, MAX_ACTIONS, MAX_STATES = 32, 8, 128
MAX_DEPTH, MAX_WORDS, MAX_OUTPUT_BYTES = 6, 2048, 4096


class HypothesisError(ValueError):
    """Malformed candidate, probe plan, or observation."""


def _canonical(value: Any) -> bytes:
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=False, allow_nan=False).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise HypothesisError(f"non-canonical value: {exc}") from exc


def _digest(value: Any) -> str:
    return hashlib.sha256(_canonical(value)).hexdigest()


@dataclass(frozen=True, slots=True)
class GroundHypothesis:
    """A complete deterministic finite candidate with predicted outputs."""
    ground_id: str
    states: tuple[str, ...]
    actions: tuple[str, ...]
    initial_state: str
    transitions: Mapping[str, Mapping[str, tuple[str, Any]]]
    hypothesis_digest: str

    @classmethod
    def from_dict(cls, record: Mapping[str, Any]) -> "GroundHypothesis":
        required = {"schema", "ground_id", "states", "actions", "initial_state", "transitions"}
        allowed = required | {"hypothesis_digest"}
        if not isinstance(record, Mapping) or set(record) - allowed or not required <= set(record):
            raise HypothesisError("hypothesis fields do not match schema")
        if record["schema"] != SCHEMA:
            raise HypothesisError("unsupported hypothesis schema")
        gid = record["ground_id"]
        states, actions = tuple(record["states"]), tuple(record["actions"])
        if type(gid) is not str or not gid.strip() or len(gid) > 128:
            raise HypothesisError("invalid ground_id")
        if not 1 <= len(states) <= MAX_STATES or any(type(x) is not str or not x.strip() for x in states) or len(set(states)) != len(states):
            raise HypothesisError("states must be unique non-empty identifiers within bounds")
        if not 1 <= len(actions) <= MAX_ACTIONS or any(type(x) is not str or not x.strip() for x in actions) or len(set(actions)) != len(actions):
            raise HypothesisError("actions must be unique non-empty identifiers within bounds")
        initial = record["initial_state"]
        if type(initial) is not str or initial not in states:
            raise HypothesisError("initial state is outside declared states")
        raw = record["transitions"]
        if not isinstance(raw, Mapping) or set(raw) != set(states):
            raise HypothesisError("every state must have a transition row")
        table, normalized = {}, {}
        for state in states:
            row = raw[state]
            if not isinstance(row, Mapping) or set(row) != set(actions):
                raise HypothesisError("every state/action row must be complete")
            table_row, normalized_row = {}, {}
            for action in actions:
                cell = row[action]
                if not isinstance(cell, Mapping) or set(cell) != {"next_state", "output"}:
                    raise HypothesisError("transition needs next_state and output")
                target, output = cell["next_state"], cell["output"]
                if type(target) is not str or target not in states:
                    raise HypothesisError("transition target is outside declared states")
                encoded = _canonical(output)
                if len(encoded) > MAX_OUTPUT_BYTES:
                    raise HypothesisError("predicted output exceeds size bound")
                output = json.loads(encoded.decode("utf-8"))
                table_row[action] = (target, output)
                normalized_row[action] = {"next_state": target, "output": output}
            table[state] = MappingProxyType(table_row)
            normalized[state] = normalized_row
        payload = {"schema": SCHEMA, "ground_id": gid, "states": list(states),
                   "actions": list(actions), "initial_state": initial,
                   "transitions": normalized}
        digest = _digest(payload)
        if record.get("hypothesis_digest") not in (None, digest):
            raise HypothesisError("hypothesis digest mismatch")
        return cls(gid, states, actions, initial, MappingProxyType(table), digest)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": SCHEMA, "ground_id": self.ground_id,
            "states": list(self.states), "actions": list(self.actions),
            "initial_state": self.initial_state,
            "transitions": {
                state: {action: {"next_state": self.transitions[state][action][0],
                                 "output": self.transitions[state][action][1]}
                        for action in self.actions}
                for state in self.states
            },
            "hypothesis_digest": self.hypothesis_digest,
        }

    def predict(self, word: Sequence[str]) -> tuple[Any, ...]:
        if isinstance(word, (str, bytes)) or not isinstance(word, Sequence) or not word:
            raise HypothesisError("action word must be a non-empty sequence")
        state, outputs = self.initial_state, []
        for action in word:
            if action not in self.actions:
                raise HypothesisError(f"unregistered action: {action!r}")
            state, output = self.transitions[state][action]
            outputs.append(output)
        return tuple(outputs)


def _validate_models(hypotheses: Sequence[GroundHypothesis]) -> tuple[GroundHypothesis, ...]:
    if isinstance(hypotheses, (str, bytes)) or not isinstance(hypotheses, Sequence) or not 1 <= len(hypotheses) <= MAX_HYPOTHESES:
        raise HypothesisError("expected 1..32 candidate hypotheses")
    models = tuple(hypotheses)
    if any(not isinstance(x, GroundHypothesis) for x in models):
        raise HypothesisError("all candidates must be GroundHypothesis instances")
    if len({x.hypothesis_digest for x in models}) != len(models):
        raise HypothesisError("candidate digests must be unique")
    if any(x.actions != models[0].actions for x in models):
        raise HypothesisError("all candidates must share the ordered action alphabet")
    return models


def _partitions(models: Sequence[GroundHypothesis], word: tuple[str, ...]):
    groups = {}
    for model in models:
        outputs = list(model.predict(word))
        key = _canonical(outputs)
        groups.setdefault(key, {"outputs": outputs, "hypothesis_digests": []})
        groups[key]["hypothesis_digests"].append(model.hypothesis_digest)
    parts = sorted(groups.values(), key=lambda p: _canonical(p["outputs"]))
    for part in parts:
        part["hypothesis_digests"].sort()
    sizes = [len(p["hypothesis_digests"]) for p in parts]
    return parts, (len(parts), max(sizes), sum(n*n for n in sizes))


def plan_distinguishing_probe(hypotheses: Sequence[GroundHypothesis], *,
                              costs: Mapping[str, int] | None = None,
                              max_depth: int = 4, max_words: int = 512,
                              max_cost: int = 16) -> dict[str, Any]:
    """Choose an action word by exact partition quality and declared cost."""
    models = _validate_models(hypotheses)
    if type(max_depth) is not int or not 1 <= max_depth <= MAX_DEPTH:
        raise HypothesisError("max_depth outside supported bound")
    if type(max_words) is not int or not 1 <= max_words <= MAX_WORDS:
        raise HypothesisError("max_words outside supported bound")
    if type(max_cost) is not int or max_cost < 1:
        raise HypothesisError("max_cost must be positive")
    alphabet = models[0].actions
    action_costs = dict(costs or {a: 1 for a in alphabet})
    if set(action_costs) != set(alphabet) or any(type(v) is not int or not 1 <= v <= 100 for v in action_costs.values()):
        raise HypothesisError("costs must give each action a positive integer cost")
    total = sum(len(alphabet)**d for d in range(1, max_depth+1))
    examined, best, selected = 0, None, None
    for depth in range(1, max_depth+1):
        for word in itertools.product(alphabet, repeat=depth):
            if examined >= max_words:
                break
            examined += 1
            cost = sum(action_costs[a] for a in word)
            if cost > max_cost:
                continue
            parts, profile = _partitions(models, word)
            if profile[0] <= 1:
                continue
            rank = (-profile[0], profile[1], profile[2], cost, len(word), word)
            if best is None or rank < best:
                best = rank
                selected = (word, cost, parts, profile)
        if examined >= max_words:
            break
    common = {"schema": PLAN_SCHEMA, "candidate_count": len(models),
              "hypothesis_digests": sorted(x.hypothesis_digest for x in models),
              "examined_words": examined, "exhaustive_within_depth": examined == total}
    if selected is None:
        return {**common, "status": "UNRESOLVED",
                "reason": "NO_DISCRIMINATOR_WITHIN_DECLARED_BOUNDS",
                "scope": "finite-candidate-prediction-only"}
    word, cost, parts, profile = selected
    plan = {**common, "status": "PROBE_PROPOSED", "action_word": list(word),
            "predicted_partitions": parts,
            "partition_profile": {"distinct_classes": profile[0],
                                  "largest_class": profile[1],
                                  "squared_class_size_sum": profile[2]},
            "declared_cost": cost,
            "evidence_scope": "candidate-family-and-declared-action-costs",
            "scope": "proposal-only-no-action-executed"}
    plan["plan_digest"] = _digest(plan)
    return plan


class ActiveGroundSession:
    """Append-only candidate refinement; contains no probe callback."""
    def __init__(self, hypotheses: Sequence[GroundHypothesis], *,
                 costs: Mapping[str, int] | None = None):
        self.models = list(_validate_models(hypotheses))
        self.costs = dict(costs or {a: 1 for a in self.models[0].actions})
        self.initial_digests = sorted(x.hypothesis_digest for x in self.models)
        self.observations: list[dict[str, Any]] = []
        self.status = "HYPOTHESES_UNRESOLVED"

    def plan(self, **limits) -> dict[str, Any]:
        if len(self.models) < 2:
            return {"schema": PLAN_SCHEMA, "status": "UNRESOLVED",
                    "reason": "FEWER_THAN_TWO_SURVIVING_HYPOTHESES",
                    "candidate_count": len(self.models)}
        return plan_distinguishing_probe(self.models, costs=self.costs, **limits)

    def apply(self, plan: Mapping[str, Any], observed_outputs: Sequence[Any], *,
              probe_source: str = "unattributed",
              authority: str = "externally-recorded") -> dict[str, Any]:
        if not isinstance(plan, Mapping) or plan.get("schema") != PLAN_SCHEMA or plan.get("status") != "PROBE_PROPOSED":
            raise HypothesisError("valid proposed probe plan required")
        unsigned = {k: v for k, v in plan.items() if k != "plan_digest"}
        if plan.get("plan_digest") != _digest(unsigned):
            raise HypothesisError("probe plan digest mismatch")
        current = sorted(x.hypothesis_digest for x in self.models)
        if current != plan.get("hypothesis_digests") or len(current) != plan.get("candidate_count"):
            raise HypothesisError("stale probe plan cannot update current candidate family")
        word = plan.get("action_word")
        if not isinstance(word, list) or not word or any(a not in self.models[0].actions for a in word):
            raise HypothesisError("invalid action word in probe plan")
        parts, _ = _partitions(self.models, tuple(word))
        if parts != plan.get("predicted_partitions"):
            raise HypothesisError("probe predictions do not match current candidates")
        if isinstance(observed_outputs, (str, bytes)) or not isinstance(observed_outputs, Sequence) or len(observed_outputs) != len(word):
            raise HypothesisError("observation must contain one output per action")
        observed = list(observed_outputs)
        if any(len(_canonical(x)) > MAX_OUTPUT_BYTES for x in observed):
            raise HypothesisError("observed output exceeds size bound")
        for value, label in ((probe_source, "probe_source"), (authority, "authority")):
            if type(value) is not str or not value.strip() or len(value) > 128:
                raise HypothesisError(f"invalid {label}")
        survivors = [m for m in self.models if list(m.predict(word)) == observed]
        record = {
            "schema": "intelligent_emulation.active-probe-observation.v1",
            "plan_digest": plan["plan_digest"], "action_word": list(word),
            "observed_outputs": observed, "observed_output_digest": _digest(observed),
            "probe_source": probe_source, "authority": authority,
            "before_hypothesis_digests": current,
            "after_hypothesis_digests": sorted(m.hypothesis_digest for m in survivors),
            "eliminated_hypothesis_digests": sorted(set(current)-{m.hypothesis_digest for m in survivors}),
            "status": ("CONTRADICTED_ALL_HYPOTHESES" if not survivors else
                       "ONE_HYPOTHESIS_REMAINS" if len(survivors) == 1 else "HYPOTHESES_REFINED"),
            "scope": "observed-word-vs-finite-candidates-not-equivalence-proof",
        }
        record["observation_digest"] = _digest(record)
        self.models = survivors
        self.observations.append(record)
        self.status = record["status"]
        return record

    def receipt(self) -> dict[str, Any]:
        record = {"schema": "intelligent_emulation.active-probe-session.v1",
                  "status": self.status,
                  "initial_hypothesis_digests": list(self.initial_digests),
                  "remaining_hypothesis_digests": sorted(m.hypothesis_digest for m in self.models),
                  "observations": list(self.observations),
                  "scope": "append-only-finite-hypothesis-discrimination-not-model-proof"}
        record["session_digest"] = _digest(record)
        return record
