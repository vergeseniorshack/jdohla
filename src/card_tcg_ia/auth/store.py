# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any

from card_tcg_ia.auth.models import (
    AICredentialSummary,
    AuthTokenResponse,
    CardUsageHighlight,
    PlayerDashboardResponse,
    SupportedTCG,
    TCGRankingSummary,
    UpdateEmailRequest,
    UpdatePasswordRequest,
    UpsertAICredentialRequest,
    UserLoginRequest,
    UserPublicProfile,
    UserRegisterRequest,
)
from card_tcg_ia.auth.security import (
    create_jwt_access_token,
    decrypt_api_key,
    encrypt_api_key,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    mask_api_key,
    verify_password,
)
from card_tcg_ia.config import AppSettings, get_settings
from card_tcg_ia.notifications.mailer import NotificationMailer


class AuthError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


@dataclass
class _MemUser:
    user_id: str
    alias: str
    first_name: str
    last_name: str
    nationality: str
    birth_date: date
    email: str
    password_hash: str
    preferred_tcgs: list[SupportedTCG]
    preferred_language: str
    timezone: str
    email_verified: bool = False
    is_active: bool = True
    failed_login_attempts: int = 0
    locked_until: datetime | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))


class UserAccountStore:
    """Repositorio híbrido PostgreSQL + fallback en memoria para cuentas, sesiones, BYOK y rankings."""

    def __init__(
        self,
        settings: AppSettings | None = None,
        mailer: NotificationMailer | None = None,
        enable_external_io: bool = True,
    ) -> None:
        self.settings = settings or get_settings()
        self.mailer = mailer or NotificationMailer()
        self.enable_external_io = enable_external_io
        self.pg_dsn = self.settings.database_url.replace("postgresql+psycopg://", "postgresql://")

        # Respaldo en memoria para tests aislados
        self._users: dict[str, _MemUser] = {}
        self._sessions: dict[str, dict[str, Any]] = {}
        self._credentials: dict[tuple[str, str], dict[str, Any]] = {}
        self._rankings: dict[tuple[str, str], dict[str, Any]] = {}
        self._card_stats: dict[tuple[str, str, str], dict[str, Any]] = {}

    def _pg_conn(self) -> Any | None:
        if not self.enable_external_io:
            return None
        try:
            import psycopg

            conn = psycopg.connect(self.pg_dsn, connect_timeout=2)
            return conn
        except Exception:  # noqa: BLE001
            return None

    def _to_public(self, row: dict[str, Any] | _MemUser) -> UserPublicProfile:
        if isinstance(row, _MemUser):
            return UserPublicProfile(
                user_id=row.user_id,
                alias=row.alias,
                first_name=row.first_name,
                last_name=row.last_name,
                nationality=row.nationality,
                birth_date=row.birth_date,
                email=row.email,
                preferred_tcgs=row.preferred_tcgs,
                preferred_language=row.preferred_language,
                timezone=row.timezone,
                email_verified=row.email_verified,
                created_at=row.created_at,
            )
        tcgs = row["preferred_tcgs"]
        if isinstance(tcgs, str):
            tcgs = json.loads(tcgs)
        return UserPublicProfile(
            user_id=str(row["id"]),
            alias=row["alias"],
            first_name=row["first_name"],
            last_name=row["last_name"],
            nationality=row["nationality"].strip(),
            birth_date=row["birth_date"],
            email=row["email"],
            preferred_tcgs=tcgs,
            preferred_language=row["preferred_language"],
            timezone=row["timezone"],
            email_verified=bool(row["email_verified"]),
            created_at=row["created_at"],
        )

    def register_user(
        self,
        req: UserRegisterRequest,
        *,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> AuthTokenResponse:
        user_id = str(uuid.uuid4())
        pw_hash = hash_password(req.password)
        now = datetime.now(UTC)

        conn = self._pg_conn()
        if conn is not None:
            try:
                with conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            "SELECT 1 FROM users WHERE LOWER(email) = LOWER(%s) OR LOWER(alias) = LOWER(%s)",
                            (req.email, req.alias),
                        )
                        if cur.fetchone() is not None:
                            raise AuthError(
                                "account_conflict",
                                "El alias o el correo electrónico ya están registrados.",
                                status_code=409,
                            )
                        cur.execute(
                            """
                            INSERT INTO users (
                                id, alias, first_name, last_name, nationality, birth_date,
                                email, password_hash, preferred_tcgs, preferred_language, timezone,
                                terms_accepted_at, created_at, updated_at
                            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s, %s, %s)
                            """,
                            (
                                user_id,
                                req.alias,
                                req.first_name,
                                req.last_name,
                                req.nationality,
                                req.birth_date,
                                req.email,
                                pw_hash,
                                json.dumps(req.preferred_tcgs),
                                req.preferred_language,
                                req.timezone,
                                now,
                                now,
                                now,
                            ),
                        )
                        for tcg in req.preferred_tcgs:
                            cur.execute(
                                """
                                INSERT INTO user_tcg_rankings (user_id, tcg_id, elo_rating)
                                VALUES (%s, %s, 1200)
                                ON CONFLICT (user_id, tcg_id) DO NOTHING
                                """,
                                (user_id, tcg),
                            )
            finally:
                conn.close()
        else:
            for u in self._users.values():
                if u.email.lower() == req.email.lower() or u.alias.lower() == req.alias.lower():
                    raise AuthError(
                        "account_conflict",
                        "El alias o el correo electrónico ya están registrados.",
                        status_code=409,
                    )
            self._users[user_id] = _MemUser(
                user_id=user_id,
                alias=req.alias,
                first_name=req.first_name,
                last_name=req.last_name,
                nationality=req.nationality,
                birth_date=req.birth_date,
                email=req.email,
                password_hash=pw_hash,
                preferred_tcgs=list(req.preferred_tcgs),
                preferred_language=req.preferred_language,
                timezone=req.timezone,
                created_at=now,
                updated_at=now,
            )
            for tcg in req.preferred_tcgs:
                self._rankings[(user_id, tcg)] = {
                    "elo_rating": 1200,
                    "wins": 0,
                    "losses": 0,
                    "draws": 0,
                    "current_streak": 0,
                    "best_streak": 0,
                }

        self.mailer.send_welcome_registration(
            to_email=req.email,
            alias=req.alias,
            preferred_tcgs=list(req.preferred_tcgs),
        )

        profile = self.get_user_by_id(user_id)
        return self._issue_session_tokens(profile, ip_address=ip_address, user_agent=user_agent)

    def _issue_session_tokens(
        self,
        profile: UserPublicProfile,
        *,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> AuthTokenResponse:
        access_token, expires_in = create_jwt_access_token(
            subject_user_id=profile.user_id,
            alias=profile.alias,
            secret_key=self.settings.jwt_secret_key,
            expire_minutes=self.settings.jwt_access_expire_minutes,
        )
        raw_refresh, refresh_hash = generate_refresh_token()
        session_id = str(uuid.uuid4())
        expires_at = datetime.now(UTC) + timedelta(days=self.settings.jwt_refresh_expire_days)

        conn = self._pg_conn()
        if conn is not None:
            try:
                with conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            INSERT INTO user_sessions (
                                id, user_id, refresh_token_hash, ip_address, user_agent, expires_at
                            ) VALUES (%s, %s, %s, %s, %s, %s)
                            """,
                            (
                                session_id,
                                profile.user_id,
                                refresh_hash,
                                ip_address,
                                user_agent,
                                expires_at,
                            ),
                        )
            finally:
                conn.close()
        else:
            self._sessions[refresh_hash] = {
                "id": session_id,
                "user_id": profile.user_id,
                "expires_at": expires_at,
                "revoked_at": None,
            }

        return AuthTokenResponse(
            access_token=access_token,
            refresh_token=raw_refresh,
            expires_in_seconds=expires_in,
            user=profile,
        )

    def login(
        self,
        req: UserLoginRequest,
        *,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> AuthTokenResponse:
        ident = req.identifier.strip()
        now = datetime.now(UTC)

        conn = self._pg_conn()
        if conn is not None:
            try:
                with conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            SELECT id, alias, first_name, last_name, nationality, birth_date,
                                   email, password_hash, preferred_tcgs, preferred_language,
                                   timezone, email_verified, is_active, failed_login_attempts,
                                   locked_until, created_at
                            FROM users
                            WHERE LOWER(email) = LOWER(%s) OR LOWER(alias) = LOWER(%s)
                            """,
                            (ident, ident),
                        )
                        row = cur.fetchone()
                        if row is None:
                            raise AuthError("invalid_credentials", "Credenciales inválidas.", 401)

                        cols = [desc[0] for desc in cur.description]
                        user_row = dict(zip(cols, row, strict=True))
                        if not user_row["is_active"]:
                            raise AuthError("account_disabled", "La cuenta está desactivada.", 403)
                        if user_row["locked_until"] and user_row["locked_until"] > now:
                            raise AuthError(
                                "account_locked",
                                "Cuenta bloqueada temporalmente por intentos fallidos. Intenta más tarde.",
                                429,
                            )

                        if not verify_password(req.password, user_row["password_hash"]):
                            attempts = int(user_row["failed_login_attempts"]) + 1
                            locked_until = (
                                now + timedelta(minutes=self.settings.auth_lockout_minutes)
                                if attempts >= self.settings.auth_max_failed_attempts
                                else None
                            )
                            cur.execute(
                                "UPDATE users SET failed_login_attempts = %s, locked_until = %s WHERE id = %s",
                                (attempts, locked_until, user_row["id"]),
                            )
                            raise AuthError("invalid_credentials", "Credenciales inválidas.", 401)

                        cur.execute(
                            "UPDATE users SET failed_login_attempts = 0, locked_until = NULL WHERE id = %s",
                            (user_row["id"],),
                        )
                        profile = self._to_public(user_row)
            finally:
                conn.close()
            return self._issue_session_tokens(profile, ip_address=ip_address, user_agent=user_agent)

        # Fallback en memoria
        target = next(
            (
                u
                for u in self._users.values()
                if u.email.lower() == ident.lower() or u.alias.lower() == ident.lower()
            ),
            None,
        )
        if target is None:
            raise AuthError("invalid_credentials", "Credenciales inválidas.", 401)
        if target.locked_until and target.locked_until > now:
            raise AuthError(
                "account_locked",
                "Cuenta bloqueada temporalmente por intentos fallidos. Intenta más tarde.",
                429,
            )
        if not verify_password(req.password, target.password_hash):
            target.failed_login_attempts += 1
            if target.failed_login_attempts >= self.settings.auth_max_failed_attempts:
                target.locked_until = now + timedelta(minutes=self.settings.auth_lockout_minutes)
            raise AuthError("invalid_credentials", "Credenciales inválidas.", 401)

        target.failed_login_attempts = 0
        target.locked_until = None
        return self._issue_session_tokens(
            self._to_public(target), ip_address=ip_address, user_agent=user_agent
        )

    def refresh_session(
        self,
        raw_refresh_token: str,
        *,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> AuthTokenResponse:
        r_hash = hash_refresh_token(raw_refresh_token)
        now = datetime.now(UTC)

        conn = self._pg_conn()
        if conn is not None:
            try:
                with conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            SELECT user_id, expires_at, revoked_at
                            FROM user_sessions
                            WHERE refresh_token_hash = %s
                            """,
                            (r_hash,),
                        )
                        row = cur.fetchone()
                        if row is None or row[2] is not None or row[1] <= now:
                            raise AuthError("invalid_refresh", "Sesión expirada o revocada.", 401)
                        user_id = str(row[0])
                        cur.execute(
                            "UPDATE user_sessions SET revoked_at = %s WHERE refresh_token_hash = %s",
                            (now, r_hash),
                        )
            finally:
                conn.close()
            profile = self.get_user_by_id(user_id)
            return self._issue_session_tokens(profile, ip_address=ip_address, user_agent=user_agent)

        sess = self._sessions.get(r_hash)
        if sess is None or sess["revoked_at"] is not None or sess["expires_at"] <= now:
            raise AuthError("invalid_refresh", "Sesión expirada o revocada.", 401)
        sess["revoked_at"] = now
        profile = self.get_user_by_id(sess["user_id"])
        return self._issue_session_tokens(profile, ip_address=ip_address, user_agent=user_agent)

    def logout_session(self, raw_refresh_token: str) -> None:
        r_hash = hash_refresh_token(raw_refresh_token)
        now = datetime.now(UTC)
        conn = self._pg_conn()
        if conn is not None:
            try:
                with conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            "UPDATE user_sessions SET revoked_at = %s WHERE refresh_token_hash = %s",
                            (now, r_hash),
                        )
            finally:
                conn.close()
            return
        if r_hash in self._sessions:
            self._sessions[r_hash]["revoked_at"] = now

    def get_user_by_id(self, user_id: str) -> UserPublicProfile:
        conn = self._pg_conn()
        if conn is not None:
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT id, alias, first_name, last_name, nationality, birth_date,
                               email, preferred_tcgs, preferred_language, timezone,
                               email_verified, created_at
                        FROM users WHERE id = %s
                        """,
                        (user_id,),
                    )
                    row = cur.fetchone()
                    if row is None:
                        raise AuthError("user_not_found", "Usuario no encontrado.", 404)
                    cols = [d[0] for d in cur.description]
                    return self._to_public(dict(zip(cols, row, strict=True)))
            finally:
                conn.close()

        u = self._users.get(user_id)
        if u is None:
            raise AuthError("user_not_found", "Usuario no encontrado.", 404)
        return self._to_public(u)

    def update_email(self, user_id: str, req: UpdateEmailRequest) -> UserPublicProfile:
        now = datetime.now(UTC)
        conn = self._pg_conn()
        if conn is not None:
            try:
                with conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            "SELECT alias, email, password_hash FROM users WHERE id = %s",
                            (user_id,),
                        )
                        row = cur.fetchone()
                        if row is None:
                            raise AuthError("user_not_found", "Usuario no encontrado.", 404)
                        alias, old_email, pw_hash = row
                        if not verify_password(req.current_password, pw_hash):
                            raise AuthError("invalid_password", "La contraseña actual es incorrecta.", 401)
                        if old_email.lower() == req.new_email.lower():
                            raise AuthError("same_email", "El nuevo correo es igual al actual.", 400)
                        cur.execute(
                            "SELECT 1 FROM users WHERE LOWER(email) = LOWER(%s) AND id <> %s",
                            (req.new_email, user_id),
                        )
                        if cur.fetchone() is not None:
                            raise AuthError("email_taken", "Ese correo ya está en uso.", 409)

                        cur.execute(
                            "UPDATE users SET email = %s, email_verified = FALSE, updated_at = %s WHERE id = %s",
                            (req.new_email, now, user_id),
                        )
            finally:
                conn.close()
        else:
            u = self._users.get(user_id)
            if u is None:
                raise AuthError("user_not_found", "Usuario no encontrado.", 404)
            if not verify_password(req.current_password, u.password_hash):
                raise AuthError("invalid_password", "La contraseña actual es incorrecta.", 401)
            if any(
                other.email.lower() == req.new_email.lower() and other.user_id != user_id
                for other in self._users.values()
            ):
                raise AuthError("email_taken", "Ese correo ya está en uso.", 409)
            alias, old_email = u.alias, u.email
            u.email = req.new_email
            u.email_verified = False
            u.updated_at = now

        # Notificar tanto al correo anterior como al nuevo
        self.mailer.send_email_change_alert(
            to_email=old_email, alias=alias, new_email=req.new_email, is_new_address=False
        )
        self.mailer.send_email_change_alert(
            to_email=req.new_email, alias=alias, new_email=req.new_email, is_new_address=True
        )
        return self.get_user_by_id(user_id)

    def update_password(self, user_id: str, req: UpdatePasswordRequest) -> None:
        now = datetime.now(UTC)
        new_hash = hash_password(req.new_password)

        conn = self._pg_conn()
        if conn is not None:
            try:
                with conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            "SELECT alias, email, password_hash FROM users WHERE id = %s",
                            (user_id,),
                        )
                        row = cur.fetchone()
                        if row is None:
                            raise AuthError("user_not_found", "Usuario no encontrado.", 404)
                        alias, email, pw_hash = row
                        if not verify_password(req.current_password, pw_hash):
                            raise AuthError("invalid_password", "La contraseña actual es incorrecta.", 401)

                        cur.execute(
                            """
                            UPDATE users
                            SET password_hash = %s, password_changed_at = %s, updated_at = %s
                            WHERE id = %s
                            """,
                            (new_hash, now, now, user_id),
                        )
                        cur.execute(
                            "UPDATE user_sessions SET revoked_at = %s WHERE user_id = %s AND revoked_at IS NULL",
                            (now, user_id),
                        )
            finally:
                conn.close()
        else:
            u = self._users.get(user_id)
            if u is None:
                raise AuthError("user_not_found", "Usuario no encontrado.", 404)
            if not verify_password(req.current_password, u.password_hash):
                raise AuthError("invalid_password", "La contraseña actual es incorrecta.", 401)
            alias, email = u.alias, u.email
            u.password_hash = new_hash
            u.updated_at = now
            for sess in self._sessions.values():
                if sess["user_id"] == user_id and sess["revoked_at"] is None:
                    sess["revoked_at"] = now

        self.mailer.send_password_changed_alert(to_email=email, alias=alias)

    def upsert_ai_credential(
        self, user_id: str, req: UpsertAICredentialRequest
    ) -> AICredentialSummary:
        now = datetime.now(UTC)
        encrypted = encrypt_api_key(req.api_key.strip(), master_key=self.settings.master_encryption_key)
        masked = mask_api_key(req.api_key)
        cred_id = str(uuid.uuid4())

        conn = self._pg_conn()
        if conn is not None:
            try:
                with conn:
                    with conn.cursor() as cur:
                        if req.is_default:
                            cur.execute(
                                "UPDATE user_ai_credentials SET is_default = FALSE WHERE user_id = %s",
                                (user_id,),
                            )
                        cur.execute(
                            """
                            INSERT INTO user_ai_credentials (
                                id, user_id, provider_id, encrypted_api_key, masked_hint,
                                preferred_model, is_default, created_at, updated_at
                            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                            ON CONFLICT (user_id, provider_id) DO UPDATE SET
                                encrypted_api_key = EXCLUDED.encrypted_api_key,
                                masked_hint = EXCLUDED.masked_hint,
                                preferred_model = EXCLUDED.preferred_model,
                                is_default = EXCLUDED.is_default,
                                updated_at = EXCLUDED.updated_at
                            """,
                            (
                                cred_id,
                                user_id,
                                req.provider_id,
                                encrypted,
                                masked,
                                req.preferred_model,
                                req.is_default,
                                now,
                                now,
                            ),
                        )
            finally:
                conn.close()
        else:
            if req.is_default:
                for (uid, _), val in self._credentials.items():
                    if uid == user_id:
                        val["is_default"] = False
            self._credentials[(user_id, req.provider_id)] = {
                "provider_id": req.provider_id,
                "encrypted_api_key": encrypted,
                "masked_hint": masked,
                "preferred_model": req.preferred_model,
                "is_default": req.is_default,
                "updated_at": now,
            }

        return AICredentialSummary(
            provider_id=req.provider_id,
            masked_hint=masked,
            preferred_model=req.preferred_model,
            is_default=req.is_default,
            updated_at=now,
        )

    def resolve_decrypted_user_api_key(
        self, user_id: str, provider_id: str | None = None
    ) -> tuple[str, str, str | None] | None:
        """Devuelve (provider_id, api_key_descifrada, preferred_model) para el Copiloto personal del jugador."""
        conn = self._pg_conn()
        if conn is not None:
            try:
                with conn.cursor() as cur:
                    if provider_id:
                        cur.execute(
                            """
                            SELECT provider_id, encrypted_api_key, preferred_model
                            FROM user_ai_credentials
                            WHERE user_id = %s AND provider_id = %s
                            """,
                            (user_id, provider_id),
                        )
                    else:
                        cur.execute(
                            """
                            SELECT provider_id, encrypted_api_key, preferred_model
                            FROM user_ai_credentials
                            WHERE user_id = %s
                            ORDER BY is_default DESC, updated_at DESC
                            LIMIT 1
                            """,
                            (user_id,),
                        )
                    row = cur.fetchone()
                    if row is None:
                        return None
                    raw_key = decrypt_api_key(row[1], master_key=self.settings.master_encryption_key)
                    return row[0], raw_key, row[2]
            finally:
                conn.close()

        items = [v for (uid, _), v in self._credentials.items() if uid == user_id]
        if provider_id:
            items = [v for v in items if v["provider_id"] == provider_id]
        if not items:
            return None
        items.sort(key=lambda x: (x["is_default"], x["updated_at"]), reverse=True)
        chosen = items[0]
        return (
            chosen["provider_id"],
            decrypt_api_key(chosen["encrypted_api_key"], master_key=self.settings.master_encryption_key),
            chosen["preferred_model"],
        )

    def list_ai_credentials(self, user_id: str) -> list[AICredentialSummary]:
        conn = self._pg_conn()
        if conn is not None:
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT provider_id, masked_hint, preferred_model, is_default, updated_at
                        FROM user_ai_credentials
                        WHERE user_id = %s
                        ORDER BY is_default DESC, provider_id ASC
                        """,
                        (user_id,),
                    )
                    return [
                        AICredentialSummary(
                            provider_id=r[0],
                            masked_hint=r[1],
                            preferred_model=r[2],
                            is_default=bool(r[3]),
                            updated_at=r[4],
                        )
                        for r in cur.fetchall()
                    ]
            finally:
                conn.close()

        return [
            AICredentialSummary(
                provider_id=v["provider_id"],
                masked_hint=v["masked_hint"],
                preferred_model=v["preferred_model"],
                is_default=v["is_default"],
                updated_at=v["updated_at"],
            )
            for (uid, _), v in self._credentials.items()
            if uid == user_id
        ]

    def get_dashboard(self, user_id: str) -> PlayerDashboardResponse:
        profile = self.get_user_by_id(user_id)
        creds = self.list_ai_credentials(user_id)

        conn = self._pg_conn()
        if conn is not None:
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        WITH ranked AS (
                            SELECT
                                r.user_id,
                                r.tcg_id,
                                r.elo_rating,
                                r.wins,
                                r.losses,
                                r.draws,
                                r.current_streak,
                                r.best_streak,
                                DENSE_RANK() OVER (
                                    PARTITION BY r.tcg_id, u.nationality
                                    ORDER BY r.elo_rating DESC
                                ) AS national_rank,
                                DENSE_RANK() OVER (
                                    PARTITION BY r.tcg_id
                                    ORDER BY r.elo_rating DESC
                                ) AS world_rank
                            FROM user_tcg_rankings r
                            JOIN users u ON u.id = r.user_id
                        )
                        SELECT tcg_id, elo_rating, wins, losses, draws,
                               current_streak, best_streak, national_rank, world_rank
                        FROM ranked
                        WHERE user_id = %s
                        ORDER BY tcg_id ASC
                        """,
                        (user_id,),
                    )
                    rankings: list[TCGRankingSummary] = []
                    for r in cur.fetchall():
                        total = r[2] + r[3] + r[4]
                        wr = round(r[2] / total, 4) if total > 0 else 0.0
                        rankings.append(
                            TCGRankingSummary(
                                tcg_id=r[0],
                                elo_rating=r[1],
                                wins=r[2],
                                losses=r[3],
                                draws=r[4],
                                win_rate=wr,
                                current_streak=r[5],
                                best_streak=r[6],
                                national_rank=int(r[7]),
                                world_rank=int(r[8]),
                            )
                        )

                    cur.execute(
                        """
                        SELECT card_id, card_name, tcg_id, times_in_deck, times_played
                        FROM user_card_usage_stats
                        WHERE user_id = %s
                        ORDER BY times_played DESC, times_in_deck DESC
                        LIMIT 1
                        """,
                        (user_id,),
                    )
                    most_row = cur.fetchone()
                    most_card = (
                        CardUsageHighlight(
                            card_id=most_row[0],
                            card_name=most_row[1],
                            tcg_id=most_row[2],
                            times_in_deck=most_row[3],
                            times_played=most_row[4],
                        )
                        if most_row
                        else None
                    )

                    cur.execute(
                        """
                        SELECT card_id, card_name, tcg_id, times_in_deck, times_played
                        FROM user_card_usage_stats
                        WHERE user_id = %s AND times_in_deck > 0
                        ORDER BY times_played ASC, times_in_deck DESC
                        LIMIT 1
                        """,
                        (user_id,),
                    )
                    least_row = cur.fetchone()
                    least_card = (
                        CardUsageHighlight(
                            card_id=least_row[0],
                            card_name=least_row[1],
                            tcg_id=least_row[2],
                            times_in_deck=least_row[3],
                            times_played=least_row[4],
                        )
                        if least_row
                        else None
                    )
            finally:
                conn.close()
        else:
            rankings = []
            for (uid, tcg), data in self._rankings.items():
                if uid == user_id:
                    tot = data["wins"] + data["losses"] + data["draws"]
                    rankings.append(
                        TCGRankingSummary(
                            tcg_id=tcg,
                            elo_rating=data["elo_rating"],
                            wins=data["wins"],
                            losses=data["losses"],
                            draws=data["draws"],
                            win_rate=round(data["wins"] / tot, 4) if tot else 0.0,
                            current_streak=data["current_streak"],
                            best_streak=data["best_streak"],
                            national_rank=1,
                            world_rank=1,
                        )
                    )
                    
            user_cards = [
                v for (uid, _, _), v in self._card_stats.items() if uid == user_id and v["times_in_deck"] > 0
            ]
            if user_cards:
                top_c = max(user_cards, key=lambda c: (c["times_played"], c["times_in_deck"]))
                low_c = min(user_cards, key=lambda c: (c["times_played"], -c["times_in_deck"]))
                most_card = CardUsageHighlight(**top_c)
                least_card = CardUsageHighlight(**low_c)
            else:
                most_card = None
                least_card = None

        t_wins = sum(x.wins for x in rankings)
        t_losses = sum(x.losses for x in rankings)
        t_draws = sum(x.draws for x in rankings)
        t_matches = t_wins + t_losses + t_draws
        return PlayerDashboardResponse(
            profile=profile,
            total_wins=t_wins,
            total_losses=t_losses,
            total_draws=t_draws,
            overall_win_rate=round(t_wins / t_matches, 4) if t_matches else 0.0,
            most_used_card=most_card,
            least_used_card=least_card,
            rankings_by_tcg=rankings,
            configured_ai_providers=creds,
        )

    def record_match_outcome_and_cards(
        self,
        *,
        user_id: str,
        tcg_id: str,
        outcome: str,
        opponent_elo: int = 1200,
        deck_cards: list[tuple[str, str]] | None = None,
        played_card_ids: list[str] | None = None,
    ) -> TCGRankingSummary:
        """
        Actualiza tras una partida:
        - Elo competitivo (fórmula K=32), victorias, derrotas, empates y rachas.
        - Contadores de `times_in_deck` y `times_played` de cada carta para alimentar
          'carta más usada' y 'carta menos usada' en el Dashboard del perfil.
        """
        norm_tcg = tcg_id.strip().lower()
        norm_outcome = outcome.strip().lower()
        if norm_outcome not in {"win", "loss", "draw"}:
            raise AuthError("invalid_outcome", "El resultado debe ser 'win', 'loss' o 'draw'.", 400)

        actual_score = 1.0 if norm_outcome == "win" else (0.5 if norm_outcome == "draw" else 0.0)
        played_set = set(played_card_ids or [])
        deck_list = deck_cards or []
        now = datetime.now(UTC)

        conn = self._pg_conn()
        if conn is not None:
            try:
                with conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            INSERT INTO user_tcg_rankings (user_id, tcg_id, elo_rating)
                            VALUES (%s, %s, 1200)
                            ON CONFLICT (user_id, tcg_id) DO NOTHING
                            """,
                            (user_id, norm_tcg),
                        )
                        cur.execute(
                            """
                            SELECT elo_rating, wins, losses, draws, current_streak, best_streak
                            FROM user_tcg_rankings
                            WHERE user_id = %s AND tcg_id = %s
                            FOR UPDATE
                            """,
                            (user_id, norm_tcg),
                        )
                        row = cur.fetchone()
                        cur_elo, wins, losses, draws, streak, best_streak = row

                        expected = 1.0 / (1.0 + 10 ** ((opponent_elo - cur_elo) / 400.0))
                        new_elo = max(100, round(cur_elo + 32 * (actual_score - expected)))

                        if norm_outcome == "win":
                            wins += 1
                            streak = streak + 1 if streak >= 0 else 1
                            best_streak = max(best_streak, streak)
                        elif norm_outcome == "loss":
                            losses += 1
                            streak = streak - 1 if streak <= 0 else -1
                        else:
                            draws += 1
                            streak = 0

                        cur.execute(
                            """
                            UPDATE user_tcg_rankings
                            SET elo_rating = %s, wins = %s, losses = %s, draws = %s,
                                current_streak = %s, best_streak = %s, updated_at = %s
                            WHERE user_id = %s AND tcg_id = %s
                            """,
                            (
                                new_elo,
                                wins,
                                losses,
                                draws,
                                streak,
                                best_streak,
                                now,
                                user_id,
                                norm_tcg,
                            ),
                        )

                        for card_id, card_name in deck_list:
                            was_played = 1 if card_id in played_set else 0
                            win_inc = 1 if (was_played and norm_outcome == "win") else 0
                            loss_inc = 1 if (was_played and norm_outcome == "loss") else 0
                            cur.execute(
                                """
                                INSERT INTO user_card_usage_stats (
                                    user_id, tcg_id, card_id, card_name,
                                    times_in_deck, times_played, wins_when_played, losses_when_played, last_played_at
                                ) VALUES (%s, %s, %s, %s, 1, %s, %s, %s, %s)
                                ON CONFLICT (user_id, tcg_id, card_id) DO UPDATE SET
                                    card_name = EXCLUDED.card_name,
                                    times_in_deck = user_card_usage_stats.times_in_deck + 1,
                                    times_played = user_card_usage_stats.times_played + %s,
                                    wins_when_played = user_card_usage_stats.wins_when_played + %s,
                                    losses_when_played = user_card_usage_stats.losses_when_played + %s,
                                    last_played_at = CASE WHEN %s > 0 THEN %s ELSE user_card_usage_stats.last_played_at END
                                """,
                                (
                                    user_id,
                                    norm_tcg,
                                    card_id,
                                    card_name,
                                    was_played,
                                    win_inc,
                                    loss_inc,
                                    now if was_played else None,
                                    was_played,
                                    win_inc,
                                    loss_inc,
                                    was_played,
                                    now,
                                ),
                            )
            finally:
                conn.close()
        else:
            rec = self._rankings.setdefault(
                (user_id, norm_tcg),
                {
                    "elo_rating": 1200,
                    "wins": 0,
                    "losses": 0,
                    "draws": 0,
                    "current_streak": 0,
                    "best_streak": 0,
                },
            )
            expected = 1.0 / (1.0 + 10 ** ((opponent_elo - rec["elo_rating"]) / 400.0))
            rec["elo_rating"] = max(100, round(rec["elo_rating"] + 32 * (actual_score - expected)))
            if norm_outcome == "win":
                rec["wins"] += 1
                rec["current_streak"] = rec["current_streak"] + 1 if rec["current_streak"] >= 0 else 1
                rec["best_streak"] = max(rec["best_streak"], rec["current_streak"])
            elif norm_outcome == "loss":
                rec["losses"] += 1
                rec["current_streak"] = rec["current_streak"] - 1 if rec["current_streak"] <= 0 else -1
            else:
                rec["draws"] += 1
                rec["current_streak"] = 0

            for card_id, card_name in deck_list:
                was_played = 1 if card_id in played_set else 0
                cs = self._card_stats.setdefault(
                    (user_id, norm_tcg, card_id),
                    {
                        "card_id": card_id,
                        "card_name": card_name,
                        "tcg_id": norm_tcg,
                        "times_in_deck": 0,
                        "times_played": 0,
                    },
                )
                cs["times_in_deck"] += 1
                cs["times_played"] += was_played

        # Si estamos en modo fallback en memoria, calculamos también most/least card en get_dashboard
        dash = self.get_dashboard(user_id)
        for r in dash.rankings_by_tcg:
            if r.tcg_id == norm_tcg:
                return r
        return TCGRankingSummary(
            tcg_id=norm_tcg,
            elo_rating=1200,
            wins=0,
            losses=0,
            draws=0,
            win_rate=0.0,
            current_streak=0,
            best_streak=0,
            national_rank=1,
            world_rank=1,
        )