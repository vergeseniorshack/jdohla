# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from card_tcg_ia.api.infra.idempotency import (
    IdempotencyContext,
    IdempotencyStore,
    get_default_idempotency_store,
    get_idempotency_context,
)
from card_tcg_ia.auth.social_models import (
    SocialAuthStartRequest,
    SocialProvider,
    VerifiedSocialIdentity,
)
from card_tcg_ia.auth.social_service import (
    InvalidSocialStateError,
    SocialAuthService,
    SocialLinkingDisabledError,
)

from typing import Any, Callable

class SocialAuthCallbackRequest(BaseModel):
    state: str = Field(min_length=8, max_length=256)
    identity: VerifiedSocialIdentity


class SocialLinkAttemptRequest(BaseModel):
    current_auth_provider: str = Field(default="local", min_length=2, max_length=32)


def build_social_auth_router(
    social_auth_service: SocialAuthService,
    idempotency_store: IdempotencyStore | None = None,
    token_issuer: TokenIssuer | None = None,
) -> APIRouter:
    router = APIRouter(prefix="/api/v1/auth/social", tags=["social-auth"])
    idem_store = idempotency_store or get_default_idempotency_store()

    @router.post("/{provider}/start")
    def start_social_login(
        provider: SocialProvider,
        payload: SocialAuthStartRequest,
    ) -> dict[str, Any]:
        result = social_auth_service.start_login(
            provider=provider,
            initial_tcg_id=payload.initial_tcg_id,
            redirect_uri=payload.redirect_uri,
        )
        return result.model_dump(mode="json")

    @router.post("/{provider}/callback")
    def complete_social_login(
        provider: SocialProvider,
        payload: SocialAuthCallbackRequest,
        response: Response,
        idem_ctx: IdempotencyContext = Depends(get_idempotency_context),
    ) -> dict[str, Any]:
        actor_key = f"{provider}:{payload.identity.provider_subject_id}"

        def _op() -> dict[str, Any]:
            try:
                result = social_auth_service.complete_login(
                    provider=provider,
                    state=payload.state,
                    identity=payload.identity,
                )
                data = result.model_dump(mode="json")
                if token_issuer is not None:
                    data["access_token"] = token_issuer(data)
                    data["token_type"] = "bearer"
                return data
            except InvalidSocialStateError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc

        return idem_store.execute(
            ctx=idem_ctx,
            endpoint_scope=f"auth:social:callback:{provider}",
            actor_id=actor_key,
            payload=payload,
            response=response,
            operation=_op,
        )

    @router.post("/{provider}/link")
    def reject_local_social_linking(
        provider: SocialProvider,
        payload: SocialLinkAttemptRequest,
    ) -> dict[str, Any]:
        _ = provider
        try:
            social_auth_service.assert_local_linking_forbidden(
                payload.current_auth_provider
            )
        except SocialLinkingDisabledError as exc:
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "SOCIAL_LINKING_DISABLED_FOR_LOCAL_ACCOUNTS",
                    "message": str(exc),
                },
            ) from exc
        raise HTTPException(
            status_code=400,
            detail="La vinculación manual de redes sociales no está habilitada.",
        )

    return router

TokenIssuer = Callable[[dict[str, Any]], str]
