# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field

from card_tcg_ia.settings.models import TcgId

SocialProvider = Literal["google", "microsoft", "facebook", "apple"]


class SocialAuthStartRequest(BaseModel):
    initial_tcg_id: TcgId
    redirect_uri: str = Field(min_length=8, max_length=500)


class SocialAuthStartResponse(BaseModel):
    provider: SocialProvider
    state: str
    nonce: str
    authorization_url: str
    initial_tcg_id: TcgId
    expires_in_seconds: int = 300


class VerifiedSocialIdentity(BaseModel):
    """Identidad ya verificada contra el proveedor (JWKS / OIDC / OAuth)."""

    provider: SocialProvider
    provider_subject_id: str = Field(min_length=2, max_length=128)
    email: str | None = Field(default=None, max_length=254)
    display_name: str | None = Field(default=None, max_length=64)
    avatar_url: str | None = Field(default=None, max_length=300)


class SocialAccountRecord(BaseModel):
    user_id: str
    auth_provider: SocialProvider
    provider_subject_id: str
    email: str | None = None
    display_name: str
    avatar_url: str | None = None
    initial_tcg_id: TcgId
    tcg_levels: dict[TcgId, int]
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    last_synced_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class SocialLoginResult(BaseModel):
    user_id: str
    auth_provider: SocialProvider
    is_new_social_account: bool
    initial_tcg_id: TcgId
    player_level: int
    display_name: str
    email: str | None = None
    avatar_url: str | None = None
    last_synced_at: datetime
    access_token: str | None = None
    token_type: str = "bearer"