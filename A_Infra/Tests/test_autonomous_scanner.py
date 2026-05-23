"""Tests for the autonomous scanner module.

Math: verifies the latent-value scoring function:
    score = (usefulness × transformability × proofability × agent_demand × low_friction)
          / (complexity × max(legal_risk, 0.01) × max(compute_cost, 0.01))
and the safety predicate S(t) = 1.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from autonomous_scanner import (
    ScanTarget,
    compute_latent_value_score,
    get_builtin_targets,
    run_scan,
    safety_check,
)


class TestScannerScoring:
    def test_scoring_formula(self):
        # A perfectly scored target
        target = ScanTarget(
            url="https://example.com/data.csv",
            name="Test",
            surface_type="csv",
            usefulness=1.0,
            transformability=1.0,
            proofability=1.0,
            agent_demand=1.0,
            low_friction=1.0,
            complexity=1.0,
            legal_risk=1.0,
            compute_cost=1.0,
        )
        # score = (1.0*1.0*1.0*1.0*1.0) / (1.0*1.0*1.0) = 1.0
        assert abs(compute_latent_value_score(target) - 1.0) < 1e-9

    def test_scoring_floor_limits(self):
        # Verify that max(legal_risk, 0.01) and max(compute_cost, 0.01) prevent division by zero
        target = ScanTarget(
            url="https://example.com/data.csv",
            name="Test",
            surface_type="csv",
            usefulness=1.0,
            transformability=1.0,
            proofability=1.0,
            agent_demand=1.0,
            low_friction=1.0,
            complexity=1.0,
            legal_risk=0.0,
            compute_cost=0.0,
        )
        # score = 1.0 / (1.0 * 0.01 * 0.01) = 1.0 / 0.0001 = 10000.0
        assert abs(compute_latent_value_score(target) - 10000.0) < 1e-9


class TestScannerSafety:
    def test_safe_target(self):
        target = ScanTarget(
            url="https://open.canada.ca/dataset.csv",
            name="Safe Dataset",
            surface_type="csv",
            requires_account=False,
            requires_scraping=False,
            legal_risk=0.01,
        )
        safe, reason = safety_check(target)
        assert safe is True
        assert reason == "safe"

    def test_unsafe_blocked_domain(self):
        target = ScanTarget(
            url="https://linkedin.com/some-profile",
            name="Blocked",
            surface_type="csv",
        )
        safe, reason = safety_check(target)
        assert safe is False
        assert "blocked_domain" in reason

    def test_unsafe_requires_account(self):
        target = ScanTarget(
            url="https://example.com/data.csv",
            name="Private",
            surface_type="csv",
            requires_account=True,
        )
        safe, reason = safety_check(target)
        assert safe is False
        assert reason == "requires_account"

    def test_unsafe_high_legal_risk(self):
        target = ScanTarget(
            url="https://example.com/data.csv",
            name="Risky",
            surface_type="csv",
            legal_risk=0.6,
        )
        safe, reason = safety_check(target)
        assert safe is False
        assert reason == "high_legal_risk"


class TestScannerSweep:
    def test_builtin_targets(self):
        targets = get_builtin_targets()
        assert len(targets) > 0
        for t in targets:
            assert t.scan_id.startswith("scan_")
            assert t.score > 0

    def test_run_scan_sorting(self):
        t1 = ScanTarget(
            url="https://example.com/t1.csv",
            name="Low Score",
            surface_type="csv",
            usefulness=0.1,
            transformability=0.1,
            proofability=0.1,
            agent_demand=0.1,
            low_friction=0.1,
            complexity=1.0,
            legal_risk=0.1,
            compute_cost=0.1,
        )
        t2 = ScanTarget(
            url="https://example.com/t2.csv",
            name="High Score",
            surface_type="csv",
            usefulness=0.9,
            transformability=0.9,
            proofability=0.9,
            agent_demand=0.9,
            low_friction=0.9,
            complexity=0.1,
            legal_risk=0.01,
            compute_cost=0.01,
        )
        result = run_scan([t1, t2])
        assert len(result.candidates) == 2
        # High score should be first
        assert result.candidates[0].name == "High Score"
        assert result.candidates[1].name == "Low Score"
        assert result.candidates[0].score > result.candidates[1].score
