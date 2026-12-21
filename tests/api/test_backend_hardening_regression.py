# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from typing import Any
import pytest

from card_tcg_ia.progression.legality_guard import DeckLegalityError, validate_deck_legality
from card_tcg_ia.progression.postgres_world_repository import PostgresWorldRepository


class _FakeLegalityLookup:
    def __init__(self, entries: dict[tuple[str, str, str], dict[str, Any]]) -> None:
        self._entries = entries

    def get_card_legality(self, tcg_id: str, card_id: str, format_id: str) -> dict[str, Any] | None:
        return self._entries.get((tcg_id, card_id, format_id))


def test_validate_deck_legality_blocks_banned_and_rotated() -> None:
    lookup = _FakeLegalityLookup(
        {
            ("magic", "mtg-banned-1", "standard"): {"status": "banned", "max_copies": 0},
            ("magic", "mtg-rot-1", "standard"): {"status": "rotated", "max_copies": 4},
            ("magic", "mtg-ok-1", "standard"): {"status": "legal", "max_copies": 4},
        }
    )
    with pytest.raises(DeckLegalityError) as exc_info:
        validate_deck_legality(
            tcg_id="magic",
            format_id="standard",
            card_ids=["mtg-ok-1", "mtg-banned-1", "mtg-rot-1"],
            legality_lookup=lookup,
        )
    statuses = {v["status"] for v in exc_info.value.violations}
    assert statuses == {"banned", "rotated"}


class _FakeCursor:
    def __init__(self, store: dict[str, tuple[Any, ...]]) -> None:
        self._store = store
        self._last: tuple[Any, ...] | None = None

    def __enter__(self) -> "_FakeCursor":
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def execute(self, sql: str, params: tuple[Any, ...]) -> None:
        norm = " ".join(sql.split()).upper()
        if norm.startswith("INSERT INTO TCG_WORLD_SETTLEMENTS"):
            key = params[0]
            if key not in self._store:
                self._store[key] = params
                self._last = (key,)
            else:
                self._last = None
        elif norm.startswith("SELECT "):
            row = self._store.get(params[0])
            if not row:
                self._last = None
            else:
                # (settlement_key, user_id, tcg_id, room_id, outcome, ruleset_version, format_id, session_game_id, payload_json, created_at)
                self._last = (
                    row[0], row[1], row[2], row[3], row[4],
                    row[5], row[6], row[7], row[8], "2026-12-18T00:00:00Z",
                )

    def fetchone(self) -> tuple[Any, ...] | None:
        return self._last


class _FakeConn:
    def __init__(self, store: dict[str, tuple[Any, ...]]) -> None:
        self._store = store

    def __enter__(self) -> "_FakeConn":
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def cursor(self) -> _FakeCursor:
        return _FakeCursor(self._store)

    def commit(self) -> None:
        return None


class _FakePool:
    def __init__(self) -> None:
        self.store: dict[str, tuple[Any, ...]] = {}

    def connection(self) -> _FakeConn:
        return _FakeConn(self.store)


def test_postgres_world_repository_settlement_replay_is_idempotent() -> None:
    pool = _FakePool()
    repo = PostgresWorldRepository(pool)

    inserted_1, rec_1 = repo.record_settlement_idempotent(
        settlement_key="settle-room-1",
        user_id="11111111-1111-1111-1111-111111111111",
        tcg_id="magic",
        room_id="room-1",
        outcome="win",
        payload={"xp": 300},
        ruleset_version="mtg-2026.4",
        format_id="standard",
        session_game_id="magic-1",
    )
    inserted_2, rec_2 = repo.record_settlement_idempotent(
        settlement_key="settle-room-1",
        user_id="11111111-1111-1111-1111-111111111111",
        tcg_id="magic",
        room_id="room-1",
        outcome="loss",
        payload={"xp": 0},
        ruleset_version="mtg-2026.4",
        format_id="standard",
        session_game_id="magic-1",
    )

    assert inserted_1 is True
    assert inserted_2 is False
    assert rec_2["outcome"] == rec_1["outcome"] == "win"
    assert len(pool.store) == 1