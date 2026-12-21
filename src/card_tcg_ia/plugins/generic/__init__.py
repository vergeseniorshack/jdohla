from card_tcg_ia.core.models import GameState, PlayerState, Zone
from card_tcg_ia.plugins.base import TCGPlugin


class GenericTCGPlugin(TCGPlugin):
    """Perfil inicial adaptable para probar partidas y narrativa estilo anime."""

    tcg_id = "generic"
    display_name = "Duelo TCG Genérico"

    _PHASES = ["draw", "main", "battle", "end"]
    _LABELS = {
        "lp": "Puntos de Vida",
        "deck": "Mazo",
        "hand": "Mano",
        "field": "Campo",
    }

    def create_initial_state(
        self,
        game_id: str,
        p1_name: str = "Jugador 1",
        p2_name: str = "Rival IA",
    ) -> GameState:
        p1 = PlayerState(
            player_id="p1",
            name=p1_name,
            resources={"lp": 4000},
            zones={
                "deck": Zone(name="deck", cards=[]),
                "hand": Zone(name="hand", cards=[]),
                "field": Zone(name="field", cards=[]),
            },
        )
        p2 = PlayerState(
            player_id="p2",
            name=p2_name,
            resources={"lp": 4000},
            zones={
                "deck": Zone(name="deck", cards=[]),
                "hand": Zone(name="hand", cards=[]),
                "field": Zone(name="field", cards=[]),
            },
        )
        return GameState(
            game_id=game_id,
            tcg_id=self.tcg_id,
            turn=1,
            phase="draw",
            active_player_id="p1",
            players={"p1": p1, "p2": p2},
        )

    def next_phase(self, current_phase: str) -> str:
        if current_phase not in self._PHASES:
            return self._PHASES[0]
        idx = self._PHASES.index(current_phase)
        return self._PHASES[(idx + 1) % len(self._PHASES)]

    def format_label(self, key: str) -> str:
        return self._LABELS.get(key, key)