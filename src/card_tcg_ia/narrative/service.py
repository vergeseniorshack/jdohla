# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

import json
from dataclasses import dataclass
from threading import RLock
from typing import Any, Callable

from card_tcg_ia.narrative.avatar_catalog import (
    AVATAR_COSMETICS_BY_TCG,
    apply_avatar_customization,
    build_default_avatar,
    sync_avatar_unlocks_for_level,
)
from card_tcg_ia.narrative.characters_catalog import (
    get_character_by_id,
    get_characters_for_tcg,
    list_unlocked_characters_for_level,
    select_contextual_dialogue,
)
from card_tcg_ia.narrative.models import (
    MAX_PLAYER_LEVEL,
    AvatarExpression,
    DialogueTriggerType,
    PlayerAvatarConfig,
    SupportedNarrativeTcg,
    TcgLevelProgressView,
    build_progress_view,
    resolve_rank_for_level,
    tomes_required_for_next_level,
    xp_required_for_next_level,
)
from card_tcg_ia.narrative.story_catalog import (
    get_mission_by_id,
    get_missions_for_tcg,
    get_story_chapters_for_tcg,
    list_gate_missions_for_level,
)

SUPPORTED_NARRATIVE_TCGS: set[str] = {"duel_monsters", "magic", "pokemon"}


@dataclass
class _ProgressRecord:
    user_id: str
    tcg_id: SupportedNarrativeTcg
    current_level: int = 0
    current_rank_id: str = ""
    xp_in_current_level: int = 0
    total_xp_earned: int = 0
    tomes_balance: int = 0
    active_companion_character_id: str | None = None


@dataclass
class _CharacterStateRecord:
    character_id: str
    unlocked_at_level: int
    affinity_points: int = 0
    interactions_count: int = 0


@dataclass
class _MissionStateRecord:
    mission_id: str
    current_count: int = 0
    target_count: int = 1
    completed: bool = False
    claimed: bool = False


class NarrativeService:
    """Orquesta progresión Nivel 0->30, barra de XP, Tomos, Avatar 5 capas, Personajes e Historia."""

    def __init__(
        self,
        *,
        connection_factory: Callable[[], Any] | None = None,
    ) -> None:
        self._lock = RLock()
        self._connection_factory = connection_factory
        self._progress: dict[tuple[str, str], _ProgressRecord] = {}
        self._avatars: dict[tuple[str, str], PlayerAvatarConfig] = {}
        self._characters: dict[tuple[str, str], dict[str, _CharacterStateRecord]] = {}
        self._missions: dict[tuple[str, str], dict[str, _MissionStateRecord]] = {}

    @staticmethod
    def _validate_tcg(tcg_id: str) -> SupportedNarrativeTcg:
        clean = tcg_id.strip().lower()
        if clean not in SUPPORTED_NARRATIVE_TCGS:
            raise ValueError(f"TCG '{tcg_id}' no soportado en narrativa.")
        return clean  # type: ignore[return-value]

    def _load_from_db_if_configured(self, user_id: str, tcg_id: SupportedNarrativeTcg) -> bool:
        if self._connection_factory is None:
            return False
        key = (user_id, tcg_id)
        loaded_any = False
        try:
            with self._connection_factory() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT current_level, current_rank_id, xp_in_current_level,
                               total_xp_earned, tomes_balance, active_companion_character_id
                        FROM narrative_tcg_progress
                        WHERE user_id = %s AND tcg_id = %s
                        """,
                        (user_id, tcg_id),
                    )
                    row = cur.fetchone()
                    if row:
                        self._progress[key] = _ProgressRecord(
                            user_id=user_id,
                            tcg_id=tcg_id,
                            current_level=int(row[0]),
                            current_rank_id=str(row[1]),
                            xp_in_current_level=int(row[2]),
                            total_xp_earned=int(row[3]),
                            tomes_balance=int(row[4]),
                            active_companion_character_id=row[5],
                        )
                        loaded_any = True

                    cur.execute(
                        """
                        SELECT base_silhouette, expression, outfit_id, frame_id,
                               companion_or_relic_id, title_badge_id, unlocked_cosmetics
                        FROM narrative_player_avatars
                        WHERE user_id = %s AND tcg_id = %s
                        """,
                        (user_id, tcg_id),
                    )
                    av_row = cur.fetchone()
                    if av_row:
                        raw_unlocked = av_row[6]
                        if isinstance(raw_unlocked, str):
                            unlocked_list = json.loads(raw_unlocked)
                        else:
                            unlocked_list = list(raw_unlocked or [])
                        self._avatars[key] = PlayerAvatarConfig(
                            user_id=user_id,
                            tcg_id=tcg_id,
                            base_silhouette=str(av_row[0]),
                            expression=str(av_row[1]),  # type: ignore[arg-type]
                            outfit_id=str(av_row[2]),
                            frame_id=str(av_row[3]),
                            companion_or_relic_id=str(av_row[4]),
                            title_badge_id=str(av_row[5]),
                            unlocked_cosmetics=unlocked_list,
                        )
                        loaded_any = True

                    cur.execute(
                        """
                        SELECT character_id, unlocked_at_level, affinity_points, interactions_count
                        FROM narrative_character_unlocks
                        WHERE user_id = %s AND tcg_id = %s
                        """,
                        (user_id, tcg_id),
                    )
                    char_rows = cur.fetchall() or []
                    if char_rows:
                        char_map = self._characters.setdefault(key, {})
                        for cid, ulv, aff, inter in char_rows:
                            char_map[str(cid)] = _CharacterStateRecord(
                                character_id=str(cid),
                                unlocked_at_level=int(ulv),
                                affinity_points=int(aff),
                                interactions_count=int(inter),
                            )
                        loaded_any = True

                    cur.execute(
                        """
                        SELECT mission_id, current_count, target_count, completed, claimed
                        FROM narrative_mission_progress
                        WHERE user_id = %s AND tcg_id = %s
                        """,
                        (user_id, tcg_id),
                    )
                    mission_rows = cur.fetchall() or []
                    if mission_rows:
                        m_map = self._missions.setdefault(key, {})
                        for mid, cur_c, tgt_c, comp, clm in mission_rows:
                            m_map[str(mid)] = _MissionStateRecord(
                                mission_id=str(mid),
                                current_count=int(cur_c),
                                target_count=int(tgt_c),
                                completed=bool(comp),
                                claimed=bool(clm),
                            )
                        loaded_any = True
        except Exception:
            return False
        return loaded_any

    def _ensure_initialized(self, user_id: str, tcg_id: SupportedNarrativeTcg) -> None:
        key = (user_id, tcg_id)
        if key not in self._progress:
            self._load_from_db_if_configured(user_id, tcg_id)

        if key not in self._progress:
            initial_chars = list_unlocked_characters_for_level(tcg_id, 0)
            guide_id = initial_chars[0].character_id if initial_chars else None
            rank0 = resolve_rank_for_level(tcg_id, 0)
            self._progress[key] = _ProgressRecord(
                user_id=user_id,
                tcg_id=tcg_id,
                current_level=0,
                current_rank_id=rank0.rank_id,
                xp_in_current_level=0,
                total_xp_earned=0,
                tomes_balance=0,
                active_companion_character_id=guide_id,
            )

        if key not in self._avatars:
            self._avatars[key] = build_default_avatar(user_id, tcg_id)

        if key not in self._characters:
            char_map: dict[str, _CharacterStateRecord] = {}
            for ch in list_unlocked_characters_for_level(tcg_id, 0):
                char_map[ch.character_id] = _CharacterStateRecord(
                    character_id=ch.character_id,
                    unlocked_at_level=0,
                )
            self._characters[key] = char_map

        if key not in self._missions:
            mission_map: dict[str, _MissionStateRecord] = {}
            for m in get_missions_for_tcg(tcg_id):
                mission_map[m.mission_id] = _MissionStateRecord(
                    mission_id=m.mission_id,
                    current_count=0,
                    target_count=m.target_count,
                )
            self._missions[key] = mission_map

    def _pending_gate_mission_ids(
        self, user_id: str, tcg_id: SupportedNarrativeTcg, level: int
    ) -> list[str]:
        gate_defs = list_gate_missions_for_level(tcg_id, level)
        if not gate_defs:
            return []
        states = self._missions[(user_id, tcg_id)]
        pending: list[str] = []
        for g in gate_defs:
            st = states.get(g.mission_id)
            if st is None or not st.completed:
                pending.append(g.mission_id)
        return pending

    def _sync_unlocks_for_level(
        self,
        user_id: str,
        tcg_id: SupportedNarrativeTcg,
        new_level: int,
        *,
        extra_cosmetic_ids: list[str] | None = None,
    ) -> list[str]:
        key = (user_id, tcg_id)
        self._avatars[key] = sync_avatar_unlocks_for_level(
            self._avatars[key],
            new_level,
            auto_equip_rank_frame=True,
            extra_cosmetic_ids=extra_cosmetic_ids,
        )
        newly_unlocked_chars: list[str] = []
        char_map = self._characters[key]
        for ch in list_unlocked_characters_for_level(tcg_id, new_level):
            if ch.character_id not in char_map:
                char_map[ch.character_id] = _CharacterStateRecord(
                    character_id=ch.character_id,
                    unlocked_at_level=new_level,
                )
                newly_unlocked_chars.append(ch.character_id)
        return newly_unlocked_chars

    def _persist_progress_if_configured(self, user_id: str, tcg_id: SupportedNarrativeTcg) -> None:
        if self._connection_factory is None:
            return
        rec = self._progress[(user_id, tcg_id)]
        av = self._avatars[(user_id, tcg_id)]
        try:
            with self._connection_factory() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO narrative_tcg_progress (
                            user_id, tcg_id, current_level, current_rank_id,
                            xp_in_current_level, total_xp_earned, tomes_balance,
                            active_companion_character_id, updated_at
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, NOW())
                        ON CONFLICT (user_id, tcg_id) DO UPDATE SET
                            current_level = EXCLUDED.current_level,
                            current_rank_id = EXCLUDED.current_rank_id,
                            xp_in_current_level = EXCLUDED.xp_in_current_level,
                            total_xp_earned = EXCLUDED.total_xp_earned,
                            tomes_balance = EXCLUDED.tomes_balance,
                            active_companion_character_id = EXCLUDED.active_companion_character_id,
                            updated_at = NOW()
                        """,
                        (
                            rec.user_id,
                            rec.tcg_id,
                            rec.current_level,
                            rec.current_rank_id,
                            rec.xp_in_current_level,
                            rec.total_xp_earned,
                            rec.tomes_balance,
                            rec.active_companion_character_id,
                        ),
                    )
                    cur.execute(
                        """
                        INSERT INTO narrative_player_avatars (
                            user_id, tcg_id, base_silhouette, expression, outfit_id,
                            frame_id, companion_or_relic_id, title_badge_id,
                            unlocked_cosmetics, updated_at
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, NOW())
                        ON CONFLICT (user_id, tcg_id) DO UPDATE SET
                            base_silhouette = EXCLUDED.base_silhouette,
                            expression = EXCLUDED.expression,
                            outfit_id = EXCLUDED.outfit_id,
                            frame_id = EXCLUDED.frame_id,
                            companion_or_relic_id = EXCLUDED.companion_or_relic_id,
                            title_badge_id = EXCLUDED.title_badge_id,
                            unlocked_cosmetics = EXCLUDED.unlocked_cosmetics,
                            updated_at = NOW()
                        """,
                        (
                            av.user_id,
                            av.tcg_id,
                            av.base_silhouette,
                            av.expression,
                            av.outfit_id,
                            av.frame_id,
                            av.companion_or_relic_id,
                            av.title_badge_id,
                            json.dumps(av.unlocked_cosmetics),
                        ),
                    )
                conn.commit()
        except Exception:
            pass

    def _persist_characters_and_missions_if_configured(
        self, user_id: str, tcg_id: SupportedNarrativeTcg
    ) -> None:
        if self._connection_factory is None:
            return
        key = (user_id, tcg_id)
        char_map = self._characters.get(key, {})
        mission_map = self._missions.get(key, {})
        try:
            with self._connection_factory() as conn:
                with conn.cursor() as cur:
                    for st in char_map.values():
                        cur.execute(
                            """
                            INSERT INTO narrative_character_unlocks (
                                user_id, tcg_id, character_id, unlocked_at_level,
                                affinity_points, interactions_count, unlocked_at
                            ) VALUES (%s, %s, %s, %s, %s, %s, NOW())
                            ON CONFLICT (user_id, tcg_id, character_id) DO UPDATE SET
                                unlocked_at_level = LEAST(
                                    narrative_character_unlocks.unlocked_at_level,
                                    EXCLUDED.unlocked_at_level
                                ),
                                affinity_points = EXCLUDED.affinity_points,
                                interactions_count = EXCLUDED.interactions_count
                            """,
                            (
                                user_id,
                                tcg_id,
                                st.character_id,
                                st.unlocked_at_level,
                                st.affinity_points,
                                st.interactions_count,
                            ),
                        )
                    for m in mission_map.values():
                        cur.execute(
                            """
                            INSERT INTO narrative_mission_progress (
                                user_id, tcg_id, mission_id, current_count,
                                target_count, completed, claimed, updated_at
                            ) VALUES (%s, %s, %s, %s, %s, %s, %s, NOW())
                            ON CONFLICT (user_id, tcg_id, mission_id) DO UPDATE SET
                                current_count = EXCLUDED.current_count,
                                target_count = EXCLUDED.target_count,
                                completed = EXCLUDED.completed,
                                claimed = EXCLUDED.claimed,
                                updated_at = NOW()
                            """,
                            (
                                user_id,
                                tcg_id,
                                m.mission_id,
                                m.current_count,
                                m.target_count,
                                m.completed,
                                m.claimed,
                            ),
                        )
                conn.commit()
        except Exception:
            pass

    def get_progress(self, user_id: str, tcg_id: str) -> TcgLevelProgressView:
        clean_tcg = self._validate_tcg(tcg_id)
        with self._lock:
            self._ensure_initialized(user_id, clean_tcg)
            rec = self._progress[(user_id, clean_tcg)]
            pending = self._pending_gate_mission_ids(user_id, clean_tcg, rec.current_level)
            return build_progress_view(
                user_id=user_id,
                tcg_id=clean_tcg,
                current_level=rec.current_level,
                xp_in_current_level=rec.xp_in_current_level,
                total_xp_earned=rec.total_xp_earned,
                tomes_balance=rec.tomes_balance,
                pending_gate_missions=pending,
                active_companion_character_id=rec.active_companion_character_id,
            )

    def grant_xp_and_tomes(
        self,
        user_id: str,
        tcg_id: str,
        *,
        xp_amount: int = 0,
        tomes_amount: int = 0,
        auto_level_non_gate: bool = True,
    ) -> dict[str, Any]:
        """Otorga XP/Tomos. Avanza niveles normales automáticamente y frena en techos de rango (Gate)."""
        if xp_amount < 0 or tomes_amount < 0:
            raise ValueError("xp_amount y tomes_amount no pueden ser negativos.")
        clean_tcg = self._validate_tcg(tcg_id)
        with self._lock:
            self._ensure_initialized(user_id, clean_tcg)
            rec = self._progress[(user_id, clean_tcg)]
            rec.total_xp_earned += xp_amount
            rec.tomes_balance += tomes_amount

            if rec.current_level < MAX_PLAYER_LEVEL:
                rec.xp_in_current_level += xp_amount

            levels_gained = 0
            newly_unlocked_characters: list[str] = []

            while auto_level_non_gate and rec.current_level < MAX_PLAYER_LEVEL:
                xp_req = xp_required_for_next_level(rec.current_level)
                tomes_req = tomes_required_for_next_level(rec.current_level)
                pending_gates = self._pending_gate_mission_ids(user_id, clean_tcg, rec.current_level)
                is_gate = tomes_req > 0 or len(pending_gates) > 0

                if rec.xp_in_current_level < xp_req:
                    break
                if is_gate:
                    rec.xp_in_current_level = xp_req
                    break

                rec.xp_in_current_level -= xp_req
                rec.current_level += 1
                rec.current_rank_id = resolve_rank_for_level(clean_tcg, rec.current_level).rank_id
                levels_gained += 1
                newly_unlocked_characters.extend(
                    self._sync_unlocks_for_level(user_id, clean_tcg, rec.current_level)
                )

            if rec.current_level >= MAX_PLAYER_LEVEL:
                rec.xp_in_current_level = 0

            self._persist_progress_if_configured(user_id, clean_tcg)
            self._persist_characters_and_missions_if_configured(user_id, clean_tcg)
            progress = self.get_progress(user_id, clean_tcg)
            return {
                "levels_gained": levels_gained,
                "newly_unlocked_characters": newly_unlocked_characters,
                "progress": progress.model_dump(),
            }

    def perform_level_or_rank_up(self, user_id: str, tcg_id: str) -> dict[str, Any]:
        """Ejecuta el ascenso explícito (consumiendo Tomos si es un nivel de ruptura de rango)."""
        clean_tcg = self._validate_tcg(tcg_id)
        with self._lock:
            self._ensure_initialized(user_id, clean_tcg)
            rec = self._progress[(user_id, clean_tcg)]
            if rec.current_level >= MAX_PLAYER_LEVEL:
                raise ValueError("El jugador ya alcanzó el Nivel 30 máximo en este TCG.")

            xp_req = xp_required_for_next_level(rec.current_level)
            if rec.xp_in_current_level < xp_req:
                raise PermissionError(
                    f"XP insuficiente para subir de nivel ({rec.xp_in_current_level}/{xp_req})."
                )

            pending_gates = self._pending_gate_mission_ids(user_id, clean_tcg, rec.current_level)
            if pending_gates:
                raise PermissionError(
                    f"Faltan misiones de ascenso obligatorias: {', '.join(pending_gates)}."
                )

            tomes_req = tomes_required_for_next_level(rec.current_level)
            if rec.tomes_balance < tomes_req:
                raise PermissionError(
                    f"Tomos insuficientes ({rec.tomes_balance}/{tomes_req}) para romper el techo de rango."
                )

            previous_rank_id = rec.current_rank_id
            rec.xp_in_current_level = max(0, rec.xp_in_current_level - xp_req)
            rec.tomes_balance -= tomes_req
            rec.current_level += 1
            new_rank = resolve_rank_for_level(clean_tcg, rec.current_level)
            rec.current_rank_id = new_rank.rank_id
            if rec.current_level >= MAX_PLAYER_LEVEL:
                rec.xp_in_current_level = 0

            unlocked_chars = self._sync_unlocks_for_level(user_id, clean_tcg, rec.current_level)
            rank_changed = new_rank.rank_id != previous_rank_id

            congrats_dialogue: dict[str, Any] | None = None
            if rank_changed and rec.active_companion_character_id:
                companion = get_character_by_id(clean_tcg, rec.active_companion_character_id)
                line = select_contextual_dialogue(
                    companion,
                    trigger_type="rank_up_congrats",
                    player_level=rec.current_level,
                )
                congrats_dialogue = {
                    "character_id": companion.character_id,
                    "display_name": companion.display_name,
                    "line": line.model_dump(),
                }

            self._persist_progress_if_configured(user_id, clean_tcg)
            self._persist_characters_and_missions_if_configured(user_id, clean_tcg)
            return {
                "new_level": rec.current_level,
                "rank_changed": rank_changed,
                "tomes_consumed": tomes_req,
                "newly_unlocked_characters": unlocked_chars,
                "companion_congrats": congrats_dialogue,
                "progress": self.get_progress(user_id, clean_tcg).model_dump(),
                "avatar": self._avatars[(user_id, clean_tcg)].model_dump(),
            }

    def get_avatar(self, user_id: str, tcg_id: str) -> dict[str, Any]:
        clean_tcg = self._validate_tcg(tcg_id)
        with self._lock:
            self._ensure_initialized(user_id, clean_tcg)
            avatar = self._avatars[(user_id, clean_tcg)]
            catalog = [item.model_dump() for item in AVATAR_COSMETICS_BY_TCG[clean_tcg]]
            return {
                "avatar": avatar.model_dump(),
                "catalog": catalog,
            }

    def update_avatar(
        self,
        user_id: str,
        tcg_id: str,
        *,
        base_silhouette: str | None = None,
        expression: AvatarExpression | None = None,
        outfit_id: str | None = None,
        frame_id: str | None = None,
        companion_or_relic_id: str | None = None,
        title_badge_id: str | None = None,
    ) -> PlayerAvatarConfig:
        clean_tcg = self._validate_tcg(tcg_id)
        with self._lock:
            self._ensure_initialized(user_id, clean_tcg)
            updated = apply_avatar_customization(
                self._avatars[(user_id, clean_tcg)],
                base_silhouette=base_silhouette,
                expression=expression,
                outfit_id=outfit_id,
                frame_id=frame_id,
                companion_or_relic_id=companion_or_relic_id,
                title_badge_id=title_badge_id,
            )
            self._avatars[(user_id, clean_tcg)] = updated
            self._persist_progress_if_configured(user_id, clean_tcg)
            return updated

    def list_characters_status(self, user_id: str, tcg_id: str) -> dict[str, Any]:
        clean_tcg = self._validate_tcg(tcg_id)
        with self._lock:
            self._ensure_initialized(user_id, clean_tcg)
            rec = self._progress[(user_id, clean_tcg)]
            unlocked_map = self._characters[(user_id, clean_tcg)]
            items: list[dict[str, Any]] = []
            for ch in get_characters_for_tcg(clean_tcg):
                st = unlocked_map.get(ch.character_id)
                items.append(
                    {
                        "character_id": ch.character_id,
                        "display_name": ch.display_name,
                        "title": ch.title,
                        "narrative_role": ch.narrative_role,
                        "unlock_level": ch.unlock_level,
                        "unlocked": st is not None,
                        "unlocked_at_level": st.unlocked_at_level if st else None,
                        "affinity_points": st.affinity_points if st else 0,
                        "interactions_count": st.interactions_count if st else 0,
                        "is_active_companion": rec.active_companion_character_id == ch.character_id,
                        "archetype_summary": ch.archetype_summary,
                        "signature_card_name": ch.signature_card_name,
                        "ai_persona_style": ch.ai_persona_style,
                    }
                )
            return {
                "tcg_id": clean_tcg,
                "player_level": rec.current_level,
                "active_companion_character_id": rec.active_companion_character_id,
                "characters": items,
            }

    def set_active_companion(self, user_id: str, tcg_id: str, character_id: str) -> dict[str, Any]:
        clean_tcg = self._validate_tcg(tcg_id)
        with self._lock:
            self._ensure_initialized(user_id, clean_tcg)
            char_def = get_character_by_id(clean_tcg, character_id)
            if character_id not in self._characters[(user_id, clean_tcg)]:
                raise PermissionError(
                    f"'{char_def.display_name}' se desbloquea en Nivel {char_def.unlock_level}."
                )
            rec = self._progress[(user_id, clean_tcg)]
            rec.active_companion_character_id = character_id
            line = select_contextual_dialogue(
                char_def,
                trigger_type="lobby_greeting",
                player_level=rec.current_level,
            )
            self._persist_progress_if_configured(user_id, clean_tcg)
            return {
                "active_companion_character_id": character_id,
                "display_name": char_def.display_name,
                "greeting": line.model_dump(),
            }

    def interact_with_character(
        self,
        user_id: str,
        tcg_id: str,
        character_id: str,
        *,
        trigger_type: DialogueTriggerType = "lobby_idle_poke",
        rival_character_id: str | None = None,
    ) -> dict[str, Any]:
        clean_tcg = self._validate_tcg(tcg_id)
        with self._lock:
            self._ensure_initialized(user_id, clean_tcg)
            char_def = get_character_by_id(clean_tcg, character_id)
            unlocked_map = self._characters[(user_id, clean_tcg)]
            st = unlocked_map.get(character_id)
            if st is None:
                raise PermissionError(
                    f"'{char_def.display_name}' aún está bloqueado (requiere Nivel {char_def.unlock_level})."
                )

            rec = self._progress[(user_id, clean_tcg)]
            line = select_contextual_dialogue(
                char_def,
                trigger_type=trigger_type,
                player_level=rec.current_level,
                interaction_index=st.interactions_count,
                rival_character_id=rival_character_id,
            )
            st.interactions_count += 1
            st.affinity_points += 5

            self._persist_characters_and_missions_if_configured(user_id, clean_tcg)
            return {
                "character_id": char_def.character_id,
                "display_name": char_def.display_name,
                "trigger_type": trigger_type,
                "affinity_points": st.affinity_points,
                "interactions_count": st.interactions_count,
                "dialogue": line.model_dump(),
            }

    def get_story_and_missions(self, user_id: str, tcg_id: str) -> dict[str, Any]:
        clean_tcg = self._validate_tcg(tcg_id)
        with self._lock:
            self._ensure_initialized(user_id, clean_tcg)
            rec = self._progress[(user_id, clean_tcg)]
            mission_states = self._missions[(user_id, clean_tcg)]

            chapters_payload: list[dict[str, Any]] = []
            for ch in get_story_chapters_for_tcg(clean_tcg):
                ch_missions = [
                    m for m in get_missions_for_tcg(clean_tcg) if m.chapter_number == ch.chapter_number
                ]
                missions_view: list[dict[str, Any]] = []
                all_completed = True
                for m in ch_missions:
                    st = mission_states[m.mission_id]
                    if not st.completed:
                        all_completed = False
                    missions_view.append(
                        {
                            **m.model_dump(),
                            "unlocked": rec.current_level >= m.required_level,
                            "current_count": st.current_count,
                            "completed": st.completed,
                            "claimed": st.claimed,
                        }
                    )
                chapters_payload.append(
                    {
                        **ch.model_dump(),
                        "unlocked": rec.current_level >= ch.min_level,
                        "completed": all_completed,
                        "missions": missions_view,
                    }
                )

            return {
                "tcg_id": clean_tcg,
                "player_level": rec.current_level,
                "chapters": chapters_payload,
            }

    def record_mission_event(
        self,
        user_id: str,
        tcg_id: str,
        *,
        event_key: str,
        increment: int = 1,
    ) -> dict[str, Any]:
        if increment <= 0:
            raise ValueError("increment debe ser mayor que 0.")
        clean_tcg = self._validate_tcg(tcg_id)
        with self._lock:
            self._ensure_initialized(user_id, clean_tcg)
            rec = self._progress[(user_id, clean_tcg)]
            states = self._missions[(user_id, clean_tcg)]
            updated_missions: list[dict[str, Any]] = []

            for m in get_missions_for_tcg(clean_tcg):
                if m.event_key != event_key or rec.current_level < m.required_level:
                    continue
                st = states[m.mission_id]
                if st.completed:
                    continue
                st.current_count = min(st.target_count, st.current_count + increment)
                if st.current_count >= st.target_count:
                    st.completed = True
                updated_missions.append(
                    {
                        "mission_id": m.mission_id,
                        "current_count": st.current_count,
                        "target_count": st.target_count,
                        "completed": st.completed,
                    }
                )

            self._persist_characters_and_missions_if_configured(user_id, clean_tcg)
            return {
                "event_key": event_key,
                "updated_missions": updated_missions,
                "progress": self.get_progress(user_id, clean_tcg).model_dump(),
            }

    def claim_mission_reward(self, user_id: str, tcg_id: str, mission_id: str) -> dict[str, Any]:
        clean_tcg = self._validate_tcg(tcg_id)
        with self._lock:
            self._ensure_initialized(user_id, clean_tcg)
            mission = get_mission_by_id(clean_tcg, mission_id)
            st = self._missions[(user_id, clean_tcg)][mission_id]
            if not st.completed:
                raise PermissionError(f"La misión '{mission_id}' aún no ha sido completada.")
            if st.claimed:
                raise ValueError(f"La recompensa de '{mission_id}' ya fue reclamada.")

            st.claimed = True
            extra_cosmetics = [mission.cosmetic_reward_id] if mission.cosmetic_reward_id else None
            if extra_cosmetics:
                rec = self._progress[(user_id, clean_tcg)]
                self._sync_unlocks_for_level(
                    user_id,
                    clean_tcg,
                    rec.current_level,
                    extra_cosmetic_ids=extra_cosmetics,
                )

            grant_result = self.grant_xp_and_tomes(
                user_id,
                clean_tcg,
                xp_amount=mission.xp_reward,
                tomes_amount=mission.tomes_reward,
                auto_level_non_gate=True,
            )

            self._persist_characters_and_missions_if_configured(user_id, clean_tcg)
            return {
                "mission_id": mission_id,
                "xp_granted": mission.xp_reward,
                "tomes_granted": mission.tomes_reward,
                "cosmetic_unlocked": mission.cosmetic_reward_id,
                **grant_result,
            }