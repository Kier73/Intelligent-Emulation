"""HTTP(S) fetch to bytes with receipts (translation = bytes on disk)."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from rai.global_budget import EvolutionBudget, load_evolution_budget

_SCHEMA_FETCH = "rai.external_fetch.v1"


def external_fetch_allowed() -> bool:
    return str(os.environ.get("RAI_ALLOW_EXTERNAL_FETCH", "")).strip() == "1"


def fetch_url_bytes(
    url: str,
    *,
    max_bytes: int,
    timeout_sec: float = 30.0,
) -> tuple[bytes, dict[str, Any]]:
    """Return (body_truncated, receipt). Raises on hard errors if caller wants."""
    req = Request(url, headers={"User-Agent": "RAI-evolution/1.0"})
    with urlopen(req, timeout=timeout_sec) as resp:
        raw = resp.read(max_bytes + 1)
    truncated = len(raw) > max_bytes
    body = raw[:max_bytes]
    digest = hashlib.sha256(body).hexdigest()
    receipt: dict[str, Any] = {
        "schema": _SCHEMA_FETCH,
        "url": url,
        "byte_len": len(body),
        "sha256_hex": digest,
        "truncated": truncated,
        "max_bytes": max_bytes,
    }
    return body, receipt


def execute_external_fetch_plan(
    state_root: Path,
    items: list[dict[str, Any]],
    *,
    budget: EvolutionBudget | None = None,
) -> list[dict[str, Any]]:
    """
    For each ``{"url", "max_bytes"}`` entry, fetch and persist under
    ``state_root/external_bytes/`` when ``RAI_ALLOW_EXTERNAL_FETCH=1``.
    """
    budget = budget or load_evolution_budget()
    out: list[dict[str, Any]] = []
    if not external_fetch_allowed():
        for it in items:
            out.append(
                {
                    "schema": _SCHEMA_FETCH,
                    "status": "blocked",
                    "url": it.get("url"),
                    "reason": "set RAI_ALLOW_EXTERNAL_FETCH=1 to execute network translation",
                }
            )
        return out

    root = Path(state_root).resolve() / "external_bytes"
    root.mkdir(parents=True, exist_ok=True)
    used_bytes = 0
    for i, it in enumerate(items[: budget.max_external_urls_per_cycle]):
        if not isinstance(it, dict):
            continue
        url = str(it.get("url", "")).strip()
        if not url or not (url.startswith("http://") or url.startswith("https://")):
            out.append({"schema": _SCHEMA_FETCH, "status": "skipped", "reason": "invalid_or_non_http_url"})
            continue
        mb = int(it.get("max_bytes", 65536))
        mb = min(mb, budget.max_external_bytes_per_cycle - used_bytes, 8_000_000)
        if mb <= 0:
            out.append({"schema": _SCHEMA_FETCH, "status": "skipped", "reason": "byte_budget_exhausted"})
            break
        try:
            body, rec = fetch_url_bytes(url, max_bytes=mb)
        except (HTTPError, URLError, TimeoutError, OSError, ValueError) as exc:
            out.append({"schema": _SCHEMA_FETCH, "status": "error", "url": url, "reason": repr(exc)})
            continue
        used_bytes += len(body)
        digest = rec["sha256_hex"]
        bin_path = root / f"{digest[:16]}.bin"
        json_path = root / f"{digest[:16]}.receipt.json"
        bin_path.write_bytes(body)
        rec["path"] = str(bin_path)
        json_path.write_text(json.dumps(rec, indent=2), encoding="utf-8")
        out.append({**rec, "status": "ok"})
    return out
