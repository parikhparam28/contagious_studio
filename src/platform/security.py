"""
src/platform/security.py - Production Cryptography, PBKDF2 Passwords, HS256 JWT,
Authenticated Credential Vault, and Stripe Webhook Signature Verification.
"""

from __future__ import annotations
import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from typing import Any, Dict, Optional


def _jwt_secret() -> bytes:
    return os.environ.get("PLATFORM_JWT_SECRET", "contagious-dev-jwt-secret-change-me").encode("utf-8")


def _vault_master_key() -> bytes:
    return os.environ.get("PLATFORM_VAULT_KEY", "contagious-dev-vault-key-change-me").encode("utf-8")


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    pad = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + pad)


# --- Passwords (PBKDF2-HMAC-SHA256) ---
def hash_password(password: str, iterations: int = 120_000) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"pbkdf2_sha256${iterations}${_b64url_encode(salt)}${_b64url_encode(dk)}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        alg, iter_s, salt_b64, hash_b64 = encoded.split("$", 3)
        if alg != "pbkdf2_sha256":
            return False
        iterations = int(iter_s)
        salt = _b64url_decode(salt_b64)
        expected = _b64url_decode(hash_b64)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


# --- JWT (HS256) ---
def create_access_token(claims: Dict[str, Any], ttl_seconds: int = 86400) -> str:
    now = int(time.time())
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {**claims, "iat": now, "exp": now + ttl_seconds}
    h_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    p_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{h_b64}.{p_b64}".encode("ascii")
    sig = hmac.new(_jwt_secret(), signing_input, hashlib.sha256).digest()
    return f"{h_b64}.{p_b64}.{_b64url_encode(sig)}"


def verify_access_token(token: str) -> Optional[Dict[str, Any]]:
    try:
        parts = token.strip().split(".")
        if len(parts) != 3:
            return None
        h_b64, p_b64, s_b64 = parts
        signing_input = f"{h_b64}.{p_b64}".encode("ascii")
        expected_sig = hmac.new(_jwt_secret(), signing_input, hashlib.sha256).digest()
        actual_sig = _b64url_decode(s_b64)
        if not hmac.compare_digest(actual_sig, expected_sig):
            return None
        payload = json.loads(_b64url_decode(p_b64).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return payload
    except Exception:
        return None


# --- Authenticated Credential Encryption (Encrypt-then-MAC) ---
def _derive_stream(nonce: bytes, length: int) -> bytes:
    enc_key = hashlib.pbkdf2_hmac("sha256", _vault_master_key(), nonce + b"enc", 10_000, dklen=32)
    out = bytearray()
    counter = 0
    while len(out) < length:
        block = hashlib.sha256(enc_key + nonce + counter.to_bytes(4, "big")).digest()
        out.extend(block)
        counter += 1
    return bytes(out[:length])


def encrypt_credentials(data: Dict[str, Any]) -> str:
    plaintext = json.dumps(data, separators=(",", ":")).encode("utf-8")
    nonce = secrets.token_bytes(16)
    stream = _derive_stream(nonce, len(plaintext))
    ciphertext = bytes(a ^ b for a, b in zip(plaintext, stream))
    mac_key = hashlib.pbkdf2_hmac("sha256", _vault_master_key(), nonce + b"mac", 10_000, dklen=32)
    tag = hmac.new(mac_key, nonce + ciphertext, hashlib.sha256).digest()
    return f"v1.{_b64url_encode(nonce)}.{_b64url_encode(ciphertext)}.{_b64url_encode(tag)}"


def decrypt_credentials(token: str) -> Dict[str, Any]:
    parts = token.split(".")
    if len(parts) != 4 or parts[0] != "v1":
        raise ValueError("Unsupported or invalid encrypted credential envelope.")
    nonce = _b64url_decode(parts[1])
    ciphertext = _b64url_decode(parts[2])
    tag = _b64url_decode(parts[3])
    mac_key = hashlib.pbkdf2_hmac("sha256", _vault_master_key(), nonce + b"mac", 10_000, dklen=32)
    expected_tag = hmac.new(mac_key, nonce + ciphertext, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected_tag):
        raise ValueError("Credential integrity verification failed.")
    stream = _derive_stream(nonce, len(ciphertext))
    plaintext = bytes(a ^ b for a, b in zip(ciphertext, stream))
    return json.loads(plaintext.decode("utf-8"))


# --- Stripe Webhook Signature Verification ---
def verify_stripe_signature(payload_bytes: bytes, sig_header: str, webhook_secret: str, tolerance_sec: int = 300) -> bool:
    if not sig_header or not webhook_secret:
        return False
    parsed: Dict[str, str] = {}
    for item in sig_header.split(","):
        if "=" in item:
            k, v = item.strip().split("=", 1)
            parsed[k] = v
    ts_str = parsed.get("t")
    v1 = parsed.get("v1")
    if not ts_str or not v1:
        return False
    try:
        ts = int(ts_str)
    except ValueError:
        return False
    if abs(int(time.time()) - ts) > tolerance_sec:
        return False
    signed_payload = f"{ts_str}.".encode("utf-8") + payload_bytes
    expected = hmac.new(webhook_secret.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, v1)
