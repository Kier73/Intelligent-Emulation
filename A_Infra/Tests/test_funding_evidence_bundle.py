from __future__ import annotations

"""Tests for funding evidence bundle generation.

Math: a funding packet is valid when every required proof coordinate exists,
passes, and has its file digest recomputed into a public-safe bundle.
"""

import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent_machine_api import AgentMachineAPI
from funding_evidence_bundle import PROOF_COORDINATES, build_funding_evidence_bundle, collect_proof_references
from virtual_layer_service import ServiceSettings, service_manifest


def _write_summary(project_root: Path, relative: str, payload: dict) -> None:
    # Math: test proof summaries occupy the same coordinate basis as real runs.
    path = project_root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def _fake_project(tmp_path: Path) -> Path:
    # Math: a fake project root contains A_Infra plus .benchmarks, matching the
    # production path geometry without using production artifacts.
    project = tmp_path / "project"
    (project / "A_Infra" / "distribution").mkdir(parents=True)
    (project / "A_Infra" / "distribution" / "funding_proof_manifest.json").write_text(
        json.dumps({"support_url": "https://example.test/support"}),
        encoding="utf-8",
    )
    for index, relative in enumerate(PROOF_COORDINATES.values()):
        _write_summary(
            project,
            relative,
            {
                "status": "passed",
                "failed_count": 0,
                "passed_count": index + 1,
                "evidence_digest": f"digest-{index}",
            },
        )
    return project


def test_collect_proof_references_recomputes_file_digests(tmp_path: Path) -> None:
    """Every fake proof should be present, passed, and file-digested."""
    project = _fake_project(tmp_path)
    refs = collect_proof_references(project)

    assert len(refs) == len(PROOF_COORDINATES)
    assert all(ref["present"] for ref in refs)
    assert all(ref["passed"] for ref in refs)
    assert all(ref["file_digest"] for ref in refs)


def test_build_funding_bundle_writes_public_artifacts(tmp_path: Path) -> None:
    """Bundle generator should write local and public-safe artifacts."""
    project = _fake_project(tmp_path)
    summary = build_funding_evidence_bundle(
        project / "A_Infra",
        output_root=tmp_path / "bundle",
        distribution_dir=project / "A_Infra" / "distribution",
    )

    assert summary["failed_count"] == 0
    assert summary["status"] == "passed"
    assert summary["evidence_digest"] == summary["public_bundle"]["bundle_digest"]
    assert Path(summary["public_json_path"]).exists()
    assert Path(summary["public_markdown_path"]).exists()
    assert "local_path" not in Path(summary["public_json_path"]).read_text(encoding="utf-8")


def test_agent_api_exposes_funding_bundle(tmp_path: Path) -> None:
    """Agent API should expose funding.evidence_bundle with a proof receipt."""
    project = _fake_project(tmp_path)
    api = AgentMachineAPI(root=project / "A_Infra", state_root=tmp_path / "agent_state")
    ids = {item["capability_id"] for item in api.discover()["capabilities"]}
    assert "funding.evidence_bundle" in ids

    result = api.call(
        "funding.evidence_bundle",
        {
            "output_root": str(tmp_path / "api_bundle"),
            "distribution_dir": str(project / "A_Infra" / "distribution"),
        },
    )

    assert result["status"] == "modeled"
    assert result["receipt"]["proof"]["proven"] is True
    assert result["result"]["failed_count"] == 0


def test_service_manifest_exposes_funding_bundle(tmp_path: Path) -> None:
    """HTTP manifest should advertise the funding evidence route."""
    settings = ServiceSettings(root=ROOT, state_root=tmp_path / "state")
    manifest = service_manifest(settings)

    assert manifest["routes"]["funding_evidence_bundle"] == "/v1/call/funding.evidence_bundle"
