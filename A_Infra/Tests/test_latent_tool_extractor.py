"""Tests for the latent tool extractor.

Math: each test verifies one predicate of the public projection:
  - JSON parse safety
  - no secret/path leakage
  - digest reproducibility
  - test fixture validity
  - MCP descriptor format compliance
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from latent_tool_extractor import (
    ArtifactBundle,
    classify_csv,
    classify_json,
    classify_surface,
    content_hash,
    generate_artifact_bundle,
    generate_preview,
    generate_proof,
    infer_field_type,
    infer_schema,
    write_artifact_bundle,
)


SAMPLE_CSV = """name,population,province,latitude,longitude
Toronto,2731571,Ontario,43.6532,-79.3832
Montreal,1704694,Quebec,45.5017,-73.5673
Vancouver,631486,British Columbia,49.2827,-123.1207
Calgary,1239220,Alberta,51.0447,-114.0719
Ottawa,934243,Ontario,45.4215,-75.6972
"""

SAMPLE_JSON = json.dumps([
    {"id": 1, "name": "Widget A", "price": 9.99, "category": "hardware"},
    {"id": 2, "name": "Widget B", "price": 14.50, "category": "software"},
    {"id": 3, "name": "Widget C", "price": 7.25, "category": "hardware"},
])


class TestClassification:
    def test_classify_csv(self):
        result = classify_csv(SAMPLE_CSV, source="cities.csv")
        assert result.surface_type == "csv"
        assert result.can_convert is True
        assert "name" in result.field_names
        assert "population" in result.field_names
        assert result.row_count >= 5
        assert len(result.sample_rows) == 5
        assert result.confidence > 0.0

    def test_classify_json(self):
        result = classify_json(SAMPLE_JSON, source="widgets.json")
        assert result.surface_type == "json"
        assert result.can_convert is True
        assert "id" in result.field_names
        assert "name" in result.field_names
        assert result.row_count == 3

    def test_auto_detect_csv(self):
        result = classify_surface(SAMPLE_CSV, source="data.csv")
        assert result.surface_type == "csv"
        assert result.can_convert is True

    def test_auto_detect_json(self):
        result = classify_surface(SAMPLE_JSON, source="data.json")
        assert result.surface_type == "json"
        assert result.can_convert is True

    def test_unknown_surface(self):
        result = classify_surface("just some random text", source="random.txt")
        assert result.can_convert is False


class TestSchemaInference:
    def test_infer_field_type_string(self):
        assert infer_field_type(["a", "b", "c"]) == "string"

    def test_infer_field_type_number(self):
        assert infer_field_type([1.0, 2.5, 3.7]) == "number"

    def test_infer_field_type_integer(self):
        assert infer_field_type([1, 2, 3]) == "integer"

    def test_infer_schema_csv(self):
        classification = classify_csv(SAMPLE_CSV)
        schema = infer_schema(classification)
        assert "$schema" in schema
        assert schema["type"] == "array"
        items = schema.get("items", {})
        assert "properties" in items
        assert "name" in items["properties"]


class TestArtifactBundle:
    def test_generate_csv_bundle(self):
        bundle = generate_artifact_bundle(
            content=SAMPLE_CSV,
            source="canadian_cities.csv",
            name="Canadian Cities Dataset",
            description="Search and filter Canadian city data",
            intent="Filter Canadian cities by province, return normalized JSON",
            price="1.00",
        )
        assert bundle is not None
        assert bundle.artifact_id.startswith("tool_")
        assert bundle.price == "1.00"
        assert bundle.artifact_hash
        assert bundle.proof["test_passed"] is True

    def test_generate_json_bundle(self):
        bundle = generate_artifact_bundle(
            content=SAMPLE_JSON,
            source="widgets.json",
            name="Widget Catalog",
            description="Search widget catalog",
            intent="Search and filter widgets by category",
            price="0.50",
            hint="json",
        )
        assert bundle is not None
        assert bundle.proof["test_passed"] is True

    def test_bundle_no_secrets(self):
        """Verify no secrets or local paths leak into the bundle."""
        bundle = generate_artifact_bundle(
            content=SAMPLE_CSV,
            source="test.csv",
            name="Test",
            description="Test",
            intent="Test",
        )
        assert bundle is not None
        serialized = json.dumps({
            "schema": bundle.schema,
            "mcp": bundle.mcp_descriptor,
            "openapi": bundle.openapi_spec,
            "proof": bundle.proof,
        })
        # No absolute paths
        assert "C:\\" not in serialized
        assert "Users\\" not in serialized
        # No sensitive keys
        assert "secret" not in serialized.lower()
        assert "bearer" not in serialized.lower()
        assert "password" not in serialized.lower()

    def test_proof_digest_reproducible(self):
        """Verify proof digest is deterministic."""
        bundle1 = generate_artifact_bundle(
            content=SAMPLE_CSV,
            source="test.csv",
            name="Test",
            description="Test",
            intent="Test",
        )
        bundle2 = generate_artifact_bundle(
            content=SAMPLE_CSV,
            source="test.csv",
            name="Test",
            description="Test",
            intent="Test",
        )
        assert bundle1 is not None and bundle2 is not None
        # Source hash should be identical
        assert bundle1.proof["source_hash"] == bundle2.proof["source_hash"]
        assert bundle1.proof["input_hash"] == bundle2.proof["input_hash"]

    def test_mcp_descriptor_format(self):
        bundle = generate_artifact_bundle(
            content=SAMPLE_CSV,
            source="test.csv",
            name="Test Tool",
            description="A test tool",
            intent="Test",
        )
        assert bundle is not None
        mcp = bundle.mcp_descriptor
        assert "name" in mcp
        assert "inputSchema" in mcp
        assert "outputSchema" in mcp
        assert mcp["inputSchema"]["type"] == "object"
        assert "query" in mcp["inputSchema"]["properties"]


class TestPreview:
    def test_preview_generation(self):
        bundle = generate_artifact_bundle(
            content=SAMPLE_CSV,
            source="test.csv",
            name="Test",
            description="Test",
            intent="Test",
        )
        assert bundle is not None
        preview = generate_preview(bundle)
        assert preview["can_convert"] is True
        assert preview["proof_available"] is True
        assert preview["artifact_id"] == bundle.artifact_id
        assert preview["unlock_price"] == bundle.price


class TestWriteBundle:
    def test_write_and_read(self, tmp_path: Path):
        bundle = generate_artifact_bundle(
            content=SAMPLE_CSV,
            source="test.csv",
            name="Test Write",
            description="Test",
            intent="Test",
        )
        assert bundle is not None
        paths = write_artifact_bundle(bundle, tmp_path)

        # All expected files exist
        for name in ("schema.json", "mcp-server.json", "openapi.json",
                      "test-input.json", "test-output.json", "proof.json",
                      "README.md", "artifact-hash.txt"):
            assert name in paths
            assert Path(paths[name]).exists()

        # All JSON files parse
        for name in ("schema.json", "mcp-server.json", "openapi.json",
                      "test-input.json", "test-output.json", "proof.json"):
            data = json.loads(Path(paths[name]).read_text(encoding="utf-8"))
            assert isinstance(data, dict)

        # Hash file matches
        hash_content = Path(paths["artifact-hash.txt"]).read_text(encoding="utf-8").strip()
        assert hash_content == bundle.artifact_hash

    def test_no_leaked_paths(self, tmp_path: Path):
        bundle = generate_artifact_bundle(
            content=SAMPLE_CSV,
            source="test.csv",
            name="Leak Test",
            description="Test",
            intent="Test",
        )
        assert bundle is not None
        paths = write_artifact_bundle(bundle, tmp_path)

        for name, path_str in paths.items():
            if name.endswith(".json"):
                content = Path(path_str).read_text(encoding="utf-8")
                assert "C:\\" not in content, f"Local path leaked in {name}"
                assert "/Users/" not in content, f"Local path leaked in {name}"


class TestContentHash:
    def test_deterministic(self):
        data = {"a": 1, "b": [2, 3]}
        h1 = content_hash(data)
        h2 = content_hash(data)
        assert h1 == h2

    def test_order_independent(self):
        h1 = content_hash({"b": 2, "a": 1})
        h2 = content_hash({"a": 1, "b": 2})
        assert h1 == h2
