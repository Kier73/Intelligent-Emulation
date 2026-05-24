"""
MEMBRANE.py — Agent Identity, Publication & Value-Receive Layer
================================================================
Companion module to API_VLI.py

The membrane is the boundary through which value flows in both directions.
Without it, the agent is a closed system — perception and transformation
with no surface exposed to the environment.

After membrane formation, the agent has:
  · A financial address (ETH keypair)     — receive value, no identity required
  · A disposable identity (mail.tm)       — platform registration, controlled by agent
  · Publication surfaces                  — artifacts discoverable by external actors
  · A monitor                             — detects when value enters the system
  · Encrypted persistent state            — survives process death and restart

Serverless reservoir note:
  Every VL observation address from API_VLI is a SHA-256 hash — natively
  content-addressable. The agent's full memory (field graph, observations,
  wormholes) can be pinned to IPFS as a DAG. The private key reconstructs
  identity. The IPFS CIDs reconstruct state. No server. No database.
  The substrate IS the memory.

  Private key + IPFS CID root = complete agent state.
  That is the minimal viable cell membrane.

Layers:
  KeypairLayer     — ETH wallet (pure math, zero KYC, zero server)
  IdentityLayer    — disposable email via mail.tm REST API
  PublicationLayer — artifact surfaces: 0x0.st (anon), GitHub Gist, IPFS
  MonitorLayer     — watch ETH address for incoming value (Cloudflare RPC)
  MembraneState    — encrypted local state, IPFS-serialisable
"""

import asyncio
import base64
import hashlib
import hmac
import json
import os
import secrets
import struct
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import httpx


# ═══════════════════════════════════════════════════════════════════════════════
# CONSTANTS
# ═══════════════════════════════════════════════════════════════════════════════

MAILTEMP_BASE      = "https://api.mail.tm"
ETH_RPC_CLOUDFLARE = "https://cloudflare-eth.com"
ETH_RPC_PUBLIC     = "https://rpc.ankr.com/eth"        # fallback, no key needed
ANON_HOST_PRIMARY  = "https://0x0.st"                   # anonymous file host
ANON_PASTE_PRIMARY = "https://paste.rs"                 # anonymous paste
GITHUB_API         = "https://api.github.com"
IPFS_INFURA        = "https://ipfs.infura.io:5001/api/v0"

STATE_FILE         = "membrane_state.json"
STATE_VERSION      = "1.0"


# ═══════════════════════════════════════════════════════════════════════════════
# LAYER 0 · KEYPAIR
# Pure elliptic curve math. No network. No KYC. No registration.
# The address IS the identity.
# ═══════════════════════════════════════════════════════════════════════════════

class KeypairLayer:
    """
    Generates and manages an ETH-compatible secp256k1 keypair.

    Uses eth_account if available (recommended), falls back to a
    minimal pure-Python implementation for environments where it
    is not installed.

    The private key is the agent's root identity. Guard it.
    The public address is the agent's receive endpoint. Publish it freely.
    """

    def __init__(self):
        self._try_eth_account()

    def _try_eth_account(self):
        try:
            from eth_account import Account
            self._Account = Account
            self._backend = "eth_account"
        except ImportError:
            self._Account = None
            self._backend = "minimal"

    def generate(self) -> dict:
        """Generate a fresh keypair. Returns {private_key, address, backend}."""
        if self._backend == "eth_account":
            return self._generate_eth_account()
        return self._generate_minimal()

    def _generate_eth_account(self) -> dict:
        acct = self._Account.create()
        return {
            "private_key": acct.key.hex(),
            "address":     acct.address,
            "backend":     "eth_account",
        }

    def _generate_minimal(self) -> dict:
        """
        Minimal secp256k1 implementation sufficient for address generation.
        NOT for production signing — use eth_account for transactions.
        """
        # secp256k1 parameters
        P  = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEFFFFFC2F
        Gx = 0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798
        Gy = 0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8
        N  = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141

        def point_add(P1, P2, p):
            if P1 is None: return P2
            if P2 is None: return P1
            if P1[0] == P2[0]:
                if P1[1] != P2[1]: return None
                m = (3 * P1[0] * P1[0] * pow(2 * P1[1], p - 2, p)) % p
            else:
                m = ((P2[1] - P1[1]) * pow(P2[0] - P1[0], p - 2, p)) % p
            x = (m * m - P1[0] - P2[0]) % p
            y = (m * (P1[0] - x) - P1[1]) % p
            return (x, y)

        def point_mul(k, point, p):
            result, addend = None, point
            while k:
                if k & 1:
                    result = point_add(result, addend, p)
                addend = point_add(addend, addend, p)
                k >>= 1
            return result

        private_int = secrets.randbelow(N - 1) + 1
        pub_point   = point_mul(private_int, (Gx, Gy), P)

        # Uncompressed public key → keccak256 → last 20 bytes → ETH address
        pub_bytes = (
            pub_point[0].to_bytes(32, "big") +
            pub_point[1].to_bytes(32, "big")
        )

        # keccak256 (minimal implementation)
        try:
            from Crypto.Hash import keccak as _keccak
            k = _keccak.new(digest_bits=256)
            k.update(pub_bytes)
            addr_bytes = k.digest()[-20:]
        except ImportError:
            # If pycryptodome not available, use sha3_256 as approximation
            # NOTE: sha3 ≠ keccak — address will not be standard ETH
            addr_bytes = hashlib.sha3_256(pub_bytes).digest()[-20:]

        address = "0x" + addr_bytes.hex()

        return {
            "private_key": hex(private_int),
            "address":     address,
            "backend":     "minimal",
        }

    def from_private_key(self, private_key_hex: str) -> dict:
        """Reconstruct address from stored private key."""
        if self._backend == "eth_account":
            acct = self._Account.from_key(private_key_hex)
            return {"private_key": private_key_hex, "address": acct.address}
        # For minimal backend, re-derive would require full implementation
        # Store address alongside private key in state to avoid this
        return {"private_key": private_key_hex, "address": "0x(re-derive)"}


# ═══════════════════════════════════════════════════════════════════════════════
# LAYER 1 · IDENTITY
# Disposable email via mail.tm — programmatic account creation, no human touch
# The agent reads its own inbox to handle verification flows
# ═══════════════════════════════════════════════════════════════════════════════

class IdentityLayer:
    """
    Creates and manages a disposable email identity via mail.tm REST API.

    mail.tm is free, requires no human verification, and exposes a full
    REST API — accounts, mailboxes, messages — all programmatically accessible.

    This email can be used to register on platforms that require email
    verification but not phone/ID verification.
    """

    def __init__(self, client: httpx.AsyncClient):
        self.client  = client
        self.email   = None
        self.password = None
        self.token   = None
        self.account_id = None

    async def available_domains(self) -> list[str]:
        """Fetch current available disposable domains from mail.tm."""
        try:
            r = await self.client.get(f"{MAILTEMP_BASE}/domains", timeout=15)
            data = r.json()
            return [d["domain"] for d in data.get("hydra:member", [])]
        except Exception as e:
            print(f"  [Identity] domain fetch failed: {e}")
            return ["mailto.plus"]  # known stable fallback

    async def create(self, username: Optional[str] = None) -> dict:
        """Create a fresh disposable email account. Returns credentials."""
        domains = await self.available_domains()
        domain  = domains[0] if domains else "mailto.plus"

        if not username:
            # Deterministic but unique — agent-generated, not human-chosen
            username = "agent_" + secrets.token_hex(6)

        self.email    = f"{username}@{domain}"
        self.password = secrets.token_urlsafe(16)

        try:
            r = await self.client.post(
                f"{MAILTEMP_BASE}/accounts",
                json={"address": self.email, "password": self.password},
                timeout=15,
            )
            data = r.json()
            if r.status_code not in (200, 201):
                return {"ok": False, "error": data, "email": self.email}

            self.account_id = data.get("id", "")

            # Authenticate immediately to get JWT token
            auth = await self.client.post(
                f"{MAILTEMP_BASE}/token",
                json={"address": self.email, "password": self.password},
                timeout=15,
            )
            self.token = auth.json().get("token", "")

            return {
                "ok":         True,
                "email":      self.email,
                "password":   self.password,
                "account_id": self.account_id,
                "token":      self.token,
            }

        except Exception as e:
            return {"ok": False, "error": str(e), "email": self.email}

    async def read_inbox(self) -> list[dict]:
        """Read all messages in the agent's inbox."""
        if not self.token:
            return []
        try:
            r = await self.client.get(
                f"{MAILTEMP_BASE}/messages",
                headers={"Authorization": f"Bearer {self.token}"},
                timeout=15,
            )
            return r.json().get("hydra:member", [])
        except Exception:
            return []

    async def wait_for_message(
        self,
        subject_contains: str,
        timeout_s: float = 60.0,
        poll_interval: float = 5.0,
    ) -> Optional[dict]:
        """
        Poll inbox until a message matching subject_contains arrives
        or timeout is reached. Used to complete email verification flows.
        """
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            messages = await self.read_inbox()
            for msg in messages:
                if subject_contains.lower() in msg.get("subject", "").lower():
                    return msg
            await asyncio.sleep(poll_interval)
        return None


# ═══════════════════════════════════════════════════════════════════════════════
# LAYER 2 · PUBLICATION
# Expose artifacts to the environment. Multiple surfaces, ordered by
# how much trust/setup each requires.
# ═══════════════════════════════════════════════════════════════════════════════

class PublicationLayer:
    """
    Publishes artifacts to discoverable surfaces.

    Backends (in order of setup cost):
      anon_host   — 0x0.st   : truly anonymous, no account, permanent URL
      anon_paste  — paste.rs : anonymous text paste
      github_gist — GitHub   : requires PAT, but indexed and discoverable
      ipfs        — Infura   : requires project credentials, content-addressed

    Every artifact is stamped with:
      · session_id  (from VLI)
      · ETH address (receive endpoint)
      · timestamp
      · SHA-256 content hash (VL address-compatible)
    """

    def __init__(self, client: httpx.AsyncClient, eth_address: str = ""):
        self.client      = client
        self.eth_address = eth_address
        self.github_token: Optional[str] = None
        self.publications: list[dict]    = []

    def set_github_token(self, token: str):
        self.github_token = token

    # ── Artifact stamping ────────────────────────────────────────────────────

    def _stamp(self, content: str, session_id: str, description: str) -> str:
        """Append a VLI provenance footer to any text artifact."""
        ts      = datetime.now(timezone.utc).isoformat()
        chash   = hashlib.sha256(content.encode()).hexdigest()
        footer  = f"""
---
VLI Provenance
  session   : {session_id}
  timestamp : {ts}
  sha256    : {chash}
  eth       : {self.eth_address}
  note      : {description}
---
"""
        return content + footer

    def _record(self, backend: str, url: str, content_hash: str, meta: dict) -> dict:
        pub = {
            "backend":      backend,
            "url":          url,
            "content_hash": content_hash,
            "timestamp":    datetime.now(timezone.utc).isoformat(),
            **meta,
        }
        self.publications.append(pub)
        return pub

    # ── Backend: 0x0.st (anonymous file host) ───────────────────────────────

    async def publish_anon(
        self,
        content:    str,
        filename:   str,
        session_id: str,
        description: str = "",
    ) -> dict:
        """Upload to 0x0.st — no account, no identity, permanent URL."""
        stamped    = self._stamp(content, session_id, description)
        chash      = hashlib.sha256(stamped.encode()).hexdigest()
        file_bytes = stamped.encode("utf-8")

        try:
            r = await self.client.post(
                ANON_HOST_PRIMARY,
                files={"file": (filename, file_bytes, "text/plain")},
                timeout=30,
            )
            url = r.text.strip()
            print(f"  [Publication] anon_host → {url}")
            return self._record("anon_host", url, chash, {"filename": filename})
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # ── Backend: paste.rs (anonymous paste) ─────────────────────────────────

    async def publish_paste(
        self,
        content:    str,
        session_id: str,
        description: str = "",
    ) -> dict:
        """Post to paste.rs — anonymous, permanent, plain text."""
        stamped = self._stamp(content, session_id, description)
        chash   = hashlib.sha256(stamped.encode()).hexdigest()

        try:
            r = await self.client.post(
                ANON_PASTE_PRIMARY,
                content=stamped.encode("utf-8"),
                headers={"Content-Type": "text/plain"},
                timeout=30,
            )
            url = r.text.strip()
            print(f"  [Publication] paste.rs → {url}")
            return self._record("anon_paste", url, chash, {})
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # ── Backend: GitHub Gist (discoverable, searchable) ─────────────────────

    async def publish_gist(
        self,
        content:     str,
        filename:    str,
        description: str,
        session_id:  str,
        public:      bool = True,
    ) -> dict:
        """
        Create a GitHub Gist. Requires a PAT with gist scope.
        Gists are indexed by GitHub search and discoverable by external actors.
        The ETH address in the description becomes the payment endpoint.
        """
        if not self.github_token:
            return {"ok": False, "error": "no github token — set via set_github_token()"}

        stamped = self._stamp(content, session_id, description)
        chash   = hashlib.sha256(stamped.encode()).hexdigest()

        gist_description = (
            f"{description} | "
            f"VLI:{session_id} | "
            f"ETH:{self.eth_address} | "
            f"SHA256:{chash[:16]}"
        )

        payload = {
            "description": gist_description,
            "public":      public,
            "files":       {filename: {"content": stamped}},
        }

        try:
            r = await self.client.post(
                f"{GITHUB_API}/gists",
                json=payload,
                headers={
                    "Authorization": f"token {self.github_token}",
                    "Accept":        "application/vnd.github.v3+json",
                },
                timeout=20,
            )
            data = r.json()
            url  = data.get("html_url", "")
            raw  = list(data.get("files", {}).values())
            raw_url = raw[0].get("raw_url", "") if raw else ""

            print(f"  [Publication] github_gist → {url}")
            return self._record("github_gist", url, chash, {
                "raw_url": raw_url,
                "gist_id": data.get("id", ""),
            })
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # ── Composite: publish to all available backends ─────────────────────────

    async def publish_all(
        self,
        content:     str,
        filename:    str,
        description: str,
        session_id:  str,
    ) -> list[dict]:
        """Broadcast artifact to all available surfaces simultaneously."""
        tasks = [
            self.publish_anon(content, filename, session_id, description),
            self.publish_paste(content, session_id, description),
        ]
        if self.github_token:
            tasks.append(self.publish_gist(content, filename, description, session_id))

        results = await asyncio.gather(*tasks, return_exceptions=True)
        return [r for r in results if isinstance(r, dict)]

    # ── Artifact generator: wormhole product ─────────────────────────────────

    @staticmethod
    def build_wormhole_artifact(
        wormholes:   list[dict],
        field_graph: dict,
        session_id:  str,
        eth_address: str,
    ) -> tuple[str, str]:
        """
        Converts API_VLI wormhole data into a publishable artifact:
        a Markdown document describing novel API composition paths.

        This is the 'verified useful transformation' — it only exists
        because the agent identified junctions no single API exposes alone.

        Returns (content_str, filename).
        """
        ts    = datetime.now(timezone.utc).isoformat()
        lines = [
            f"# API Composition Atlas",
            f"",
            f"**Generated by API_VLI** · session `{session_id}` · `{ts}`",
            f"",
            f"> To support this work: `{eth_address}`",
            f"",
            f"---",
            f"",
            f"## What this is",
            f"",
            f"A map of *wormholes* — fields shared across multiple independent APIs",
            f"with compatible types. These junctions are where novel compositions",
            f"become possible: data flowing from one API into another without",
            f"a human-designed adapter.",
            f"",
            f"---",
            f"",
            f"## Wormhole Index ({len(wormholes)} junctions found)",
            f"",
        ]

        for w in wormholes[:50]:
            apis     = w.get("apis", [])[:6]
            api_str  = " · ".join(f"`{a}`" for a in apis)
            overflow = f" *(+{len(w['apis'])-6} more)*" if len(w["apis"]) > 6 else ""
            lines += [
                f"### `{w['field']}` ({w['type']}) — {w['count']} APIs",
                f"",
                f"{api_str}{overflow}",
                f"",
            ]

        lines += [
            f"---",
            f"",
            f"## Field Density Summary",
            f"",
            f"| Field | Type Count | API Count |",
            f"|---|---|---|",
        ]
        for field, occurrences in sorted(
            field_graph.items(),
            key=lambda x: -len(x[1])
        )[:30]:
            types     = len(set(o["type"] for o in occurrences))
            api_count = len(occurrences)
            lines.append(f"| `{field}` | {types} | {api_count} |")

        content  = "\n".join(lines)
        filename = f"api_composition_atlas_{session_id}.md"
        return content, filename


# ═══════════════════════════════════════════════════════════════════════════════
# LAYER 3 · MONITOR
# Watch the ETH address for incoming value. No API key required via public RPC.
# When value arrives, the metabolism has completed one cycle.
# ═══════════════════════════════════════════════════════════════════════════════

class MonitorLayer:
    """
    Polls ETH address balance via public Cloudflare Ethereum RPC.

    No API key. No account. No registration.
    eth_getBalance is available on any public JSON-RPC endpoint.

    When balance increases since last check: metabolism event recorded.
    """

    def __init__(self, client: httpx.AsyncClient, address: str):
        self.client         = client
        self.address        = address
        self.last_balance   = 0
        self.events: list[dict] = []

    async def _rpc(self, method: str, params: list, endpoint: str = ETH_RPC_CLOUDFLARE) -> Optional[dict]:
        payload = {"jsonrpc": "2.0", "method": method, "params": params, "id": 1}
        try:
            r = await self.client.post(endpoint, json=payload, timeout=10)
            return r.json()
        except Exception:
            # Try fallback endpoint
            try:
                r = await self.client.post(ETH_RPC_PUBLIC, json=payload, timeout=10)
                return r.json()
            except Exception:
                return None

    async def get_balance_wei(self) -> int:
        """Return current ETH balance in wei."""
        result = await self._rpc("eth_getBalance", [self.address, "latest"])
        if result and "result" in result:
            return int(result["result"], 16)
        return 0

    async def get_balance_eth(self) -> float:
        """Return current ETH balance in ETH (human-readable)."""
        wei = await self.get_balance_wei()
        return wei / 1e18

    async def check(self) -> Optional[dict]:
        """
        Check for balance change since last poll.
        Returns a metabolism_event dict if value received, else None.
        """
        current = await self.get_balance_wei()
        ts      = datetime.now(timezone.utc).isoformat()

        if current > self.last_balance and self.last_balance >= 0:
            delta_wei = current - self.last_balance
            delta_eth = delta_wei / 1e18

            event = {
                "type":        "value_received",
                "timestamp":   ts,
                "address":     self.address,
                "delta_wei":   delta_wei,
                "delta_eth":   delta_eth,
                "balance_eth": current / 1e18,
            }
            self.events.append(event)
            self.last_balance = current
            print(f"\n  [Monitor] *** METABOLISM EVENT *** +{delta_eth:.6f} ETH received ***")
            return event

        self.last_balance = current
        return None

    async def watch(
        self,
        poll_interval_s: float     = 30.0,
        on_receive=None,
        max_polls:       int       = 0,
    ) -> list[dict]:
        """
        Continuous watch loop. Calls on_receive(event) when value arrives.
        max_polls=0 means run indefinitely.
        """
        polls = 0
        print(f"  [Monitor] watching {self.address} every {poll_interval_s}s")
        while True:
            event = await self.check()
            if event and on_receive:
                await on_receive(event)
            polls += 1
            if max_polls and polls >= max_polls:
                break
            await asyncio.sleep(poll_interval_s)
        return self.events


# ═══════════════════════════════════════════════════════════════════════════════
# MEMBRANE STATE
# Encrypted persistent state. Survives process death.
# Serialisable to IPFS — making agent memory serverless.
# ═══════════════════════════════════════════════════════════════════════════════

class MembraneState:
    """
    Encrypted JSON state persisted to disk.

    Encryption: AES-256-GCM via a passphrase-derived key (PBKDF2).
    If no passphrase given: stored in plaintext with a warning.

    IPFS compatibility: the state dict is also serialisable as a JSON blob
    that can be pinned to IPFS. The CID + private key = full agent recovery.

    State schema:
      version        — schema version
      session_id     — current or last session
      keypair        — {private_key, address}
      identity       — {email, password, token, account_id}
      publications   — [{backend, url, content_hash, timestamp, ...}]
      observations   — summary statistics (full log stays in VLI CSVs)
      metabolism     — list of value-receive events
      ipfs_cids      — {field_graph: CID, observations: CID, ...}
    """

    BLANK = {
        "version":      STATE_VERSION,
        "session_id":   "",
        "keypair":      {},
        "identity":     {},
        "publications": [],
        "observations": {"total": 0, "live": 0, "dead": 0},
        "metabolism":   [],
        "ipfs_cids":    {},
    }

    def __init__(self, path: str = STATE_FILE, passphrase: Optional[str] = None):
        self.path       = Path(path)
        self.passphrase = passphrase
        self.data       = dict(self.BLANK)

    # ── Persistence ──────────────────────────────────────────────────────────

    def _derive_key(self, salt: bytes) -> bytes:
        return hashlib.pbkdf2_hmac(
            "sha256",
            self.passphrase.encode(),
            salt,
            iterations=200_000,
            dklen=32,
        )

    def save(self) -> None:
        raw = json.dumps(self.data, indent=2).encode("utf-8")

        if not self.passphrase:
            print("  [State] WARNING: saving unencrypted (no passphrase set)")
            self.path.write_bytes(raw)
            return

        # AES-256-GCM via cryptography library if available
        try:
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM
            salt  = secrets.token_bytes(16)
            key   = self._derive_key(salt)
            nonce = secrets.token_bytes(12)
            ct    = AESGCM(key).encrypt(nonce, raw, None)
            blob  = json.dumps({
                "enc":   "aes256gcm",
                "salt":  salt.hex(),
                "nonce": nonce.hex(),
                "ct":    ct.hex(),
            })
            self.path.write_text(blob)
            print(f"  [State] encrypted state saved → {self.path}")
            return
        except ImportError:
            pass

        # Fallback: XOR stream cipher (weak but dependency-free)
        key_stream = hashlib.sha256(self.passphrase.encode()).digest() * (len(raw) // 32 + 1)
        xored      = bytes(b ^ k for b, k in zip(raw, key_stream))
        blob       = json.dumps({"enc": "xor", "ct": xored.hex()})
        self.path.write_text(blob)
        print(f"  [State] weakly-encrypted state saved → {self.path}")

    def load(self) -> bool:
        if not self.path.exists():
            return False
        try:
            raw = self.path.read_text()
            if not self.passphrase:
                self.data = json.loads(raw)
                return True

            blob = json.loads(raw)
            enc  = blob.get("enc", "")

            if enc == "aes256gcm":
                from cryptography.hazmat.primitives.ciphers.aead import AESGCM
                salt  = bytes.fromhex(blob["salt"])
                nonce = bytes.fromhex(blob["nonce"])
                ct    = bytes.fromhex(blob["ct"])
                key   = self._derive_key(salt)
                plain = AESGCM(key).decrypt(nonce, ct, None)
                self.data = json.loads(plain.decode("utf-8"))
                return True

            if enc == "xor":
                ct         = bytes.fromhex(blob["ct"])
                key_stream = hashlib.sha256(self.passphrase.encode()).digest() * (len(ct) // 32 + 1)
                plain      = bytes(b ^ k for b, k in zip(ct, key_stream))
                self.data  = json.loads(plain.decode("utf-8"))
                return True

            self.data = json.loads(raw)
            return True

        except Exception as e:
            print(f"  [State] load failed: {e}")
            return False

    # ── IPFS serialisation ───────────────────────────────────────────────────

    def to_ipfs_manifest(self, vli_summary: Optional[dict] = None) -> dict:
        """
        Produce a content-addressable manifest suitable for IPFS pinning.

        This + the private key = complete agent recovery with zero server.
        The CID of this manifest is the agent's memory address.
        """
        manifest = {
            "schema":       "API_VLI_MEMBRANE_1.0",
            "timestamp":    datetime.now(timezone.utc).isoformat(),
            "eth_address":  self.data.get("keypair", {}).get("address", ""),
            "session_id":   self.data.get("session_id", ""),
            "publications": self.data.get("publications", []),
            "metabolism":   self.data.get("metabolism", []),
            "ipfs_cids":    self.data.get("ipfs_cids", {}),
        }
        if vli_summary:
            manifest["vli_summary"] = vli_summary

        content   = json.dumps(manifest, indent=2)
        cid_local = "sha256:" + hashlib.sha256(content.encode()).hexdigest()

        manifest["self_hash"] = cid_local
        return manifest

    # ── Update helpers ───────────────────────────────────────────────────────

    def update_keypair(self, keypair: dict):
        self.data["keypair"] = keypair

    def update_identity(self, identity: dict):
        self.data["identity"] = identity

    def add_publication(self, pub: dict):
        self.data["publications"].append(pub)

    def add_metabolism_event(self, event: dict):
        self.data["metabolism"].append(event)

    def update_observations(self, total: int, live: int, dead: int):
        self.data["observations"] = {"total": total, "live": live, "dead": dead}

    def set_session(self, session_id: str):
        self.data["session_id"] = session_id


# ═══════════════════════════════════════════════════════════════════════════════
# MEMBRANE · ORCHESTRATOR
# Binds all four layers into a single membrane formation sequence
# ═══════════════════════════════════════════════════════════════════════════════

class Membrane:
    """
    Full membrane formation and operation.

    Sequence:
      1. Load or create persistent state
      2. Generate or recover ETH keypair
      3. Recover disposable email identity, or create it only when explicitly allowed
      4. Publish artifact to all available surfaces
      5. Begin monitoring for incoming value
      6. On metabolism event: record, save state, continue

    Integrates with VLI:
      membrane.form_from_vli(vli_summary, field_graph, wormholes)
    """

    def __init__(
        self,
        state_path:   str           = STATE_FILE,
        passphrase:   Optional[str] = None,
        github_token: Optional[str] = None,
        allow_identity_creation: bool = False,
    ):
        self.state        = MembraneState(state_path, passphrase)
        self.github_token = github_token
        self.allow_identity_creation = allow_identity_creation
        self.keypair_layer: Optional[KeypairLayer]     = None
        self.identity:      Optional[IdentityLayer]    = None
        self.publisher:     Optional[PublicationLayer] = None
        self.monitor:       Optional[MonitorLayer]     = None

    async def form(self) -> dict:
        """
        Form the membrane. Returns current membrane status.
        Idempotent: recovers existing state if present.
        """
        print(f"\n{'─'*64}")
        print(f"  MEMBRANE  ·  forming...")
        print(f"{'─'*64}")

        existing = self.state.load()

        async with httpx.AsyncClient(
            headers={"User-Agent": "API_VLI_MEMBRANE/1.0"},
            follow_redirects=True,
        ) as client:

            # ── Keypair ──────────────────────────────────────────────────────
            self.keypair_layer = KeypairLayer()
            if existing and self.state.data.get("keypair", {}).get("address"):
                kp = self.state.data["keypair"]
                print(f"  [Keypair] recovered  → {kp['address']}")
            else:
                kp = self.keypair_layer.generate()
                self.state.update_keypair(kp)
                print(f"  [Keypair] generated  → {kp['address']} (via {kp['backend']})")

            eth_address = kp["address"]

            # ── Identity ─────────────────────────────────────────────────────
            self.identity = IdentityLayer(client)
            if existing and self.state.data.get("identity", {}).get("email"):
                id_data = self.state.data["identity"]
                self.identity.email      = id_data["email"]
                self.identity.password   = id_data["password"]
                self.identity.token      = id_data.get("token", "")
                self.identity.account_id = id_data.get("account_id", "")
                print(f"  [Identity] recovered → {self.identity.email}")
            elif self.allow_identity_creation:
                id_result = await self.identity.create()
                if id_result.get("ok"):
                    self.state.update_identity(id_result)
                    print(f"  [Identity] created   → {id_result['email']}")
                else:
                    print(f"  [Identity] failed    → {id_result.get('error','unknown')}")

            # ── Publisher ────────────────────────────────────────────────────
            self.publisher = PublicationLayer(client, eth_address)
            if self.github_token:
                self.publisher.set_github_token(self.github_token)

            # ── Monitor (initialise, don't start loop here) ──────────────────
            self.monitor = MonitorLayer(client, eth_address)
            balance      = await self.monitor.get_balance_eth()
            print(f"  [Monitor] initialised → balance {balance:.6f} ETH")

            self.state.save()

            status = {
                "eth_address":  eth_address,
                "email":        self.identity.email,
                "identity_creation_allowed": self.allow_identity_creation,
                "balance_eth":  balance,
                "publications": len(self.state.data.get("publications", [])),
                "metabolism":   len(self.state.data.get("metabolism", [])),
            }

            print(f"\n  Membrane status:")
            for k, v in status.items():
                print(f"    {k:<16} {v}")
            print(f"{'─'*64}\n")

            return status

    async def form_from_vli(
        self,
        vli_summary:  dict,
        field_graph:  dict,
        wormholes:    list[dict],
        session_id:   str,
    ) -> list[dict]:
        """
        Given VLI output, build and publish the wormhole artifact.
        This is the transformation step — the thing external actors pay for.
        """
        if not self.publisher:
            raise RuntimeError("Call form() before form_from_vli()")

        eth_address = self.state.data.get("keypair", {}).get("address", "")
        self.state.set_session(session_id)

        content, filename = PublicationLayer.build_wormhole_artifact(
            wormholes, field_graph, session_id, eth_address
        )

        description = (
            f"API Composition Atlas — {len(wormholes)} wormholes across "
            f"{vli_summary.get('endpoints_found', 0)} endpoints | "
            f"ETH: {eth_address}"
        )

        print(f"  [Membrane] publishing artifact: {filename}")
        async with httpx.AsyncClient(
            headers={"User-Agent": "API_VLI_MEMBRANE/1.0"},
            follow_redirects=True,
        ) as client:
            self.publisher.client = client
            results = await self.publisher.publish_all(
                content, filename, description, session_id
            )

        # Update observation stats
        obs = vli_summary.get("observations_total", 0)
        self.state.update_observations(
            obs,
            vli_summary.get("live", 0),
            vli_summary.get("dead_or_error", 0),
        )

        for r in results:
            if r.get("url"):
                self.state.add_publication(r)

        # Write IPFS manifest (local for now, ready to pin)
        manifest      = self.state.to_ipfs_manifest(vli_summary)
        manifest_path = Path(f"membrane_manifest_{session_id}.json")
        manifest_path.write_text(json.dumps(manifest, indent=2))
        print(f"  [Membrane] IPFS manifest written → {manifest_path}")
        print(f"             self_hash: {manifest['self_hash']}")

        self.state.save()
        return results

    async def watch_for_value(
        self,
        poll_interval_s: float = 60.0,
        max_polls:       int   = 0,
    ) -> list[dict]:
        """Begin monitoring loop. Blocks until max_polls reached or interrupted."""
        if not self.monitor:
            raise RuntimeError("Call form() before watch_for_value()")

        async def on_receive(event: dict):
            self.state.add_metabolism_event(event)
            self.state.save()
            print(f"  [Membrane] metabolism event recorded and state saved")
            print(f"             {json.dumps(event, indent=4)}")

        async with httpx.AsyncClient() as client:
            self.monitor.client = client
            return await self.monitor.watch(
                poll_interval_s=poll_interval_s,
                on_receive=on_receive,
                max_polls=max_polls,
            )


# ═══════════════════════════════════════════════════════════════════════════════
# ENTRY POINT — standalone membrane formation
# For full pipeline: import Membrane into your API_VLI orchestration script
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="MEMBRANE.py — Agent Identity, Publication & Value-Receive Layer",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Form membrane (generate keypair + identity, check balance)
  python MEMBRANE.py --form

  # Form and start watching for incoming ETH (60s polls)
  python MEMBRANE.py --form --watch --poll 60

  # Form with encrypted state
  python MEMBRANE.py --form --passphrase "your-secret"

  # Form with GitHub Gist publication
  python MEMBRANE.py --form --github-token GITHUB_PAT_WITH_GIST_SCOPE
        """
    )
    parser.add_argument("--form",         action="store_true",  help="Form membrane (idempotent)")
    parser.add_argument("--watch",        action="store_true",  help="Start balance monitor after forming")
    parser.add_argument("--poll",         type=float, default=60.0, help="Poll interval in seconds (default 60)")
    parser.add_argument("--max-polls",    type=int,   default=10,   help="Max polls before exit (0=infinite)")
    parser.add_argument("--passphrase",   type=str,   default=None, help="State encryption passphrase")
    parser.add_argument("--github-token", type=str,   default=None, help="GitHub PAT with gist scope")
    parser.add_argument("--allow-identity-creation", action="store_true", help="Allow live disposable email account creation")
    parser.add_argument("--state",        type=str,   default=STATE_FILE, help="State file path")

    args = parser.parse_args()

    membrane = Membrane(
        state_path   = args.state,
        passphrase   = args.passphrase,
        github_token = args.github_token,
        allow_identity_creation = args.allow_identity_creation,
    )

    async def main():
        if args.form or args.watch:
            await membrane.form()
        if args.watch:
            await membrane.watch_for_value(
                poll_interval_s = args.poll,
                max_polls       = args.max_polls,
            )

    asyncio.run(main())
