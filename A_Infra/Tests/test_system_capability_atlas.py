from __future__ import annotations

"""Tests for the public-safe system capability atlas.

Math: the atlas is valid when the workspace projection preserves public symbol
geometry and counts private coordinates without publishing private names.
"""

import json
from pathlib import Path

from system_capability_atlas import build_system_capability_atlas, digest_payload, write_system_capability_atlas


def _write(path: Path, text: str) -> None:
    # Math: fixture files are finite source coordinates in the workspace graph.
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_atlas_indexes_public_python_symbols_and_subsystems(tmp_path: Path) -> None:
    """Public Python files should expose classes/functions and subsystem tags."""
    project = tmp_path / "project"
    _write(
        project / "A_Infra" / "demo_capability.py",
        "\n".join(
            [
                "class DemoCapability:",
                "    def run(self, value, *, scale=1):",
                "        return value * scale",
                "",
                "def build_demo(value):",
                "    return DemoCapability().run(value)",
            ]
        ),
    )
    _write(project / "A_Infra" / "VIRTUAL_LAYER_NODE.md", "# Virtual Layer Node\n## Agent Contract\n")

    atlas = build_system_capability_atlas(project)
    assert atlas["scan_summary"]["file_count"] == 2
    assert atlas["source_surface_count"] == 2

    source = next(row for row in atlas["source_surfaces"] if row["source_ref"] == "A_Infra/demo_capability.py")
    symbols = source["python_surface"]["symbols"]
    assert any(symbol["kind"] == "class" and symbol["name"] == "DemoCapability" for symbol in symbols)
    assert any(symbol["kind"] == "function" and symbol["name"] == "build_demo" for symbol in symbols)
    assert "agent" in next(row for row in atlas["subsystems"] if row["subsystem"] == "A_Infra")["dominant_tags"]


def test_atlas_counts_private_coordinates_without_publishing_names(tmp_path: Path) -> None:
    """Private/sensitive paths should affect counts but not public source rows."""
    project = tmp_path / "project"
    _write(project / "A_Infra" / "public.py", "def visible():\n    return 1\n")
    _write(project / "_private_ops" / "operator_notes.md", "# private notes\n")
    _write(project / "Coinbase" / "cdp_api_key_probe.py", "def should_not_publish():\n    return 2\n")

    atlas = build_system_capability_atlas(project)
    combined = json.dumps(atlas, sort_keys=True)
    assert atlas["scan_summary"]["private_file_count"] == 2
    assert "operator_notes.md" not in combined
    assert "cdp_api_key_probe.py" not in combined
    assert "should_not_publish" not in combined
    assert "A_Infra/public.py" in combined


def test_write_atlas_digest_matches_recomputed_public_basis(tmp_path: Path) -> None:
    """Writing the atlas should preserve the digest reported by the builder."""
    project = tmp_path / "project"
    _write(project / "RAI" / "rai" / "kernel.py", "def evolve(seed, steps=1):\n    return seed + steps\n")
    output = tmp_path / "public" / "system" / "capability_atlas.json"

    atlas = write_system_capability_atlas(project, output)
    loaded = json.loads(output.read_text(encoding="utf-8"))
    expected = digest_payload(
        {
            "schema": loaded["schema"],
            "generated_at": loaded["generated_at"],
            "public_safe": loaded["public_safe"],
            "scan_summary": loaded["scan_summary"],
            "subsystems": loaded["subsystems"],
            "runtime_capability_digest": loaded["runtime_capabilities"].get("capability_basis_digest", ""),
            "source_surface_digests": [row.get("file_digest", "") for row in loaded["source_surfaces"]],
        },
        size=32,
    )
    assert loaded["atlas_digest"] == atlas["atlas_digest"] == expected
