from __future__ import annotations

import base64
import json
import sys
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec


X402_ROOT = Path(__file__).resolve().parents[2] / "x402"
if str(X402_ROOT) not in sys.path:
    sys.path.insert(0, str(X402_ROOT))

from cdp_jwt import generate_cdp_jwt, jwt_uri, url_host_path


def _decode_segment(segment: str) -> dict[str, object]:
    # Math: compact JWT segments are base64url values with omitted padding.
    padded = segment + "=" * (-len(segment) % 4)
    return json.loads(base64.urlsafe_b64decode(padded.encode("ascii")))


def _decode_bytes(segment: str) -> bytes:
    # Math: the ES256 signature segment decodes to raw r||s, a 64-byte point.
    padded = segment + "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode(padded.encode("ascii"))


def _fixture_private_key_pem() -> str:
    # Math: tests create an ephemeral P-256 scalar so no real CDP key material
    # appears in the repository.
    private_key = ec.generate_private_key(ec.SECP256R1())
    return private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("ascii")


def test_url_host_path_and_jwt_uri_bind_exact_request_coordinate() -> None:
    host, path = url_host_path("https://api.cdp.coinbase.com/platform/v2/x402/verify?x=1")

    assert host == "api.cdp.coinbase.com"
    assert path == "/platform/v2/x402/verify?x=1"
    assert jwt_uri("post", host, path) == "POST api.cdp.coinbase.com/platform/v2/x402/verify?x=1"


def test_generate_cdp_jwt_uses_es256_and_raw_signature() -> None:
    token = generate_cdp_jwt(
        key_name="organizations/test/apiKeys/key-1",
        private_key_pem=_fixture_private_key_pem(),
        request_method="POST",
        request_host="api.cdp.coinbase.com",
        request_path="/platform/v2/x402/verify",
        now=1778613600,
        nonce="nonce-fixture",
    )

    header_segment, payload_segment, signature_segment = token.split(".")
    header = _decode_segment(header_segment)
    payload = _decode_segment(payload_segment)
    signature = _decode_bytes(signature_segment)

    assert header["alg"] == "ES256"
    assert header["kid"] == "organizations/test/apiKeys/key-1"
    assert header["nonce"] == "nonce-fixture"
    assert payload["iss"] == "cdp"
    assert payload["aud"] == ["cdp_service"]
    assert payload["sub"] == "organizations/test/apiKeys/key-1"
    assert payload["nbf"] == 1778613600
    assert payload["exp"] == 1778613720
    assert payload["uri"] == "POST api.cdp.coinbase.com/platform/v2/x402/verify"
    assert len(signature) == 64
