from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field

from card_tcg_ia.ai.training_mentor import (
    TrainingFocus,
    TrainingMentorService,
    TrainingTCG,
)
from card_tcg_ia.api.infra.idempotency import (
    IdempotencyContext,
    IdempotencyStore,
    get_default_idempotency_store,
    get_idempotency_context,
)
from card_tcg_ia.api.infra.security_guard import (
    AuthenticatedPrincipal,
    assert_actor_matches_principal,
    get_optional_principal,
)

# Excepciones opcionales si el servicio las expone; si no, fallback seguro.
try:
    from card_tcg_ia.ai.training_mentor import TrainingQuotaExceededError  # type: ignore[attr-defined]
except ImportError:  # pragma: no cover
    TrainingQuotaExceededError = None  # type: ignore[misc,assignment]


class StartTrainingRequest(BaseModel):
    user_id: str = Field(min_length=2, max_length=64)
    focus: TrainingFocus = "new_unlocks"
    unlocked_mechanics: list[str] = Field(default_factory=list, max_length=20)


class StepTrainingRequest(BaseModel):
    user_id: str = Field(min_length=2, max_length=64)
    focus_override: TrainingFocus | None = None
    action_note: str = Field(default="", max_length=240)


class HintTrainingRequest(BaseModel):
    user_id: str = Field(min_length=2, max_length=64)
    question: str = Field(default="", max_length=600)
    provider_name: str = Field(default="byok-generic", max_length=64)


class SessionActorRequest(BaseModel):
    user_id: str = Field(min_length=2, max_length=64)


def _raise_domain_http_error(exc: Exception) -> None:
    if TrainingQuotaExceededError is not None and isinstance(exc, TrainingQuotaExceededError):
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    if isinstance(exc, KeyError):
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if isinstance(exc, ValueError):
        msg = str(exc)
        lowered = msg.lower()
        if "quota" in lowered or "rate limit" in lowered or "cuota" in lowered:
            raise HTTPException(status_code=429, detail=msg) from exc
        raise HTTPException(status_code=400, detail=msg) from exc
    raise exc


def _assert_session_owner(
    service: TrainingMentorService,
    session_id: str,
    tcg_id: TrainingTCG,
    user_id: str,
    principal: AuthenticatedPrincipal | None,
) -> str:
    actor = assert_actor_matches_principal(
        principal, user_id, action_label="operar sesión de entrenamiento"
    )
    record = service.get_session(session_id)
    if record is None:
        raise HTTPException(
            status_code=404, detail=f"Sesión '{session_id}' no encontrada."
        )
    record_tcg = getattr(record, "tcg_id", None)
    if record_tcg is not None and record_tcg != tcg_id:
        raise HTTPException(
            status_code=404,
            detail=f"Sesión '{session_id}' no pertenece al TCG '{tcg_id}'.",
        )
    if record.user_id != user_id and not (principal and principal.is_admin_or_judge):
        raise HTTPException(
            status_code=403,
            detail="No puedes acceder a una sesión de entrenamiento de otro jugador.",
        )
    return actor


def build_training_router(
    mentor_service: TrainingMentorService,
    idempotency_store: IdempotencyStore | None = None,
) -> APIRouter:
    router = APIRouter(prefix="/api/v1/training", tags=["adaptive-training-mentor"])
    idem_store = idempotency_store or get_default_idempotency_store()

    @router.get("/{tcg_id}/mentor")
    def get_home_training_mentor(
        tcg_id: TrainingTCG,
        user_id: str = Query(..., min_length=2, max_length=64),
        unlocked: list[str] = Query(default=[]),
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
    ) -> dict[str, Any]:
        assert_actor_matches_principal(
            principal, user_id, action_label="consultar asistente de entrenamiento"
        )
        try:
            return mentor_service.get_mentor_overview(
                user_id=user_id,
                tcg_id=tcg_id,
                unlocked_mechanics=unlocked,
            )
        except Exception as exc:
            _raise_domain_http_error(exc)
            raise

    @router.post("/{tcg_id}/sessions")
    def start_training_session(
        tcg_id: TrainingTCG,
        payload: StartTrainingRequest,
        response: Response,
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
        idem_ctx: IdempotencyContext = Depends(get_idempotency_context),
    ) -> dict[str, Any]:
        actor = assert_actor_matches_principal(
            principal, payload.user_id, action_label="iniciar entrenamiento con IA"
        )

        def _op() -> dict[str, Any]:
            try:
                return mentor_service.start_session(
                    user_id=payload.user_id,
                    tcg_id=tcg_id,
                    focus=payload.focus,
                    unlocked_mechanics=payload.unlocked_mechanics,
                )
            except Exception as exc:
                _raise_domain_http_error(exc)
                raise

        return idem_store.execute(
            ctx=idem_ctx,
            endpoint_scope=f"training:start:{tcg_id}",
            actor_id=actor,
            payload=payload,
            response=response,
            operation=_op,
        )

    @router.post("/{tcg_id}/sessions/{session_id}/turn")
    def step_training_session(
        tcg_id: TrainingTCG,
        session_id: str,
        payload: StepTrainingRequest,
        response: Response,
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
        idem_ctx: IdempotencyContext = Depends(get_idempotency_context),
    ) -> dict[str, Any]:
        actor = _assert_session_owner(
            mentor_service, session_id, tcg_id, payload.user_id, principal
        )

        def _op() -> dict[str, Any]:
            try:
                return mentor_service.step_session(
                    session_id=session_id,
                    focus_override=payload.focus_override,
                    action_note=payload.action_note,
                )
            except Exception as exc:
                _raise_domain_http_error(exc)
                raise

        return idem_store.execute(
            ctx=idem_ctx,
            endpoint_scope=f"training:turn:{tcg_id}:{session_id}",
            actor_id=actor,
            payload=payload,
            response=response,
            operation=_op,
        )

    @router.post("/{tcg_id}/sessions/{session_id}/hint")
    def request_training_hint(
        tcg_id: TrainingTCG,
        session_id: str,
        payload: HintTrainingRequest,
        response: Response,
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
        idem_ctx: IdempotencyContext = Depends(get_idempotency_context),
    ) -> dict[str, Any]:
        actor = _assert_session_owner(
            mentor_service, session_id, tcg_id, payload.user_id, principal
        )

        def _op() -> dict[str, Any]:
            try:
                return mentor_service.request_hint(
                    session_id=session_id,
                    question=payload.question,
                    provider_name=payload.provider_name,
                )
            except Exception as exc:
                _raise_domain_http_error(exc)
                raise

        return idem_store.execute(
            ctx=idem_ctx,
            endpoint_scope=f"training:hint:{tcg_id}:{session_id}",
            actor_id=actor,
            payload=payload,
            response=response,
            operation=_op,
        )

    @router.post("/{tcg_id}/sessions/{session_id}/{action}")
    def pause_or_exit_training_session(
        tcg_id: TrainingTCG,
        session_id: str,
        action: Literal["pause", "exit"],
        payload: SessionActorRequest,
        response: Response,
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
        idem_ctx: IdempotencyContext = Depends(get_idempotency_context),
    ) -> dict[str, Any]:
        actor = _assert_session_owner(
            mentor_service, session_id, tcg_id, payload.user_id, principal
        )

        def _op() -> dict[str, Any]:
            try:
                if action == "pause":
                    return mentor_service.pause_session(session_id)
                return mentor_service.exit_session(session_id)
            except Exception as exc:
                _raise_domain_http_error(exc)
                raise

        return idem_store.execute(
            ctx=idem_ctx,
            endpoint_scope=f"training:{action}:{tcg_id}:{session_id}",
            actor_id=actor,
            payload=payload,
            response=response,
            operation=_op,
        )

    return router