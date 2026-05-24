"""
API_VLI — Application Programming Intelligence / Virtual Layer Interface
=========================================================================
Three cooperative layers over a single observation substrate:

  Layer 0 · EXPLORER  — discovers the endpoint space (curated + crawled)
  Layer 1 · ENCODER   — converts every observation into a cryptographic address
  Layer 2 · ROUTER    — navigates the live semantic field graph toward intent

Dead endpoints → reservoir substrate  (echo state, entropy anchor)
Live endpoints → typed field graph    (readout layer, semantic carrier)
Intent         → path through graph   (navigation = query)

The web's own decay pattern is the signal.
The schema corpus is the map.
Computation is the interference pattern between them.
"""

import asyncio
import csv
import hashlib
import itertools
import json
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import httpx


# ═══════════════════════════════════════════════════════════════════════════════
# CONSTANTS
# ═══════════════════════════════════════════════════════════════════════════════

APIS_GURU_INDEX    = "https://api.apis.guru/v2/list.json"
PUBLIC_APIS_INDEX  = "https://api.publicapis.org/entries"
COMMON_CRAWL_META  = "https://index.commoncrawl.org/collinfo.json"

DEFAULT_CONCURRENCY = 64
DEFAULT_TIMEOUT     = 5.0
TIME_BUCKET_RES     = 10          # seconds — parallel calls within window share bucket
BODY_SAMPLE_BYTES   = 512
ADDRESS_BITS        = 16          # hex chars from sha256 digest


# ═══════════════════════════════════════════════════════════════════════════════
# LAYER 0 · EXPLORER
# Discovers endpoint space from curated directories and Common Crawl
# ═══════════════════════════════════════════════════════════════════════════════

class Explorer:
    """Discovers raw endpoint URLs from multiple sources."""

    def __init__(self, client: httpx.AsyncClient):
        self.client = client

    # ── Curated sources ──────────────────────────────────────────────────────

    async def from_apis_guru(self) -> list[dict]:
        """~3000 entries with OpenAPI spec URLs."""
        try:
            r = await self.client.get(APIS_GURU_INDEX, timeout=30)
            data = r.json()
        except Exception as e:
            print(f"  [Explorer] apis.guru failed: {e}")
            return []

        entries = []
        for name, meta in data.items():
            pref    = meta.get("preferred", "")
            version = meta.get("versions", {}).get(pref, {})
            info    = version.get("info", {})
            entries.append({
                "source":      "apis.guru",
                "name":        name,
                "title":       info.get("title", ""),
                "description": str(info.get("description", ""))[:120],
                "url":         version.get("swaggerUrl", ""),
                "spec_url":    version.get("swaggerUrl", "") or version.get("openApiUrl", ""),
                "preferred":   pref,
            })
        return entries

    async def from_public_apis(self) -> list[dict]:
        """~1400 categorised public APIs."""
        try:
            r = await self.client.get(PUBLIC_APIS_INDEX, timeout=30)
            data = r.json()
        except Exception as e:
            print(f"  [Explorer] publicapis.org failed: {e}")
            return []

        return [
            {
                "source":      "publicapis.org",
                "name":        e.get("API", ""),
                "title":       e.get("Category", ""),
                "description": e.get("Description", "")[:120],
                "url":         e.get("Link", ""),
                "spec_url":    "",
                "preferred":   "auth=" + e.get("Auth", ""),
            }
            for e in data.get("entries", [])
        ]

    async def from_common_crawl(self, limit: int = 500) -> list[dict]:
        """
        Sweeps Common Crawl index for exposed swagger/openapi endpoints.
        Returns raw URL records — many will be dead, staging, or redirected.
        That is intentional: these feed the Encoder reservoir.
        """
        try:
            meta = await self.client.get(COMMON_CRAWL_META, timeout=15)
            cdx  = meta.json()[0]["cdx-api"]
        except Exception as e:
            print(f"  [Explorer] Common Crawl meta failed: {e}")
            return []

        entries = []
        for pattern in ["*/swagger.json", "*/openapi.json", "*/api-docs"]:
            try:
                r = await self.client.get(
                    cdx,
                    params={"url": pattern, "output": "json", "limit": limit // 3},
                    timeout=30,
                )
                for line in r.text.strip().splitlines():
                    try:
                        rec = json.loads(line)
                        entries.append({
                            "source":      "common_crawl",
                            "name":        rec.get("urlkey", ""),
                            "title":       pattern,
                            "description": f"status={rec.get('status','')} mime={rec.get('mime','')}",
                            "url":         rec.get("url", ""),
                            "spec_url":    rec.get("url", ""),
                            "preferred":   rec.get("timestamp", ""),
                        })
                    except json.JSONDecodeError:
                        continue
            except Exception as e:
                print(f"  [Explorer] Common Crawl pattern {pattern} failed: {e}")

        return entries

    async def discover_all(
        self,
        include_crawl: bool = True,
        crawl_limit:   int  = 300,
    ) -> list[dict]:
        tasks = [self.from_apis_guru(), self.from_public_apis()]
        if include_crawl:
            tasks.append(self.from_common_crawl(limit=crawl_limit))

        results = await asyncio.gather(*tasks)
        combined = list(itertools.chain.from_iterable(results))

        # Deduplicate by URL
        seen, unique = set(), []
        for entry in combined:
            u = entry["url"]
            if u and u not in seen:
                seen.add(u)
                unique.append(entry)

        print(f"  [Explorer] {len(unique)} unique endpoints discovered")
        return unique


# ═══════════════════════════════════════════════════════════════════════════════
# LAYER 1 · ENCODER
# Probes every endpoint and encodes the observation as a VL cryptographic address
# ═══════════════════════════════════════════════════════════════════════════════

class Encoder:
    """
    Converts any endpoint response — including errors, timeouts, and dead links —
    into a deterministic observation tuple and a cryptographic address.

    Address scheme:
        addr = SHA256( url | time_bucket | status_code | body_hash )[:ADDRESS_BITS]

    Properties:
        · Reproducible: same state at same time → same address
        · Unforgeable: requires actual call; cannot be fabricated retroactively
        · Typed: error_class partitions the state space into named regions
        · Temporal: time_bucket makes addresses time-indexed without storing state
    """

    def __init__(self, client: httpx.AsyncClient, session_id: str):
        self.client     = client
        self.session_id = session_id

    async def probe(self, url: str) -> dict:
        t0 = time.monotonic()
        ts = datetime.now(timezone.utc).isoformat()

        try:
            r = await self.client.get(
                url,
                timeout=DEFAULT_TIMEOUT,
                follow_redirects=False,
            )
            body_hash   = hashlib.sha256(r.content[:BODY_SAMPLE_BYTES]).hexdigest()[:ADDRESS_BITS]
            status      = r.status_code
            error_class = "live" if status < 400 else f"http_{status}"
            content_type = r.headers.get("content-type", "")
            is_json     = "json" in content_type
            body_sample = r.text[:256] if is_json else ""

        except httpx.TimeoutException:
            body_hash    = "0" * ADDRESS_BITS
            status       = -1
            error_class  = "timeout"
            content_type = ""
            is_json      = False
            body_sample  = ""

        except Exception as exc:
            body_hash    = hashlib.sha256(type(exc).__name__.encode()).hexdigest()[:ADDRESS_BITS]
            status       = -2
            error_class  = f"err_{type(exc).__name__}"
            content_type = ""
            is_json      = False
            body_sample  = ""

        latency_ms  = int((time.monotonic() - t0) * 1000)
        time_bucket = int(time.time() // TIME_BUCKET_RES)

        # Deterministic VL address
        addr_input = f"{url}|{time_bucket}|{status}|{body_hash}"
        address    = hashlib.sha256(addr_input.encode()).hexdigest()

        return {
            "session_id":   self.session_id,
            "timestamp":    ts,
            "time_bucket":  time_bucket,
            "url":          url,
            "status":       status,
            "error_class":  error_class,
            "content_type": content_type,
            "is_json":      is_json,
            "body_hash":    body_hash,
            "body_sample":  body_sample,
            "latency_ms":   latency_ms,
            "address":      address,
        }

    async def sweep(
        self,
        endpoints:   list[dict],
        concurrency: int = DEFAULT_CONCURRENCY,
    ) -> list[dict]:
        """Parallel sweep across all endpoint URLs."""
        sem = asyncio.Semaphore(concurrency)
        urls = [e["url"] for e in endpoints if e.get("url")]

        async def bounded(url: str) -> dict:
            async with sem:
                return await self.probe(url)

        results = await asyncio.gather(*[bounded(u) for u in urls])
        live    = sum(1 for r in results if r["error_class"] == "live")
        print(f"  [Encoder] {len(results)} probes complete — {live} live, {len(results)-live} dead/error")
        return list(results)


# ═══════════════════════════════════════════════════════════════════════════════
# LAYER 2 · ROUTER
# Harvests OpenAPI schemas from live endpoints, builds the semantic field graph,
# identifies wormholes, and resolves intent as a navigation path
# ═══════════════════════════════════════════════════════════════════════════════

class Router:
    """
    Builds a typed field graph from OpenAPI schemas and resolves intent
    as a path through that graph.

    Nodes:  (api_name, field_path, json_type)
    Edges:  fields that share name and type across different APIs  → wormholes
    Intent: target field name → set of APIs that can produce it
    """

    def __init__(self, client: httpx.AsyncClient):
        self.client      = client
        self.field_graph: dict[str, list[dict]] = defaultdict(list)
        self.wormholes:   list[dict]            = []

    # ── Schema harvesting ────────────────────────────────────────────────────

    @staticmethod
    def _flatten(obj, prefix: str = "", sep: str = "/") -> dict:
        """Recursively flatten a JSON schema or response into (path → type) pairs."""
        items: dict = {}
        if isinstance(obj, dict):
            for k, v in obj.items():
                items.update(Router._flatten(v, f"{prefix}{sep}{k}" if prefix else k, sep))
        elif isinstance(obj, list) and obj:
            items.update(Router._flatten(obj[0], f"{prefix}[]", sep))
        else:
            items[prefix] = type(obj).__name__
        return items

    @staticmethod
    def _extract_schema_props(spec: dict) -> dict[str, dict]:
        """Pull all named schema property definitions from an OpenAPI spec."""
        schemas = (
            spec.get("components", {}).get("schemas", {})
            or spec.get("definitions", {})
        )
        props: dict[str, dict] = {}
        for schema_name, schema in schemas.items():
            for field, meta in schema.get("properties", {}).items():
                path = f"{schema_name}/{field}"
                props[path] = {
                    "field":       field,
                    "type":        meta.get("type", "object"),
                    "description": meta.get("description", "")[:80],
                    "format":      meta.get("format", ""),
                }
        return props

    async def _fetch_spec(self, spec_url: str) -> Optional[dict]:
        if not spec_url:
            return None
        try:
            r = await self.client.get(spec_url, timeout=10)
            if "json" in r.headers.get("content-type", ""):
                return r.json()
        except Exception:
            pass
        return None

    async def harvest(
        self,
        endpoints:   list[dict],
        observations: list[dict],
        max_specs:   int = 150,
    ) -> None:
        """
        For every endpoint that returned a live JSON response or carries a spec_url,
        fetch and parse its OpenAPI schema into the field graph.
        """
        # Build live URL set from encoder observations
        live_urls = {
            o["url"] for o in observations
            if o["error_class"] == "live" and o["is_json"]
        }

        # Gather spec URLs from explorer entries
        spec_targets = [
            e for e in endpoints
            if e.get("spec_url") and (
                e["url"] in live_urls or e["source"] == "apis.guru"
            )
        ][:max_specs]

        sem = asyncio.Semaphore(32)

        async def bounded_fetch(entry: dict):
            async with sem:
                return entry, await self._fetch_spec(entry["spec_url"])

        results = await asyncio.gather(*[bounded_fetch(e) for e in spec_targets])

        parsed = 0
        for entry, spec in results:
            if spec is None:
                continue
            props = self._extract_schema_props(spec)
            for path, meta in props.items():
                self.field_graph[meta["field"]].append({
                    "api":         entry["name"],
                    "path":        path,
                    "type":        meta["type"],
                    "description": meta["description"],
                    "format":      meta["format"],
                })
            parsed += 1

        print(f"  [Router] {parsed} specs parsed → {len(self.field_graph)} unique fields in graph")
        self._compute_wormholes()

    # ── Wormhole detection ───────────────────────────────────────────────────

    def _compute_wormholes(self) -> None:
        """
        A wormhole is a field that appears in 2+ APIs with the same type.
        These are the routing junctions — data can flow between APIs through them.
        """
        self.wormholes = []
        for field, occurrences in self.field_graph.items():
            if len(occurrences) < 2:
                continue
            by_type: dict[str, list] = defaultdict(list)
            for o in occurrences:
                by_type[o["type"]].append(o)
            for ftype, group in by_type.items():
                if len(group) >= 2:
                    self.wormholes.append({
                        "field":  field,
                        "type":   ftype,
                        "count":  len(group),
                        "apis":   [g["api"] for g in group],
                    })
        self.wormholes.sort(key=lambda x: -x["count"])

    # ── Intent resolution ────────────────────────────────────────────────────

    def resolve(self, intent: str, top_k: int = 10) -> list[dict]:
        """
        Given a target field name (intent), return the ranked list of APIs
        that can produce it, ordered by specificity of type information.
        """
        candidates = self.field_graph.get(intent, [])
        scored = sorted(
            candidates,
            key=lambda c: (0 if c["type"] not in ("object", "array") else 1, c["type"])
        )
        return scored[:top_k]

    def suggest_path(self, from_fields: list[str], to_field: str) -> list[dict]:
        """
        Simple one-hop path: given available fields, find APIs that accept any of
        them as input and produce the target field. Returns candidate chain steps.
        """
        # APIs that produce the target
        target_apis = {c["api"] for c in self.field_graph.get(to_field, [])}

        # APIs that also expose any of the from_fields (wormhole connectors)
        path_steps = []
        for field in from_fields:
            for occ in self.field_graph.get(field, []):
                if occ["api"] in target_apis:
                    path_steps.append({
                        "step":       "direct",
                        "api":        occ["api"],
                        "via_field":  field,
                        "to_field":   to_field,
                    })

        return path_steps[:10]


# ═══════════════════════════════════════════════════════════════════════════════
# VLI · ORCHESTRATOR
# Binds Explorer, Encoder, and Router into a single session
# ═══════════════════════════════════════════════════════════════════════════════

class VLI:
    """
    API_VLI orchestration layer.

    session_id  — unique identifier for this run; becomes part of every address
    output_dir  — where all artefacts are written
    """

    def __init__(
        self,
        session_id:    Optional[str] = None,
        output_dir:    str           = "vli_output",
        include_crawl: bool          = True,
        crawl_limit:   int           = 300,
        max_specs:     int           = 150,
        sweep_rounds:  int           = 1,
        sweep_delay_s: float         = 0.0,
    ):
        self.session_id    = session_id or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        self.output_dir    = Path(output_dir)
        self.include_crawl = include_crawl
        self.crawl_limit   = crawl_limit
        self.max_specs     = max_specs
        self.sweep_rounds  = sweep_rounds
        self.sweep_delay_s = sweep_delay_s

        self.endpoints:    list[dict] = []
        self.observations: list[dict] = []
        self.field_graph:  dict       = {}
        self.wormholes:    list[dict] = []

        self.output_dir.mkdir(parents=True, exist_ok=True)

    # ── Persistence ──────────────────────────────────────────────────────────

    def _write_csv(self, rows: list[dict], filename: str) -> Path:
        path = self.output_dir / filename
        if not rows:
            return path
        fields = list(rows[0].keys())
        exists = path.exists()
        with open(path, "a", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
            if not exists:
                w.writeheader()
            w.writerows(rows)
        return path

    def _write_json(self, obj, filename: str) -> Path:
        path = self.output_dir / filename
        with open(path, "w", encoding="utf-8") as f:
            json.dump(obj, f, indent=2)
        return path

    # ── Main run ─────────────────────────────────────────────────────────────

    async def run(
        self,
        intent:      Optional[str]       = None,
        from_fields: Optional[list[str]] = None,
    ) -> dict:
        """
        Full VLI pipeline:
          1. Explore   — discover endpoint space
          2. Encode    — sweep and address every endpoint
          3. Route     — harvest schemas, build field graph, resolve intent

        Returns a summary dict. All artefacts written to output_dir.
        """
        print(f"\n{'═'*64}")
        print(f"  API_VLI  ·  session {self.session_id}")
        print(f"{'═'*64}\n")

        async with httpx.AsyncClient(
            headers={"User-Agent": "API_VLI/1.0"},
            follow_redirects=False,
        ) as client:

            # ── Layer 0: Explore ─────────────────────────────────────────────
            print("[0] EXPLORER — discovering endpoint space...")
            explorer       = Explorer(client)
            self.endpoints = await explorer.discover_all(
                include_crawl=self.include_crawl,
                crawl_limit=self.crawl_limit,
            )
            self._write_csv(self.endpoints, f"endpoints_{self.session_id}.csv")
            self._write_json(self.endpoints, f"endpoints_{self.session_id}.json")
            print(f"      → {len(self.endpoints)} endpoints written\n")

            # ── Layer 1: Encode ──────────────────────────────────────────────
            print("[1] ENCODER — probing and addressing all endpoints...")
            encoder = Encoder(client, self.session_id)

            for round_n in range(self.sweep_rounds):
                if round_n > 0:
                    print(f"    [round {round_n+1}/{self.sweep_rounds}] sleeping {self.sweep_delay_s}s...")
                    await asyncio.sleep(self.sweep_delay_s)

                sweep_session = f"{self.session_id}_r{round_n:02d}"
                encoder.session_id = sweep_session
                round_obs = await encoder.sweep(self.endpoints)
                self.observations.extend(round_obs)
                self._write_csv(round_obs, f"observations_{sweep_session}.csv")
                print(f"      → round {round_n+1} observations written\n")

            # ── Layer 2: Route ───────────────────────────────────────────────
            print("[2] ROUTER — harvesting schemas and building field graph...")
            router = Router(client)
            await router.harvest(
                self.endpoints,
                self.observations,
                max_specs=self.max_specs,
            )

            self.field_graph = dict(router.field_graph)
            self.wormholes   = router.wormholes

            self._write_json(self.field_graph, f"field_graph_{self.session_id}.json")
            self._write_json(self.wormholes,   f"wormholes_{self.session_id}.json")

            print(f"\n  Top wormholes (shared typed fields across APIs):")
            for w in self.wormholes[:15]:
                apis_str = ", ".join(w["apis"][:4])
                suffix   = f" +{len(w['apis'])-4} more" if len(w["apis"]) > 4 else ""
                print(f"    '{w['field']}' ({w['type']}) × {w['count']} — {apis_str}{suffix}")

            # ── Intent resolution ────────────────────────────────────────────
            intent_result = {}
            if intent:
                print(f"\n[→] INTENT: resolving '{intent}'...")
                candidates = router.resolve(intent)
                path_steps = router.suggest_path(from_fields or [], intent)

                intent_result = {
                    "intent":      intent,
                    "from_fields": from_fields or [],
                    "candidates":  candidates,
                    "path":        path_steps,
                }

                self._write_json(intent_result, f"intent_{intent}_{self.session_id}.json")

                print(f"  APIs that produce '{intent}':")
                for c in candidates[:8]:
                    print(f"    {c['api']} → {c['path']} ({c['type']})")

                if path_steps:
                    print(f"\n  Suggested path from {from_fields} → '{intent}':")
                    for step in path_steps[:5]:
                        print(f"    {step['api']} via '{step['via_field']}' → '{step['to_field']}'")

        # ── Summary ──────────────────────────────────────────────────────────
        live_count   = sum(1 for o in self.observations if o["error_class"] == "live")
        dead_count   = len(self.observations) - live_count
        error_types  = {}
        for o in self.observations:
            error_types[o["error_class"]] = error_types.get(o["error_class"], 0) + 1

        summary = {
            "session_id":         self.session_id,
            "endpoints_found":    len(self.endpoints),
            "observations_total": len(self.observations),
            "live":               live_count,
            "dead_or_error":      dead_count,
            "error_distribution": error_types,
            "field_graph_nodes":  len(self.field_graph),
            "wormholes":          len(self.wormholes),
            "intent_result":      intent_result,
            "output_dir":         str(self.output_dir),
        }

        self._write_json(summary, f"summary_{self.session_id}.json")

        print(f"\n{'═'*64}")
        print(f"  SESSION COMPLETE — {self.session_id}")
        print(f"  endpoints:    {summary['endpoints_found']}")
        print(f"  observations: {summary['observations_total']}  (live={live_count}, dead={dead_count})")
        print(f"  field graph:  {summary['field_graph_nodes']} fields, {summary['wormholes']} wormholes")
        print(f"  output:       {self.output_dir}/")
        print(f"{'═'*64}\n")

        return summary


# ═══════════════════════════════════════════════════════════════════════════════
# ENTRY POINT
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="API_VLI — Application Programming Intelligence / Virtual Layer Interface",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Full discovery run, resolve intent for 'temperature'
  python API_VLI.py --intent temperature --from-fields city lat

  # Quiet run, no crawl, two sweep rounds 30s apart
  python API_VLI.py --no-crawl --rounds 2 --delay 30

  # Custom output directory
  python API_VLI.py --output ./vli_run_01 --intent timestamp
        """
    )
    parser.add_argument("--intent",      type=str,   default=None,       help="Target field name to resolve")
    parser.add_argument("--from-fields", type=str,   nargs="+", default=[], help="Available input fields for path resolution")
    parser.add_argument("--no-crawl",    action="store_true",             help="Skip Common Crawl harvesting")
    parser.add_argument("--crawl-limit", type=int,   default=300,         help="Max Common Crawl results (default 300)")
    parser.add_argument("--max-specs",   type=int,   default=150,         help="Max OpenAPI specs to parse (default 150)")
    parser.add_argument("--rounds",      type=int,   default=1,           help="Encoder sweep rounds (default 1)")
    parser.add_argument("--delay",       type=float, default=0.0,         help="Seconds between sweep rounds (default 0)")
    parser.add_argument("--output",      type=str,   default="vli_output",help="Output directory")
    parser.add_argument("--session",     type=str,   default=None,        help="Session ID (auto-generated if omitted)")

    args = parser.parse_args()

    vli = VLI(
        session_id    = args.session,
        output_dir    = args.output,
        include_crawl = not args.no_crawl,
        crawl_limit   = args.crawl_limit,
        max_specs     = args.max_specs,
        sweep_rounds  = args.rounds,
        sweep_delay_s = args.delay,
    )

    asyncio.run(vli.run(
        intent      = args.intent,
        from_fields = args.from_fields,
    ))
