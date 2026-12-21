# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from card_tcg_ia.settings.models import (
    AuthProvider,
    DuelMonstersSettings,
    EffectiveUserSettings,
    GeneralGameSettingsPatch,
    MagicSettings,
    PokemonSettings,
    ProfileSettingsPatch,
    TcgId,
)


class SettingsStore:
    """Almacén de ajustes de 3 capas con persistencia PostgreSQL y fallback en memoria."""

    def __init__(self, dsn: str | None = None) -> None:
        self._dsn = (dsn or "").strip() or None
        self._pg_enabled = False
        self._records: dict[str, EffectiveUserSettings] = {}
        if self._dsn:
            self._init_pg_schema()

    def _init_pg_schema(self) -> None:
        try:
            import psycopg

            with psycopg.connect(self._dsn, connect_timeout=2) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        CREATE TABLE IF NOT EXISTS user_settings (
                            user_id TEXT PRIMARY KEY,
                            payload JSONB NOT NULL,
                            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                        )
                        """
                    )
                conn.commit()
            self._pg_enabled = True
        except Exception:
            self._pg_enabled = False

    def _load_from_pg(self, user_id: str) -> EffectiveUserSettings | None:
        if not self._pg_enabled or not self._dsn:
            return None
        try:
            import psycopg

            with psycopg.connect(self._dsn, connect_timeout=2) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT payload FROM user_settings WHERE user_id = %s",
                        (user_id,),
                    )
                    row = cur.fetchone()
                    if row is None:
                        return None
                    raw = row[0] if isinstance(row[0], dict) else json.loads(row[0])
                    return EffectiveUserSettings.model_validate(raw)
        except Exception:
            return None

    def _save_to_pg(self, record: EffectiveUserSettings) -> None:
        if not self._pg_enabled or not self._dsn:
            return
        try:
            import psycopg

            payload_json = record.model_dump_json()
            with psycopg.connect(self._dsn, connect_timeout=2) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO user_settings (user_id, payload, updated_at)
                        VALUES (%s, %s::jsonb, %s)
                        ON CONFLICT (user_id)
                        DO UPDATE SET payload = EXCLUDED.payload, updated_at = EXCLUDED.updated_at
                        """,
                        (record.user_id, payload_json, record.updated_at),
                    )
                conn.commit()
        except Exception:
            pass

    def _delete_from_pg(self, user_id: str) -> bool:
        if not self._pg_enabled or not self._dsn:
            return False
        try:
            import psycopg

            with psycopg.connect(self._dsn, connect_timeout=2) as conn:
                with conn.cursor() as cur:
                    cur.execute("DELETE FROM user_settings WHERE user_id = %s", (user_id,))
                    deleted = cur.rowcount > 0
                conn.commit()
            return deleted
        except Exception:
            return False

    def get_or_create(
        self,
        user_id: str,
        auth_provider: AuthProvider = "local",
    ) -> EffectiveUserSettings:
        record = self._records.get(user_id)
        if record is None:
            record = self._load_from_pg(user_id)
        if record is None:
            record = EffectiveUserSettings(user_id=user_id, auth_provider=auth_provider)
            self._save_to_pg(record)
        self._records[user_id] = record
        return record.model_copy(deep=True)

    def patch_profile(
        self,
        user_id: str,
        patch: ProfileSettingsPatch,
        auth_provider: AuthProvider | None = None,
    ) -> EffectiveUserSettings:
        current = self.get_or_create(user_id, auth_provider=auth_provider or "local")
        if auth_provider is not None:
            current.auth_provider = auth_provider
        updated_profile = current.profile.model_copy(
            update=patch.model_dump(exclude_unset=True)
        )
        current.profile = updated_profile
        current.updated_at = datetime.now(timezone.utc)
        self._records[user_id] = current
        self._save_to_pg(current)
        return current.model_copy(deep=True)

    def patch_game(
        self,
        user_id: str,
        patch: GeneralGameSettingsPatch,
    ) -> EffectiveUserSettings:
        current = self.get_or_create(user_id)
        current.game = current.game.model_copy(update=patch.model_dump(exclude_unset=True))
        current.updated_at = datetime.now(timezone.utc)
        self._records[user_id] = current
        self._save_to_pg(current)
        return current.model_copy(deep=True)

    def patch_tcg(
        self,
        user_id: str,
        tcg_id: TcgId,
        raw_patch: dict[str, Any],
    ) -> EffectiveUserSettings:
        current = self.get_or_create(user_id)
        if tcg_id == "duel_monsters":
            merged = {**current.tcg.duel_monsters.model_dump(), **raw_patch}
            current.tcg.duel_monsters = DuelMonstersSettings.model_validate(merged)
        elif tcg_id == "pokemon":
            merged = {**current.tcg.pokemon.model_dump(), **raw_patch}
            current.tcg.pokemon = PokemonSettings.model_validate(merged)
        elif tcg_id == "magic":
            merged = {**current.tcg.magic.model_dump(), **raw_patch}
            current.tcg.magic = MagicSettings.model_validate(merged)
        else:
            raise ValueError(f"TCG no soportado: {tcg_id}")

        current.updated_at = datetime.now(timezone.utc)
        self._records[user_id] = current
        self._save_to_pg(current)
        return current.model_copy(deep=True)

    def delete_user(self, user_id: str) -> bool:
        mem_deleted = self._records.pop(user_id, None) is not None
        pg_deleted = self._delete_from_pg(user_id)
        return mem_deleted or pg_deleted