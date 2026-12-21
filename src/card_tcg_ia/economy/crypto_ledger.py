# free signals: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from typing import Any


def _ledger_hmac_secret() -> bytes:
    raw = (
        os.getenv("ECONOMY_LEDGER_SECRET_KEY", "").strip()
        or os.getenv("JWT_SECRET_KEY", "").strip()
        or "card-tcg-ia-ledger-hmac-dev-secret-2026"
    )
    return raw.encode("utf-8")


def _receipt_master_secret() -> bytes:
    raw = (
        os.getenv("ECONOMY_ENCRYPTION_KEY", "").strip()
        or os.getenv("JWT_SECRET_KEY", "").strip()
        or "card-tcg-ia-receipt-aead-dev-secret-2026"
    )
    return hashlib.sha256(raw.encode("utf-8")).digest()


def _stripe_webhook_secret() -> bytes:
    raw = (
        os.getenv("STRIPE_WEBHOOK_SECRET", "").strip()
        or "whsec_card_tcg_ia_sandbox_stripe_2026"
    )
    return raw.encode("utf-8")


def compute_ledger_entry_hmac(
    *,
    entry_id: str,
    user_id: str,
    currency_code: str,
    tx_type: str,
    delta_amount: int,
    paid_delta: int,
    bonus_delta: int,
    balance_after: int,
    reference_id: str,
    created_at: str,
    prev_entry_hmac: str,
    secret: bytes | None = None,
) -> str:
    """Calcula la firma HMAC-SHA256 encadenada de un asiento contable."""
    key = secret or _ledger_hmac_secret()
    canonical = "|".join(
        [
            entry_id,
            user_id,
            currency_code,
            tx_type,
            str(delta_amount),
            str(paid_delta),
            str(bonus_delta),
            str(balance_after),
            reference_id,
            created_at,
            prev_entry_hmac,
        ]
    )
    return hmac.new(key, canonical.encode("utf-8"), hashlib.sha256).hexdigest()


def _keystream_sha256(enc_key: bytes, nonce: bytes, length: int) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < length:
        block = hmac.new(
            enc_key,
            nonce + counter.to_bytes(8, "big"),
            hashlib.sha256,
        ).digest()
        out.extend(block)
        counter += 1
    return bytes(out[:length])


def encrypt_sensitive_receipt(
    receipt_data: dict[str, Any],
    *,
    associated_order_id: str,
    key_version: str = "v1",
) -> str:
    """
    Cifra metadatos sensibles de pago en reposo con esquema autenticado Encrypt-then-MAC
    vinculado al order_id (AAD) para impedir trasplante de recibos entre órdenes.
    """
    master = _receipt_master_secret()
    enc_key = hmac.new(master, f"enc:{key_version}".encode("utf-8"), hashlib.sha256).digest()
    mac_key = hmac.new(master, f"mac:{key_version}".encode("utf-8"), hashlib.sha256).digest()

    nonce = secrets.token_bytes(16)
    plaintext = json.dumps(receipt_data, separators=(",", ":"), sort_keys=True).encode("utf-8")
    stream = _keystream_sha256(enc_key, nonce, len(plaintext))
    ciphertext = bytes(a ^ b for a, b in zip(plaintext, stream))

    aad = f"{key_version}|{associated_order_id}".encode("utf-8")
    tag = hmac.new(mac_key, aad + nonce + ciphertext, hashlib.sha256).digest()

    envelope = (
        f"{key_version}."
        f"{base64.urlsafe_b64encode(nonce).decode('ascii')}."
        f"{base64.urlsafe_b64encode(ciphertext).decode('ascii')}."
        f"{base64.urlsafe_b64encode(tag).decode('ascii')}"
    )
    return envelope


def decrypt_sensitive_receipt(
    encrypted_envelope: str,
    *,
    associated_order_id: str,
) -> dict[str, Any]:
    """Verifica la etiqueta MAC en tiempo constante y descifra el recibo de pago."""
    parts = encrypted_envelope.strip().split(".")
    if len(parts) != 4:
        raise ValueError("Formato de sobre cifrado inválido.")

    key_version, nonce_b64, ct_b64, tag_b64 = parts
    nonce = base64.urlsafe_b64decode(nonce_b64.encode("ascii"))
    ciphertext = base64.urlsafe_b64decode(ct_b64.encode("ascii"))
    provided_tag = base64.urlsafe_b64decode(tag_b64.encode("ascii"))

    master = _receipt_master_secret()
    enc_key = hmac.new(master, f"enc:{key_version}".encode("utf-8"), hashlib.sha256).digest()
    mac_key = hmac.new(master, f"mac:{key_version}".encode("utf-8"), hashlib.sha256).digest()

    aad = f"{key_version}|{associated_order_id}".encode("utf-8")
    expected_tag = hmac.new(mac_key, aad + nonce + ciphertext, hashlib.sha256).digest()
    if not hmac.compare_digest(provided_tag, expected_tag):
        raise ValueError("Alerta de integridad: el recibo cifrado fue adulterado o no pertenece a esta orden.")

    stream = _keystream_sha256(enc_key, nonce, len(ciphertext))
    plaintext = bytes(a ^ b for a, b in zip(ciphertext, stream))
    return json.loads(plaintext.decode("utf-8"))


def build_stripe_style_signature(
    raw_body: bytes,
    *,
    timestamp: int | None = None,
    webhook_secret: bytes | None = None,
) -> str:
    """Genera un encabezado 't=<ts>,v1=<hmac>' idéntico al estándar Stripe-Signature."""
    ts = int(timestamp if timestamp is not None else time.time())
    secret = webhook_secret or _stripe_webhook_secret()
    signed_payload = f"{ts}.".encode("utf-8") + raw_body
    digest = hmac.new(secret, signed_payload, hashlib.sha256).hexdigest()
    return f"t={ts},v1={digest}"


def verify_stripe_style_signature(
    raw_body: bytes,
    signature_header: str,
    *,
    tolerance_seconds: int = 300,
    webhook_secret: bytes | None = None,
) -> int:
    """
    Valida un encabezado Stripe-Signature ('t=...,v1=...') en tiempo constante
    y bloquea replays fuera de la ventana de tolerancia (por defecto 5 minutos).
    """
    if not signature_header or not signature_header.strip():
        raise PermissionError("Falta el encabezado de firma criptográfica del webhook.")

    ts_val: int | None = None
    v1_candidates: list[str] = []
    for item in signature_header.split(","):
        k, _, v = item.strip().partition("=")
        if k == "t":
            try:
                ts_val = int(v)
            except ValueError as exc:
                raise PermissionError("Marca de tiempo inválida en firma del webhook.") from exc
        elif k == "v1" and v:
            v1_candidates.append(v)

    if ts_val is None or not v1_candidates:
        raise PermissionError("Estructura de firma Stripe inválida (se requiere 't' y 'v1').")

    now = int(time.time())
    if abs(now - ts_val) > tolerance_seconds:
        raise PermissionError(
            "Firma de webhook fuera de la ventana temporal permitida (posible ataque replay)."
        )

    secret = webhook_secret or _stripe_webhook_secret()
    expected = hmac.new(
        secret, f"{ts_val}.".encode("utf-8") + raw_body, hashlib.sha256
    ).hexdigest()

    matched = any(
        hmac.compare_digest(candidate.encode("utf-8"), expected.encode("utf-8"))
        for candidate in v1_candidates
    )
    if not matched:
        raise PermissionError("Firma criptográfica de webhook inválida.")

    return ts_val