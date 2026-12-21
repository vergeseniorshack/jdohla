# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
from typing import Any
from pydantic import BaseModel, Field

class Card(BaseModel):
    card_id: str
    name: str
    card_type: str = "generic"
    atk: int = 0
    defense: int = 0
    position: str = "ATK"
    level: int = 0
    rank: int = 0
    link_rating: int = 0
    pendulum_scale: int | None = None
    card_subtype: str = "normal"
    metadata: dict[str, Any] = Field(default_factory=dict)

class Zone(BaseModel):
    """Representa una zona del tablero o área de juego."""

    name: str
    cards: list[Card] = Field(default_factory=list)


class PlayerState(BaseModel):
    """Estado actual de un jugador o rival."""

    player_id: str
    name: str
    resources: dict[str, int | float] = Field(default_factory=dict)
    zones: dict[str, Zone] = Field(default_factory=dict)


class GameState(BaseModel):
    """Fotografía completa de la partida en un momento dado."""

    game_id: str
    tcg_id: str = "generic"
    turn: int = 1
    phase: str = "main"
    active_player_id: str
    players: dict[str, PlayerState] = Field(default_factory=dict)