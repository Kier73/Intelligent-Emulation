"""Tests for the dynamic code synthesis engine.

These tests verify that the DynamicCodeSynthesizer correctly:
1. Analyzes Python source files via AST
2. Generates capability integration operations (manifest + dispatch + test)
3. Falls back to heuristic when no template matches
4. Produces idempotent operations safe for replay
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping

import pytest

from c_agi.dynamic_synthesis import (
    DynamicCodeSynthesizer,
    SynthesisResult,
    analyze_file,
)
from c_agi.operation_planner import OperationPlanner, PlannedOperationSet


# ---------------------------------------------------------------------------
# analyze_file unit tests
# ---------------------------------------------------------------------------

def test_analyze_file_extracts_classes_and_functions() -> None:
    source = '''
class Foo:
    def bar(self):
        pass

    def baz(self, x: int) -> str:
        return str(x)

def top_level(a, b):
    return a + b
'''
    result = analyze_file(source, "test.py")
    assert result["parseable"] is True
    assert len(result["classes"]) == 1
    assert result["classes"][0]["name"] == "Foo"
    assert "bar" in result["classes"][0]["methods"]
    assert "baz" in result["classes"][0]["methods"]
    assert len(result["functions"]) == 1
    assert result["functions"][0]["name"] == "top_level"


def test_analyze_file_extracts_imports() -> None:
    source = '''
import os
import sys
from pathlib import Path
from typing import Any, Mapping
'''
    result = analyze_file(source, "test.py")
    assert "import os" in result["imports"]
    assert "import sys" in result["imports"]
    assert "from pathlib import Path" in result["imports"]


def test_analyze_file_handles_syntax_errors() -> None:
    source = "def broken(:\n    pass"
    result = analyze_file(source, "broken.py")
    assert result["parseable"] is False
    assert result["line_count"] == 2


# ---------------------------------------------------------------------------
# SynthesisResult data structure tests
# ---------------------------------------------------------------------------

def test_synthesis_result_has_stable_id() -> None:
    r1 = SynthesisResult(
        status="bounded",
        operations=({"path": "a.py", "mode": "create", "text": "x"},),
        rationale=("test",),
    )
    r2 = SynthesisResult(
        status="bounded",
        operations=({"path": "a.py", "mode": "create", "text": "x"},),
        rationale=("test",),
    )
    assert r1.synthesis_id == r2.synthesis_id


def test_synthesis_result_summary_is_complete() -> None:
    r = SynthesisResult(
        status="heuristic",
        operations=(),
        rationale=("no match",),
        analysis={"files": 3},
    )
    s = r.summary()
    assert s["status"] == "heuristic"
    assert s["rationale"] == ["no match"]
    assert "synthesis_id" in s


# ---------------------------------------------------------------------------
# DynamicCodeSynthesizer integration tests
# ---------------------------------------------------------------------------

def _create_workspace(tmp_path: Path) -> Path:
    """Create a minimal workspace with operator.py and test_operator.py."""
    workspace = tmp_path / "workspace"
    workspace.mkdir()

    # Create minimal operator.py
    c_agi_dir = workspace / "C_AGI" / "c_agi"
    c_agi_dir.mkdir(parents=True)
    operator_source = '''\
from __future__ import annotations
from pathlib import Path
from typing import Any

class AutonomousOperator:
    def execute_task(self, task):
        if task.task_family == "workspace_map":
            return self._execute_workspace_map(task)
        return self._execute_note(task)

    def _execute_note(self, task):
        return {"kind": "note", "status": "heuristic"}, ()
'''
    (c_agi_dir / "operator.py").write_text(operator_source, encoding="utf-8")

    # Create minimal test_operator.py
    tests_dir = workspace / "C_AGI" / "tests"
    tests_dir.mkdir(parents=True)
    test_source = '''\
from pathlib import Path

def test_placeholder():
    assert True
'''
    (tests_dir / "test_operator.py").write_text(test_source, encoding="utf-8")

    return workspace


def test_synthesizer_produces_operations_for_known_capability(tmp_path: Path) -> None:
    """Math: a known capability module should produce non-empty operations."""
    workspace = _create_workspace(tmp_path)
    state_root = workspace / "state"
    state_root.mkdir()

    synthesizer = DynamicCodeSynthesizer(workspace, state_root)
    proposal = {
        "proposal_id": "test_proposal",
        "objective": "Integrate operation_planner capability module",
        "files": ("C_AGI/c_agi/operator.py", "C_AGI/tests/test_operator.py"),
        "payload": {"task_payload": {"module": "operation_planner"}},
    }
    result = synthesizer.synthesize(proposal, {"status": "bounded"})

    assert len(result.operations) > 0, "Expected non-empty operations for known capability"
    assert any("capability" in str(r).lower() for r in result.rationale)


def test_synthesizer_returns_heuristic_for_unknown_objective(tmp_path: Path) -> None:
    """Math: an unrecognized objective should fall through to heuristic."""
    workspace = _create_workspace(tmp_path)
    state_root = workspace / "state"
    state_root.mkdir()

    synthesizer = DynamicCodeSynthesizer(workspace, state_root)
    proposal = {
        "proposal_id": "test_unknown",
        "objective": "Do something completely unrecognized",
        "files": (),
        "payload": {},
    }
    result = synthesizer.synthesize(proposal)

    assert result.status == "heuristic"
    assert len(result.operations) == 0


def test_synthesizer_generates_idempotent_dispatch(tmp_path: Path) -> None:
    """Math: running synthesis twice should produce the same operations."""
    workspace = _create_workspace(tmp_path)
    state_root = workspace / "state"
    state_root.mkdir()

    synthesizer = DynamicCodeSynthesizer(workspace, state_root)
    proposal = {
        "proposal_id": "test_idempotent",
        "objective": "Integrate gap_task_planner capability",
        "files": ("C_AGI/c_agi/operator.py", "C_AGI/tests/test_operator.py"),
        "payload": {"task_payload": {"module": "gap_task_planner"}},
    }
    r1 = synthesizer.synthesize(proposal, {"status": "bounded"})
    r2 = synthesizer.synthesize(proposal, {"status": "bounded"})

    assert r1.synthesis_id == r2.synthesis_id


def test_synthesizer_writes_artifact(tmp_path: Path) -> None:
    """Math: synthesis artifacts should be persisted to the state root."""
    workspace = _create_workspace(tmp_path)
    state_root = workspace / "state"
    state_root.mkdir()

    synthesizer = DynamicCodeSynthesizer(workspace, state_root)
    result = SynthesisResult(
        status="bounded",
        operations=({"path": "test.py", "mode": "create", "text": "pass"},),
        rationale=("test artifact write",),
    )
    path = synthesizer.write_artifact(result)
    assert Path(path).exists()


# ---------------------------------------------------------------------------
# OperationPlanner fallback integration tests
# ---------------------------------------------------------------------------

def test_operation_planner_uses_dynamic_fallback(tmp_path: Path) -> None:
    """Math: the planner should fall through to dynamic synthesis when no
    hardcoded rule matches."""
    workspace = _create_workspace(tmp_path)
    state_root = workspace / "state"
    state_root.mkdir()

    planner = OperationPlanner(workspace, state_root)
    proposal = {
        "proposal_id": "test_fallback",
        "objective": "Integrate gap_task_planner capability module",
        "files": ("C_AGI/c_agi/operator.py", "C_AGI/tests/test_operator.py"),
        "payload": {"task_payload": {"module": "gap_task_planner"}},
    }
    proof = {"status": "bounded"}
    result = planner.plan(proposal, proof)

    # Should have produced operations via dynamic synthesis
    assert len(result.operations) > 0, (
        f"Expected dynamic synthesis to produce operations, got rationale: {result.rationale}"
    )
    assert "dynamic" in " ".join(result.rationale).lower() or "capability" in " ".join(result.rationale).lower()


def test_operation_planner_hardcoded_still_works(tmp_path: Path) -> None:
    """Math: hardcoded capability rules should still fire before fallback."""
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    state_root = workspace / "state"
    state_root.mkdir()

    planner = OperationPlanner(workspace, state_root)
    proposal = {
        "proposal_id": "test_hardcoded",
        "objective": "test",
        "files": (),
        "payload": {"task_payload": {"module": "operation_planner"}},
    }
    proof = {"status": "bounded"}
    result = planner.plan(proposal, proof)

    # Hardcoded rule should fire for operation_planner module
    assert result.status == "bounded"
    assert any("capability" in str(r) for r in result.rationale)
