# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from fastapi import FastAPI, Response
from fastapi.testclient import TestClient

from card_tcg_ia.api.infra.idempotency import IdempotencyContext
from card_tcg_ia.api.routers.training_router import build_training_router


@dataclass
class _FakeSessionRecord:
    session_id: str
    user_id: str
    tcg_id: str
    status: str = "active"
    turn_count: int = 0


class _FakeIdempotencyStore:
    """Simula ejecución idempotente por (endpoint_scope, actor_id, idempotency_key)."""

    def __init__(self) -> None:
        self._cache: dict[tuple[str, str, str], dict[str, Any]] = {}
        self.calls: list[tuple[str, str | None]] = []

    def execute(
        self,
        *,
        ctx: IdempotencyContext,
        endpoint_scope: str,
        actor_id: str,
        payload: Any,
        response: Response,
        operation: Any,
    ) -> dict[str, Any]:
        _ = payload
        key = ctx.idempotency_key.strip() if ctx.idempotency_key else None
        self.calls.append((endpoint_scope, key))
        if key:
            cache_key = (endpoint_scope, actor_id, key)
            if cache_key in self._cache:
                response.headers["X-Idempotent-Replay"] = "true"
                return dict(self._cache[cache_key])
            result = operation()
            self._cache[cache_key] = dict(result)
            return result
        return operation()


class _FakeTrainingMentorService:
    def __init__(self) -> None:
        self.sessions: dict[str, _FakeSessionRecord] = {}
        self.quota_remaining = 5
        self.raise_quota_on_next = False
        self._seq = 0

    def get_session(self, session_id: str) -> _FakeSessionRecord | None:
        return self.sessions.get(session_id)

    def get_mentor_overview(
        self, user_id: str, tcg_id: str, unlocked_mechanics: list[str]
    ) -> dict[str, Any]:
        return {
            "user_id": user_id,
            "tcg_id": tcg_id,
            "unlocked": unlocked_mechanics,
            "quota_remaining": self.quota_remaining,
        }

    def start_session(
        self,
        user_id: str,
        tcg_id: str,
        focus: str,
        unlocked_mechanics: list[str],
    ) -> dict[str, Any]:
        self._seq += 1
        sid = f"sess-{self._seq}"
        rec = _FakeSessionRecord(session_id=sid, user_id=user_id, tcg_id=tcg_id)
        self.sessions[sid] = rec
        return {"session_id": sid, "tcg_id": tcg_id, "focus": focus, "turn_count": 0}

    def step_session(
        self, session_id: str, focus_override: str | None, action_note: str
    ) -> dict[str, Any]:
        _ = focus_override
        rec = self.sessions.get(session_id)
        if rec is None:
            raise KeyError(session_id)
        if self.raise_quota_on_next or self.quota_remaining <= 0:
            raise ValueError("AI quota exceeded for training mentor")
        self.quota_remaining -= 1
        rec.turn_count += 1
        return {
            "session_id": session_id,
            "turn_count": rec.turn_count,
            "action_note": action_note,
            "quota_remaining": self.quota_remaining,
        }

    def request_hint(
        self, session_id: str, question: str, provider_name: str
    ) -> dict[str, Any]:
        rec = self.sessions.get(session_id)
        if rec is None:
            raise KeyError(session_id)
        if self.raise_quota_on_next or self.quota_remaining <= 0:
            raise ValueError("Rate limit reached")
        self.quota_remaining -= 1
        return {
            "session_id": session_id,
            "question": question,
            "provider_name": provider_name,
            "quota_remaining": self.quota_remaining,
        }

    def pause_session(self, session_id: str) -> dict[str, Any]:
        rec = self.sessions[session_id]
        rec.status = "paused"
        return {"session_id": session_id, "status": rec.status}

    def exit_session(self, session_id: str) -> dict[str, Any]:
        rec = self.sessions[session_id]
        rec.status = "exited"
        return {"session_id": session_id, "status": rec.status}


def _make_client() -> tuple[TestClient, _FakeTrainingMentorService, _FakeIdempotencyStore]:
    service = _FakeTrainingMentorService()
    idem = _FakeIdempotencyStore()
    app = FastAPI()

    router = build_training_router(service, idempotency_store=idem)  # type: ignore[arg-type]
    app.include_router(router)
    return TestClient(app), service, idem


def test_turn_and_hint_are_idempotent_on_retry() -> None:
    client, service, idem = _make_client()

    created = client.post(
        "/api/v1/training/magic/sessions",
        json={"user_id": "player-1", "focus": "new_unlocks"},
        headers={"Idempotency-Key": "start-key-1"},
    )
    assert created.status_code == 200
    session_id = created.json()["session_id"]

    headers = {"Idempotency-Key": "turn-key-1"}
    body = {"user_id": "player-1", "action_note": "Guardar maná azul"}
    t1 = client.post(
        f"/api/v1/training/magic/sessions/{session_id}/turn",
        json=body,
        headers=headers,
    )
    t2 = client.post(
        f"/api/v1/training/magic/sessions/{session_id}/turn",
        json=body,
        headers=headers,
    )

    assert t1.status_code == 200
    assert t2.status_code == 200
    assert t1.json()["turn_count"] == 1
    assert t2.json()["turn_count"] == 1, f"t2={t2.json()} | idem.calls={idem.calls}"
    assert t2.headers.get("X-Idempotent-Replay") == "true"
    assert service.sessions[session_id].turn_count == 1
    assert service.quota_remaining == 4

    turn_calls = [call for call in idem.calls if call[0].startswith("training:turn:")]
    assert len(turn_calls) == 2, f"Se esperaban 2 llamadas interceptadas por idem: {idem.calls}"
    assert all(key == "turn-key-1" for _, key in turn_calls), f"Clave inesperada: {idem.calls}"

    h_headers = {"Idempotency-Key": "hint-key-1"}
    h_body = {"user_id": "player-1", "question": "¿Qué línea conviene?"}
    h1 = client.post(
        f"/api/v1/training/magic/sessions/{session_id}/hint",
        json=h_body,
        headers=h_headers,
    )
    h2 = client.post(
        f"/api/v1/training/magic/sessions/{session_id}/hint",
        json=h_body,
        headers=h_headers,
    )

    assert h1.status_code == 200
    assert h2.status_code == 200
    assert h1.json() == h2.json()
    assert h2.headers.get("X-Idempotent-Replay") == "true"
    assert service.quota_remaining == 3


def test_session_tcg_mismatch_returns_404() -> None:
    client, _, _ = _make_client()

    created = client.post(
        "/api/v1/training/pokemon/sessions",
        json={"user_id": "player-1"},
        headers={"Idempotency-Key": "start-poke-1"},
    )
    session_id = created.json()["session_id"]

    resp = client.post(
        f"/api/v1/training/duel_monsters/sessions/{session_id}/turn",
        json={"user_id": "player-1", "action_note": "Invocar"},
        headers={"Idempotency-Key": "turn-mismatch-1"},
    )
    assert resp.status_code == 404


def test_session_owner_mismatch_returns_403() -> None:
    client, _, _ = _make_client()

    created = client.post(
        "/api/v1/training/magic/sessions",
        json={"user_id": "player-1"},
        headers={"Idempotency-Key": "start-owner-1"},
    )
    session_id = created.json()["session_id"]

    resp = client.post(
        f"/api/v1/training/magic/sessions/{session_id}/pause",
        json={"user_id": "player-2"},
        headers={"Idempotency-Key": "pause-other-1"},
    )
    assert resp.status_code == 403


def test_quota_exhaustion_maps_to_429() -> None:
    client, service, _ = _make_client()

    created = client.post(
        "/api/v1/training/magic/sessions",
        json={"user_id": "player-1"},
        headers={"Idempotency-Key": "start-quota-1"},
    )
    session_id = created.json()["session_id"]
    service.raise_quota_on_next = True

    resp = client.post(
        f"/api/v1/training/magic/sessions/{session_id}/turn",
        json={"user_id": "player-1", "action_note": "Intento extra"},
        headers={"Idempotency-Key": "turn-quota-1"},
    )
    assert resp.status_code == 429