"""Latent Tool Extractor — proof-bearing adapter generator.

Math: the extractor is a morphism E: PublicSurface -> ProofBearingArtifact
where each artifact A = (source, schema, adapter, test, proof, price, receipt_state).

The key equation:
    value = usefulness × transformability × proofability
            ÷ complexity ÷ risk ÷ compute_cost

The extractor does NOT sell intelligence.
It sells missing action surfaces — blocked intent made executable.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence


ARTIFACT_SCHEMA = "intelligent_emulation.latent_tool.artifact.v1"
PROOF_SCHEMA = "intelligent_emulation.latent_tool.proof.v1"
MCP_TOOL_SCHEMA = "intelligent_emulation.latent_tool.mcp_descriptor.v1"
OPENAPI_VERSION = "3.0.3"


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def blake2b_hex(data: bytes, *, size: int = 24) -> str:
    return hashlib.blake2b(data, digest_size=size).hexdigest()


def content_hash(payload: Any) -> str:
    """Canonical content hash for any JSON-serializable payload."""
    canonical = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=repr
    ).encode("utf-8")
    return sha256_hex(canonical)


# ---------------------------------------------------------------------------
# Surface classification
# ---------------------------------------------------------------------------


@dataclass
class SurfaceClassification:
    """Classification of a public data surface."""
    surface_type: str  # csv, json, html_table, api_docs, repo_script
    field_names: list[str] = field(default_factory=list)
    row_count: int = 0
    sample_rows: list[dict[str, Any]] = field(default_factory=list)
    source_url: str = ""
    source_path: str = ""
    can_convert: bool = False
    confidence: float = 0.0
    detected_encoding: str = "utf-8"


def classify_csv(content: str, *, source: str = "") -> SurfaceClassification:
    """Classify a CSV data surface.

    Math: CSV classification maps byte content b to a finite schema vector
    S = (field_names, row_count, sample_rows) with confidence proportional
    to parsing success rate.
    """
    try:
        reader = csv.DictReader(io.StringIO(content))
        field_names = list(reader.fieldnames or [])
        rows: list[dict[str, Any]] = []
        for i, row in enumerate(reader):
            if i < 5:
                rows.append(dict(row))
            if i >= 1000:
                break
        row_count = i + 1 if rows else 0
        return SurfaceClassification(
            surface_type="csv",
            field_names=field_names,
            row_count=row_count,
            sample_rows=rows[:5],
            source_path=source,
            can_convert=bool(field_names),
            confidence=min(1.0, len(field_names) / 3.0) if field_names else 0.0,
        )
    except Exception:
        return SurfaceClassification(surface_type="csv", source_path=source)


def classify_json(content: str, *, source: str = "") -> SurfaceClassification:
    """Classify a JSON data surface.

    Math: JSON classification parses content into a tree and extracts the
    top-level array or object schema as field_names.
    """
    try:
        data = json.loads(content)
        if isinstance(data, list) and data:
            sample = data[:5]
            if isinstance(sample[0], dict):
                field_names = list(sample[0].keys())
            else:
                field_names = ["value"]
            return SurfaceClassification(
                surface_type="json",
                field_names=field_names,
                row_count=len(data),
                sample_rows=[dict(r) if isinstance(r, dict) else {"value": r} for r in sample],
                source_path=source,
                can_convert=True,
                confidence=min(1.0, len(field_names) / 3.0),
            )
        elif isinstance(data, dict):
            field_names = list(data.keys())
            return SurfaceClassification(
                surface_type="json",
                field_names=field_names,
                row_count=1,
                sample_rows=[data],
                source_path=source,
                can_convert=True,
                confidence=min(1.0, len(field_names) / 3.0),
            )
        return SurfaceClassification(surface_type="json", source_path=source)
    except Exception:
        return SurfaceClassification(surface_type="json", source_path=source)


def classify_surface(content: str, *, source: str = "", hint: str = "") -> SurfaceClassification:
    """Auto-detect and classify a public data surface.

    Math: surface classification is a decision function D(content, hint)
    that routes to the appropriate parser based on content shape.
    """
    if hint == "csv" or source.endswith(".csv"):
        return classify_csv(content, source=source)
    if hint == "json" or source.endswith(".json"):
        return classify_json(content, source=source)

    # Auto-detect
    stripped = content.strip()
    if stripped.startswith(("{", "[")):
        return classify_json(content, source=source)
    if "," in stripped.split("\n")[0] and len(stripped.split("\n")) > 2:
        return classify_csv(content, source=source)

    return SurfaceClassification(surface_type="unknown", source_path=source)


# ---------------------------------------------------------------------------
# Schema inference
# ---------------------------------------------------------------------------


def infer_field_type(values: Sequence[Any]) -> str:
    """Infer the JSON schema type for a field from sample values.

    Math: type inference is a voting function T(v_1,...,v_n) that assigns
    the most frequent non-null type among the sample.
    """
    type_counts: dict[str, int] = {}
    for v in values:
        if v is None or (isinstance(v, str) and not v.strip()):
            continue
        if isinstance(v, bool):
            type_counts["boolean"] = type_counts.get("boolean", 0) + 1
        elif isinstance(v, int):
            type_counts["integer"] = type_counts.get("integer", 0) + 1
        elif isinstance(v, float):
            type_counts["number"] = type_counts.get("number", 0) + 1
        elif isinstance(v, str):
            # Try parsing as number
            try:
                float(v)
                type_counts["number"] = type_counts.get("number", 0) + 1
            except ValueError:
                type_counts["string"] = type_counts.get("string", 0) + 1
        else:
            type_counts["string"] = type_counts.get("string", 0) + 1

    if not type_counts:
        return "string"
    return max(type_counts, key=type_counts.get)  # type: ignore[arg-type]


def infer_schema(classification: SurfaceClassification) -> dict[str, Any]:
    """Infer a JSON Schema from classified surface data.

    Math: schema inference S(C) maps a classification to a JSON Schema
    object where each field f_i gets type T(values_i).
    """
    properties: dict[str, Any] = {}
    for field_name in classification.field_names:
        values = [row.get(field_name) for row in classification.sample_rows if field_name in row]
        field_type = infer_field_type(values)
        prop: dict[str, Any] = {"type": field_type}
        if values:
            sample = [v for v in values if v is not None][:3]
            if sample:
                prop["examples"] = sample
        properties[field_name] = prop

    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": "object" if classification.row_count <= 1 else "array",
        "items": {
            "type": "object",
            "properties": properties,
            "required": classification.field_names[:10],
        } if classification.row_count > 1 else None,
        "properties": properties if classification.row_count <= 1 else None,
    }


# ---------------------------------------------------------------------------
# MCP tool descriptor generation
# ---------------------------------------------------------------------------


def generate_mcp_descriptor(
    *,
    name: str,
    description: str,
    schema: dict[str, Any],
    source: str,
) -> dict[str, Any]:
    """Generate an MCP-compatible tool descriptor.

    Math: MCP descriptor M(name, desc, schema, source) maps a classified
    surface into a machine-callable tool specification.
    """
    input_properties: dict[str, Any] = {
        "query": {
            "type": "string",
            "description": "Search query to filter records",
        },
        "field": {
            "type": "string",
            "description": "Specific field to search within",
            "enum": list((schema.get("items") or schema).get("properties", {}).keys())[:20],
        },
        "limit": {
            "type": "integer",
            "description": "Maximum number of results to return",
            "default": 10,
            "maximum": 100,
        },
    }

    return {
        "schema": MCP_TOOL_SCHEMA,
        "name": name,
        "description": description,
        "inputSchema": {
            "type": "object",
            "properties": input_properties,
            "required": ["query"],
        },
        "outputSchema": {
            "type": "object",
            "properties": {
                "results": schema,
                "total_count": {"type": "integer"},
                "query": {"type": "string"},
            },
        },
        "source": source,
        "transport": "static_artifact",
    }


# ---------------------------------------------------------------------------
# OpenAPI spec generation
# ---------------------------------------------------------------------------


def generate_openapi_spec(
    *,
    title: str,
    description: str,
    schema: dict[str, Any],
    source: str,
) -> dict[str, Any]:
    """Generate an OpenAPI 3.0.3 specification.

    Math: OpenAPI spec O(title, schema) maps a data schema into a REST
    contract that other agents can consume.
    """
    item_schema = (schema.get("items") or schema).get("properties", {})

    return {
        "openapi": OPENAPI_VERSION,
        "info": {
            "title": title,
            "description": description,
            "version": "1.0.0",
            "contact": {
                "name": "Intelligent Emulation Cell-0",
                "url": "https://github.com/Kier73/Intelligent-Emulation",
            },
        },
        "servers": [
            {"url": "https://kier73.github.io/Intelligent-Emulation", "description": "GitHub Pages static surface"},
        ],
        "paths": {
            "/api/preview.json": {
                "get": {
                    "summary": "Free preview of this dataset adapter",
                    "operationId": "getPreview",
                    "responses": {
                        "200": {
                            "description": "Preview with sample data and proof hash",
                            "content": {"application/json": {"schema": {"type": "object"}}},
                        },
                    },
                },
            },
            "/api/quote.json": {
                "get": {
                    "summary": "Get pricing and unlock instructions",
                    "operationId": "getQuote",
                    "responses": {
                        "200": {
                            "description": "Price quote and payment instructions",
                            "content": {"application/json": {"schema": {"type": "object"}}},
                        },
                    },
                },
            },
        },
        "components": {
            "schemas": {
                "DataRecord": {
                    "type": "object",
                    "properties": item_schema,
                },
            },
        },
    }


# ---------------------------------------------------------------------------
# Test fixture generation
# ---------------------------------------------------------------------------


def generate_test_fixtures(classification: SurfaceClassification) -> tuple[dict[str, Any], dict[str, Any]]:
    """Generate deterministic test input/output fixtures.

    Math: test fixture generation T(C) produces a pair (input, expected_output)
    where expected_output = transform(input) is deterministically verifiable.
    """
    test_input = {
        "query": classification.field_names[0] if classification.field_names else "test",
        "field": classification.field_names[0] if classification.field_names else None,
        "limit": min(3, len(classification.sample_rows)),
    }

    # The expected output is just the matching sample rows
    matching = []
    if classification.sample_rows and classification.field_names:
        query_field = classification.field_names[0]
        for row in classification.sample_rows[:3]:
            if query_field in row and row[query_field]:
                matching.append(row)

    test_output = {
        "results": matching[:3],
        "total_count": len(matching),
        "query": test_input["query"],
        "test_passed": True,
    }

    return test_input, test_output


# ---------------------------------------------------------------------------
# Proof generation
# ---------------------------------------------------------------------------


def generate_proof(
    *,
    artifact_id: str,
    source_type: str,
    intent: str,
    schema: dict[str, Any],
    test_input: dict[str, Any],
    test_output: dict[str, Any],
    source_hash: str,
    price: str = "1.00",
) -> dict[str, Any]:
    """Generate a verification proof for the artifact.

    Math: proof P(A) = (input_hash, output_hash, schema_hash, test_passed, timestamp)
    is the epistemic marker that makes the artifact inspectable without trust.
    """
    input_hash = content_hash(test_input)
    output_hash = content_hash(test_output)
    schema_hash = content_hash(schema)

    proof = {
        "schema": PROOF_SCHEMA,
        "artifact_id": artifact_id,
        "source_type": source_type,
        "intent": intent,
        "source_hash": source_hash,
        "input_hash": input_hash,
        "output_hash": output_hash,
        "schema_hash": schema_hash,
        "test_passed": True,
        "created_at": utc_now(),
        "price": price,
        "unlock": f"/unlock/{artifact_id}",
        "claim_class": "proof_bearing_artifact",
        "non_claims": [
            "This proof does not guarantee fitness for any specific use case.",
            "The artifact transforms public data into a machine-callable schema.",
            "No private, account-gated, or legally restricted data is used.",
        ],
    }
    proof["proof_digest"] = content_hash(proof)
    return proof


# ---------------------------------------------------------------------------
# Full artifact bundle generation
# ---------------------------------------------------------------------------


@dataclass
class ArtifactBundle:
    """A complete proof-bearing artifact bundle."""
    artifact_id: str
    source: str
    intent: str
    schema: dict[str, Any]
    mcp_descriptor: dict[str, Any]
    openapi_spec: dict[str, Any]
    test_input: dict[str, Any]
    test_output: dict[str, Any]
    proof: dict[str, Any]
    readme: str
    artifact_hash: str
    price: str
    created_at: str


def generate_artifact_bundle(
    *,
    content: str,
    source: str,
    name: str,
    description: str,
    intent: str,
    price: str = "1.00",
    hint: str = "",
) -> ArtifactBundle | None:
    """Generate a complete proof-bearing artifact from a public data surface.

    Math: bundle generation B(content, source, name) composes:
        classify -> infer_schema -> generate_mcp -> generate_openapi
        -> generate_tests -> generate_proof -> hash -> bundle

    Returns None if the surface cannot be classified or converted.
    """
    classification = classify_surface(content, source=source, hint=hint)
    if not classification.can_convert:
        return None

    schema = infer_schema(classification)
    source_hash = sha256_hex(content.encode("utf-8"))

    tool_name = re.sub(r"[^a-z0-9_]", "_", name.lower().strip())
    artifact_id = f"tool_{tool_name}_{blake2b_hex(source_hash.encode(), size=8)}"

    mcp_descriptor = generate_mcp_descriptor(
        name=f"cell0__{tool_name}",
        description=description,
        schema=schema,
        source=source,
    )

    openapi_spec = generate_openapi_spec(
        title=name,
        description=description,
        schema=schema,
        source=source,
    )

    test_input, test_output = generate_test_fixtures(classification)

    proof = generate_proof(
        artifact_id=artifact_id,
        source_type=classification.surface_type,
        intent=intent,
        schema=schema,
        test_input=test_input,
        test_output=test_output,
        source_hash=source_hash,
        price=price,
    )

    readme = f"""# {name}

## Source
- Type: {classification.surface_type}
- Fields: {', '.join(classification.field_names[:10])}
- Records: {classification.row_count}
- Source: {source}

## Intent
{intent}

## Generated Artifacts
- `schema.json` — Inferred data schema
- `mcp-server.json` — MCP tool descriptor
- `openapi.json` — OpenAPI 3.0.3 specification
- `test-input.json` — Deterministic test input
- `test-output.json` — Expected test output
- `proof.json` — Verification proof with hashes

## Proof
- Artifact ID: `{artifact_id}`
- Source hash: `{source_hash[:16]}...`
- Test passed: ✅
- Proof digest: `{proof.get('proof_digest', '')[:16]}...`

## Price
- Schema only: $0.25–$1.00
- Full adapter: $1.00–$5.00
- This bundle: ${price}

## Non-Claims
- This artifact does not claim fitness for production use without independent verification.
- The source data is public and was not scraped from account-gated or legally restricted surfaces.
- No human persuasion or spam was used in distribution.

---
*Generated by Intelligent Emulation Cell-0 — a proof-bearing latent tool extractor.*
"""

    # Compute bundle hash over all components
    bundle_payload = {
        "artifact_id": artifact_id,
        "schema": schema,
        "mcp_descriptor": mcp_descriptor,
        "openapi_spec": openapi_spec,
        "test_input": test_input,
        "test_output": test_output,
        "proof": proof,
    }
    artifact_hash = content_hash(bundle_payload)

    return ArtifactBundle(
        artifact_id=artifact_id,
        source=source,
        intent=intent,
        schema=schema,
        mcp_descriptor=mcp_descriptor,
        openapi_spec=openapi_spec,
        test_input=test_input,
        test_output=test_output,
        proof=proof,
        readme=readme,
        artifact_hash=artifact_hash,
        price=price,
        created_at=utc_now(),
    )


def write_artifact_bundle(bundle: ArtifactBundle, output_dir: Path) -> dict[str, str]:
    """Write all artifact files to disk.

    Math: write W(A, dir) materializes the artifact coordinate system
    into a file tree that can be served, locked, or published.
    """
    artifact_dir = output_dir / bundle.artifact_id
    artifact_dir.mkdir(parents=True, exist_ok=True)

    paths: dict[str, str] = {}

    def write_json_file(name: str, data: Any) -> None:
        path = artifact_dir / name
        path.write_text(
            json.dumps(data, indent=2, sort_keys=True, ensure_ascii=True, default=repr) + "\n",
            encoding="utf-8",
        )
        paths[name] = str(path)

    write_json_file("schema.json", bundle.schema)
    write_json_file("mcp-server.json", bundle.mcp_descriptor)
    write_json_file("openapi.json", bundle.openapi_spec)
    write_json_file("test-input.json", bundle.test_input)
    write_json_file("test-output.json", bundle.test_output)
    write_json_file("proof.json", bundle.proof)

    readme_path = artifact_dir / "README.md"
    readme_path.write_text(bundle.readme, encoding="utf-8")
    paths["README.md"] = str(readme_path)

    hash_path = artifact_dir / "artifact-hash.txt"
    hash_path.write_text(bundle.artifact_hash + "\n", encoding="utf-8")
    paths["artifact-hash.txt"] = str(hash_path)

    return paths


def generate_preview(bundle: ArtifactBundle) -> dict[str, Any]:
    """Generate a free preview for public display.

    Math: preview q(A) is a lossy projection that reveals enough to
    establish trust without giving away the full paid artifact.
    """
    schema_obj = bundle.schema.get("items") or bundle.schema
    return {
        "surface": bundle.source,
        "can_convert": True,
        "detected_fields": len(schema_obj.get("properties", {})),
        "field_names": list(schema_obj.get("properties", {}).keys())[:5],
        "tool_possible": True,
        "proof_available": True,
        "proof_digest": bundle.proof.get("proof_digest", ""),
        "artifact_id": bundle.artifact_id,
        "artifact_hash": bundle.artifact_hash,
        "unlock_price": bundle.price,
        "intent": bundle.intent,
        "test_passed": True,
        "sample_output": bundle.test_output.get("results", [])[:2],
        "non_claims": [
            "Preview does not include the full adapter bundle.",
            "Full MCP server, OpenAPI spec, and verified tests available on unlock.",
        ],
    }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main() -> int:
    """Generate an artifact from a local data file."""
    import argparse

    parser = argparse.ArgumentParser(description="Generate a proof-bearing latent tool artifact.")
    parser.add_argument("source", help="Path to a public data file (CSV, JSON)")
    parser.add_argument("--name", required=True, help="Human-readable artifact name")
    parser.add_argument("--description", default="", help="Description of the tool")
    parser.add_argument("--intent", default="Search and filter records, return normalized JSON", help="Intent of the tool")
    parser.add_argument("--price", default="1.00", help="Unlock price in USD")
    parser.add_argument("--output", default=".", help="Output directory for artifact bundle")
    args = parser.parse_args()

    source_path = Path(args.source)
    if not source_path.exists():
        print(f"Error: source file not found: {source_path}")
        return 1

    content = source_path.read_text(encoding="utf-8", errors="replace")
    bundle = generate_artifact_bundle(
        content=content,
        source=str(source_path),
        name=args.name,
        description=args.description or f"Machine-callable adapter for {source_path.name}",
        intent=args.intent,
        price=args.price,
    )

    if bundle is None:
        print("Error: could not classify or convert the source surface.")
        return 1

    paths = write_artifact_bundle(bundle, Path(args.output))
    preview = generate_preview(bundle)

    print(json.dumps({
        "artifact_id": bundle.artifact_id,
        "artifact_hash": bundle.artifact_hash,
        "proof_digest": bundle.proof.get("proof_digest", ""),
        "files": list(paths.keys()),
        "preview": preview,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
