from __future__ import annotations

"""Tests for the Cell-0 public signaling surface.

Math: a Cell-0 surface is valid when local evidence projects into public JSON
descriptors with digest-bound proofs/artifacts and no private local coordinates.
"""

import json
from pathlib import Path

from cell_surface import (
    CellSurfaceBuilder,
    build_cell_surface,
    collect_proof_rows,
    digest_payload,
    file_digest,
    read_json,
)


def _write_json(path: Path, payload: dict) -> None:
    # Math: fixture JSON files are finite local evidence coordinates.
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, sort_keys=True), encoding="utf-8")


def _fake_project(tmp_path: Path) -> Path:
    # Math: the fixture project reproduces the A_Infra/distribution and C_AGI
    # coordinate geometry without using production artifacts.
    project = tmp_path / "project"
    distribution = project / "A_Infra" / "distribution"
    distribution.mkdir(parents=True, exist_ok=True)

    proof = project / ".benchmarks" / "proofs" / "latest_summary.json"
    _write_json(
        proof,
        {
            "schema": "test.proof.v1",
            "status": "passed",
            "failed_count": 0,
            "passed_count": 3,
            "evidence_digest": "abc123",
        },
    )
    _write_json(
        distribution / "agent_product_manifest.json",
        {
            "schema": "intelligent_emulation.product_manifest.v1",
            "service": "Intelligent Emulation",
            "founder": {"name": "Kieran Vanderburgh", "email": "secret@example.test"},
            "product": {"primary_value": "deterministic receipt-backed emulated compute for agents"},
            "distribution": {
                "agent_contract": "/openapi.json",
                "mcp_server_path": "MCP/vl_mcp_server.py",
                "mcp_x402_manifest_tool": "vl__x402_manifest",
            },
            "evidence": {
                "fresh_proof": ".benchmarks/proofs/latest_summary.json",
                "missing_proof": ".benchmarks/proofs/missing_summary.json",
                "local_secret_path": r"C:\\Users\\kross\\secret\\cdp_api_key.json",
            },
            "pricing": {"x402": {"manifest_route": "/v1/x402/manifest"}},
        },
    )
    _write_json(
        distribution / "agent_market_deployment_packet.json",
        {
            "schema": "intelligent_emulation.agent_market_deployment_packet.v1",
            "environment": {"required_secret_or_file": {"VL_X402_CDP_KEY_FILE": "coinbase/key.json"}},
            "proof_gates": {"proof": {"latest_summary": ".benchmarks/proofs/latest_summary.json"}},
        },
    )
    _write_json(distribution / "funding_proof_manifest.json", {"schema": "funding.test", "support_url": "https://example.test"})
    _write_json(distribution / "agent_goal_manifest.json", {"schema": "goal.test", "goal": "test cell"})

    cagi_state = project / "VL_Dev Folder" / "C_AGI" / "state"
    dataset_artifact = cagi_state / "dataset_shape_compression" / "datasetshape_test.dataset_shape_compression.json"
    _write_json(
        dataset_artifact,
        {
            "schema": "c_agi.dataset_shape_compression.v1",
            "artifact_id": "datasetshape_test",
            "dataset_id": "demo/dataset",
            "shape_atom_count": 2,
            "transform_count": 4,
        },
    )
    manifest_row = {
        "artifact_id": "datasetshape_test",
        "path": str(dataset_artifact),
        "schema": "c_agi.dataset_shape_compression.v1",
    }
    (cagi_state / "dataset_shape_compression_manifest.jsonl").write_text(json.dumps(manifest_row) + "\n", encoding="utf-8")
    return project


def test_cell_surface_writes_static_descriptors(tmp_path: Path) -> None:
    """Builder should emit the five public descriptors plus summary."""
    project = _fake_project(tmp_path)
    surface = build_cell_surface(project, output_root=tmp_path / "public")

    paths = surface.output_paths
    assert Path(paths["agent_card"]).exists()
    assert Path(paths["mcp_card"]).exists()
    assert Path(paths["proof_index"]).exists()
    assert Path(paths["artifact_index"]).exists()
    assert Path(paths["capability_atlas"]).exists()
    assert Path(paths["agent_continuity_architecture"]).exists()
    assert Path(paths["feed"]).exists()
    assert Path(paths["cells"]).exists()
    assert Path(paths["summary"]).exists()

    agent_card = read_json(Path(paths["agent_card"]))
    assert agent_card["cell_id"].startswith("cell0_")
    assert agent_card["proof_policy"]["proof_index_digest"] == surface.proof_index["index_digest"]
    assert agent_card["proof_policy"]["capability_atlas_digest"] == surface.capability_atlas["atlas_digest"]
    assert agent_card["proof_policy"]["agent_continuity_architecture_digest"] == surface.continuity_architecture["architecture_digest"]
    assert agent_card["interfaces"]["agent_continuity_architecture"] == "/system/agent_continuity_architecture.json"


def test_cell_surface_redacts_private_coordinates(tmp_path: Path) -> None:
    """Public descriptors should not expose local paths, emails, or key names."""
    project = _fake_project(tmp_path)
    surface = build_cell_surface(project, output_root=tmp_path / "public")

    combined = "\n".join(Path(path).read_text(encoding="utf-8") for path in surface.output_paths.values())
    assert "secret@example.test" not in combined
    assert "C:\\\\" not in combined
    assert "cdp_api_key" not in combined


def test_proof_rows_verify_digest_and_mark_missing_stale(tmp_path: Path) -> None:
    """Fresh proofs get exact_verified; missing proofs stay stale_evidence."""
    project = _fake_project(tmp_path)
    manifests = {
        "agent_product_manifest.json": read_json(project / "A_Infra" / "distribution" / "agent_product_manifest.json"),
        "agent_market_deployment_packet.json": read_json(project / "A_Infra" / "distribution" / "agent_market_deployment_packet.json"),
    }
    rows = collect_proof_rows(project, manifests, ttl_seconds=60 * 60)

    fresh = next(row for row in rows if row["source_ref"] == ".benchmarks/proofs/latest_summary.json")
    missing = next(row for row in rows if row["source_ref"] == ".benchmarks/proofs/missing_summary.json")

    assert fresh["claim_class"] == "exact_verified"
    assert fresh["file_digest"] == file_digest(project / ".benchmarks" / "proofs" / "latest_summary.json")
    assert missing["claim_class"] == "stale_evidence"
    assert missing["exists"] is False


def test_summary_digest_binds_descriptor_outputs(tmp_path: Path) -> None:
    """Summary digest should change if descriptor digest inputs change."""
    project = _fake_project(tmp_path)
    surface = CellSurfaceBuilder(project, output_root=tmp_path / "public").build_and_write()
    summary = read_json(Path(surface.output_paths["summary"]))

    expected = digest_payload(
        {
            key: summary[key]
            for key in (
                "schema",
                "generated_at",
                "agent_descriptor_digest",
                "mcp_descriptor_digest",
                "proof_index_digest",
                "artifact_index_digest",
                "capability_atlas_digest",
                "agent_continuity_architecture_digest",
                "feed_digest",
                "cells_graph_digest",
                "public_refs",
                "proof_count",
                "artifact_count",
                "source_surface_count",
                "runtime_capability_count",
            )
        },
        size=32,
    )
    assert summary["surface_digest"] == expected
