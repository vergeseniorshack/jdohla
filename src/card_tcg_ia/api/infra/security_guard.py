from __future__ import annotations

import base64
import copy
import hashlib
import hmac
import json
import os
import re
import threading
import time
from typing import Any, Callable

from fastapi import Header, HTTPException, Request
from pydantic import BaseModel, Field

_SAFE_IDEMPOTENCY_KEY_RE = re.compile(r"^[A-Za-z0-9_\-:.]{1,128}$")


class AuthenticatedPrincipal(BaseModel):
    user_id: str
    roles: list[str] = Field(default_factory=lambda: ["player"])
    is_authenticated: bool = True

    @property
    def is_admin_or_judge(self) -> bool:
        return any(r in {"admin", "judge"} for r in self.roles)


class IdempotencyContext(BaseModel):
    key: str | None = None
    required: bool = False


class _IdempotencyRecord(BaseModel):
    scope: str
    idempotency_key: str
    actor_id: str
    payload_hash: str
    response_body: dict[str, Any]
    expires_at_epoch: float


def _get_signing_secret() -> str:
    for env_key in ("JWT_SECRET_KEY", "AUTH_SECRET_KEY", "SECRET_KEY"):
        val = os.getenv(env_key, "").strip()
        if val:
            return val
    return "card-tcg-ia-dev-secret-change-in-prod-2026"


def _is_strict_auth_enforced(request: Request, require_auth_header: str | None) -> bool:
    if require_auth_header and require_auth_header.strip().lower() in {"1", "true", "yes"}:
        return True
    enforce_env = os.getenv("SECURITY_ENFORCE_AUTH", "").strip().lower()
    if enforce_env in {"1", "true", "yes"}:
        return True
    app_env = os.getenv("APP_ENV", "development").strip().lower()
    return app_env in {"production", "prod", "staging"}


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    padding = "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode((segment + padding).encode("ascii"))


def create_hs256_access_token(
    *,
    user_id: str,
    roles: list[str] | None = None,
    expires_in_seconds: int = 3600,
    secret: str | None = None,
) -> str:
    signing_secret = (secret or _get_signing_secret()).encode("utf-8")
    now = int(time.time())
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": user_id,
        "roles": roles or ["player"],
        "iat": now,
        "exp": now + expires_in_seconds,
    }
    h_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    p_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{h_b64}.{p_b64}".encode("ascii")
    sig = hmac.new(signing_secret, signing_input, hashlib.sha256).digest()
    return f"{h_b64}.{p_b64}.{_b64url_encode(sig)}"


def verify_hs256_access_token(token: str, *, secret: str | None = None) -> AuthenticatedPrincipal:
    parts = token.strip().split(".")
    if len(parts) != 3:
        raise HTTPException(status_code=401, detail="Formato de Bearer token inválido.")

    h_b64, p_b64, s_b64 = parts
    try:
        header = json.loads(_b64url_decode(h_b64).decode("utf-8"))
        payload = json.loads(_b64url_decode(p_b64).decode("utf-8"))
        provided_sig = _b64url_decode(s_b64)
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Token malformado o ilegible.") from exc

    if header.get("alg") != "HS256":
        raise HTTPException(status_code=401, detail="Algoritmo de firma no permitido.")

    signing_secret = (secret or _get_signing_secret()).encode("utf-8")
    expected_sig = hmac.new(
        signing_secret, f"{h_b64}.{p_b64}".encode("ascii"), hashlib.sha256
    ).digest()

    if not hmac.compare_digest(provided_sig, expected_sig):
        raise HTTPException(status_code=401, detail="Firma de token inválida.")

    now = int(time.time())
    exp = payload.get("exp")
    if exp is not None:
        try:
            if now >= int(exp):
                raise HTTPException(status_code=401, detail="El token de acceso ha expirado.")
        except ValueError as exc:
            raise HTTPException(status_code=401, detail="Claim 'exp' inválido en token.") from exc

    sub = str(payload.get("sub") or payload.get("user_id") or "").strip()
    if not sub:
        raise HTTPException(status_code=401, detail="El token no contiene identidad ('sub').")

    raw_roles = payload.get("roles") or ["player"]
    roles = [str(r).strip().lower() for r in raw_roles] if isinstance(raw_roles, list) else ["player"]

    return AuthenticatedPrincipal(user_id=sub, roles=roles, is_authenticated=True)


def get_optional_principal(
    request: Request,
    authorization: str | None = Header(default=None),
    x_enforce_auth: str | None = Header(default=None),
) -> AuthenticatedPrincipal | None:
    strict = _is_strict_auth_enforced(request, x_enforce_auth)

    if authorization:
        scheme, _, param = authorization.strip().partition(" ")
        if scheme.lower() != "bearer" or not param.strip():
            raise HTTPException(
                status_code=401,
                detail="Encabezado Authorization debe usar el esquema 'Bearer <token>'.",
            )
        return verify_hs256_access_token(param.strip())

    if strict:
        raise HTTPException(
            status_code=401,
            detail="Autenticación Bearer requerida para esta operación.",
        )
    return None


def get_idempotency_context(
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    x_require_idempotency: str | None = Header(default=None, alias="X-Require-Idempotency"),
) -> IdempotencyContext:
    req_env = os.getenv("SECURITY_REQUIRE_IDEMPOTENCY", "").strip().lower() in {"1", "true", "yes"}
    req_hdr = bool(
        x_require_idempotency and x_require_idempotency.strip().lower() in {"1", "true", "yes"}
    )
    required = req_env or req_hdr

    if idempotency_key is None or not idempotency_key.strip():
        if required:
            raise HTTPException(
                status_code=400,
                detail="El encabezado 'Idempotency-Key' es obligatorio para esta operación.",
            )
        return IdempotencyContext(key=None, required=False)

    clean = idempotency_key.strip()
    if not _SAFE_IDEMPOTENCY_KEY_RE.match(clean):
        raise HTTPException(
            status_code=400,
            detail="Formato de 'Idempotency-Key' inválido (1-128 caracteres alfanuméricos, '-', '_', ':', '.').",
        )
    return IdempotencyContext(key=clean, required=required)


def assert_actor_matches_principal(
    principal: AuthenticatedPrincipal | None,
    claimed_user_id: str,
    *,
    action_label: str = "ejecutar esta operación",
) -> str:
    clean_claim = claimed_user_id.strip()
    if principal is None:
        return clean_claim

    if principal.user_id != clean_claim and not principal.is_admin_or_judge:
        raise HTTPException(
            status_code=403,
            detail=(
                f"Acceso denegado: el token pertenece a '{principal.user_id}', "
                f"no puedes suplantar a '{clean_claim}' para {action_label}."
            ),
        )
    return clean_claim


def assert_time_override_allowed(
    principal: AuthenticatedPrincipal | None,
    as_of_iso: str | None,
) -> None:
    if not as_of_iso:
        return
    app_env = os.getenv("APP_ENV", "development").strip().lower()
    if app_env in {"production", "prod", "staging"}:
        if principal is None or "admin" not in principal.roles:
            raise HTTPException(
                status_code=403,
                detail="El parámetro 'as_of_iso' está restringido exclusivamente a administradores.",
            )
    elif principal is not None and not principal.is_admin_or_judge:
        raise HTTPException(
            status_code=403,
            detail="Un usuario estándar autenticado no tiene permisos para alterar 'as_of_iso'.",
        )


def assert_safe_payload_strings(
    value: Any,
    *,
    max_depth: int = 8,
    max_list_items: int = 2000,
    _depth: int = 0,
) -> None:
    """
    Bloquea bytes nulos (0x00), caracteres de control ASCII no imprimibles
    y estructuras JSON excesivamente profundas o masivas.
    """
    if _depth > max_depth:
        raise HTTPException(
            status_code=400,
            detail="La carga JSON excede la profundidad máxima permitida.",
        )
    if isinstance(value, str):
        if len(value) > 10000:
            raise HTTPException(
                status_code=400,
                detail="Un campo de texto excede la longitud máxima permitida.",
            )
        for ch in value:
            code = ord(ch)
            if code == 0 or (code < 32 and ch not in ("\n", "\r", "\t")):
                raise HTTPException(
                    status_code=400,
                    detail="La carga contiene bytes nulos o caracteres de control no permitidos.",
                )
    elif isinstance(value, dict):
        if len(value) > 1000:
            raise HTTPException(
                status_code=400,
                detail="Un objeto JSON excede el número máximo de propiedades permitidas.",
            )
        for k, v in value.items():
            assert_safe_payload_strings(
                k, max_depth=max_depth, max_list_items=max_list_items, _depth=_depth + 1
            )
            assert_safe_payload_strings(
                v, max_depth=max_depth, max_list_items=max_list_items, _depth=_depth + 1
            )
    elif isinstance(value, (list, tuple)):
        if len(value) > max_list_items:
            raise HTTPException(
                status_code=400,
                detail=f"Una lista excede el límite máximo de {max_list_items} elementos.",
            )
        for item in value:
            assert_safe_payload_strings(
                item, max_depth=max_depth, max_list_items=max_list_items, _depth=_depth + 1
            )


def redact_fog_of_war_state(
    state_snapshot: dict[str, Any],
    *,
    viewer_player_id: str | None = None,
) -> dict[str, Any]:
    safe_state = copy.deepcopy(state_snapshot)
    hidden_zones = {"hand", "deck", "library", "prizes", "extra_deck"}

    players = safe_state.get("players")
    if isinstance(players, dict):
        for pid, pdata in players.items():
            if not isinstance(pdata, dict):
                continue
            if viewer_player_id is not None and str(pid) == str(viewer_player_id):
                zones_to_mask = {"deck", "library", "prizes"}
            else:
                zones_to_mask = hidden_zones

            zones = pdata.get("zones")
            if isinstance(zones, dict):
                for zname, zval in zones.items():
                    if zname not in zones_to_mask:
                        continue
                    if isinstance(zval, dict) and isinstance(zval.get("cards"), list):
                        count = len(zval["cards"])
                        zval["cards"] = [{"hidden": True} for _ in range(count)]
                    elif isinstance(zval, list):
                        count = len(zval)
                        zones[zname] = [{"hidden": True} for _ in range(count)]

    return safe_state


class IdempotencyStore:
    """
    Registro thread-safe + PostgreSQL 17 para operaciones financieras y competitivas
    protegidas mediante 'Idempotency-Key'.
    """

    def __init__(self, dsn: str | None = None, ttl_seconds: int = 86400) -> None:
        self._dsn = dsn
        self._dsn_resolved = dsn is not None
        self._ttl_seconds = ttl_seconds
        self._meta_lock = threading.RLock()
        self._key_locks: dict[tuple[str, str], threading.RLock] = {}
        self._records: dict[tuple[str, str], _IdempotencyRecord] = {}

    def execute(
        self,
        *,
        ctx: IdempotencyContext,
        scope: str,
        actor_id: str,
        payload: dict[str, Any],
        operation: Callable[[], dict[str, Any]],
    ) -> dict[str, Any]:
        if ctx.key is None:
            return operation()

        payload_hash = self._compute_payload_hash(actor_id=actor_id, payload=payload)
        composite_key = (scope, ctx.key)
        key_lock = self._get_key_lock(composite_key)

        with key_lock:
            existing = self._load_record(scope, ctx.key)
            if existing is not None:
                if existing.actor_id != actor_id or existing.payload_hash != payload_hash:
                    raise HTTPException(
                        status_code=409,
                        detail=(
                            f"Conflicto de Idempotency-Key '{ctx.key}': la clave ya fue "
                            "utilizada con parámetros o usuario distintos."
                        ),
                    )
                replayed = copy.deepcopy(existing.response_body)
                replayed["idempotent_replay"] = True
                return replayed

            result = operation()
            record = _IdempotencyRecord(
                scope=scope,
                idempotency_key=ctx.key,
                actor_id=actor_id,
                payload_hash=payload_hash,
                response_body=copy.deepcopy(result),
                expires_at_epoch=time.time() + self._ttl_seconds,
            )
            with self._meta_lock:
                self._records[composite_key] = record
            self._persist_record_db(record)
            return result

    def _compute_payload_hash(self, *, actor_id: str, payload: dict[str, Any]) -> str:
        canonical = json.dumps(
            {"actor_id": actor_id, "payload": payload},
            sort_keys=True,
            separators=(",", ":"),
            default=str,
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def _get_key_lock(self, composite_key: tuple[str, str]) -> threading.RLock:
        with self._meta_lock:
            lock = self._key_locks.get(composite_key)
            if lock is None:
                lock = threading.RLock()
                self._key_locks[composite_key] = lock
            return lock

    def _get_dsn(self) -> str | None:
        if self._dsn_resolved:
            return self._dsn
        self._dsn_resolved = True
        try:
            from card_tcg_ia.api.infra.session_store import DuelSessionStore
            from card_tcg_ia.config import get_settings

            self._dsn = DuelSessionStore(settings=get_settings()).pg_dsn
        except Exception:
            self._dsn = os.getenv("DATABASE_URL") or None
        return self._dsn

    def _load_record(self, scope: str, idempotency_key: str) -> _IdempotencyRecord | None:
        now = time.time()
        composite_key = (scope, idempotency_key)
        with self._meta_lock:
            rec = self._records.get(composite_key)
            if rec is not None:
                if now < rec.expires_at_epoch:
                    return rec
                self._records.pop(composite_key, None)

        dsn = self._get_dsn()
        if not dsn:
            return None
        try:
            import psycopg

            with psycopg.connect(dsn, connect_timeout=2) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT actor_id, payload_hash, response_body,
                               EXTRACT(EPOCH FROM expires_at)
                        FROM api_idempotency_records
                        WHERE scope = %s AND idempotency_key = %s AND expires_at > NOW()
                        """,
                        (scope, idempotency_key),
                    )
                    row = cur.fetchone()
                    if row is None:
                        return None
                    body = row[2] if isinstance(row[2], dict) else json.loads(str(row[2]))
                    loaded = _IdempotencyRecord(
                        scope=scope,
                        idempotency_key=idempotency_key,
                        actor_id=str(row[0]),
                        payload_hash=str(row[1]),
                        response_body=body,
                        expires_at_epoch=float(row[3]),
                    )
                    with self._meta_lock:
                        self._records[composite_key] = loaded
                    return loaded
        except Exception:
            return None

    def _persist_record_db(self, record: _IdempotencyRecord) -> None:
        dsn = self._get_dsn()
        if not dsn:
            return
        try:
            import psycopg

            with psycopg.connect(dsn, connect_timeout=2) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO api_idempotency_records (
                            scope, idempotency_key, actor_id, payload_hash, response_body, expires_at
                        )
                        VALUES (
                            %s, %s, %s, %s, %s::jsonb,
                            NOW() + (%s * INTERVAL '1 second')
                        )
                        ON CONFLICT (scope, idempotency_key) DO NOTHING
                        """,
                        (
                            record.scope,
                            record.idempotency_key,
                            record.actor_id,
                            record.payload_hash,
                            json.dumps(record.response_body),
                            self._ttl_seconds,
                        ),
                    )
                conn.commit()
        except Exception:
            return


IDEMPOTENCY_GUARD = IdempotencyStore()