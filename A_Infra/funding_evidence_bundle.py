from __future__ import annotations

"""Funding evidence bundle generator.

This module packages the current proof surface into a reproducible funding
packet. It verifies that referenced proof summaries exist, recomputes file
digests, preserves non-claims, and emits both local and public-safe artifacts.
"""

import argparse
import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence


SCHEMA = "intelligent_emulation.funding_evidence_bundle.v1"

PROOF_COORDINATES = {
    "reproducible_proof": ".benchmarks/reproducible_proof/latest_summary.json",
    "industry_scale": ".benchmarks/industry_scale/latest_summary.json",
    "nvidia_gpu": ".benchmarks/nvidia_gpu/latest_summary.json",
    "vl_navigation_advantage": ".benchmarks/vl_navigation_advantage/latest_summary.json",
    "vl_gpu_fabric": ".benchmarks/vl_gpu_fabric/latest_summary.json",
    "vl_fabric_byte_model": ".benchmarks/vl_fabric_byte_model/latest_summary.json",
    "opportunity_radar": ".benchmarks/opportunity_radar/latest_summary.json",
    "agent_usecase_lab": ".benchmarks/agent_usecase_lab/latest_summary.json",
    "institution_mission_lab": ".benchmarks/institution_mission_lab/latest_summary.json",
    "grand_challenge_lab": ".benchmarks/grand_challenge_lab/latest_summary.json",
}

NON_CLAIMS = [
    "Virtual parameter count is coordinate-space scale unless a proof ties it to behavior.",
    "Dense CUDA remains the physical baseline for ordinary dense kernels.",
    "The 10T MathByte surface is deterministic and addressable, not a fully trained 10T general assistant checkpoint.",
    "The GPU fabric's dense-equivalent TFLOPS is a coordinate-space marker, not measured physical throughput.",
    "The current ByteModels are concrete specialist byte predictors and adapter seeds, not general intelligence by themselves.",
]

FUNDING_MILESTONES = [
    {
        "milestone": "proof_packet_review",
        "budget": "zero_upfront",
        "deliverable": "reproducible local evidence bundle with all proof digests recomputed",
    },
    {
        "milestone": "cheap_public_demo",
        "budget": "sponsored or free-tier only",
        "deliverable": "host cheap proof endpoints only: discovery, receipts, route plan, WASM invoke, small emulation",
    },
    {
        "milestone": "trace_distillation_sprint",
        "budget": "first sponsorship or credit pack",
        "deliverable": "collect hardware/kernel traces and add FFT/NTT/attention/compression ByteModel families",
    },
    {
        "milestone": "agent_integration_partner",
        "budget": "paid integration",
        "deliverable": "one external agent framework calling VL receipts as a compute/proof substrate",
    },
]


def jsonable(value: Any) -> Any:
    # Math: JSON projection maps all local proof objects into finite public and
    # local bundle coordinates.
    if isinstance(value, Mapping):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(item) for item in value]
    if isinstance(value, set):
        return [jsonable(item) for item in sorted(value, key=repr)]
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, bytes):
        return value.hex()
    return value


def canonical_json(value: Any) -> str:
    # Math: canonical JSON J(x) is the bundle normal form used for digesting
    # proof references, public packets, and local summaries.
    return json.dumps(jsonable(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=repr)


def digest_payload(value: Any, *, size: int = 16) -> str:
    # Math: BLAKE2b(J(x)) maps finite bundle state to one reproducible address.
    return hashlib.blake2b(canonical_json(value).encode("utf-8"), digest_size=size).hexdigest()


def file_digest(path: Path, *, size: int = 24) -> str:
    # Math: file digest is BLAKE2b over raw bytes, proving a referenced summary
    # file is exactly the file included in the bundle.
    digest = hashlib.blake2b(digest_size=size)
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def utc_now() -> str:
    # Math: timestamps label bundle creation; public evidence digests are
    # computed from proof coordinates rather than wall-clock time.
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _run_id(profile: str) -> str:
    # Math: run id separates repeated bundle builds on disk.
    return f"{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}_{digest_payload({'profile': profile, 't': time.time_ns()}, size=4)}"


def project_root_from_workspace(workspace: str | Path) -> Path:
    # Math: A_Infra is the source coordinate; its parent is the full project
    # coordinate that contains .benchmarks and distribution artifacts.
    root = Path(workspace).resolve()
    return root.parent if root.name == "A_Infra" else root


def _read_json(path: Path) -> dict[str, Any]:
    # Math: funding bundle inputs are finite JSON summaries.
    return dict(json.loads(path.read_text(encoding="utf-8")))


def _failure_count(summary: Mapping[str, Any]) -> int:
    # Math: normalize different benchmark schemas to one failed-count scalar.
    for key in ("failed_count", "failed_call_count"):
        if key in summary:
            return int(summary.get(key) or 0)
    status = str(summary.get("status", "")).lower()
    return 0 if status in {"passed", "modeled", "ok"} else 1


def _passed_count(summary: Mapping[str, Any]) -> int:
    # Math: normalize different proof schemas to one passed-count scalar.
    for key in ("passed_count", "passed_call_count", "targets_met"):
        if key in summary:
            return int(summary.get(key) or 0)
    return 1 if _failure_count(summary) == 0 else 0


def _evidence_digest(summary: Mapping[str, Any]) -> str:
    # Math: choose the strongest functional digest exposed by the source proof.
    for key in ("evidence_digest", "functional_evidence_digest", "reproducibility_digest"):
        value = str(summary.get(key, ""))
        if value:
            return value
    return digest_payload(summary, size=24)


def _metric_projection(summary: Mapping[str, Any]) -> dict[str, Any]:
    # Math: metrics are low-dimensional projections of large proof files so a
    # funder can scan evidence without loading full event logs.
    metrics: dict[str, Any] = {
        "status": summary.get("status", "unknown"),
        "failed": _failure_count(summary),
        "passed": _passed_count(summary),
    }
    if "capacity_advantage" in summary:
        cap = dict(summary.get("capacity_advantage", {}))
        metrics.update(
            {
                "dense_vector_exceeds_gpu_memory": cap.get("dense_vector_exceeds_gpu_memory"),
                "dense_vector_bytes_required": cap.get("dense_vector_bytes_required"),
                "dense_vector_to_vl_proof_ratio": cap.get("dense_vector_to_vl_proof_ratio"),
            }
        )
    if "field" in summary:
        field = dict(summary.get("field", {}))
        metrics.update(
            {
                "gpu_count": field.get("gpu_count"),
                "total_memory_bytes": field.get("total_memory_bytes"),
                "dense_equivalent_tensor_tflops": field.get("dense_equivalent_tensor_tflops"),
            }
        )
    if "training" in summary:
        training = dict(summary.get("training", {}))
        loss = dict(training.get("loss", {})) if isinstance(training.get("loss"), Mapping) else {}
        metrics["training_loss_baseline"] = loss.get("baseline")
        metrics["training_loss_after"] = loss.get("after")
    if "models" in summary:
        models = [dict(item) for item in summary.get("models", []) if isinstance(item, Mapping)]
        metrics["model_count"] = len(models)
        metrics["trained_bits_per_byte"] = {
            str(model.get("name", model.get("system", ""))): model.get("adapter", {}).get("trained_bits_per_byte")
            for model in models
        }
    if "workloads" in summary:
        workloads = [dict(item) for item in summary.get("workloads", []) if isinstance(item, Mapping)]
        metrics["workload_count"] = len(workloads)
        metrics["workload_ids"] = [str(item.get("workload_id", "")) for item in workloads]
    if "opportunities" in summary:
        opportunities = [dict(item) for item in summary.get("opportunities", []) if isinstance(item, Mapping)]
        metrics["top_opportunity_ids"] = [str(item.get("opportunity_id", "")) for item in opportunities[:5]]
    if "total_virtual_parameters" in summary:
        metrics["total_virtual_parameters"] = summary.get("total_virtual_parameters")
    return metrics


def load_support_url(project_root: Path) -> str:
    # Math: support URL is optional distribution metadata; it is included only
    # if already present in the repo manifest or explicitly provided.
    manifest_path = project_root / "A_Infra" / "distribution" / "funding_proof_manifest.json"
    if not manifest_path.exists():
        return ""
    try:
        return str(_read_json(manifest_path).get("support_url", ""))
    except Exception:
        return ""


def collect_proof_references(project_root: str | Path) -> list[dict[str, Any]]:
    # Math: proof collection maps the fixed coordinate basis to present/missing
    # references and recomputed file digests.
    root = Path(project_root).resolve()
    refs: list[dict[str, Any]] = []
    for name, relative in PROOF_COORDINATES.items():
        path = root / Path(relative)
        if not path.exists():
            refs.append(
                {
                    "proof_id": name,
                    "relative_path": relative,
                    "present": False,
                    "passed": False,
                    "missing_reason": "proof summary not found",
                }
            )
            continue
        summary = _read_json(path)
        refs.append(
            {
                "proof_id": name,
                "relative_path": relative,
                "local_path": str(path),
                "present": True,
                "passed": _failure_count(summary) == 0,
                "failed": _failure_count(summary),
                "passed_count": _passed_count(summary),
                "evidence_digest": _evidence_digest(summary),
                "file_digest": file_digest(path),
                "metrics": _metric_projection(summary),
            }
        )
    return refs


def public_reference(ref: Mapping[str, Any]) -> dict[str, Any]:
    # Math: public projection removes absolute local paths while preserving
    # digest-addressable proof coordinates.
    public = {key: value for key, value in dict(ref).items() if key != "local_path"}
    public["path_scope"] = "relative_to_project_root"
    return public


def build_markdown(public_bundle: Mapping[str, Any]) -> str:
    # Math: markdown is a human-readable projection of the same public bundle
    # object; the JSON remains canonical for machine verification.
    lines = [
        "# Intelligent Emulation Funding Evidence Bundle",
        "",
        f"Bundle digest: `{public_bundle.get('bundle_digest', '')}`",
        f"Status: `{public_bundle.get('status', '')}`",
        f"Proof pass ratio: `{public_bundle.get('proof_pass_ratio', 0)}`",
        "",
        "## Claim",
        "",
        str(public_bundle.get("core_claim", "")),
        "",
        "## Proofs",
        "",
    ]
    for ref in public_bundle.get("proof_references", []):
        if not isinstance(ref, Mapping):
            continue
        lines.extend(
            [
                f"### {ref.get('proof_id', '')}",
                "",
                f"- Passed: `{ref.get('passed', False)}`",
                f"- Evidence digest: `{ref.get('evidence_digest', '')}`",
                f"- File digest: `{ref.get('file_digest', '')}`",
                f"- Relative path: `{ref.get('relative_path', '')}`",
                "",
            ]
        )
    lines.extend(["## Non-Claims", ""])
    for item in public_bundle.get("non_claims", []):
        lines.append(f"- {item}")
    lines.extend(["", "## Funding Milestones", ""])
    for item in public_bundle.get("funding_milestones", []):
        if isinstance(item, Mapping):
            lines.append(f"- `{item.get('milestone', '')}`: {item.get('deliverable', '')}")
    support_url = str(public_bundle.get("support_url", ""))
    if support_url:
        lines.extend(["", "## Support", "", f"- {support_url}"])
    lines.append("")
    return "\n".join(lines)


def build_funding_evidence_bundle(
    workspace: str | Path | None = None,
    *,
    output_root: str | Path | None = None,
    distribution_dir: str | Path | None = None,
    profile: str = "proof",
    support_url: str | None = None,
) -> dict[str, Any]:
    # Math: bundle B=(proof refs, non-claims, milestones, support URL) is valid
    # when every present proof digest recomputes and all required proofs pass.
    project_root = project_root_from_workspace(workspace or Path.cwd())
    run_id = _run_id(profile)
    out_root = Path(output_root or (project_root / ".benchmarks" / "funding_evidence_bundle")).resolve()
    run_dir = out_root / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    dist_dir = Path(distribution_dir or (project_root / "A_Infra" / "distribution")).resolve()
    dist_dir.mkdir(parents=True, exist_ok=True)

    refs = collect_proof_references(project_root)
    present_count = sum(1 for ref in refs if ref.get("present"))
    passed_count = sum(1 for ref in refs if ref.get("passed"))
    failed_count = len(refs) - passed_count
    effective_support_url = str(support_url if support_url is not None else load_support_url(project_root))
    public_bundle = {
        "schema": SCHEMA,
        "kind": "public_funding_evidence_bundle",
        "created_at": utc_now(),
        "project": "Intelligent Emulation / The Virtual Layer",
        "core_claim": (
            "The Virtual Layer is an agent-first emulated compute framework that "
            "uses deterministic law navigation, byte/system emulation traces, "
            "and proof receipts to reduce waste in suitable structured tasks."
        ),
        "status": "passed" if failed_count == 0 else "incomplete",
        "proof_expected_count": len(PROOF_COORDINATES),
        "proof_present_count": present_count,
        "proof_passed_count": passed_count,
        "proof_failed_count": failed_count,
        "proof_pass_ratio": passed_count / max(1, len(PROOF_COORDINATES)),
        "proof_references": [public_reference(ref) for ref in refs],
        "non_claims": list(NON_CLAIMS),
        "funding_milestones": list(FUNDING_MILESTONES),
        "support_url": effective_support_url,
    }
    public_basis = {key: value for key, value in public_bundle.items() if key not in {"created_at", "bundle_digest"}}
    public_bundle["bundle_digest"] = digest_payload(public_basis, size=32)
    local_bundle = {
        "schema": SCHEMA,
        "kind": "local_funding_evidence_bundle",
        "run_id": run_id,
        "created_at": utc_now(),
        "workspace": str(Path(workspace or Path.cwd()).resolve()),
        "project_root": str(project_root),
        "run_dir": str(run_dir),
        "summary_path": str(run_dir / "summary.json"),
        "public_json_path": str(dist_dir / "funding_evidence_bundle.json"),
        "public_markdown_path": str(dist_dir / "FUNDING_EVIDENCE_BUNDLE.md"),
        "proof_references": refs,
        "public_bundle": public_bundle,
        "passed_count": passed_count,
        "failed_count": failed_count,
        "status": public_bundle["status"],
        "evidence_digest": public_bundle["bundle_digest"],
    }
    summary_text = json.dumps(local_bundle, indent=2, sort_keys=True)
    public_text = json.dumps(public_bundle, indent=2, sort_keys=True)
    markdown_text = build_markdown(public_bundle)
    (run_dir / "summary.json").write_text(summary_text, encoding="utf-8")
    (out_root / "latest_summary.json").write_text(summary_text, encoding="utf-8")
    (dist_dir / "funding_evidence_bundle.json").write_text(public_text, encoding="utf-8")
    (dist_dir / "FUNDING_EVIDENCE_BUNDLE.md").write_text(markdown_text, encoding="utf-8")
    return local_bundle


def main(argv: Sequence[str] | None = None) -> int:
    # Math: CLI maps arguments to one bundle build and emits the local summary.
    parser = argparse.ArgumentParser(description="Build a reproducible funding evidence bundle")
    parser.add_argument("--workspace", default=str(Path(__file__).resolve().parent))
    parser.add_argument("--profile", default="proof")
    parser.add_argument("--output-root", default=None)
    parser.add_argument("--distribution-dir", default=None)
    parser.add_argument("--support-url", default=None)
    args = parser.parse_args(argv)
    summary = build_funding_evidence_bundle(
        workspace=args.workspace,
        profile=args.profile,
        output_root=args.output_root,
        distribution_dir=args.distribution_dir,
        support_url=args.support_url,
    )
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if int(summary.get("failed_count", 1)) == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
