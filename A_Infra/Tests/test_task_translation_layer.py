from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
A_INFRA = ROOT / "A_Infra"
sys.path.insert(0, str(A_INFRA))

import task_translation_layer as translation


def test_plan_digest_is_stable_across_distinct_creation_times(monkeypatch) -> None:
    payload = {
        "origin": "agent",
        "task": {"operation": "bytes.observe", "target": "workspace:fixtures/input.bin"},
        "constraints": {"max_bytes": 4096, "pure_only": True},
    }
    times = iter(("2026-12-16T18:00:00+00:00", "2026-12-16T18:05:00+00:00"))
    monkeypatch.setattr(translation, "utc_now", lambda: next(times))

    first = translation.translate_task_envelope(payload)
    second = translation.translate_task_envelope(payload)

    assert first["created_at"] != second["created_at"]
    assert first["plan_digest"] == second["plan_digest"]
    assert first["normalized"]["input_digest"] == second["normalized"]["input_digest"]


def test_plan_digest_changes_when_intention_or_constraints_change(monkeypatch) -> None:
    monkeypatch.setattr(translation, "utc_now", lambda: "2026-12-16T18:00:00+00:00")
    base = {
        "origin": "agent",
        "task": {"operation": "bytes.observe", "target": "workspace:fixtures/input.bin"},
        "constraints": {"max_bytes": 4096, "pure_only": True},
    }
    different_target = {
        **base,
        "task": {"operation": "bytes.observe", "target": "workspace:fixtures/other.bin"},
    }
    different_policy = {
        **base,
        "constraints": {"max_bytes": 2048, "pure_only": True},
    }

    base_digest = translation.translate_task_envelope(base)["plan_digest"]
    assert translation.translate_task_envelope(different_target)["plan_digest"] != base_digest
    assert translation.translate_task_envelope(different_policy)["plan_digest"] != base_digest


def test_plan_digest_is_the_digest_of_the_plan_without_wall_time(monkeypatch) -> None:
    monkeypatch.setattr(translation, "utc_now", lambda: "2026-12-16T18:00:00+00:00")
    plan = translation.translate_task_envelope({
        "origin": "agent",
        "task": {"operation": "inspect", "target": "workspace:fixtures"},
    })
    basis = {key: value for key, value in plan.items() if key != "created_at" and key != "plan_digest"}

    assert plan["plan_digest"] == translation.digest_payload(basis, size=24)
