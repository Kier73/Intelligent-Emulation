#!/usr/bin/env python3
"""Verify the pinned cross-repository byte n-gram release independently."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

from intelligent_emulation.byte_ngram_adapter import (
    BOS, EOS, ByteNGramPrior,
)

EXPECTED_TAG = "byte-lm-e5edbb3b-40d7184aae8a7537-9bf6f87a9b36f3cb"
EXPECTED_TRAINER_COMMIT = "e5edbb3b9771eb393a3d9e97d0cb1ba943094644"
EXPECTED_SOURCE_RUN = "52366522862"
EXPECTED_INPUT_DIGEST = "859ad928c1bed568846e210d79c027edb99d15698b07ff4543097973d1c5b400"


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def summarize_held_out(held_out: dict[str, dict]) -> dict:
    """Compare cross-repository held-out loss with a uniform byte baseline."""
    if not held_out:
        raise ValueError("held-out evaluation requires at least one document")
    token_count = sum(int(item["byte_count"]) + 1 for item in held_out.values())
    weighted_bits = sum(
        float(item["bits_per_token"]) * (int(item["byte_count"]) + 1)
        for item in held_out.values()
    ) / token_count
    uniform_bits = math.log2(258)
    better = sorted(name for name, item in held_out.items()
                    if float(item["bits_per_token"]) < uniform_bits)
    worse = sorted(name for name, item in held_out.items()
                   if float(item["bits_per_token"]) > uniform_bits)
    return {
        "document_count": len(held_out),
        "token_count_including_eos": token_count,
        "weighted_bits_per_token": weighted_bits,
        "uniform_bits_per_token": uniform_bits,
        "delta_bits_per_token_vs_uniform": weighted_bits - uniform_bits,
        "better_than_uniform_documents": better,
        "worse_than_uniform_documents": worse,
        "aggregate_better_than_uniform": weighted_bits < uniform_bits,
        "interpretation_status": "cross_repository_generalization_diagnostic_only",
    }


def verify_release(release_dir: Path, temp_root: Path, repo_root: Path) -> dict:
    sys.path.insert(0, str(temp_root))
    from tempsynth.byte_ngram import ByteNGramModel

    registry_path = release_dir / "model-registry-manifest.json"
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    _require(registry.get("schema") == "kier73.content-addressed-model-registry.v1",
             "unsupported model-registry schema")
    _require(registry.get("tag") == EXPECTED_TAG, "release tag mismatch")
    trainer = registry.get("trainer", {})
    _require(trainer.get("repository") == "Kier73/temp", "trainer repository mismatch")
    _require(trainer.get("commit") == EXPECTED_TRAINER_COMMIT, "trainer commit mismatch")
    _require(registry.get("training_state") == "integer_counts_only",
             "training state is not integer-count-only")
    _require(set(registry.get("accepted_corpora", [])) == {"readme", "exchange"},
             "accepted corpus set mismatch")
    source = registry.get("source_exchange_run", {})
    _require(source.get("repository") == "Kier73/In-Formation-Space", "source exchange repository mismatch")
    _require(str(source.get("run_id")) == EXPECTED_SOURCE_RUN, "source exchange run mismatch")
    _require(str(registry.get("input_artifact_digest")) == EXPECTED_INPUT_DIGEST,
             "source input artifact digest mismatch")

    histories = [
        [], [BOS], [BOS, 82], [BOS, 82, 69], [0, 1, 2, 3],
        [BOS, EOS], [BOS, 82, 69, 80],
    ]
    symbols = [0, 1, 10, 32, 65, 97, 255, BOS, EOS]
    documents = {
        "repository_readme": (repo_root / "README.md").read_bytes(),
        "byte_language_implementation": (
            repo_root / "intelligent_emulation" / "byte_language.py"
        ).read_bytes(),
        "emulation_tests": (repo_root / "tests" / "test_emulation_v2.py").read_bytes(),
    }
    _require(all(documents.values()), "held-out evaluation document is empty")

    models_report = {}
    expected_orders = {"readme": 2, "exchange": 3}
    for name in ("readme", "exchange"):
        item = registry["models"][name]
        filename = item["file"]
        _require(Path(filename).name == filename, f"{name} model filename is not a basename")
        payload = (release_dir / filename).read_bytes()
        file_digest = _sha256(payload)
        _require(file_digest == item["file_sha256"], f"{name} model file SHA-256 mismatch")
        model = ByteNGramPrior.from_json_bytes(payload)
        reference = ByteNGramModel.from_json_bytes(payload)
        _require(model.fingerprint == item["promoted_fingerprint"],
                 f"{name} promoted fingerprint mismatch")
        _require(model.fingerprint == reference.fingerprint,
                 f"{name} independent fingerprint mismatch")
        _require(model.manifest() == reference.manifest(),
                 f"{name} independent manifest mismatch")
        _require(model.order == item["promoted_order"], f"{name} promoted order mismatch")
        _require(model.order == expected_orders[name], f"{name} expected order mismatch")
        _require(item["promotion"] == "ACCEPTED", f"{name} corpus was not accepted")
        _require(item["candidate_fingerprint"] == item["promoted_fingerprint"],
                 f"{name} candidate/promoted fingerprint mismatch")

        probability_checks = 0
        for history in histories:
            for symbol in symbols:
                actual = model.probability(history, symbol)
                expected = reference.probability(history, symbol)
                _require(math.isclose(actual, expected, rel_tol=0.0, abs_tol=1e-15),
                         f"{name} probability parity failure")
                probability_checks += 1
            _require(model.predict_next(history) == reference.predict_next(history),
                     f"{name} greedy prediction parity failure")

        held_out = {}
        for label, document in documents.items():
            actual = model.bits_per_token(document)
            expected = reference.bits_per_token(document)
            _require(math.isclose(actual, expected, rel_tol=0.0, abs_tol=1e-15),
                     f"{name} held-out scoring parity failure for {label}")
            held_out[label] = {
                "byte_count": len(document),
                "bits_per_token": actual,
                "perplexity": 2.0 ** actual,
            }

        models_report[name] = {
            "order": model.order,
            "fingerprint": model.fingerprint,
            "file_sha256": file_digest,
            "probability_parity_checks": probability_checks,
            "held_out_file_evaluation": held_out,
            "cross_repository_generalization": summarize_held_out(held_out),
            "validation_gain_fraction": item["validation_gain_fraction"],
            "challenge_guard_ratio": item["challenge_guard_ratio"],
            "claim_boundary": model.claim_boundary,
        }

    return {
        "schema": "intelligent_emulation.byte_ngram_release_audit.v1",
        "status": "verified",
        "release_tag": registry["tag"],
        "trainer_commit": trainer["commit"],
        "source_exchange_run": EXPECTED_SOURCE_RUN,
        "source_peer_count": 28,
        "directed_exchange_count": 756,
        "input_artifact_digest": registry["input_artifact_digest"],
        "independent_reference": "Kier73/temp:tempsynth.byte_ngram.ByteNGramModel",
        "held_out_repository": "Kier73/Intelligent-Emulation",
        "held_out_documents": list(documents),
        "models": models_report,
        "semantic_verification": False,
        "all_integrity_checks_passed": True,
        "all_checks_passed": True,
        "quality_claim_boundary": (
            "all_checks_passed denotes provenance, digest, parity and held-out scoring integrity; "
            "cross_repository_generalization is a descriptive diagnostic, not a semantic correctness claim."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--release-dir", type=Path, required=True)
    parser.add_argument("--temp-root", type=Path, required=True)
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = verify_release(args.release_dir, args.temp_root, args.repo_root)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, sort_keys=True, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({
        "status": report["status"],
        "release_tag": report["release_tag"],
        "models": {
            name: {
                "order": item["order"],
                "fingerprint": item["fingerprint"],
                "probability_parity_checks": item["probability_parity_checks"],
                "cross_repository_generalization": item["cross_repository_generalization"],
            }
            for name, item in report["models"].items()
        },
        "all_checks_passed": report["all_checks_passed"],
    }, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
