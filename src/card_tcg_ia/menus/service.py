# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

import secrets
import time
from datetime import datetime, timezone

from card_tcg_ia.auth.social_service import SocialAuthService
from card_tcg_ia.menus.models import (
    EmoteDefinition,
    InboxGiftItem,
    LobbyBottomTab,
    LobbyMenuResponse,
    LobbyMissionSummary,
    LobbyUtilityItem,
    MatchEmoteEvent,
    MatchMenuResponse,
    MatchMode,
    MatchReportRecord,
    MatchTacticalControl,
    NewsEventItem,
    ReportReason,
)
from card_tcg_ia.settings.models import TcgId
from card_tcg_ia.settings.store import SettingsStore


class MenuServiceError(ValueError):
    """Error base del servicio de menús."""


class InvalidEmoteError(MenuServiceError):
    """El emote no pertenece al catálogo del TCG."""


class EmoteCooldownError(MenuServiceError):
    """El usuario intentó enviar emotes demasiado rápido."""


class GiftNotFoundError(MenuServiceError):
    """El regalo no existe en el buzón del usuario."""


class GiftAlreadyClaimedError(MenuServiceError):
    """El regalo ya fue reclamado."""


_COMMON_EMOTES: list[EmoteDefinition] = [
    EmoteDefinition(emote_id="nice", label="¡Buena jugada!", category="common"),
    EmoteDefinition(emote_id="thinking", label="Pensando...", category="common"),
    EmoteDefinition(emote_id="oops", label="¡Oops!", category="common"),
    EmoteDefinition(emote_id="gg", label="Buen duelo", category="common"),
]

_THEMED_EMOTES: dict[TcgId, list[EmoteDefinition]] = {
    "duel_monsters": [
        EmoteDefinition(emote_id="ygo_duel", label="¡Es hora del duelo!", category="themed"),
        EmoteDefinition(emote_id="ygo_trap", label="¡Activaste mi carta trampa!", category="themed"),
        EmoteDefinition(emote_id="ygo_turn", label="¡Mi turno, robo!", category="themed"),
    ],
    "pokemon": [
        EmoteDefinition(emote_id="pkmn_pika", label="⚡ Pikachu sorprendido", category="themed"),
        EmoteDefinition(emote_id="pkmn_evolve", label="¡Buena evolución!", category="themed"),
        EmoteDefinition(emote_id="pkmn_ball", label="¡Yo te elijo!", category="themed"),
    ],
    "magic": [
        EmoteDefinition(emote_id="mtg_your_go", label="Tu turno (Your Go)", category="themed"),
        EmoteDefinition(emote_id="mtg_response", label="En respuesta...", category="themed"),
        EmoteDefinition(emote_id="mtg_spark", label="¡Chispa de Planeswalker!", category="themed"),
    ],
}

_INSPECTABLE_ZONES: dict[TcgId, list[str]] = {
    "duel_monsters": ["graveyard", "banished", "extra_deck"],
    "pokemon": ["discard_pile", "lost_zone", "bench", "prize_cards"],
    "magic": ["graveyard", "exile", "command_zone", "stack"],
}

_DEFAULT_NEWS: dict[TcgId, list[NewsEventItem]] = {
    "duel_monsters": [
        NewsEventItem(
            item_id="ygo-banlist-2026",
            tcg_id="duel_monsters",
            category="banlist",
            title="Actualización de Banlist",
            summary="Nuevos límites en cartas de invocación rápida para la temporada actual.",
        ),
        NewsEventItem(
            item_id="ygo-kc-cup",
            tcg_id="duel_monsters",
            category="event",
            title="Copa de Duelistas en curso",
            summary="Compite en PvP Arena para desbloquear sobres y fundas exclusivas.",
        ),
    ],
    "pokemon": [
        NewsEventItem(
            item_id="pkmn-rotation-2026",
            tcg_id="pokemon",
            category="update",
            title="Rotación de Formato Estándar",
            summary="Revisa las marcas de regulación legales antes de entrar a la Liga.",
        ),
        NewsEventItem(
            item_id="pkmn-gym-cup",
            tcg_id="pokemon",
            category="event",
            title="Copa de Gimnasio",
            summary="Gana medallas especiales jugando mazos monotipo esta semana.",
        ),
    ],
    "magic": [
        NewsEventItem(
            item_id="mtg-br-2026",
            tcg_id="magic",
            category="banlist",
            title="Anuncio de Banned & Restricted",
            summary="Ajustes de balance en Estándar y Commander competitivo.",
        ),
        NewsEventItem(
            item_id="mtg-midweek",
            tcg_id="magic",
            category="event",
            title="Midweek Magic: Draft Rápido",
            summary="Participa en mesas de Draft y gana comodines y estilos de carta.",
        ),
    ],
}


class MenusService:
    """Gestiona menús de Lobby (Home) e In-Match integrados con Settings y Auth Social."""

    def __init__(
        self,
        settings_store: SettingsStore,
        social_auth_service: SocialAuthService | None = None,
        emote_cooldown_seconds: float = 3.0,
    ) -> None:
        self._settings_store = settings_store
        self._social_auth_service = social_auth_service
        self._emote_cooldown_seconds = emote_cooldown_seconds

        self._inbox_by_user: dict[str, list[InboxGiftItem]] = {}
        self._muted_opponents: dict[tuple[str, str], bool] = {}
        self._last_emote_ts: dict[tuple[str, str], float] = {}
        self._emote_history: dict[str, list[MatchEmoteEvent]] = {}
        self._reports: list[MatchReportRecord] = []

    def _ensure_welcome_gifts(self, user_id: str) -> list[InboxGiftItem]:
        if user_id not in self._inbox_by_user:
            self._inbox_by_user[user_id] = [
                InboxGiftItem(
                    gift_id=f"welcome-{tcg_id}",
                    tcg_id=tcg_id,  # type: ignore[arg-type]
                    title=f"Regalo de bienvenida ({tcg_id})",
                    reward_type="starter_gems",
                    amount=50,
                )
                for tcg_id in ("duel_monsters", "pokemon", "magic")
            ]
        return self._inbox_by_user[user_id]

    def get_news_and_events(self, tcg_id: TcgId) -> list[NewsEventItem]:
        return [item.model_copy(deep=True) for item in _DEFAULT_NEWS[tcg_id] if item.active]

    def get_inbox(self, user_id: str, tcg_id: TcgId | None = None) -> list[InboxGiftItem]:
        items = self._ensure_welcome_gifts(user_id)
        if tcg_id is not None:
            items = [g for g in items if g.tcg_id == tcg_id]
        return [g.model_copy(deep=True) for g in items]

    def claim_gift(self, user_id: str, gift_id: str) -> InboxGiftItem:
        items = self._ensure_welcome_gifts(user_id)
        for gift in items:
            if gift.gift_id == gift_id:
                if gift.claimed:
                    raise GiftAlreadyClaimedError(f"El regalo '{gift_id}' ya fue reclamado.")
                gift.claimed = True
                return gift.model_copy(deep=True)
        raise GiftNotFoundError(f"No se encontró el regalo '{gift_id}'.")

    def get_lobby_menu(self, tcg_id: TcgId, user_id: str) -> LobbyMenuResponse:
        user_settings = self._settings_store.get_or_create(user_id=user_id)
        social_account = (
            self._social_auth_service.get_account(user_id)
            if self._social_auth_service is not None
            else None
        )
        player_level = (
            social_account.tcg_levels.get(tcg_id, 0) if social_account is not None else 1
        )

        active_events = self.get_news_and_events(tcg_id)
        unclaimed_gifts = sum(
            1 for g in self._ensure_welcome_gifts(user_id) if g.tcg_id == tcg_id and not g.claimed
        )

        if tcg_id == "duel_monsters":
            world_title = "Ciudad Batallas — Duel Monsters"
            progress_title = "Misiones de Fase (Stage)"
            mentor_label = "Duel School (Training Mentor)"
            bottom_tabs = [
                LobbyBottomTab(
                    tab_id="gate",
                    label="Gate",
                    subtitle="Portal de Duelistas y Duel School",
                    route_key="/duel-monsters/gate",
                ),
                LobbyBottomTab(
                    tab_id="pvp_arena",
                    label="PvP Arena",
                    subtitle="Ranked, Casual y Torneos Suizos",
                    route_key="/duel-monsters/arena",
                ),
                LobbyBottomTab(
                    tab_id="store",
                    label="Tienda",
                    subtitle="Cajas, Mazos Estructurados y Fundas",
                    route_key="/duel-monsters/store",
                    badge_count=1,
                ),
                LobbyBottomTab(
                    tab_id="inventory",
                    label="Mazos y Cartas",
                    subtitle="Estudio de Mazos, P2P y Deck Lab",
                    route_key="/duel-monsters/inventory",
                ),
            ]
        elif tcg_id == "pokemon":
            world_title = "Región Competitiva — Pokémon TCG"
            progress_title = "Pase de Batalla y Medallas"
            mentor_label = "Academia Pokémon (Training Mentor)"
            bottom_tabs = [
                LobbyBottomTab(
                    tab_id="gate",
                    label="Gimnasios",
                    subtitle="Liga PvE y Academia Pokémon",
                    route_key="/pokemon/gyms",
                ),
                LobbyBottomTab(
                    tab_id="pvp_arena",
                    label="PvP Arena",
                    subtitle="Liga Arceus, Casual y Torneos",
                    route_key="/pokemon/arena",
                ),
                LobbyBottomTab(
                    tab_id="store",
                    label="Tienda",
                    subtitle="Sobres, Mazos de Liga y Monedas",
                    route_key="/pokemon/store",
                    badge_count=1,
                ),
                LobbyBottomTab(
                    tab_id="inventory",
                    label="Colección",
                    subtitle="Mazos de 60, Intercambio P2P y Deck Lab",
                    route_key="/pokemon/inventory",
                ),
            ]
        else:
            world_title = "Multiverso — Magic: The Gathering"
            progress_title = "Maestría de Set y Misiones"
            mentor_label = "Desafío de Color (Training Mentor)"
            bottom_tabs = [
                LobbyBottomTab(
                    tab_id="gate",
                    label="Planos (PvE)",
                    subtitle="Campaña, Bot Sparky y Mentor",
                    route_key="/magic/planes",
                ),
                LobbyBottomTab(
                    tab_id="pvp_arena",
                    label="PvP Arena",
                    subtitle="Estándar, Commander, Draft y Suizos",
                    route_key="/magic/arena",
                ),
                LobbyBottomTab(
                    tab_id="store",
                    label="Tienda",
                    subtitle="Sobres, Bundles de Draft y Wildcards",
                    route_key="/magic/store",
                    badge_count=1,
                ),
                LobbyBottomTab(
                    tab_id="inventory",
                    label="Bóveda y Mazos",
                    subtitle="Constructor 60/100, P2P y Deck Lab",
                    route_key="/magic/inventory",
                ),
            ]

        return LobbyMenuResponse(
            tcg_id=tcg_id,
            user_id=user_id,
            auth_provider=user_settings.auth_provider,
            world_title=world_title,
            mission_hud=LobbyMissionSummary(
                progress_title=progress_title,
                current_stage=max(1, player_level),
                pending_missions_count=3,
                active_character_name=user_settings.profile.display_name,
                active_character_level=player_level,
            ),
            utilities=[
                LobbyUtilityItem(
                    utility_id="gift_box",
                    label="Buzón de Regalos",
                    badge_count=unclaimed_gifts,
                ),
                LobbyUtilityItem(
                    utility_id="news",
                    label="Noticias y Eventos",
                    badge_count=len(active_events),
                ),
                LobbyUtilityItem(utility_id="social", label="Social y Perfil", badge_count=0),
                LobbyUtilityItem(utility_id="settings", label="Ajustes", badge_count=0),
            ],
            bottom_tabs=bottom_tabs,
            active_events=active_events,
            training_mentor_label=mentor_label,
        )

    def get_match_menu(
        self,
        tcg_id: TcgId,
        user_id: str,
        *,
        mode: MatchMode = "pvp",
        game_id: str | None = None,
    ) -> MatchMenuResponse:
        user_settings = self._settings_store.get_or_create(user_id=user_id)
        muted = self._muted_opponents.get((game_id, user_id), False) if game_id else False

        if tcg_id == "duel_monsters":
            ygo = user_settings.tcg.duel_monsters
            controls = [
                MatchTacticalControl(
                    control_id="chain_response_mode",
                    label="Cadena (AUTO / ON / OFF)",
                    control_type="cycle",
                    current_value=ygo.chain_response_mode,
                ),
                MatchTacticalControl(
                    control_id="manual_segoc_order",
                    label="Orden manual SEGOC",
                    control_type="toggle",
                    current_value=ygo.manual_segoc_order,
                ),
            ]
        elif tcg_id == "pokemon":
            pkmn = user_settings.tcg.pokemon
            controls = [
                MatchTacticalControl(
                    control_id="quick_prize_cards_view",
                    label="Vista rápida de Premios",
                    control_type="panel",
                    current_value=pkmn.quick_prize_cards_view,
                ),
                MatchTacticalControl(
                    control_id="show_weakness_resistance_badges",
                    label="Debilidad / Resistencia",
                    control_type="toggle",
                    current_value=pkmn.show_weakness_resistance_badges,
                ),
            ]
        else:
            mtg = user_settings.tcg.magic
            controls = [
                MatchTacticalControl(
                    control_id="full_control_mode",
                    label="Full Control",
                    control_type="toggle",
                    current_value=mtg.full_control_mode,
                ),
                MatchTacticalControl(
                    control_id="auto_tap_lands",
                    label="Auto-Tap de tierras",
                    control_type="toggle",
                    current_value=mtg.auto_tap_lands,
                ),
                MatchTacticalControl(
                    control_id="phase_stops",
                    label="Paradas por fase",
                    control_type="panel",
                    current_value=list(mtg.phase_stops),
                ),
            ]

        return MatchMenuResponse(
            tcg_id=tcg_id,
            mode=mode,
            confirm_concede=user_settings.game.confirm_concede,
            opponent_muted=muted,
            training_mentor_enabled=(mode == "training"),
            tactical_controls=controls,
            inspectable_zones=list(_INSPECTABLE_ZONES[tcg_id]),
            emotes=[*_COMMON_EMOTES, *_THEMED_EMOTES[tcg_id]],
        )

    def send_emote(
        self,
        *,
        game_id: str,
        tcg_id: TcgId,
        sender_user_id: str,
        emote_id: str,
    ) -> MatchEmoteEvent:
        catalog = {e.emote_id: e for e in [*_COMMON_EMOTES, *_THEMED_EMOTES[tcg_id]]}
        emote = catalog.get(emote_id)
        if emote is None:
            raise InvalidEmoteError(f"Emote '{emote_id}' no válido para {tcg_id}.")

        now_mono = time.monotonic()
        key = (game_id, sender_user_id)
        last = self._last_emote_ts.get(key)
        if last is not None and (now_mono - last) < self._emote_cooldown_seconds:
            raise EmoteCooldownError("Espera unos segundos antes de enviar otro emote.")
        self._last_emote_ts[key] = now_mono

        event = MatchEmoteEvent(
            game_id=game_id,
            tcg_id=tcg_id,
            sender_user_id=sender_user_id,
            emote_id=emote.emote_id,
            label=emote.label,
            sent_at=datetime.now(timezone.utc),
        )
        self._emote_history.setdefault(game_id, []).append(event)
        return event

    def set_opponent_muted(self, *, game_id: str, user_id: str, muted: bool) -> bool:
        self._muted_opponents[(game_id, user_id)] = muted
        return muted

    def report_player(
        self,
        *,
        game_id: str,
        tcg_id: TcgId,
        reporter_user_id: str,
        reported_user_id: str,
        reason: ReportReason,
        details: str = "",
    ) -> MatchReportRecord:
        record = MatchReportRecord(
            report_id=f"rep_{secrets.token_hex(6)}",
            game_id=game_id,
            tcg_id=tcg_id,
            reporter_user_id=reporter_user_id,
            reported_user_id=reported_user_id,
            reason=reason,
            details=details.strip()[:300],
        )
        self._reports.append(record)
        return record

    def delete_user_data(self, user_id: str) -> None:
        """Limpia buzón y estados in-match del usuario al borrar su cuenta."""
        self._inbox_by_user.pop(user_id, None)
        for key in [k for k in self._muted_opponents if k[1] == user_id]:
            self._muted_opponents.pop(key, None)
        for key in [k for k in self._last_emote_ts if k[1] == user_id]:
            self._last_emote_ts.pop(key, None)

    def __init__(
        self,
        settings_store: SettingsStore,
        social_auth_service: SocialAuthService | None = None,
        emote_cooldown_seconds: float = 3.0,
        dsn: str | None = None,
    ) -> None:
        self._settings_store = settings_store
        self._social_auth_service = social_auth_service
        self._emote_cooldown_seconds = emote_cooldown_seconds
        self._dsn = (dsn or "").strip() or None
        self._pg_enabled = False

        self._inbox_by_user: dict[str, list[InboxGiftItem]] = {}
        self._muted_opponents: dict[tuple[str, str], bool] = {}
        self._last_emote_ts: dict[tuple[str, str], float] = {}
        self._emote_history: dict[str, list[MatchEmoteEvent]] = {}
        self._reports: list[MatchReportRecord] = []

        if self._dsn:
            self._init_pg_schema()

    def _init_pg_schema(self) -> None:
        try:
            import psycopg

            with psycopg.connect(self._dsn, connect_timeout=2) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        CREATE TABLE IF NOT EXISTS menu_inbox_gifts (
                            user_id TEXT NOT NULL,
                            gift_id TEXT NOT NULL,
                            tcg_id TEXT NOT NULL,
                            claimed BOOLEAN NOT NULL DEFAULT FALSE,
                            payload JSONB NOT NULL,
                            PRIMARY KEY (user_id, gift_id)
                        )
                        """
                    )
                    cur.execute(
                        """
                        CREATE TABLE IF NOT EXISTS menu_match_reports (
                            report_id TEXT PRIMARY KEY,
                            game_id TEXT NOT NULL,
                            tcg_id TEXT NOT NULL,
                            reporter_user_id TEXT NOT NULL,
                            reported_user_id TEXT NOT NULL,
                            reason TEXT NOT NULL,
                            details TEXT NOT NULL,
                            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                        )
                        """
                    )
                conn.commit()
            self._pg_enabled = True
        except Exception:
            self._pg_enabled = False