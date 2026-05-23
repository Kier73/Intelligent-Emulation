"""Tests for the organism loop and ledger modules.

Math: verifies the discrete dynamical system:
    S_(t+1) = M(O(S_t))
and ledger monotonically growing properties.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from autonomous_scanner import ScanTarget
from mutation_engine import StrategyState
from organism_loop import Ledger, LedgerEntry, OrganismLoop, OrganismState


class TestLedger:
    def test_ledger_append_and_load(self, tmp_path: Path):
        ledger_file = tmp_path / "ledger.jsonl"
        ledger = Ledger(ledger_file)
        assert len(ledger.entries) == 0

        entry1 = LedgerEntry(
            timestamp="2026-05-22T23:00:00Z",
            event_type="scan_completed",
            details={"candidate_count": 10},
        )
        ledger.append(entry1)
        assert len(ledger.entries) == 1
        assert ledger.count_by_type("scan_completed") == 1

        entry2 = LedgerEntry(
            timestamp="2026-05-22T23:01:00Z",
            event_type="payment_received",
            artifact_id="tool_test",
            details={"amount": "1.00"},
        )
        ledger.append(entry2)
        assert len(ledger.entries) == 2
        assert ledger.has_metabolic_closure() is True

        # Reload ledger from file
        ledger_reloaded = Ledger(ledger_file)
        assert len(ledger_reloaded.entries) == 2
        assert ledger_reloaded.entries[0].event_type == "scan_completed"
        assert ledger_reloaded.entries[1].event_type == "payment_received"
        assert ledger_reloaded.has_metabolic_closure() is True


class TestSuccessLadder:
    def test_update_level_sequence(self, tmp_path: Path):
        ledger_file = tmp_path / "ledger.jsonl"
        ledger = Ledger(ledger_file)
        state = OrganismState()

        # Level 0 (no artifacts)
        state.update_level(ledger)
        assert state.level == 0

        # Level 1 (artifact generated)
        state.artifacts_generated = 1
        state.update_level(ledger)
        assert state.level == 1

        # Level 2 (proof published)
        state.proofs_published = 1
        state.update_level(ledger)
        assert state.level == 2

        # Level 3 (preview exposed)
        state.previews_exposed = 1
        state.update_level(ledger)
        assert state.level == 3

        # Level 4 (payment received / attempt logged)
        state.payments_received = 1
        state.update_level(ledger)
        assert state.level == 4

        # Level 5 (metabolic closure achieved)
        state.metabolic_closure = True
        state.update_level(ledger)
        assert state.level == 5


class TestOrganismLoopCycle:
    def test_organism_loop_run_cycle(self, tmp_path: Path):
        # We need a project root directory structure
        project_root = tmp_path / "project"
        project_root.mkdir()
        (project_root / "A_Infra").mkdir()

        # Let's mock a scan target
        target_url = "https://www.bankofcanada.ca/valet/observations/group/FX_RATES_DAILY/json"
        test_content = {
            target_url: json.dumps([
                {"date": "2026-05-22", "FXUSDCAD": "1.36"}
            ])
        }

        loop = OrganismLoop(
            project_root=project_root,
            ledger_path=project_root / "A_Infra" / "ledger.jsonl",
            artifacts_dir=project_root / "docs" / "artifacts",
            max_artifacts_per_cycle=1,
        )

        # Mock observe to return our specific target
        mock_target = ScanTarget(
            url=target_url,
            name="Bank of Canada FX Rates",
            surface_type="json",
            usefulness=0.9,
            transformability=0.95,
            proofability=0.95,
            agent_demand=0.8,
            low_friction=0.95,
            complexity=0.2,
            compute_cost=0.05,
            legal_risk=0.01,
        )
        loop.observe = lambda: [mock_target]

        # Run one cycle with test content
        summary = loop.run_cycle(test_content=test_content)
        assert summary["cycle"] == 1
        # The target "Bank of Canada FX Rates" has high ranking and matches our test_content
        assert len(summary["artifacts_this_cycle"]) == 1
        assert summary["total_artifacts"] == 1
        assert summary["total_proofs"] == 1
        assert summary["level"] == 3  # Previews exposed

        # Verify artifact files were written
        artifact_id = summary["artifacts_this_cycle"][0]
        artifact_dir = project_root / "docs" / "artifacts" / artifact_id
        assert (artifact_dir / "schema.json").exists()
        assert (artifact_dir / "proof.json").exists()
        assert (artifact_dir / "preview.json").exists()

        # Run another cycle without new test content — should trigger mutation
        summary2 = loop.run_cycle(test_content={})
        assert summary2["cycle"] == 2
        assert summary2["mutations"] == 2
        assert float(summary2["strategy"]["price"]) < 1.00
