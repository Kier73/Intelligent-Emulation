"""Autonomous Scanner — discover unclaimed public usefulness.

Math: the scanner implements a latent-value scoring function:

    score(target) = (usefulness × transformability × proofability
                     × agent_demand_likelihood × low_friction_access)
                  / (complexity × legal_risk × compute_cost)

The scanner prefers boring surfaces: public CSV/JSON without schemas,
docs without structured search, repos with useful scripts but no MCP wrapper.

It avoids anything requiring accounts, scraping defenses, private data,
payment bypass, or legal ambiguity.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence


SCANNER_SCHEMA = "intelligent_emulation.scanner.v1"
CANDIDATE_SCHEMA = "intelligent_emulation.scanner.candidate.v1"


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def content_hash(payload: Any) -> str:
    canonical = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=repr
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


# ---------------------------------------------------------------------------
# Target classification
# ---------------------------------------------------------------------------


@dataclass
class ScanTarget:
    """A candidate public surface for latent-tool extraction."""
    url: str
    name: str
    surface_type: str  # csv, json, html_table, api_docs, repo_script
    description: str = ""
    license: str = "open"
    requires_account: bool = False
    requires_scraping: bool = False
    legal_risk: float = 0.0
    # Scoring components
    usefulness: float = 0.5
    transformability: float = 0.5
    proofability: float = 0.5
    agent_demand: float = 0.5
    low_friction: float = 0.5
    complexity: float = 0.5
    compute_cost: float = 0.1
    # Computed
    score: float = 0.0
    scan_id: str = ""


def compute_latent_value_score(target: ScanTarget) -> float:
    """Compute the latent value score for a target.

    Math:
        score = (usefulness × transformability × proofability
                 × agent_demand × low_friction)
              / (complexity × max(legal_risk, 0.01) × max(compute_cost, 0.01))

    Higher score = better candidate for first artifact generation.
    """
    numerator = (
        target.usefulness
        * target.transformability
        * target.proofability
        * target.agent_demand
        * target.low_friction
    )
    denominator = (
        max(target.complexity, 0.01)
        * max(target.legal_risk, 0.01)
        * max(target.compute_cost, 0.01)
    )
    return numerator / denominator if denominator > 0 else 0.0


# ---------------------------------------------------------------------------
# Safety policy
# ---------------------------------------------------------------------------


BLOCKED_DOMAINS = {
    # Account-gated
    "api.twitter.com", "api.x.com", "graph.facebook.com",
    # Legal risk
    "sci-hub.se", "libgen.rs",
    # Scraping-defended
    "linkedin.com",
}

ALLOWED_SURFACE_TYPES = {"csv", "json", "html_table", "api_docs", "repo_script", "open_data_portal"}


def safety_check(target: ScanTarget) -> tuple[bool, str]:
    """Check if a target passes the safety policy.

    Math: safety is a binary predicate S(t) = 1 iff all safety conditions hold.
    """
    if target.requires_account:
        return False, "requires_account"
    if target.requires_scraping:
        return False, "requires_scraping"
    if target.legal_risk > 0.5:
        return False, "high_legal_risk"
    if target.surface_type not in ALLOWED_SURFACE_TYPES:
        return False, f"disallowed_surface_type_{target.surface_type}"

    # Check domain blocklist
    for domain in BLOCKED_DOMAINS:
        if domain in target.url:
            return False, f"blocked_domain_{domain}"

    return True, "safe"


# ---------------------------------------------------------------------------
# Built-in target catalog — Canadian open data and public surfaces
# ---------------------------------------------------------------------------


def get_builtin_targets() -> list[ScanTarget]:
    """Return the initial catalog of scan targets.

    These are pre-scored, publicly accessible, Canadian-friendly surfaces
    that the scanner uses as its first sweep before autonomous discovery.

    Math: builtin targets B = {t_1, ..., t_n} form the initial support
    set for the scanner's bandit selection policy.
    """
    targets = [
        # Canadian Open Data Portal
        ScanTarget(
            url="https://open.canada.ca/data/en/dataset",
            name="Canada Open Data Portal",
            surface_type="open_data_portal",
            description="Federal open data with thousands of CSV/JSON datasets covering "
                        "demographics, economics, environment, health, and more.",
            license="Open Government Licence - Canada",
            usefulness=0.9,
            transformability=0.9,
            proofability=0.95,
            agent_demand=0.7,
            low_friction=0.85,
            complexity=0.3,
            compute_cost=0.1,
            legal_risk=0.01,
        ),
        # Statistics Canada
        ScanTarget(
            url="https://www150.statcan.gc.ca/n1/tbl/csv/",
            name="Statistics Canada CSV Tables",
            surface_type="csv",
            description="Public statistical tables from Statistics Canada in CSV format.",
            license="Statistics Canada Open Licence",
            usefulness=0.85,
            transformability=0.9,
            proofability=0.9,
            agent_demand=0.6,
            low_friction=0.8,
            complexity=0.3,
            compute_cost=0.1,
            legal_risk=0.01,
        ),
        # Bank of Canada
        ScanTarget(
            url="https://www.bankofcanada.ca/valet/observations/group/FX_RATES_DAILY/json",
            name="Bank of Canada FX Rates",
            surface_type="json",
            description="Daily foreign exchange rates from the Bank of Canada Valet API.",
            license="Bank of Canada Terms",
            usefulness=0.9,
            transformability=0.95,
            proofability=0.95,
            agent_demand=0.8,
            low_friction=0.95,
            complexity=0.2,
            compute_cost=0.05,
            legal_risk=0.01,
        ),
        # Canadian Weather Data
        ScanTarget(
            url="https://climate.weather.gc.ca/climate_data/bulk_data_e.html",
            name="Environment Canada Weather Data",
            surface_type="csv",
            description="Historical weather data from Environment and Climate Change Canada.",
            license="Open Government Licence - Canada",
            usefulness=0.8,
            transformability=0.85,
            proofability=0.9,
            agent_demand=0.6,
            low_friction=0.7,
            complexity=0.4,
            compute_cost=0.15,
            legal_risk=0.01,
        ),
        # GitHub trending (public repos)
        ScanTarget(
            url="https://github.com/trending",
            name="GitHub Trending Repos",
            surface_type="repo_script",
            description="Public trending repositories that may have useful scripts without MCP wrappers.",
            license="various_open_source",
            usefulness=0.7,
            transformability=0.6,
            proofability=0.7,
            agent_demand=0.8,
            low_friction=0.6,
            complexity=0.6,
            compute_cost=0.3,
            legal_risk=0.05,
        ),
        # Canadian Geographic Names
        ScanTarget(
            url="https://natural-resources.canada.ca/earth-sciences/geography/download-geographical-names-data/9245",
            name="Canadian Geographical Names Database",
            surface_type="csv",
            description="Official geographical names of Canada (places, features, water bodies).",
            license="Open Government Licence - Canada",
            usefulness=0.75,
            transformability=0.9,
            proofability=0.95,
            agent_demand=0.5,
            low_friction=0.8,
            complexity=0.25,
            compute_cost=0.1,
            legal_risk=0.01,
        ),
        # Canada Jobs API
        ScanTarget(
            url="https://www.jobbank.gc.ca/api/",
            name="Job Bank Canada",
            surface_type="api_docs",
            description="Canadian federal job listings with occupational information.",
            license="Open Government Licence - Canada",
            usefulness=0.8,
            transformability=0.7,
            proofability=0.8,
            agent_demand=0.65,
            low_friction=0.6,
            complexity=0.4,
            compute_cost=0.15,
            legal_risk=0.02,
        ),
        # World Bank Open Data
        ScanTarget(
            url="https://api.worldbank.org/v2/country/CAN/indicator/NY.GDP.MKTP.CD?format=json",
            name="World Bank Canada GDP Data",
            surface_type="json",
            description="World Bank economic indicators for Canada in JSON format.",
            license="Creative Commons Attribution 4.0",
            usefulness=0.85,
            transformability=0.9,
            proofability=0.95,
            agent_demand=0.7,
            low_friction=0.9,
            complexity=0.2,
            compute_cost=0.05,
            legal_risk=0.01,
        ),
        # CKAN API (open data)
        ScanTarget(
            url="https://open.canada.ca/data/api/3/action/package_search?q=csv&rows=50",
            name="Canada Open Data CKAN API",
            surface_type="json",
            description="CKAN API for discovering and accessing Canadian open data packages.",
            license="Open Government Licence - Canada",
            usefulness=0.85,
            transformability=0.85,
            proofability=0.9,
            agent_demand=0.75,
            low_friction=0.85,
            complexity=0.3,
            compute_cost=0.1,
            legal_risk=0.01,
        ),
        # Public Domain Datasets (Kaggle-like, but open)
        ScanTarget(
            url="https://raw.githubusercontent.com/datasets/country-codes/main/data/country-codes.csv",
            name="Country Codes Dataset",
            surface_type="csv",
            description="ISO 3166 country codes with names, regions, and metadata. Public domain.",
            license="Public Domain (PDDL)",
            usefulness=0.8,
            transformability=0.95,
            proofability=0.95,
            agent_demand=0.7,
            low_friction=0.95,
            complexity=0.15,
            compute_cost=0.05,
            legal_risk=0.01,
        ),
    ]

    # Compute scores and IDs
    for target in targets:
        target.score = compute_latent_value_score(target)
        target.scan_id = "scan_" + hashlib.blake2b(
            target.url.encode(), digest_size=8
        ).hexdigest()

    return targets


# ---------------------------------------------------------------------------
# Scanner core
# ---------------------------------------------------------------------------


@dataclass
class ScanResult:
    """Result of a scanner sweep."""
    candidates: list[ScanTarget]
    rejected: list[tuple[ScanTarget, str]]
    scan_time: str
    scan_digest: str = ""


def run_scan(targets: list[ScanTarget] | None = None) -> ScanResult:
    """Execute a scan sweep: score, filter, rank.

    Math: scan S(T) = sort(filter(T, safety), score, descending)
    """
    if targets is None:
        targets = get_builtin_targets()

    accepted: list[ScanTarget] = []
    rejected: list[tuple[ScanTarget, str]] = []

    for target in targets:
        safe, reason = safety_check(target)
        if safe:
            target.score = compute_latent_value_score(target)
            accepted.append(target)
        else:
            rejected.append((target, reason))

    # Sort by score descending
    accepted.sort(key=lambda t: t.score, reverse=True)

    result = ScanResult(
        candidates=accepted,
        rejected=rejected,
        scan_time=utc_now(),
    )
    result.scan_digest = content_hash({
        "candidates": [t.url for t in accepted],
        "scan_time": result.scan_time,
    })

    return result


def scan_result_to_json(result: ScanResult) -> dict[str, Any]:
    """Serialize a scan result for publication.

    Math: serialization S(R) maps the scan result to a JSON descriptor
    with public-safe fields only.
    """
    return {
        "schema": SCANNER_SCHEMA,
        "scan_time": result.scan_time,
        "scan_digest": result.scan_digest,
        "candidate_count": len(result.candidates),
        "rejected_count": len(result.rejected),
        "candidates": [
            {
                "scan_id": t.scan_id,
                "name": t.name,
                "url": t.url,
                "surface_type": t.surface_type,
                "description": t.description,
                "license": t.license,
                "score": round(t.score, 4),
                "usefulness": t.usefulness,
                "transformability": t.transformability,
                "proofability": t.proofability,
                "agent_demand": t.agent_demand,
                "complexity": t.complexity,
            }
            for t in result.candidates
        ],
        "rejected": [
            {"name": t.name, "reason": reason}
            for t, reason in result.rejected
        ],
    }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Run the autonomous scanner.")
    parser.add_argument("--output", default="-", help="Output file (- for stdout)")
    parser.add_argument("--top", type=int, default=10, help="Number of top candidates to show")
    args = parser.parse_args()

    result = run_scan()
    output = scan_result_to_json(result)
    output["candidates"] = output["candidates"][:args.top]

    text = json.dumps(output, indent=2)
    if args.output == "-":
        print(text)
    else:
        Path(args.output).write_text(text + "\n", encoding="utf-8")
        print(f"Scan complete: {len(result.candidates)} candidates, top {args.top} written to {args.output}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
