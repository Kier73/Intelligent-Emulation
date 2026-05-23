from __future__ import annotations

"""CDP JWT generation helpers for x402 facilitator calls."""

import base64
import json
import secrets
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, utils


def _b64url(data: bytes) -> str:
    # Math: JWT compact encoding maps bytes to base64url without padding.
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def canonical_json_bytes(value: dict[str, Any]) -> bytes:
    # Math: canonical header/payload bytes are the exact message signed by
    # ECDSA, so stable ordering gives stable test vectors aside from nonce/time.
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def load_cdp_api_key(path: str | Path) -> tuple[str, str]:
    # Math: the key file projects to (key id, signing scalar PEM) while callers
    # decide whether to treat it as sufficient for a given request.
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    name = str(data.get("name") or data.get("keyName") or data.get("id") or "")
    private_key = str(data.get("privateKey") or data.get("private_key") or data.get("keySecret") or "")
    if not name or not private_key:
        raise ValueError("CDP key file must contain name and privateKey")
    return name, private_key


def jwt_uri(method: str, host: str, path: str) -> str:
    # Math: CDP signs the request coordinate as METHOD + host + path.
    return f"{method.upper()} {host}{path}"


def url_host_path(url: str) -> tuple[str, str]:
    # Math: facilitator URL decomposes into the host and path used in the CDP
    # JWT uri claim.
    parsed = urlparse(url)
    host = parsed.netloc
    path = parsed.path or "/"
    if parsed.query:
        path = f"{path}?{parsed.query}"
    if not host:
        raise ValueError(f"invalid URL for CDP JWT: {url}")
    return host, path


def generate_cdp_jwt(
    *,
    key_name: str,
    private_key_pem: str,
    request_method: str,
    request_host: str,
    request_path: str,
    expires_in: int = 120,
    now: int | None = None,
    nonce: str | None = None,
) -> str:
    # Math: JWT = b64(header).b64(payload).ES256(signature). The ES256
    # signature is raw r||s over SHA-256(message), matching CDP's bearer format.
    issued_at = int(now if now is not None else time.time())
    header = {
        "alg": "ES256",
        "typ": "JWT",
        "kid": key_name,
        "nonce": nonce or secrets.token_hex(16),
    }
    payload = {
        "sub": key_name,
        "iss": "cdp",
        "aud": ["cdp_service"],
        "nbf": issued_at,
        "exp": issued_at + int(expires_in),
        "uri": jwt_uri(request_method, request_host, request_path),
    }
    signing_input = _b64url(canonical_json_bytes(header)) + "." + _b64url(canonical_json_bytes(payload))
    private_key = serialization.load_pem_private_key(private_key_pem.encode("utf-8"), password=None)
    signature_der = private_key.sign(signing_input.encode("ascii"), ec.ECDSA(hashes.SHA256()))
    r_value, s_value = utils.decode_dss_signature(signature_der)
    signature = r_value.to_bytes(32, "big") + s_value.to_bytes(32, "big")
    return signing_input + "." + _b64url(signature)


def generate_cdp_jwt_for_url(
    *,
    key_name: str,
    private_key_pem: str,
    request_method: str,
    url: str,
    expires_in: int = 120,
) -> str:
    # Math: URL-specific JWT generation binds one bearer to one facilitator
    # endpoint, so /verify and /settle can each be authenticated precisely.
    host, path = url_host_path(url)
    return generate_cdp_jwt(
        key_name=key_name,
        private_key_pem=private_key_pem,
        request_method=request_method,
        request_host=host,
        request_path=path,
        expires_in=expires_in,
    )
