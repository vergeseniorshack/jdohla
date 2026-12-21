# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

import re
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

SupportedTCG = Literal["duel_monsters", "pokemon", "magic"]

_TCG_ALIAS_MAP: dict[str, SupportedTCG] = {
    "duel_monsters": "duel_monsters",
    "duel monsters": "duel_monsters",
    "yugioh": "duel_monsters",
    "yu-gi-oh": "duel_monsters",
    "yu gi oh": "duel_monsters",
    "pokemon": "pokemon",
    "pokémon": "pokemon",
    "pokemon tcg": "pokemon",
    "pokémon tcg": "pokemon",
    "magic": "magic",
    "mtg": "magic",
    "magic: the gathering": "magic",
    "magic the gathering": "magic",
}

_ALIAS_RE = re.compile(r"^[A-Za-z0-9_-]{3,24}$")
_COUNTRY_RE = re.compile(r"^[A-Z]{2}$")
_EMAIL_RE = re.compile(r"^[^@\s\r\n]+@[^@\s\r\n]+\.[^@\s\r\n]+$")


def validate_strong_password(value: str) -> str:
    if len(value) < 10:
        raise ValueError("La contraseña debe tener al menos 10 caracteres.")
    if not any(ch.isupper() for ch in value):
        raise ValueError("La contraseña debe incluir al menos una letra mayúscula.")
    if not any(ch.islower() for ch in value):
        raise ValueError("La contraseña debe incluir al menos una letra minúscula.")
    if not any(ch.isdigit() for ch in value):
        raise ValueError("La contraseña debe incluir al menos un número.")
    if not any(not ch.isalnum() for ch in value):
        raise ValueError("La contraseña debe incluir al menos un carácter especial.")
    return value


class UserRegisterRequest(BaseModel):
    alias: str = Field(min_length=3, max_length=24, description="Nickname público único")
    first_name: str = Field(min_length=2, max_length=60)
    last_name: str = Field(min_length=2, max_length=60)
    nationality: str = Field(min_length=2, max_length=2, description="Código ISO-2 (ej. CO, MX, ES)")
    birth_date: date
    email: str = Field(max_length=254)
    password: str = Field(min_length=10, max_length=128)
    confirm_password: str = Field(min_length=10, max_length=128)
    preferred_tcgs: list[str] = Field(
        min_length=1,
        description="Selección múltiple sobre el catálogo actual: duel_monsters, pokemon, magic",
    )
    terms_accepted: bool = Field(default=True)
    preferred_language: str = Field(default="es", max_length=8)
    timezone: str = Field(default="UTC", max_length=64)

    @field_validator("alias")
    @classmethod
    def _validate_alias(cls, v: str) -> str:
        cleaned = v.strip()
        if not _ALIAS_RE.match(cleaned):
            raise ValueError(
                "El alias debe tener entre 3 y 24 caracteres alfanuméricos, guion o guion bajo."
            )
        return cleaned

    @field_validator("first_name", "last_name")
    @classmethod
    def _validate_names(cls, v: str) -> str:
        cleaned = " ".join(v.strip().split())
        if len(cleaned) < 2:
            raise ValueError("El nombre y apellido deben tener al menos 2 caracteres válidos.")
        return cleaned

    @field_validator("nationality")
    @classmethod
    def _validate_nationality(cls, v: str) -> str:
        code = v.strip().upper()
        if not _COUNTRY_RE.match(code):
            raise ValueError("La nacionalidad debe ser un código ISO-2 de 2 letras (ej. CO, MX, ES).")
        return code

    @field_validator("email")
    @classmethod
    def _validate_email(cls, v: str) -> str:
        cleaned = v.strip().lower()
        if not _EMAIL_RE.match(cleaned):
            raise ValueError("Formato de correo electrónico inválido.")
        return cleaned

    @field_validator("password")
    @classmethod
    def _check_password_strength(cls, v: str) -> str:
        return validate_strong_password(v)

    @field_validator("preferred_tcgs")
    @classmethod
    def _normalize_and_deduplicate_tcgs(cls, v: list[str]) -> list[SupportedTCG]:
        normalized: list[SupportedTCG] = []
        for raw in v:
            raw_lower = str(raw).strip().lower()
            spaced_lower = " ".join(raw_lower.replace("_", " ").split())
            canonical = _TCG_ALIAS_MAP.get(raw_lower) or _TCG_ALIAS_MAP.get(spaced_lower)
            if canonical is None:
                raise ValueError(
                    f"TCG no soportado '{raw}'. Catálogo válido: duel_monsters, pokemon, magic."
                )
            if canonical not in normalized:
                normalized.append(canonical)
        if not normalized:
            raise ValueError("Debes seleccionar al menos un Tipo de TCG.")
        return normalized

    @model_validator(mode="after")
    def _check_confirm_and_age_and_terms(self) -> UserRegisterRequest:
        if self.password != self.confirm_password:
            raise ValueError("La contraseña y su confirmación no coinciden.")
        if not self.terms_accepted:
            raise ValueError("Debes aceptar los términos y condiciones para crear la cuenta.")

        today = date.today()
        age = today.year - self.birth_date.year - (
            (today.month, today.day) < (self.birth_date.month, self.birth_date.day)
        )
        if age < 13:
            raise ValueError("Debes tener al menos 13 años para registrarte.")
        if age > 120:
            raise ValueError("Fecha de nacimiento fuera de rango válido.")
        return self


class UserLoginRequest(BaseModel):
    identifier: str = Field(description="Correo electrónico o Alias del jugador")
    password: str = Field(min_length=1, max_length=128)


class RefreshTokenRequest(BaseModel):
    refresh_token: str = Field(min_length=16)


class UpdateEmailRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_email: str = Field(max_length=254)
    confirm_new_email: str = Field(max_length=254)

    @field_validator("new_email", "confirm_new_email")
    @classmethod
    def _validate_new_email(cls, v: str) -> str:
        cleaned = v.strip().lower()
        if not _EMAIL_RE.match(cleaned):
            raise ValueError("Formato de correo electrónico inválido.")
        return cleaned

    @model_validator(mode="after")
    def _emails_match(self) -> UpdateEmailRequest:
        if self.new_email != self.confirm_new_email:
            raise ValueError("El nuevo correo y su confirmación no coinciden.")
        return self


class UpdatePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=10, max_length=128)
    confirm_new_password: str = Field(min_length=10, max_length=128)

    @field_validator("new_password")
    @classmethod
    def _check_strength(cls, v: str) -> str:
        return validate_strong_password(v)

    @model_validator(mode="after")
    def _passwords_match(self) -> UpdatePasswordRequest:
        if self.new_password != self.confirm_new_password:
            raise ValueError("La nueva contraseña y su confirmación no coinciden.")
        if self.new_password == self.current_password:
            raise ValueError("La nueva contraseña debe ser diferente a la actual.")
        return self


class UpsertAICredentialRequest(BaseModel):
    provider_id: Literal[
        "gemini", "groq", "openai", "anthropic", "deepseek", "xai", "mistral"
    ]
    api_key: str = Field(min_length=8, max_length=256)
    preferred_model: str | None = Field(default=None, max_length=80)
    is_default: bool = Field(default=True)


class AICredentialSummary(BaseModel):
    provider_id: str
    masked_hint: str
    preferred_model: str | None = None
    is_default: bool
    updated_at: datetime


class UserPublicProfile(BaseModel):
    user_id: str
    alias: str
    first_name: str
    last_name: str
    nationality: str
    birth_date: date
    email: str
    preferred_tcgs: list[SupportedTCG]
    preferred_language: str
    timezone: str
    email_verified: bool
    created_at: datetime


class AuthTokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in_seconds: int
    user: UserPublicProfile


class CardUsageHighlight(BaseModel):
    card_id: str
    card_name: str
    tcg_id: str
    times_in_deck: int
    times_played: int


class TCGRankingSummary(BaseModel):
    tcg_id: str
    elo_rating: int
    wins: int
    losses: int
    draws: int
    win_rate: float
    current_streak: int
    best_streak: int
    national_rank: int
    world_rank: int


class PlayerDashboardResponse(BaseModel):
    profile: UserPublicProfile
    total_wins: int
    total_losses: int
    total_draws: int
    overall_win_rate: float
    most_used_card: CardUsageHighlight | None = None
    least_used_card: CardUsageHighlight | None = None
    rankings_by_tcg: list[TCGRankingSummary]
    configured_ai_providers: list[AICredentialSummary]