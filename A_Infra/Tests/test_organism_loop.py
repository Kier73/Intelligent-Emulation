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

        # A bare payment event is only a claim, not metabolic closure.
        ledger.append(LedgerEntry(
            timestamp="2026-05-22T23:01:00Z",
            event_type="payment_received",
            artifact_id="tool_test",
            details={"amount": "1.00"},
        ))
        assert len(ledger.entries) == 2
        assert ledger.has_metabolic_closure() is False

        proof_digest = "a" * 64
        ledger.append(LedgerEntry(
            timestamp="2026-05-22T23:02:00Z",
            event_type="artifact_generated",
            artifact_id="tool_test",
            details={"proof_digest": proof_digest},
        ))
        ledger.append(LedgerEntry(
            timestamp="2026-05-22T23:03:00Z",
            event_type="proof_published",
            artifact_id="tool_test",
            details={"proof_digest": proof_digest},
        ))
        ledger.append(LedgerEntry(
            timestamp="2026-05-22T23:04:00Z",
            event_type="payment_received",
            artifact_id="tool_test",
            details={
                "amount": "1.00",
                "verified": True,
                "payment_id": "payment-1",
                "proof_digest": proof_digest,
                "verification_receipt_digest": "b" * 64,
            },
        ))
        assert ledger.has_metabolic_closure() is True

        # Reload ledger from file and re-verify the proof-linked closure.
        ledger_reloaded = Ledger(ledger_file)
        assert len(ledger_reloaded.entries) == 5
        assert ledger_reloaded.entries[0].event_type == "scan_completed"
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

        # Level 4 (payment claim / attempt logged)
        state.payment_claims = 1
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


class TestPaymentEvidenceBoundary:
    def test_unverified_payment_file_is_claim_only_and_idempotent(self, tmp_path: Path):
        project_root = tmp_path / "project"
        payment_dir = project_root / "A_Infra" / "distribution" / "cell_surface" / "public" / "payments"
        payment_dir.mkdir(parents=True)
        (payment_dir / "claim.json").write_text(
            json.dumps({"artifact_id": "artifact-1", "amount": "2.50"}),
            encoding="utf-8",
        )
        loop = OrganismLoop(
            project_root=project_root,
            ledger_path=project_root / "ledger.jsonl",
            artifacts_dir=project_root / "artifacts",
        )

        events = loop.check_events()
        payment_events = [event for event in events if event["type"] in {"payment_claimed", "payment_received"}]
        assert len(payment_events) == 1
        assert payment_events[0]["type"] == "payment_claimed"
        loop.process_events(events)
        loop.process_events(events)

        assert loop.state.payment_claims == 1
        assert loop.state.payments_received == 0
        assert loop.state.metabolic_closure is False
        assert loop.ledger.has_metabolic_closure() is False

    def test_verified_payment_requires_matching_published_proof(self, tmp_path: Path):
        project_root = tmp_path / "project"
        payment_dir = project_root / "A_Infra" / "distribution" / "cell_surface" / "public" / "payments"
        payment_dir.mkdir(parents=True)
        (payment_dir / "claim.json").write_text(
            json.dumps({"artifact_id": "artifact-1", "amount": "2.50"}),
            encoding="utf-8",
        )
        proof_digest = "a" * 64
        loop = OrganismLoop(
            project_root=project_root,
            ledger_path=project_root / "ledger.jsonl",
            artifacts_dir=project_root / "artifacts",
            payment_verifier=lambda data: {
                "verified": True,
                "payment_id": "payment-1",
                "proof_digest": proof_digest,
                "receipt_digest": "b" * 64,
                "provider": "test-verifier",
            },
        )
        loop.ledger.append(LedgerEntry(
            timestamp="2026-05-22T23:00:00Z",
            event_type="artifact_generated",
            artifact_id="artifact-1",
            details={"proof_digest": proof_digest},
        ))
        loop.ledger.append(LedgerEntry(
            timestamp="2026-05-22T23:01:00Z",
            event_type="proof_published",
            artifact_id="artifact-1",
            details={"proof_digest": proof_digest},
        ))

        loop.process_events(loop.check_events())
        assert loop.state.payments_received == 1
        assert loop.state.payment_claims == 0
        assert loop.state.metabolic_closure is True
        assert loop.ledger.has_metabolic_closure() is True

    def test_payment_verifier_with_wrong_proof_is_downgraded_to_claim(self, tmp_path: Path):
        project_root = tmp_path / "project"
        payment_dir = project_root / "A_Infra" / "distribution" / "cell_surface" / "public" / "payments"
        payment_dir.mkdir(parents=True)
        (payment_dir / "claim.json").write_text(
            json.dumps({"artifact_id": "artifact-1", "amount": "2.50"}),
            encoding="utf-8",
        )
        loop = OrganismLoop(
            project_root=project_root,
            ledger_path=project_root / "ledger.jsonl",
            artifacts_dir=project_root / "artifacts",
            payment_verifier=lambda data: {
                "verified": True,
                "payment_id": "payment-1",
                "proof_digest": "c" * 64,
                "receipt_digest": "b" * 64,
            },
        )
        loop.ledger.append(LedgerEntry(
            timestamp="2026-05-22T23:00:00Z",
            event_type="artifact_generated",
            artifact_id="artifact-1",
            details={"proof_digest": "a" * 64},
        ))
        loop.ledger.append(LedgerEntry(
            timestamp="2026-05-22T23:01:00Z",
            event_type="proof_published",
            artifact_id="artifact-1",
            details={"proof_digest": "a" * 64},
        ))

        loop.process_events(loop.check_events())
        assert loop.state.payment_claims == 1
        assert loop.state.payments_received == 0
        assert loop.state.metabolic_closure is False

    def test_corrupt_ledger_fails_closed_instead_of_silently_resetting(self, tmp_path: Path):
        ledger_file = tmp_path / "ledger.jsonl"
        ledger_file.write_text('{"timestamp":"ok","event_type":"scan_completed"}\n{broken\n', encoding="utf-8")
        with pytest.raises(RuntimeError, match="corrupt at line 2"):
            Ledger(ledger_file)

    def test_claim_can_be_upgraded_after_independent_verification(self, tmp_path: Path):
        project_root = tmp_path / "project"
        payment_dir = project_root / "A_Infra" / "distribution" / "cell_surface" / "public" / "payments"
        payment_dir.mkdir(parents=True)
        (payment_dir / "claim.json").write_text(
            json.dumps({"artifact_id": "artifact-1", "amount": "2.50"}),
            encoding="utf-8",
        )
        proof_digest = "a" * 64
        loop = OrganismLoop(
            project_root=project_root,
            ledger_path=project_root / "ledger.jsonl",
            artifacts_dir=project_root / "artifacts",
        )
        loop.ledger.append(LedgerEntry(
            timestamp="2026-05-22T23:00:00Z",
            event_type="artifact_generated",
            artifact_id="artifact-1",
            details={"proof_digest": proof_digest},
        ))
        loop.ledger.append(LedgerEntry(
            timestamp="2026-05-22T23:01:00Z",
            event_type="proof_published",
            artifact_id="artifact-1",
            details={"proof_digest": proof_digest},
        ))

        loop.process_events(loop.check_events())
        assert loop.state.payment_claims == 1
        assert loop.state.metabolic_closure is False

        loop.payment_verifier = lambda data: {
            "verified": True,
            "payment_id": "payment-1",
            "proof_digest": proof_digest,
            "receipt_digest": "b" * 64,
        }
        loop.process_events(loop.check_events())
        assert loop.state.payment_claims == 1
        assert loop.state.payments_received == 1
        assert loop.state.metabolic_closure is True
