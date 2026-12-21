from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Callable

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field, ValidationError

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
from card_tcg_ia.auth.social_service import SocialAuthService
from card_tcg_ia.settings.models import (
    GeneralGameSettingsPatch,
    ProfileSettingsPatch,
    TcgId,
)
from card_tcg_ia.settings.store import SettingsStore


class ProfileSettingsPatchRequest(BaseModel):
    user_id: str = Field(min_length=2, max_length=64)
    patch: ProfileSettingsPatch


class GameSettingsPatchRequest(BaseModel):
    user_id: str = Field(min_length=2, max_length=64)
    patch: GeneralGameSettingsPatch


class TcgSettingsPatchRequest(BaseModel):
    user_id: str = Field(min_length=2, max_length=64)
    settings: dict[str, Any] = Field(default_factory=dict)


class DeleteAccountRequest(BaseModel):
    user_id: str = Field(min_length=2, max_length=64)
    confirm_phrase: str = Field(min_length=1, max_length=32)


def build_settings_router(
    settings_store: SettingsStore,
    idempotency_store: IdempotencyStore | None = None,
    social_auth_service: SocialAuthService | None = None,
    on_account_deleted: Callable[[str], None] | None = None,
) -> APIRouter:
    router = APIRouter(prefix="/api/v1/settings", tags=["user-settings"])
    idem_store = idempotency_store or get_default_idempotency_store()

    @router.get("/me")
    def get_my_settings(
        user_id: str = Query(..., min_length=2, max_length=64),
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
    ) -> dict[str, Any]:
        assert_actor_matches_principal(
            principal, user_id, action_label="consultar ajustes de usuario"
        )
        return settings_store.get_or_create(user_id=user_id).model_dump(mode="json")

    @router.patch("/profile")
    def patch_profile_settings(
        payload: ProfileSettingsPatchRequest,
        response: Response,
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
        idem_ctx: IdempotencyContext = Depends(get_idempotency_context),
    ) -> dict[str, Any]:
        actor = assert_actor_matches_principal(
            principal, payload.user_id, action_label="actualizar ajustes de perfil"
        )

        def _op() -> dict[str, Any]:
            updated = settings_store.patch_profile(
                user_id=payload.user_id,
                patch=payload.patch,
            )
            return updated.model_dump(mode="json")

        return idem_store.execute(
            ctx=idem_ctx,
            endpoint_scope="settings:profile",
            actor_id=actor,
            payload=payload,
            response=response,
            operation=_op,
        )

    @router.patch("/game")
    def patch_game_settings(
        payload: GameSettingsPatchRequest,
        response: Response,
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
        idem_ctx: IdempotencyContext = Depends(get_idempotency_context),
    ) -> dict[str, Any]:
        actor = assert_actor_matches_principal(
            principal, payload.user_id, action_label="actualizar ajustes generales del juego"
        )

        def _op() -> dict[str, Any]:
            updated = settings_store.patch_game(
                user_id=payload.user_id,
                patch=payload.patch,
            )
            return updated.model_dump(mode="json")

        return idem_store.execute(
            ctx=idem_ctx,
            endpoint_scope="settings:game",
            actor_id=actor,
            payload=payload,
            response=response,
            operation=_op,
        )

    @router.patch("/tcg/{tcg_id}")
    def patch_tcg_settings(
        tcg_id: TcgId,
        payload: TcgSettingsPatchRequest,
        response: Response,
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
        idem_ctx: IdempotencyContext = Depends(get_idempotency_context),
    ) -> dict[str, Any]:
        actor = assert_actor_matches_principal(
            principal, payload.user_id, action_label=f"actualizar ajustes de {tcg_id}"
        )

        def _op() -> dict[str, Any]:
            try:
                updated = settings_store.patch_tcg(
                    user_id=payload.user_id,
                    tcg_id=tcg_id,
                    raw_patch=payload.settings,
                )
                return updated.model_dump(mode="json")
            except ValidationError as exc:
                raise HTTPException(status_code=422, detail=exc.errors()) from exc
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc

        return idem_store.execute(
            ctx=idem_ctx,
            endpoint_scope=f"settings:tcg:{tcg_id}",
            actor_id=actor,
            payload=payload,
            response=response,
            operation=_op,
        )

    @router.delete("/account")
    def delete_account_permanently(
        payload: DeleteAccountRequest,
        response: Response,
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
        idem_ctx: IdempotencyContext = Depends(get_idempotency_context),
    ) -> dict[str, Any]:
        actor = assert_actor_matches_principal(
            principal, payload.user_id, action_label="eliminar cuenta permanentemente"
        )

        if payload.confirm_phrase.strip().upper() not in {"DELETE", "BORRAR"}:
            raise HTTPException(
                status_code=400,
                detail="Debes confirmar el borrado permanente enviando 'DELETE' o 'BORRAR'.",
            )

        def _op() -> dict[str, Any]:
            settings_deleted = settings_store.delete_user(payload.user_id)
            social_deleted = (
                social_auth_service.delete_account(payload.user_id)
                if social_auth_service is not None
                else False
            )
            if on_account_deleted is not None:
                on_account_deleted(payload.user_id)

            return {
                "user_id": payload.user_id,
                "deleted": True,
                "permanent": True,
                "settings_removed": settings_deleted,
                "social_account_removed": social_deleted,
                "deleted_at": datetime.now(timezone.utc).isoformat(),
            }

        return idem_store.execute(
            ctx=idem_ctx,
            endpoint_scope="settings:account:delete",
            actor_id=actor,
            payload=payload,
            response=response,
            operation=_op,
        )

    return router