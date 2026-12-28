from __future__ import annotations

"""Validate and publish a content-addressed TEMP → Intelligent Emulation receipt."""

import argparse
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path
from typing import Any, Mapping


RECEIPT_SCHEMA = "kier73.cross-repo-capability-receipt.v1"
PUBLICATION_SCHEMA = "kier73.capability-publication.v1"
CAPABILITY_ID = "tempsynth.boolean_anf_to_intelligent_emulation_genome"


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(
        value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _sha256(value: Any, label: str) -> None:
    _require(
        isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None,
        f"{label} must be a lowercase SHA-256 digest",
    )


def validate_receipt(
    receipt: Mapping[str, Any],
    *,
    repository: str,
    expected_temp_commit: str,
) -> None:
    """Fail closed unless the producer/consumer receipt records verified execution."""
    _require(receipt.get("schema") == RECEIPT_SCHEMA, "unsupported receipt schema")
    _require(receipt.get("capability_id") == CAPABILITY_ID, "unexpected capability identity")

    source = receipt.get("source")
    consumer = receipt.get("consumer")
    execution = receipt.get("execution")
    verification = receipt.get("verification")
    _require(all(isinstance(x, Mapping) for x in (source, consumer, execution, verification)),
             "receipt source, consumer, execution, and verification sections are required")

    _require(source.get("repository") == "Kier73/temp", "unexpected producer repository")
    _require(source.get("commit") == expected_temp_commit, "TEMP source commit is not the pinned revision")
    _require(source.get("revision_strength") == "strong", "source revision is not strong")
    _require(consumer.get("repository") == repository, "consumer repository mismatch")
    _require(consumer.get("operation") == "boolean_evidence_to_genome", "consumer operation mismatch")

    for field in ("address_fingerprint", "model_fingerprint", "envelope_fingerprint", "payload_sha256"):
        _sha256(source.get(field), f"source.{field}")

    _require(type(source.get("payload_bytes")) is int and source["payload_bytes"] > 0,
             "source payload byte count is invalid")
    dimension = consumer.get("dimension")
    domain_size = consumer.get("domain_size")
    _require(type(dimension) is int and 1 <= dimension <= 80, "consumer dimension is invalid")
    _require(domain_size == 1 << dimension, "consumer domain size does not match dimension")

    _require(execution.get("committed") is True, "Genome execution did not commit")
    _require(execution.get("if_match_on_every_range") is True,
             "revision precondition was not present on every range request")
    _require(type(execution.get("verified_samples")) is int and execution["verified_samples"] >= 1,
             "no independently checked Genome executions were recorded")
    _require(verification.get("heldout_passed") is True, "held-out source checks did not pass")
    _require(type(verification.get("heldout_count")) is int and verification["heldout_count"] >= 1,
             "no held-out source checks were recorded")
    _require(verification.get("independent_genome_execution") is True,
             "independent Genome execution is not recorded")
    _sha256(receipt.get("source", {}).get("envelope_fingerprint"), "envelope_fingerprint")


def publication_bundle(
    receipt: Mapping[str, Any],
    *,
    repository: str,
    run_id: str,
    run_attempt: str,
    workflow_commit: str,
) -> tuple[str, dict[str, Any], str]:
    """Create immutable release identity and manifest from canonical receipt bytes."""
    receipt_digest = hashlib.sha256(canonical_bytes(receipt)).hexdigest()
    tag = f"temp-anf-capability-{receipt_digest[:24]}"
    source = receipt["source"]
    consumer = receipt["consumer"]
    verification = receipt["verification"]
    manifest = {
        "schema": PUBLICATION_SCHEMA,
        "tag": tag,
        "capability_id": receipt["capability_id"],
        "receipt_sha256": receipt_digest,
        "receipt_file": "capability-receipt.json",
        "producer": {
            "repository": source["repository"],
            "commit": source["commit"],
            "evidence_schema": source["schema"],
            "source_revision": source["source_revision"],
            "address_fingerprint": source["address_fingerprint"],
            "model_fingerprint": source["model_fingerprint"],
            "envelope_fingerprint": source["envelope_fingerprint"],
        },
        "consumer": {
            "repository": consumer["repository"],
            "operation": consumer["operation"],
            "dimension": consumer["dimension"],
            "domain_size": consumer["domain_size"],
            "genome_system_id": consumer["genome_system_id"],
        },
        "verification": {
            "heldout_passed": verification["heldout_passed"],
            "heldout_count": verification["heldout_count"],
            "independent_genome_execution": verification["independent_genome_execution"],
            "verified_samples": receipt["execution"]["verified_samples"],
        },
        "publication_run": {
            "repository": repository,
            "run_id": run_id,
            "run_attempt": run_attempt,
            "workflow_commit": workflow_commit,
        },
        "limitations": list(receipt.get("limitations", [])),
        "trust_boundary": (
            "Content-addressed publication preserves receipt bytes and provenance; "
            "it is not a cryptographic attestation of the GitHub runner or an external source."
        ),
    }
    notes = (
        "# TEMP → Intelligent Emulation capability receipt\n\n"
        f"Capability: `{receipt['capability_id']}`\n\n"
        f"Receipt SHA-256: `{receipt_digest}`\n\n"
        f"Producer commit: `{source['commit']}`\n\n"
        f"Consumer: `{consumer['repository']}` / `{consumer['operation']}`\n\n"
        f"Held-out checks: {verification['heldout_count']} passed.\n\n"
        f"Genome executions: {receipt['execution']['verified_samples']} committed.\n\n"
        "The attached receipt records a deterministic synthetic TBOOL2 source transported "
        "through FileVisor's HTTP range parser. It is a reproducible integration result, "
        "not a claim about arbitrary external sources or a cryptographic runner attestation.\n"
    )
    return tag, manifest, notes


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()

    repository = os.environ["GITHUB_REPOSITORY"]
    expected_temp_commit = os.environ["TEMP_SYNTHESIS_COMMIT"]
    run_id = os.environ["GITHUB_RUN_ID"]
    run_attempt = os.environ["GITHUB_RUN_ATTEMPT"]
    workflow_commit = os.environ["GITHUB_SHA"]

    receipt = json.loads(args.receipt.read_text(encoding="utf-8"))
    validate_receipt(
        receipt,
        repository=repository,
        expected_temp_commit=expected_temp_commit,
    )
    tag, manifest, notes = publication_bundle(
        receipt,
        repository=repository,
        run_id=run_id,
        run_attempt=run_attempt,
        workflow_commit=workflow_commit,
    )

    args.output_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = args.output_dir / "capability-manifest.json"
    notes_path = args.output_dir / "release-notes.md"
    manifest_path.write_text(
        json.dumps(manifest, sort_keys=True, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    notes_path.write_text(notes, encoding="utf-8")

    existing = subprocess.run(
        ["gh", "release", "view", tag, "--repo", repository],
        capture_output=True,
        text=True,
    )
    if existing.returncode == 0:
        print(f"Content-addressed capability release already exists: {tag}")
        return

    subprocess.run(
        [
            "gh", "release", "create", tag,
            str(args.receipt), str(manifest_path),
            "--repo", repository,
            "--title", f"TEMP ANF capability {tag}",
            "--notes-file", str(notes_path),
            "--target", workflow_commit,
        ],
        check=True,
    )
    print(f"Published verified capability receipt: {tag}")


if __name__ == "__main__":
    main()
