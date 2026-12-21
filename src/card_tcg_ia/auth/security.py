# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Any


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(token: str) -> bytes:
    padding = "=" * (-len(token) % 4)
    return base64.urlsafe_b64decode((token + padding).encode("ascii"))


def hash_password(password: str) -> str:
    """Genera hash scrypt con sal aleatoria de 16 bytes."""
    salt = secrets.token_bytes(16)
    n, r, p = 16384, 8, 1
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=n,
        r=r,
        p=p,
        dklen=32,
    )
    return f"scrypt${n}${r}${p}${_b64url_encode(salt)}${_b64url_encode(derived)}"


def verify_password(password: str, password_hash: str) -> bool:
    """Verifica contraseña en tiempo constante con hmac.compare_digest."""
    try:
        scheme, n_s, r_s, p_s, salt_b64, digest_b64 = password_hash.split("$")
        if scheme != "scrypt":
            return False
        salt = _b64url_decode(salt_b64)
        expected = _b64url_decode(digest_b64)
        candidate = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=int(n_s),
            r=int(r_s),
            p=int(p_s),
            dklen=len(expected),
        )
        return hmac.compare_digest(candidate, expected)
    except Exception:  # noqa: BLE001
        return False


def create_jwt_access_token(
    *,
    subject_user_id: str,
    alias: str,
    secret_key: str,
    expire_minutes: int = 30,
) -> tuple[str, int]:
    """Emite JWT HS256 estándar firmado con expiración explícita."""
    now = int(time.time())
    expires_in = max(60, expire_minutes * 60)
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": subject_user_id,
        "alias": alias,
        "iat": now,
        "exp": now + expires_in,
        "jti": secrets.token_hex(8),
    }
    h_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    p_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{h_b64}.{p_b64}".encode("ascii")
    sig = hmac.new(secret_key.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{h_b64}.{p_b64}.{_b64url_encode(sig)}", expires_in


def decode_jwt_access_token(token: str, *, secret_key: str) -> dict[str, Any]:
    """Decodifica y verifica firma HS256 y expiración."""
    parts = token.split(".")
    if len(parts) != 3:
        raise ValueError("invalid_token_format")
    h_b64, p_b64, sig_b64 = parts
    header = json.loads(_b64url_decode(h_b64).decode("utf-8"))
    if header.get("alg") != "HS256":
        raise ValueError("unsupported_jwt_algorithm")

    signing_input = f"{h_b64}.{p_b64}".encode("ascii")
    expected_sig = hmac.new(secret_key.encode("utf-8"), signing_input, hashlib.sha256).digest()
    actual_sig = _b64url_decode(sig_b64)
    if not hmac.compare_digest(expected_sig, actual_sig):
        raise ValueError("invalid_token_signature")

    payload: dict[str, Any] = json.loads(_b64url_decode(p_b64).decode("utf-8"))
    if int(payload.get("exp", 0)) < int(time.time()):
        raise ValueError("token_expired")
    return payload


def generate_refresh_token() -> tuple[str, str]:
    """Retorna (raw_token, sha256_hash) para persistir solo el hash en BD."""
    raw = secrets.token_urlsafe(48)
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    return raw, digest


def hash_refresh_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def mask_api_key(raw_key: str) -> str:
    cleaned = raw_key.strip()
    if len(cleaned) <= 8:
        return "****" + cleaned[-2:]
    return f"{cleaned[:4]}...{cleaned[-4:]}"


def _derive_keystream(enc_key: bytes, nonce: bytes, length: int) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < length:
        block = hmac.new(
            enc_key,
            nonce + counter.to_bytes(4, "big"),
            hashlib.sha256,
        ).digest()
        out.extend(block)
        counter += 1
    return bytes(out[:length])


def encrypt_api_key(plaintext: str, *, master_key: str) -> str:
    """Cifrado simétrico autenticado (CTR-HMAC-SHA256) para bóveda BYOK."""
    master_bytes = master_key.encode("utf-8")
    enc_key = hmac.new(master_bytes, b"vault-enc-v1", hashlib.sha256).digest()
    mac_key = hmac.new(master_bytes, b"vault-mac-v1", hashlib.sha256).digest()

    nonce = secrets.token_bytes(16)
    pt_bytes = plaintext.encode("utf-8")
    keystream = _derive_keystream(enc_key, nonce, len(pt_bytes))
    ciphertext = bytes(a ^ b for a, b in zip(pt_bytes, keystream, strict=True))
    tag = hmac.new(mac_key, nonce + ciphertext, hashlib.sha256).digest()
    return f"v1.{_b64url_encode(nonce)}.{_b64url_encode(ciphertext)}.{_b64url_encode(tag)}"


def decrypt_api_key(token: str, *, master_key: str) -> str:
    """Descifra y verifica integridad autenticada de una API Key guardada."""
    version, nonce_b64, ct_b64, tag_b64 = token.split(".")
    if version != "v1":
        raise ValueError("unsupported_vault_version")

    master_bytes = master_key.encode("utf-8")
    enc_key = hmac.new(master_bytes, b"vault-enc-v1", hashlib.sha256).digest()
    mac_key = hmac.new(master_bytes, b"vault-mac-v1", hashlib.sha256).digest()

    nonce = _b64url_decode(nonce_b64)
    ciphertext = _b64url_decode(ct_b64)
    tag = _b64url_decode(tag_b64)

    expected_tag = hmac.new(mac_key, nonce + ciphertext, hashlib.sha256).digest()
    if not hmac.compare_digest(expected_tag, tag):
        raise ValueError("vault_integrity_check_failed")

    keystream = _derive_keystream(enc_key, nonce, len(ciphertext))
    pt_bytes = bytes(a ^ b for a, b in zip(ciphertext, keystream, strict=True))
    return pt_bytes.decode("utf-8")