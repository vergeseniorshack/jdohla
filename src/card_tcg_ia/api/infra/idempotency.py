# free signals: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import threading
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from fastapi import Header, HTTPException, Response
from pydantic import BaseModel

MAX_DECK_PAYLOAD_CARDS = 250
MAX_CUBE_PAYLOAD_CARDS = 1000
MAX_BUNDLE_DISTINCT_ITEMS = 100
MAX_BANLIST_ITEMS = 500

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")
_IDEMPOTENCY_KEY_RE = re.compile(r"^[\x21-\x7E]{1,128}$")


def ensure_safe_string(value: str, *, field_name: str, max_len: int = 140) -> str:
    """Rechaza bytes nulos, caracteres de control ASCII y cadenas sobredimensionadas."""
    if _CONTROL_CHARS_RE.search(value):
        raise ValueError(
            f"El campo '{field_name}' contiene caracteres de control no permitidos."
        )
    cleaned = value.strip()
    if len(cleaned) > max_len:
        raise ValueError(
            f"El campo '{field_name}' excede la longitud máxima permitida ({max_len})."
        )
    return cleaned


def ensure_safe_card_list(
    cards: list[str],
    *,
    field_name: str = "deck_cards",
    max_items: int = MAX_DECK_PAYLOAD_CARDS,
) -> list[str]:
    """Valida el tamaño máximo de una lista de cartas y sanea cada identificador."""
    if len(cards) > max_items:
        raise ValueError(
            f"'{field_name}' contiene {len(cards)} cartas; el límite máximo por petición es {max_items}."
        )
    sanitized: list[str] = []
    for idx, cid in enumerate(cards):
        clean_id = ensure_safe_string(str(cid), field_name=f"{field_name}[{idx}]", max_len=120)
        if not clean_id:
            raise ValueError(f"'{field_name}[{idx}]' no puede ser un identificador vacío.")
        sanitized.append(clean_id)
    return sanitized


class IdempotencyContext(BaseModel):
    idempotency_key: str | None = None
    require_key: bool = False


class StoredIdempotencyRecord(BaseModel):
    scope_key: str
    idempotency_key: str
    actor_id: str
    endpoint_scope: str
    payload_hash: str
    status_code: int
    response_body: dict[str, Any]
    expires_at: datetime


def get_idempotency_context(
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    x_require_idempotency: str | None = Header(default=None, alias="X-Require-Idempotency"),
) -> IdempotencyContext:
    env_req = os.getenv("SECURITY_REQUIRE_IDEMPOTENCY_KEY", "").strip().lower() in {
        "1",
        "true",
        "yes",
    }
    hdr_req = bool(
        x_require_idempotency
        and x_require_idempotency.strip().lower() in {"1", "true", "yes"}
    )
    cleaned_key = idempotency_key.strip() if idempotency_key is not None else None
    return IdempotencyContext(
        idempotency_key=cleaned_key,
        require_key=(env_req or hdr_req),
    )


def _compute_payload_hash(payload: Any) -> str:
    if hasattr(payload, "model_dump"):
        serializable = payload.model_dump(mode="json")
    else:
        serializable = payload
    canonical = json.dumps(serializable, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class IdempotencyStore:
    """
    Registro transaccional de claves de idempotencia HTTP con bloqueo por alcance
    en memoria y respaldo en PostgreSQL 17 ('api_idempotency_records').
    """

    def __init__(self, dsn: str | None = None, ttl_hours: int = 24) -> None:
        self._dsn = dsn
        self._ttl_hours = ttl_hours
        self._global_lock = threading.RLock()
        self._scope_locks: dict[str, threading.RLock] = {}
        self._records: dict[str, StoredIdempotencyRecord] = {}

    def _get_scope_lock(self, scope_key: str) -> threading.RLock:
        with self._global_lock:
            lock = self._scope_locks.get(scope_key)
            if lock is None:
                lock = threading.RLock()
                self._scope_locks[scope_key] = lock
            return lock

    def execute(
        self,
        *,
        ctx: IdempotencyContext,
        endpoint_scope: str,
        actor_id: str,
        payload: Any,
        response: Response,
        operation: Callable[[], dict[str, Any]],
    ) -> dict[str, Any]:
        if not ctx.idempotency_key:
            if ctx.require_key:
                raise HTTPException(
                    status_code=400,
                    detail="El encabezado 'Idempotency-Key' es requerido para esta operación.",
                )
            return operation()

        key = ctx.idempotency_key
        if not _IDEMPOTENCY_KEY_RE.match(key):
            raise HTTPException(
                status_code=400,
                detail="Formato inválido en 'Idempotency-Key' (1-128 caracteres ASCII visibles sin espacios).",
            )

        clean_actor = actor_id.strip() or "anonymous"
        scope_key = f"{endpoint_scope}:{clean_actor}:{key}"
        payload_hash = _compute_payload_hash(payload)
        scope_lock = self._get_scope_lock(scope_key)

        with scope_lock:
            existing = self._lookup_valid_record(scope_key)
            if existing is not None:
                if existing.payload_hash != payload_hash:
                    raise HTTPException(
                        status_code=409,
                        detail=(
                            "Conflicto de Idempotency-Key: esta clave ya fue utilizada "
                            "previamente con parámetros distintos."
                        ),
                    )
                response.headers["X-Idempotent-Replay"] = "true"
                return copy.deepcopy(existing.response_body)

            result = operation()
            now = datetime.now(timezone.utc)
            record = StoredIdempotencyRecord(
                scope_key=scope_key,
                idempotency_key=key,
                actor_id=clean_actor,
                endpoint_scope=endpoint_scope,
                payload_hash=payload_hash,
                status_code=200,
                response_body=copy.deepcopy(result),
                expires_at=now + timedelta(hours=self._ttl_hours),
            )
            with self._global_lock:
                self._records[scope_key] = record
            self._persist_record_db(record)
            response.headers["X-Idempotent-Replay"] = "false"
            return result

    def _lookup_valid_record(self, scope_key: str) -> StoredIdempotencyRecord | None:
        now = datetime.now(timezone.utc)
        with self._global_lock:
            mem = self._records.get(scope_key)
            if mem is not None:
                if mem.expires_at > now:
                    return mem
                self._records.pop(scope_key, None)

        db_rec = self._fetch_record_db(scope_key, now)
        if db_rec is not None:
            with self._global_lock:
                self._records[scope_key] = db_rec
        return db_rec

    def _fetch_record_db(
        self, scope_key: str, now: datetime
    ) -> StoredIdempotencyRecord | None:
        if not self._dsn:
            return None
        try:
            import psycopg

            with psycopg.connect(self._dsn, connect_timeout=2) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT scope_key, idempotency_key, actor_id, endpoint_scope,
                               payload_hash, status_code, response_body, expires_at
                        FROM api_idempotency_records
                        WHERE scope_key = %s AND expires_at > %s
                        """,
                        (scope_key, now),
                    )
                    row = cur.fetchone()
                    if row is None:
                        return None
                    exp = row[7]
                    if isinstance(exp, str):
                        exp = datetime.fromisoformat(exp.replace("Z", "+00:00"))
                    elif exp.tzinfo is None:
                        exp = exp.replace(tzinfo=timezone.utc)
                    body = row[6] if isinstance(row[6], dict) else json.loads(row[6])
                    return StoredIdempotencyRecord(
                        scope_key=row[0],
                        idempotency_key=row[1],
                        actor_id=row[2],
                        endpoint_scope=row[3],
                        payload_hash=row[4],
                        status_code=int(row[5]),
                        response_body=body,
                        expires_at=exp,
                    )
        except Exception:
            return None

    def _persist_record_db(self, record: StoredIdempotencyRecord) -> None:
        if not self._dsn:
            return
        try:
            import psycopg

            with psycopg.connect(self._dsn, connect_timeout=2) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO api_idempotency_records (
                            scope_key, idempotency_key, actor_id, endpoint_scope,
                            payload_hash, status_code, response_body, expires_at
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s)
                        ON CONFLICT (scope_key) DO UPDATE SET
                            payload_hash = EXCLUDED.payload_hash,
                            status_code = EXCLUDED.status_code,
                            response_body = EXCLUDED.response_body,
                            expires_at = EXCLUDED.expires_at
                        WHERE api_idempotency_records.expires_at <= NOW()
                        """,
                        (
                            record.scope_key,
                            record.idempotency_key,
                            record.actor_id,
                            record.endpoint_scope,
                            record.payload_hash,
                            record.status_code,
                            json.dumps(record.response_body),
                            record.expires_at,
                        ),
                    )
                conn.commit()
        except Exception:
            return


_DEFAULT_STORE: IdempotencyStore | None = None
_DEFAULT_STORE_LOCK = threading.Lock()


def get_default_idempotency_store() -> IdempotencyStore:
    global _DEFAULT_STORE
    with _DEFAULT_STORE_LOCK:
        if _DEFAULT_STORE is None:
            dsn: str | None = None
            try:
                from card_tcg_ia.api.infra.session_store import DuelSessionStore
                from card_tcg_ia.config import get_settings

                dsn = DuelSessionStore(settings=get_settings()).pg_dsn
            except Exception:
                dsn = None
            _DEFAULT_STORE = IdempotencyStore(dsn=dsn)
        return _DEFAULT_STORE