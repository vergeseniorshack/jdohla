# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
from abc import ABC, abstractmethod
from card_tcg_ia.core.models import GameState


class TCGPlugin(ABC):
    """Contrato que todo perfil o adaptador de TCG debe implementar."""

    tcg_id: str = "base"
    display_name: str = "Juego de Cartas Base"

    @abstractmethod
    def create_initial_state(
        self,
        game_id: str,
        p1_name: str = "Jugador 1",
        p2_name: str = "Rival IA",
    ) -> GameState:
        """Construye el estado inicial de una partida para este TCG."""

    @abstractmethod
    def next_phase(self, current_phase: str) -> str:
        """Devuelve la siguiente fase del turno según las reglas del juego."""

    @abstractmethod
    def format_label(self, key: str) -> str:
        """Traduce términos genéricos (lp, hand, field, etc.) al vocabulario del TCG."""