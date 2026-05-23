from __future__ import annotations

"""Tests for the Cell-0 agent continuity architecture graph.

Math: the graph is valid when its nodes/edges form a digest-bound transform
chain from observation to byte encoding, law memory, procedural agent
production, public membrane, and economic selection without private paths.
"""

import json
from pathlib import Path

from agent_continuity_architecture import build_agent_continuity_architecture, write_agent_continuity_architecture


def _write(path: Path, text: str = "x") -> None:
    # Math: each fixture source is a finite byte support for digest-addressed
    # architecture coordinates.
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _fake_project(tmp_path: Path) -> Path:
    # Math: the fixture covers the product-space support set used by the real
    # continuity graph while staying independent of local workspace state.
    project = tmp_path / "project"
    for source_ref in (
        "VL_Continuity/VL_D.md",
        "RAI/rai/continuity_daemon.py",
        "RAI/rai/agent_handoff.py",
        "RAI/README.md",
        "RAI/rai/synthetic_factory.py",
        "RAI/rai/verifier.py",
        "General Bit Predict/living_atlas.py",
        "General Bit Predict/atlas_compiler.py",
        "A_Infra/byte_task_runtime.py",
        "A_Infra/bit_predict_expansion.py",
        "A_Infra/procedural_blueprint.py",
        "Procedural Architecture Generation/models/procedural_blt.py",
        "Procedural Architecture Generation/models/codon_io.py",
        "Procedural Architecture Generation/utils/hardware_math.py",
        "A_Infra/cell_surface.py",
        "A_Infra/cell0_exact_route_pulse.py",
        "x402/x402_gateway.py",
        "Autonomous Agent Economics and Stigmergy.md",
        "A_Infra/organism_loop.py",
        "A_Infra/funding_operations.py",
        "A_Infra/autonomous_revenue_router.py",
    ):
        _write(project / source_ref, text=f"# {source_ref}\n")
    return project


def test_continuity_architecture_links_core_agent_loop(tmp_path: Path) -> None:
    """The graph should expose the continuous agent-producing loop."""
    project = _fake_project(tmp_path)
    architecture = build_agent_continuity_architecture(project)

    node_ids = {node["node_id"] for node in architecture["nodes"]}
    edge_pairs = {(edge["from"], edge["to"]) for edge in architecture["edges"]}

    assert architecture["schema"] == "intelligent_emulation.agent_continuity_architecture.v1"
    assert architecture["node_count"] == 8
    assert architecture["edge_count"] == 8
    assert architecture["source_summary"]["missing_source_count"] == 0
    assert "rai.recursive_continuity" in node_ids
    assert "gbp.living_atlas" in node_ids
    assert "procedural.agent_model_factory" in node_ids
    assert ("procedural.agent_model_factory", "rai.recursive_continuity") in edge_pairs
    assert architecture["architecture_digest"]


def test_continuity_architecture_is_public_safe(tmp_path: Path) -> None:
    """The descriptor should publish relative refs, not local paths or secrets."""
    project = _fake_project(tmp_path)
    architecture = build_agent_continuity_architecture(project)
    combined = json.dumps(architecture, sort_keys=True)

    assert "C:\\\\" not in combined
    assert str(tmp_path) not in combined
    assert "secret@example" not in combined.lower()
    assert "cdp_api_key" not in combined.lower()
    assert "bearer " not in combined.lower()
    assert "private_key" not in combined.lower()


def test_write_continuity_architecture_round_trips_digest(tmp_path: Path) -> None:
    """Writing should preserve the generated architecture digest."""
    project = _fake_project(tmp_path)
    output = tmp_path / "public" / "system" / "agent_continuity_architecture.json"
    architecture = write_agent_continuity_architecture(project, output_path=output)
    loaded = json.loads(output.read_text(encoding="utf-8"))

    assert loaded["architecture_digest"] == architecture["architecture_digest"]
    assert loaded["loop"]["agent_production_rule"].startswith("agent_candidate")
