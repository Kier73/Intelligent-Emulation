"""
INTERSTICE.py — Protocol-Layer Interstitial Space Extractor
============================================================
Companion to API_VLI.py and MEMBRANE.py

The internet is not just a collection of services.
It is a stack of protocols, each producing structured observation
before any application layer is reached.

These observations exist in the *interstices* — the spaces between
identity-gated, UI-mediated, toll-bearing surfaces. They require:
  · no account
  · no UI
  · no payment
  · no human in the loop

They are bounded (finite alphabet per channel), stable (protocol-defined),
and continuously available. That makes them ideal reservoir substrates:
high-dimensional, partially stochastic, structurally constrained.

Architecture
────────────
  DNSProbe       → resolution chain, TTL, RCODE, authority
  TCPProbe       → SYN-ACK RTT, IP TTL (hop proxy), port state
  TLSProbe       → cipher suite, version, cert chain, ALPN, SANs
  HTTPProbe      → full header map, encoding, compression ratio
  ContentProbe   → robots.txt, /.well-known/*, JSON-LD, JWT, binary magic
  TemporalProbe  → latency distribution over N repeated calls

  IntersticeProbe.probe_all(url) → FullObservation
    .to_vli_row()           — extends API_VLI observation format
    .to_reservoir_vector()  — fixed-length float vector (echo state)
    .address                — SHA-256 of all dimensions (VL address)

Reservoir note
──────────────
  Each dimension has a finite vocabulary (TLS versions, HTTP status
  codes, cipher suites, RCODE types). The cross-product is the
  address space. Column laws are learnable over any dimension subset.
  The temporal sequence of FullObservations is the AR process.

  The reservoir state is the high-dimensional echo of the internet's
  protocol stack — no server, no model, no identity required.
"""

import asyncio
import base64
import hashlib
import json
import math
import random
import re
import socket
import ssl
import struct
import time
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Any, Optional, Sequence
from urllib.parse import urlparse

import httpx


# ═══════════════════════════════════════════════════════════════════════════════
# OBSERVATION DATACLASSES
# Each layer produces a typed observation. All are serialisable.
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class DNSObservation:
    hostname:      str   = ""
    resolved_ips:  list  = field(default_factory=list)
    resolution_ms: float = -1.0
    rcode:         str   = "unknown"   # NOERROR, NXDOMAIN, SERVFAIL, TIMEOUT
    ttl_min:       int   = -1          # minimum TTL seen (cache freshness proxy)
    num_records:   int   = 0
    has_ipv6:      bool  = False
    error:         str   = ""


@dataclass
class TCPObservation:
    hostname:   str   = ""
    port:       int   = 443
    reachable:  bool  = False
    connect_ms: float = -1.0        # SYN-ACK RTT proxy
    ip_ttl:     int   = -1          # IP TTL from socket (hop distance proxy)
    error:      str   = ""


@dataclass
class TLSObservation:
    hostname:        str  = ""
    tls_version:     str  = ""      # TLSv1.2, TLSv1.3, ...
    cipher_name:     str  = ""
    cipher_bits:     int  = 0
    alpn_protocol:   str  = ""      # http/1.1, h2, h3
    cert_issuer:     str  = ""
    cert_subject:    str  = ""
    cert_expiry:     str  = ""
    cert_days_left:  int  = -1
    cert_san_count:  int  = 0
    ocsp_stapled:    bool = False
    negotiated_h2:   bool = False
    error:           str  = ""


@dataclass
class HTTPObservation:
    url:              str   = ""
    status:           int   = -1
    http_version:     str   = ""    # HTTP/1.1, HTTP/2
    server:           str   = ""    # Server header (technology fingerprint)
    powered_by:       str   = ""    # X-Powered-By
    via:              str   = ""    # Via header (proxy/CDN chain)
    cdn_cache_status: str   = ""    # CF-Cache-Status, X-Cache, X-Varnish
    cache_age_s:      int   = -1    # Age header (content freshness in seconds)
    etag:             str   = ""
    content_type:     str   = ""
    content_encoding: str   = ""    # gzip, br, deflate, identity
    compression_ratio: float = 1.0  # content-length / apparent uncompressed
    ratelimit_limit:  str   = ""    # X-RateLimit-Limit or RateLimit-Limit
    ratelimit_remain: str   = ""    # X-RateLimit-Remaining
    server_timing:    str   = ""    # Server-Timing (internal timing breakdown)
    strict_transport: bool  = False
    cors_origin:      str   = ""    # Access-Control-Allow-Origin
    redirect_chain:   list  = field(default_factory=list)
    response_size_b:  int   = 0
    latency_ms:       float = -1.0
    all_headers:      dict  = field(default_factory=dict)
    error:            str   = ""


@dataclass
class ContentObservation:
    url:             str  = ""
    has_robots_txt:  bool = False
    robots_disallow_count: int = 0   # number of Disallow rules (hidden space proxy)
    has_sitemap:     bool = False
    has_well_known:  bool = False
    well_known_keys: list = field(default_factory=list)
    has_json_ld:     bool = False
    json_ld_types:   list = field(default_factory=list)
    has_open_graph:  bool = False
    og_type:         str  = ""
    has_schema_org:  bool = False
    jwt_found:       bool = False
    jwt_claims:      dict = field(default_factory=dict)   # decoded header only, no verify
    binary_magic:    str  = ""    # file type from magic bytes
    cbor_detected:   bool = False
    msgpack_detected: bool = False
    content_entropy: float = -1.0  # Shannon entropy of body bytes
    error:           str   = ""


@dataclass
class TemporalObservation:
    url:          str   = ""
    n_samples:    int   = 0
    latency_mean: float = -1.0
    latency_std:  float = -1.0
    latency_min:  float = -1.0
    latency_max:  float = -1.0
    status_codes: list  = field(default_factory=list)    # sequence across samples
    hash_stable:  bool  = True     # False if body_hash changes between samples
    error_rate:   float = 0.0


@dataclass
class FullObservation:
    """Complete interstitial observation across all protocol layers."""
    url:       str               = ""
    timestamp: str               = ""
    session_id: str              = ""
    dns:       DNSObservation    = field(default_factory=DNSObservation)
    tcp:       TCPObservation    = field(default_factory=TCPObservation)
    tls:       TLSObservation    = field(default_factory=TLSObservation)
    http:      HTTPObservation   = field(default_factory=HTTPObservation)
    content:   ContentObservation = field(default_factory=ContentObservation)
    temporal:  TemporalObservation = field(default_factory=TemporalObservation)

    @property
    def address(self) -> str:
        """
        VL-compatible SHA-256 address over all protocol dimensions.
        Same state across time → same address. Unforgeable witness.
        """
        fingerprint = "|".join([
            self.url,
            self.dns.rcode,
            str(self.dns.ttl_min),
            str(self.tcp.connect_ms),
            self.tls.tls_version,
            self.tls.cipher_name,
            str(self.http.status),
            self.http.server,
            self.http.cdn_cache_status,
            str(self.http.cache_age_s),
            str(self.content.content_entropy),
        ])
        return hashlib.sha256(fingerprint.encode()).hexdigest()

    def to_vli_row(self) -> dict:
        """
        Flat dict extending API_VLI observation format.
        Drop-in compatible with VLI's observations CSV.
        """
        return {
            # Core VLI fields
            "session_id":          self.session_id,
            "timestamp":           self.timestamp,
            "url":                 self.url,
            "status":              self.http.status,
            "error_class":         "live" if 0 < self.http.status < 400 else f"http_{self.http.status}",
            "latency_ms":          int(self.http.latency_ms),
            "address":             self.address,
            # DNS layer
            "dns_rcode":           self.dns.rcode,
            "dns_ttl_min":         self.dns.ttl_min,
            "dns_ips":             len(self.dns.resolved_ips),
            "dns_ms":              self.dns.resolution_ms,
            "dns_has_ipv6":        int(self.dns.has_ipv6),
            # TCP layer
            "tcp_reachable":       int(self.tcp.reachable),
            "tcp_connect_ms":      self.tcp.connect_ms,
            "tcp_ip_ttl":          self.tcp.ip_ttl,
            # TLS layer
            "tls_version":         self.tls.tls_version,
            "tls_cipher":          self.tls.cipher_name,
            "tls_bits":            self.tls.cipher_bits,
            "tls_alpn":            self.tls.alpn_protocol,
            "tls_cert_days":       self.tls.cert_days_left,
            "tls_cert_sans":       self.tls.cert_san_count,
            "tls_h2":              int(self.tls.negotiated_h2),
            # HTTP layer
            "http_server":         self.http.server,
            "http_powered_by":     self.http.powered_by,
            "http_cdn_cache":      self.http.cdn_cache_status,
            "http_cache_age_s":    self.http.cache_age_s,
            "http_encoding":       self.http.content_encoding,
            "http_compression":    round(self.http.compression_ratio, 3),
            "http_ratelimit":      self.http.ratelimit_limit,
            "http_cors":           self.http.cors_origin,
            "http_hsts":           int(self.http.strict_transport),
            "http_size_b":         self.http.response_size_b,
            "http_redirects":      len(self.http.redirect_chain),
            # Content layer
            "ct_entropy":          round(self.content.content_entropy, 4),
            "ct_robots":           int(self.content.has_robots_txt),
            "ct_robots_disallow":  self.content.robots_disallow_count,
            "ct_well_known":       int(self.content.has_well_known),
            "ct_json_ld":          int(self.content.has_json_ld),
            "ct_og":               int(self.content.has_open_graph),
            "ct_jwt":              int(self.content.jwt_found),
            "ct_binary_magic":     self.content.binary_magic,
            "ct_cbor":             int(self.content.cbor_detected),
            # Temporal layer
            "tp_samples":          self.temporal.n_samples,
            "tp_latency_mean":     round(self.temporal.latency_mean, 2),
            "tp_latency_std":      round(self.temporal.latency_std, 2),
            "tp_hash_stable":      int(self.temporal.hash_stable),
            "tp_error_rate":       round(self.temporal.error_rate, 3),
        }

    def to_reservoir_vector(self) -> list[float]:
        """
        Fixed-length float vector encoding all protocol dimensions.
        This is the echo state for the reservoir computer.

        Encoding choices:
          · Categorical → ordinal or one-hot compressed to single float
          · Booleans    → 0.0 / 1.0
          · Counts      → log1p normalised
          · Times       → log1p(ms)
          · Ratios      → clipped [0, 1]
          · Unknown/-1  → 0.0
        """
        def safe_log(x): return math.log1p(max(0, x)) if x > 0 else 0.0
        def clip01(x):   return max(0.0, min(1.0, x))

        # TLS version → ordinal
        tls_ord = {"TLSv1": 1, "TLSv1.1": 2, "TLSv1.2": 3, "TLSv1.3": 4}.get(
            self.tls.tls_version, 0) / 4.0

        # Cipher strength → normalised bits
        cipher_norm = clip01(self.tls.cipher_bits / 256.0)

        # RCODE → ordinal
        rcode_ord = {"NOERROR": 1, "NXDOMAIN": 2, "SERVFAIL": 3,
                     "TIMEOUT": 4, "unknown": 0}.get(self.dns.rcode, 0) / 4.0

        # HTTP status family → [1xx=0.2, 2xx=0.4, 3xx=0.6, 4xx=0.8, 5xx=1.0, err=0]
        s = self.http.status
        status_norm = (s // 100) / 5.0 if 100 <= s < 600 else 0.0

        # Content entropy normalised to [0,1] (max theoretical = 8 bits/byte)
        entropy_norm = clip01(self.content.content_entropy / 8.0)

        vector = [
            # DNS (5)
            rcode_ord,
            safe_log(self.dns.resolution_ms),
            safe_log(self.dns.ttl_min),
            safe_log(self.dns.num_records),
            float(self.dns.has_ipv6),
            # TCP (3)
            float(self.tcp.reachable),
            safe_log(self.tcp.connect_ms),
            clip01(self.tcp.ip_ttl / 128.0),
            # TLS (5)
            tls_ord,
            cipher_norm,
            float(self.tls.negotiated_h2),
            clip01(self.tls.cert_days_left / 365.0) if self.tls.cert_days_left >= 0 else 0.0,
            safe_log(self.tls.cert_san_count),
            # HTTP (10)
            status_norm,
            safe_log(self.http.latency_ms),
            safe_log(self.http.cache_age_s),
            safe_log(self.http.response_size_b),
            clip01(self.http.compression_ratio),
            float(self.http.strict_transport),
            float(bool(self.http.cdn_cache_status)),
            float(bool(self.http.ratelimit_limit)),
            float(bool(self.http.cors_origin)),
            safe_log(len(self.http.redirect_chain)),
            # Content (8)
            entropy_norm,
            float(self.content.has_robots_txt),
            safe_log(self.content.robots_disallow_count),
            float(self.content.has_well_known),
            float(self.content.has_json_ld),
            float(self.content.jwt_found),
            float(self.content.cbor_detected),
            float(bool(self.content.binary_magic)),
            # Temporal (5)
            safe_log(self.temporal.latency_mean),
            safe_log(self.temporal.latency_std),
            clip01(self.temporal.error_rate),
            float(self.temporal.hash_stable),
            safe_log(self.temporal.n_samples),
        ]
        return vector  # length = 36


# ═══════════════════════════════════════════════════════════════════════════════
# PROBE IMPLEMENTATIONS
# ═══════════════════════════════════════════════════════════════════════════════

class DNSProbe:
    @staticmethod
    def probe(hostname: str) -> DNSObservation:
        obs = DNSObservation(hostname=hostname)
        t0  = time.monotonic()
        try:
            infos = socket.getaddrinfo(hostname, None)
            obs.resolution_ms = (time.monotonic() - t0) * 1000
            ips               = list({i[4][0] for i in infos})
            obs.resolved_ips  = ips
            obs.num_records   = len(ips)
            obs.has_ipv6      = any(":" in ip for ip in ips)
            obs.rcode         = "NOERROR"

            # Attempt TTL via dnspython if available
            try:
                import dns.resolver
                ans = dns.resolver.resolve(hostname, "A")
                obs.ttl_min = min(r.ttl for r in ans.rrset) if ans.rrset else -1
            except Exception:
                obs.ttl_min = -1

        except socket.gaierror as e:
            obs.resolution_ms = (time.monotonic() - t0) * 1000
            obs.rcode = "NXDOMAIN" if "Name or service not known" in str(e) else "SERVFAIL"
            obs.error = str(e)
        except Exception as e:
            obs.resolution_ms = (time.monotonic() - t0) * 1000
            obs.rcode = "TIMEOUT"
            obs.error = str(e)
        return obs


class TCPProbe:
    @staticmethod
    def probe(hostname: str, port: int = 443, timeout: float = 5.0) -> TCPObservation:
        obs = TCPObservation(hostname=hostname, port=port)
        t0  = time.monotonic()
        try:
            sock = socket.create_connection((hostname, port), timeout=timeout)
            obs.connect_ms = (time.monotonic() - t0) * 1000
            obs.reachable  = True
            # IP TTL from socket (platform-dependent)
            try:
                obs.ip_ttl = sock.getsockopt(socket.IPPROTO_IP, socket.IP_TTL)
            except Exception:
                obs.ip_ttl = -1
            sock.close()
        except (socket.timeout, TimeoutError):
            obs.connect_ms = (time.monotonic() - t0) * 1000
            obs.error      = "timeout"
        except Exception as e:
            obs.connect_ms = (time.monotonic() - t0) * 1000
            obs.error      = str(e)
        return obs


class TLSProbe:
    @staticmethod
    def probe(hostname: str, port: int = 443, timeout: float = 5.0) -> TLSObservation:
        obs = TLSObservation(hostname=hostname)
        try:
            ctx = ssl.create_default_context()
            ctx.set_alpn_protocols(["h2", "http/1.1"])

            with socket.create_connection((hostname, port), timeout=timeout) as raw:
                with ctx.wrap_socket(raw, server_hostname=hostname) as tls:
                    cipher      = tls.cipher()
                    obs.tls_version   = tls.version() or ""
                    obs.cipher_name   = cipher[0] if cipher else ""
                    obs.cipher_bits   = cipher[2] if cipher and cipher[2] else 0
                    obs.alpn_protocol = tls.selected_alpn_protocol() or ""
                    obs.negotiated_h2 = obs.alpn_protocol == "h2"

                    cert = tls.getpeercert()
                    if cert:
                        subj = dict(x[0] for x in cert.get("subject", []))
                        issr = dict(x[0] for x in cert.get("issuer", []))
                        obs.cert_subject = subj.get("commonName", "")
                        obs.cert_issuer  = issr.get("organizationName", "")
                        obs.cert_expiry  = cert.get("notAfter", "")
                        obs.cert_san_count = len(cert.get("subjectAltName", []))

                        # Days until expiry
                        try:
                            import email.utils
                            expiry_ts = ssl.cert_time_to_seconds(obs.cert_expiry)
                            obs.cert_days_left = int((expiry_ts - time.time()) / 86400)
                        except Exception:
                            obs.cert_days_left = -1

        except ssl.SSLError as e:
            obs.error = f"ssl:{e}"
        except Exception as e:
            obs.error = str(e)
        return obs


class HTTPProbe:
    KNOWN_CDN_HEADERS = [
        "cf-cache-status", "x-cache", "x-varnish", "x-amz-cf-id",
        "x-served-by", "x-cache-hits", "fastly-restarts", "x-cdn",
    ]
    RATELIMIT_HEADERS = [
        "x-ratelimit-limit", "ratelimit-limit", "x-rate-limit-limit",
        "x-rate-limit", "retry-after",
    ]
    RATELIMIT_REMAIN  = [
        "x-ratelimit-remaining", "ratelimit-remaining", "x-rate-limit-remaining",
    ]

    @staticmethod
    async def probe(url: str, client: httpx.AsyncClient) -> HTTPObservation:
        obs = HTTPObservation(url=url)
        t0  = time.monotonic()
        try:
            r = await client.get(url, timeout=8.0, follow_redirects=True)
            obs.latency_ms    = (time.monotonic() - t0) * 1000
            obs.status        = r.status_code
            obs.http_version  = f"HTTP/{r.http_version}"
            obs.response_size_b = len(r.content)
            obs.all_headers   = dict(r.headers)
            obs.redirect_chain = [str(h.url) for h in r.history]

            h = {k.lower(): v for k, v in r.headers.items()}

            obs.server           = h.get("server", "")
            obs.powered_by       = h.get("x-powered-by", "")
            obs.via              = h.get("via", "")
            obs.content_type     = h.get("content-type", "")
            obs.content_encoding = h.get("content-encoding", "")
            obs.etag             = h.get("etag", "")
            obs.strict_transport = "strict-transport-security" in h
            obs.cors_origin      = h.get("access-control-allow-origin", "")
            obs.server_timing    = h.get("server-timing", "")

            # CDN cache status — first match wins
            for cdn_h in HTTPProbe.KNOWN_CDN_HEADERS:
                if cdn_h in h:
                    obs.cdn_cache_status = h[cdn_h]
                    break

            # Cache age
            try:
                obs.cache_age_s = int(h.get("age", -1))
            except ValueError:
                obs.cache_age_s = -1

            # Rate limit
            for rl in HTTPProbe.RATELIMIT_HEADERS:
                if rl in h:
                    obs.ratelimit_limit = h[rl]
                    break
            for rr in HTTPProbe.RATELIMIT_REMAIN:
                if rr in h:
                    obs.ratelimit_remain = h[rr]
                    break

            # Compression ratio
            cl = h.get("content-length")
            if cl and obs.content_encoding in ("gzip", "br", "deflate"):
                try:
                    compressed = int(cl)
                    obs.compression_ratio = compressed / max(obs.response_size_b, 1)
                except ValueError:
                    pass

        except Exception as e:
            obs.latency_ms = (time.monotonic() - t0) * 1000
            obs.error      = str(e)
        return obs


class ContentProbe:
    BINARY_MAGIC = {
        b"\x89PNG":   "png",
        b"\xff\xd8\xff": "jpeg",
        b"GIF8":      "gif",
        b"RIFF":      "riff",
        b"\x1f\x8b":  "gzip",
        b"PK\x03\x04": "zip",
        b"%PDF":      "pdf",
        b"\x00asm":   "wasm",
        b"\xcb\xd9":  "msgpack_candidate",
        b"\xa1\xb2\xc3\xd4": "pcap",
    }

    @staticmethod
    def _shannon_entropy(data: bytes) -> float:
        if not data:
            return 0.0
        freq = {}
        for b in data:
            freq[b] = freq.get(b, 0) + 1
        n = len(data)
        return -sum((c/n) * math.log2(c/n) for c in freq.values() if c > 0)

    @staticmethod
    def _decode_jwt_header(token: str) -> Optional[dict]:
        try:
            parts = token.split(".")
            if len(parts) != 3:
                return None
            padding = "=" * (4 - len(parts[0]) % 4)
            return json.loads(base64.urlsafe_b64decode(parts[0] + padding))
        except Exception:
            return None

    @staticmethod
    async def probe(url: str, client: httpx.AsyncClient, base_response: Optional[bytes] = None) -> ContentObservation:
        obs = ContentObservation(url=url)
        parsed = urlparse(url)
        base   = f"{parsed.scheme}://{parsed.netloc}"

        # ── Binary magic on response body ────────────────────────────────────
        body = base_response or b""
        if not body:
            try:
                r    = await client.get(url, timeout=8.0, follow_redirects=True)
                body = r.content
            except Exception as e:
                obs.error = str(e)
                return obs

        obs.content_entropy = ContentProbe._shannon_entropy(body[:4096])

        # Magic bytes
        for magic, ftype in ContentProbe.BINARY_MAGIC.items():
            if body[:len(magic)] == magic:
                obs.binary_magic = ftype
                break

        # CBOR detection (first byte 0xbf/0xa0-0xbf range = CBOR map)
        if body and 0xa0 <= body[0] <= 0xbf:
            obs.cbor_detected = True

        # ── JWT detection in body ─────────────────────────────────────────────
        jwt_pattern = rb'eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}'
        jwt_match = re.search(jwt_pattern, body)
        if jwt_match:
            obs.jwt_found  = True
            hdr = ContentProbe._decode_jwt_header(jwt_match.group(0).decode("ascii", errors="replace"))
            if hdr:
                obs.jwt_claims = hdr  # just the header (alg, typ) — no verify needed

        # ── HTML semantic layer ────────────────────────────────────────────────
        text = ""
        try:
            text = body.decode("utf-8", errors="replace")
        except Exception:
            pass

        if text:
            obs.has_open_graph = 'property="og:' in text or "property='og:" in text
            og_match = re.search(r'property=["\']og:type["\'][^>]*content=["\']([^"\']+)["\']', text)
            if og_match:
                obs.og_type = og_match.group(1)

            obs.has_json_ld = '"@context"' in text
            if obs.has_json_ld:
                types = re.findall(r'"@type"\s*:\s*"([^"]+)"', text)
                obs.json_ld_types = list(set(types))[:10]

            obs.has_schema_org = "schema.org" in text

        # ── robots.txt ────────────────────────────────────────────────────────
        try:
            r = await client.get(f"{base}/robots.txt", timeout=5.0)
            if r.status_code == 200 and "User-agent" in r.text:
                obs.has_robots_txt = True
                obs.robots_disallow_count = r.text.lower().count("disallow:")
        except Exception:
            pass

        # ── /.well-known/ ─────────────────────────────────────────────────────
        known_paths = [
            "security.txt", "openid-configuration", "oauth-authorization-server",
            "nodeinfo", "webfinger", "host-meta", "dnt-policy.txt",
            "change-password", "jwks.json",
        ]
        found_keys = []
        for kp in known_paths:
            try:
                r = await client.get(
                    f"{base}/.well-known/{kp}",
                    timeout=3.0,
                    follow_redirects=False,
                )
                if r.status_code < 400:
                    found_keys.append(kp)
            except Exception:
                continue

        obs.has_well_known  = len(found_keys) > 0
        obs.well_known_keys = found_keys

        return obs


class TemporalProbe:
    @staticmethod
    async def probe(
        url:        str,
        client:     httpx.AsyncClient,
        n_samples:  int   = 4,
        interval_s: float = 2.0,
    ) -> TemporalObservation:
        obs = TemporalObservation(url=url, n_samples=n_samples)
        latencies    = []
        status_codes = []
        hashes       = []
        errors       = 0

        for i in range(n_samples):
            if i > 0:
                await asyncio.sleep(interval_s)
            t0 = time.monotonic()
            try:
                r = await client.get(url, timeout=6.0, follow_redirects=True)
                lat = (time.monotonic() - t0) * 1000
                latencies.append(lat)
                status_codes.append(r.status_code)
                hashes.append(hashlib.sha256(r.content[:512]).hexdigest())
            except Exception:
                errors += 1
                status_codes.append(-1)

        obs.status_codes = status_codes
        obs.error_rate   = errors / n_samples

        if latencies:
            obs.latency_mean = sum(latencies) / len(latencies)
            variance         = sum((l - obs.latency_mean) ** 2 for l in latencies) / len(latencies)
            obs.latency_std  = math.sqrt(variance)
            obs.latency_min  = min(latencies)
            obs.latency_max  = max(latencies)

        obs.hash_stable = len(set(hashes)) <= 1

        return obs


# ═══════════════════════════════════════════════════════════════════════════════
# INTERSTICE PROBE — unified multi-layer observer
# ═══════════════════════════════════════════════════════════════════════════════

class IntersticeProbe:
    """
    Probes a URL across all protocol layers and returns a FullObservation.

    The observation is simultaneously:
      · An extended API_VLI row (to_vli_row)
      · A reservoir echo state vector (to_reservoir_vector)
      · A VL-addressed deterministic state (address)

    This is the stable interpreter structured by API_VLI's infrastructure.
    It reads the internet at the protocol layer — below identity, below UI,
    below tolls — and encodes what it finds as a navigable address.
    """

    def __init__(
        self,
        session_id:        str   = "",
        temporal_samples:  int   = 3,
        temporal_interval: float = 1.5,
        probe_content:     bool  = True,
        probe_temporal:    bool  = True,
    ):
        self.session_id        = session_id
        self.temporal_samples  = temporal_samples
        self.temporal_interval = temporal_interval
        self.probe_content_    = probe_content
        self.probe_temporal_   = probe_temporal

    async def probe_all(self, url: str) -> FullObservation:
        parsed   = urlparse(url)
        hostname = parsed.hostname or ""
        port     = parsed.port or (443 if parsed.scheme == "https" else 80)
        ts       = datetime.now(timezone.utc).isoformat()

        full = FullObservation(url=url, timestamp=ts, session_id=self.session_id)

        # Synchronous probes (DNS, TCP, TLS) — run in thread pool
        loop = asyncio.get_event_loop()

        full.dns = await loop.run_in_executor(None, DNSProbe.probe, hostname)
        full.tcp = await loop.run_in_executor(None, TCPProbe.probe, hostname, port)

        if parsed.scheme == "https":
            full.tls = await loop.run_in_executor(None, TLSProbe.probe, hostname, port)

        # Async probes
        async with httpx.AsyncClient(
            headers={"User-Agent": "INTERSTICE/1.0 (API_VLI protocol probe)"},
            follow_redirects=True,
            http2=True,
        ) as client:
            full.http = await HTTPProbe.probe(url, client)

            if self.probe_content_:
                body = None
                if full.http.response_size_b > 0 and full.http.error == "":
                    # Re-fetch for content analysis (lightweight)
                    try:
                        r    = await client.get(url, timeout=8.0)
                        body = r.content
                    except Exception:
                        pass
                full.content = await ContentProbe.probe(url, client, body)

            if self.probe_temporal_:
                full.temporal = await TemporalProbe.probe(
                    url, client,
                    n_samples  = self.temporal_samples,
                    interval_s = self.temporal_interval,
                )

        return full

    async def probe_batch(
        self,
        urls:        list[str],
        concurrency: int = 16,
    ) -> list[FullObservation]:
        """Probe multiple URLs concurrently with bounded parallelism."""
        sem = asyncio.Semaphore(concurrency)

        async def bounded(url: str) -> FullObservation:
            async with sem:
                return await self.probe_all(url)

        results = await asyncio.gather(*[bounded(u) for u in urls], return_exceptions=True)
        return [r for r in results if isinstance(r, FullObservation)]


# ═══════════════════════════════════════════════════════════════════════════════
# RESERVOIR MATRIX BUILDER
# Converts a list of FullObservations into a matrix suitable for
# reservoir computing — echo state, readout, or VL column law extraction
# ═══════════════════════════════════════════════════════════════════════════════

class ReservoirCore:
    """
    Echo-state reservoir for INTERSTICE vectors.

    Dynamics:
        x[t] = tanh(W_in u[t] + W_res x[t-1])

    The recurrent matrix is sparse and row-normalized so
        rho(W_res) <= ||W_res||_inf <= spectral_radius < 1
    by the induced infinity norm bound. That gives the contraction prior needed
    for echo-state memory while keeping the weights deterministic and portable.
    """

    MAGIC = b"RVCR"

    def __init__(
        self,
        input_dim: int = 36,
        state_dim: int = 128,
        spectral_radius: float = 0.90,
        input_scale: float = 0.35,
        sparsity: float = 0.08,
        seed: str | int = "api-vli-reservoir-core",
        byte_encoding: str = "int16",
    ):
        # Math: W_in is fixed random projection U->X; W_res is a sparse
        # contraction on X. Deterministic seed makes the reservoir addressable.
        self.input_dim = max(1, int(input_dim))
        self.state_dim = max(1, int(state_dim))
        self.spectral_radius = max(0.0, min(0.999, float(spectral_radius)))
        self.input_scale = abs(float(input_scale))
        self.sparsity = max(0.0, min(1.0, float(sparsity)))
        self.seed = str(seed)
        self.byte_encoding = str(byte_encoding or "int16")
        self.timestep = 0
        self.state: list[float] = [0.0 for _ in range(self.state_dim)]
        rng = random.Random(self.seed)
        self.w_in = self._build_input_weights(rng)
        self.w_res = self._build_recurrent_weights(rng)

    def _build_input_weights(self, rng: random.Random) -> list[list[float]]:
        # Math: W_in[i,j] ~ Uniform(-alpha, alpha), a random feature projection
        # from 36 protocol channels into the reservoir state space X.
        return [
            [rng.uniform(-self.input_scale, self.input_scale) for _ in range(self.input_dim)]
            for _ in range(self.state_dim)
        ]

    def _build_recurrent_weights(self, rng: random.Random) -> list[list[tuple[int, float]]]:
        # Math: each row has ||row||_1 <= spectral_radius, so Gershgorin and the
        # induced norm bound imply rho(W_res) <= spectral_radius.
        fan_in = max(1, int(round(self.state_dim * self.sparsity)))
        rows: list[list[tuple[int, float]]] = []
        for _ in range(self.state_dim):
            cols = rng.sample(range(self.state_dim), k=min(fan_in, self.state_dim))
            raw = [(col, rng.uniform(-1.0, 1.0)) for col in cols]
            scale = sum(abs(weight) for _, weight in raw) or 1.0
            rows.append([(col, (weight / scale) * self.spectral_radius) for col, weight in raw])
        return rows

    @property
    def recurrent_row_l1_max(self) -> float:
        # Math: max_i sum_j |W_res[i,j]| is the infinity norm certificate used
        # to bound the recurrent spectral radius.
        return max((sum(abs(weight) for _, weight in row) for row in self.w_res), default=0.0)

    def reset(self) -> None:
        # Math: reset sets x[0]=0, giving a reproducible initial condition for
        # comparing byte traces under the same input stream.
        self.timestep = 0
        self.state = [0.0 for _ in range(self.state_dim)]

    def _normalise_input(self, u: Sequence[float]) -> list[float]:
        # Math: u is projected to R^input_dim by truncation/padding, preserving
        # a fixed vector space for every probe even when callers provide drift.
        values = [float(item) for item in list(u)[: self.input_dim]]
        if len(values) < self.input_dim:
            values.extend([0.0] * (self.input_dim - len(values)))
        return values

    def step(self, u: Sequence[float]) -> bytes:
        # Math: x[t]=tanh(W_in*u[t]+W_res*x[t-1]); the returned byte string is
        # Q(x[t]), a quantized addressable state for byte-language context.
        vector = self._normalise_input(u)
        previous = self.state
        next_state: list[float] = []
        for row_index in range(self.state_dim):
            drive = sum(weight * value for weight, value in zip(self.w_in[row_index], vector))
            recur = sum(weight * previous[col] for col, weight in self.w_res[row_index])
            next_state.append(math.tanh(drive + recur))
        self.state = next_state
        self.timestep += 1
        return self.state_bytes()

    def state_bytes(self, encoding: str | None = None) -> bytes:
        # Math: Q_int16 maps x_i in [-1,1] to signed integers in [-32767,32767];
        # Q_float32 keeps IEEE-754 bytes for easier numeric inspection.
        active = str(encoding or self.byte_encoding)
        if active == "float32":
            return struct.pack("<" + "f" * self.state_dim, *self.state)
        clipped = [max(-1.0, min(1.0, value)) for value in self.state]
        quantized = [int(round(value * 32767.0)) for value in clipped]
        return struct.pack("<" + "h" * self.state_dim, *quantized)

    def drain(self, include_header: bool = True) -> bytes:
        # Math: drain emits H||Q(x[t]); header H fixes dimensions and timestep,
        # making the byte-LM context self-delimiting.
        payload = self.state_bytes()
        if not include_header:
            return payload
        header = struct.pack("<4sHHQ", self.MAGIC, self.input_dim, self.state_dim, self.timestep)
        return header + payload

    @staticmethod
    def observation_token(obs: FullObservation) -> bytes:
        # Math: a FullObservation address is a 256-bit vocabulary symbol; hex
        # decoding maps the VL address directly into byte-language tokens.
        return bytes.fromhex(obs.address)

    def bytes_to_action(
        self,
        output_bytes: bytes,
        *,
        candidate_urls: Sequence[str] | None = None,
        candidate_fields: Sequence[str] | None = None,
        batch_size: int = 1,
    ) -> dict[str, Any]:
        # Math: action selection is a deterministic hash projection from byte
        # output b to finite action sets U and F: index = H(b) mod |set|.
        digest = hashlib.sha256(bytes(output_bytes)).digest()
        urls = [str(item) for item in (candidate_urls or []) if str(item)]
        fields = [str(item) for item in (candidate_fields or []) if str(item)]
        selected_urls: list[str] = []
        if urls:
            count = max(1, min(int(batch_size), len(urls)))
            start = int.from_bytes(digest[:4], "big") % len(urls)
            selected_urls = [urls[(start + offset) % len(urls)] for offset in range(count)]
        selected_field = ""
        if fields:
            selected_field = fields[int.from_bytes(digest[4:8], "big") % len(fields)]
        return {
            "next_urls": selected_urls,
            "intent": selected_field,
            "action_digest": hashlib.sha256(bytes(output_bytes)).hexdigest(),
            "state_timestep": self.timestep,
        }


class ReservoirMatrix:
    """
    Builds the reservoir state matrix from a collection of observations.

    Each row is a 36-dimensional echo state vector from one URL probe.
    Repeated probes of the same URL over time form a time series column.

    The matrix is the substrate for:
      · Echo state network readout training
      · VL column law extraction (AR(p) per channel)
      · Anomaly detection (deviation from learned column law)
      · Intent routing (find URLs whose echo states cluster near a target)
    """

    def __init__(self):
        self.observations: list[FullObservation] = []
        self.matrix:       list[list[float]]     = []
        self.labels:       list[str]             = []   # url per row

    def add(self, obs: FullObservation):
        # Math: snapshot row r_i = E(obs_i) keeps the non-recurrent readout
        # basis for cosine search and CSV export.
        vec = obs.to_reservoir_vector()
        if len(vec) == 36:
            self.observations.append(obs)
            self.matrix.append(vec)
            self.labels.append(obs.url)

    def add_batch(self, observations: list[FullObservation]):
        # Math: batch addition preserves observation order, so rows define the
        # same temporal input stream used by ReservoirCore.drive.
        for obs in observations:
            self.add(obs)

    def column_stats(self) -> dict:
        """Per-dimension mean and std across all observations."""
        # Math: column moments estimate E[u_d] and Var[u_d] over the observed
        # protocol substrate, useful as readout normalization statistics.
        if not self.matrix:
            return {}
        n   = len(self.matrix)
        dim = len(self.matrix[0])
        stats = {}
        for d in range(dim):
            col    = [self.matrix[r][d] for r in range(n)]
            mean   = sum(col) / n
            std    = math.sqrt(sum((x - mean) ** 2 for x in col) / n)
            stats[d] = {"mean": round(mean, 4), "std": round(std, 4),
                        "min": round(min(col), 4), "max": round(max(col), 4)}
        return stats

    def to_csv_rows(self) -> list[dict]:
        """Flat CSV-compatible rows, one per observation."""
        # Math: row export materializes E(obs_i) as named scalar coordinates
        # rv_00..rv_35 while retaining the original VL address token.
        rows = []
        for obs in self.observations:
            row  = obs.to_vli_row()
            vec  = obs.to_reservoir_vector()
            row.update({f"rv_{i:02d}": round(v, 5) for i, v in enumerate(vec)})
            rows.append(row)
        return rows

    def cosine_similarity(self, a: list[float], b: list[float]) -> float:
        # Math: cos(a,b)=<a,b>/(||a|| ||b||), the linear readout proxy used
        # before a trained byte model replaces nearest-neighbor search.
        dot  = sum(x * y for x, y in zip(a, b))
        na   = math.sqrt(sum(x * x for x in a))
        nb   = math.sqrt(sum(x * x for x in b))
        if na == 0 or nb == 0:
            return 0.0
        return dot / (na * nb)

    def nearest(self, query_vec: list[float], top_k: int = 5) -> list[dict]:
        """Find observations whose reservoir vector is closest to query_vec."""
        # Math: nearest returns arg top_k over cosine similarity on snapshot
        # vectors; it is a readout approximation, not learned dynamics.
        scored = [
            {
                "url":        self.labels[i],
                "similarity": self.cosine_similarity(query_vec, self.matrix[i]),
                "address":    self.observations[i].address,
            }
            for i in range(len(self.matrix))
        ]
        return sorted(scored, key=lambda x: -x["similarity"])[:top_k]

    def drive_core(self, core: ReservoirCore | None = None) -> list[bytes]:
        # Math: driving composes the snapshot stream u[1:T] with recurrent law
        # x[t]=tanh(W_in*u[t]+W_res*x[t-1]), yielding byte states Q(x[t]).
        active_core = core or ReservoirCore(input_dim=36)
        return [active_core.step(row) for row in self.matrix]


# ═══════════════════════════════════════════════════════════════════════════════
# API_VLI INTEGRATION POINT
# Drop-in function to enrich any VLI endpoint list with interstice observations
# ═══════════════════════════════════════════════════════════════════════════════

async def enrich_vli_endpoints(
    endpoints:  list[dict],
    session_id: str,
    sample:     int  = 50,
    output_csv: str  = "interstice_observations.csv",
) -> ReservoirMatrix:
    """
    Given an API_VLI endpoint list, probe a sample with IntersticeProbe,
    build a ReservoirMatrix, and write extended observations to CSV.

    Returns the populated ReservoirMatrix.
    """
    import csv
    from pathlib import Path

    urls  = [e["url"] for e in endpoints if e.get("url")][:sample]
    probe = IntersticeProbe(
        session_id       = session_id,
        temporal_samples = 3,
        probe_content    = True,
        probe_temporal   = True,
    )

    print(f"\n[INTERSTICE] probing {len(urls)} endpoints across all protocol layers...")
    observations = await probe.probe_batch(urls, concurrency=8)

    matrix = ReservoirMatrix()
    matrix.add_batch(observations)

    rows = matrix.to_csv_rows()
    if rows:
        path   = Path(output_csv)
        fields = list(rows[0].keys())
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            w.writerows(rows)
        print(f"[INTERSTICE] {len(rows)} enriched observations → {output_csv}")
        print(f"[INTERSTICE] reservoir matrix: {len(matrix.matrix)} × {len(matrix.matrix[0]) if matrix.matrix else 0}")

    stats = matrix.column_stats()
    print(f"[INTERSTICE] channel stats computed for {len(stats)} dimensions")

    return matrix


# ═══════════════════════════════════════════════════════════════════════════════
# ENTRY POINT
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import argparse, csv as _csv
    from pathlib import Path

    parser = argparse.ArgumentParser(
        description="INTERSTICE.py — Protocol-layer interstitial space extractor",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Probe a single URL across all layers
  python INTERSTICE.py --url https://api.github.com

  # Probe multiple URLs, write reservoir matrix CSV
  python INTERSTICE.py --urls https://api.github.com https://httpbin.org --output matrix.csv

  # Integrate with API_VLI output
  python INTERSTICE.py --vli-endpoints endpoints_s001.json --sample 30
        """
    )
    parser.add_argument("--url",           type=str,          help="Single URL to probe")
    parser.add_argument("--urls",          type=str, nargs="+", help="Multiple URLs to probe")
    parser.add_argument("--vli-endpoints", type=str,          help="API_VLI endpoints JSON file")
    parser.add_argument("--sample",        type=int, default=50, help="Max endpoints to probe")
    parser.add_argument("--output",        type=str, default="interstice_observations.csv")
    parser.add_argument("--session",       type=str, default="")
    parser.add_argument("--no-content",    action="store_true")
    parser.add_argument("--no-temporal",   action="store_true")

    args = parser.parse_args()

    async def main():
        session_id = args.session or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

        if args.vli_endpoints:
            endpoints = json.loads(Path(args.vli_endpoints).read_text())
            await enrich_vli_endpoints(endpoints, session_id, args.sample, args.output)
            return

        urls = []
        if args.url:
            urls = [args.url]
        elif args.urls:
            urls = args.urls

        if not urls:
            print("Provide --url, --urls, or --vli-endpoints")
            return

        probe = IntersticeProbe(
            session_id       = session_id,
            probe_content    = not args.no_content,
            probe_temporal   = not args.no_temporal,
        )

        if len(urls) == 1:
            obs = await probe.probe_all(urls[0])
            print(f"\n── Full Observation ──────────────────────────────")
            print(f"  address: {obs.address}")
            print(f"  dns:     rcode={obs.dns.rcode}  ttl={obs.dns.ttl_min}  ms={obs.dns.resolution_ms:.1f}")
            print(f"  tcp:     reachable={obs.tcp.reachable}  connect={obs.tcp.connect_ms:.1f}ms  ttl={obs.tcp.ip_ttl}")
            print(f"  tls:     {obs.tls.tls_version}  {obs.tls.cipher_name}  alpn={obs.tls.alpn_protocol}")
            print(f"  http:    {obs.http.status}  server='{obs.http.server}'  cdn='{obs.http.cdn_cache_status}'")
            print(f"  content: entropy={obs.content.content_entropy:.3f}  jwt={obs.content.jwt_found}  wk={obs.content.well_known_keys}")
            print(f"  temporal: mean={obs.temporal.latency_mean:.1f}ms  stable={obs.temporal.hash_stable}")
            print(f"\n── Reservoir Vector (36 dims) ────────────────────")
            vec = obs.to_reservoir_vector()
            print(" ".join(f"{v:.3f}" for v in vec))
        else:
            observations = await probe.probe_batch(urls)
            matrix = ReservoirMatrix()
            matrix.add_batch(observations)
            rows = matrix.to_csv_rows()
            if rows:
                from pathlib import Path as _P
                fields = list(rows[0].keys())
                with open(args.output, "w", newline="", encoding="utf-8") as f:
                    w = _csv.DictWriter(f, fieldnames=fields)
                    w.writeheader()
                    w.writerows(rows)
                print(f"\n{len(rows)} observations written → {args.output}")

    asyncio.run(main())
