# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from card_tcg_ia.narrative.models import (
    GATE_TOMES_BY_SOURCE_LEVEL,
    LevelMissionDefinition,
    StoryChapterDefinition,
    SupportedNarrativeTcg,
)

STORY_CHAPTERS_BY_TCG: dict[str, list[StoryChapterDefinition]] = {
    "duel_monsters": [
        StoryChapterDefinition(
            chapter_id="dm_ch_1",
            tcg_id="duel_monsters",
            chapter_number=1,
            title="Acto I: El Despertar del Disco",
            min_level=0,
            max_level=5,
            synopsis="Recibes tu primer Disco de Duelo bajo la guía de Aoi Kazama y entras al clasificatorio urbano donde Renji Kuroda defiende su invicto.",
            featured_character_id="dm_aoi_kazama",
            boss_character_id="dm_renji_kuroda",
            gate_source_level=4,
            tomes_to_break_gate=GATE_TOMES_BY_SOURCE_LEVEL[4],
            completion_title_badge_id="ttl_dm_street_breaker",
        ),
        StoryChapterDefinition(
            chapter_id="dm_ch_2",
            tcg_id="duel_monsters",
            chapter_number=2,
            title="Acto II: Red de Cadenas Corporativa",
            min_level=6,
            max_level=10,
            synopsis="El ascenso al circuito oficial te enfrenta a la red de respuestas y trampas tácticas diseñada por Valeria Vance.",
            featured_character_id="dm_renji_kuroda",
            boss_character_id="dm_valeria_vance",
            gate_source_level=9,
            tomes_to_break_gate=GATE_TOMES_BY_SOURCE_LEVEL[9],
            completion_title_badge_id="ttl_dm_chain_weaver",
        ),
        StoryChapterDefinition(
            chapter_id="dm_ch_3",
            tcg_id="duel_monsters",
            chapter_number=3,
            title="Acto III: Sombras del Eclipse Milenario",
            min_level=11,
            max_level=15,
            synopsis="Malik Vane irrumpe en la arena alterando las reglas del torneo con reliquias prohibidas que drenan recursos turno tras turno.",
            featured_character_id="dm_valeria_vance",
            boss_character_id="dm_malik_vane",
            gate_source_level=14,
            tomes_to_break_gate=GATE_TOMES_BY_SOURCE_LEVEL[14],
            completion_title_badge_id="ttl_dm_shadow_hunter",
        ),
        StoryChapterDefinition(
            chapter_id="dm_ch_4",
            tcg_id="duel_monsters",
            chapter_number=4,
            title="Acto IV: El Juicio del Horizonte",
            min_level=16,
            max_level=20,
            synopsis="El legendario Maestro Ryuji pone a prueba tu lectura de líneas futuras y simulaciones What-If antes de autorizar tu ingreso a la cumbre.",
            featured_character_id="dm_malik_vane",
            boss_character_id="dm_maestro_ryuji",
            gate_source_level=19,
            tomes_to_break_gate=GATE_TOMES_BY_SOURCE_LEVEL[19],
            completion_title_badge_id="ttl_dm_sage_disciple",
        ),
        StoryChapterDefinition(
            chapter_id="dm_ch_5",
            tcg_id="duel_monsters",
            chapter_number=5,
            title="Acto V: Ascenso a la Torre Continental",
            min_level=21,
            max_level=25,
            synopsis="Los mejores duelistas del continente convergen en las semifinales de la Torre, exigiendo mazos refinados y rachas sin margen de error.",
            featured_character_id="dm_maestro_ryuji",
            boss_character_id="dm_valeria_vance",
            gate_source_level=24,
            tomes_to_break_gate=GATE_TOMES_BY_SOURCE_LEVEL[24],
            completion_title_badge_id="ttl_dm_tower_finalist",
        ),
        StoryChapterDefinition(
            chapter_id="dm_ch_6",
            tcg_id="duel_monsters",
            chapter_number=6,
            title="Acto VI: El Trono del Cénit Astral",
            min_level=26,
            max_level=30,
            synopsis="En la cima de la Torre aguarda el Soberano Astral Kaizen. Reunir los veinte Códices y vencerlo consagra al nuevo Rey de los Duelos.",
            featured_character_id="dm_maestro_ryuji",
            boss_character_id="dm_kaizen_astral",
            gate_source_level=29,
            tomes_to_break_gate=GATE_TOMES_BY_SOURCE_LEVEL[29],
            completion_title_badge_id="ttl_dm_monarch",
        ),
    ],
    "magic": [
        StoryChapterDefinition(
            chapter_id="mtg_ch_1",
            tcg_id="magic",
            chapter_number=1,
            title="Acto I: La Chispa Despierta",
            min_level=0,
            max_level=5,
            synopsis="Lyra Voss estabiliza tu llegada al Nexo Planar justo cuando el piromante Kael Ignis desafía a los nuevos portadores en la Forja Roja.",
            featured_character_id="mtg_lyra_voss",
            boss_character_id="mtg_kael_ignis",
            gate_source_level=4,
            tomes_to_break_gate=GATE_TOMES_BY_SOURCE_LEVEL[4],
            completion_title_badge_id="ttl_mtg_flame_tamer",
        ),
        StoryChapterDefinition(
            chapter_id="mtg_ch_2",
            tcg_id="magic",
            chapter_number=2,
            title="Acto II: El Tribunal de la Pila",
            min_level=6,
            max_level=10,
            synopsis="Para cruzar los portales interiores debes superar los sellos y contraconjuros de Seraphina Vale en la Ciudadela Azoria.",
            featured_character_id="mtg_kael_ignis",
            boss_character_id="mtg_seraphina_vale",
            gate_source_level=9,
            tomes_to_break_gate=GATE_TOMES_BY_SOURCE_LEVEL[9],
            completion_title_badge_id="ttl_mtg_stack_arbiter",
        ),
        StoryChapterDefinition(
            chapter_id="mtg_ch_3",
            tcg_id="magic",
            chapter_number=3,
            title="Acto III: Grietas del Vacío Entrópico",
            min_level=11,
            max_level=15,
            synopsis="Veyron el Desgarrador abre fracturas planares que alimentan rituales de sacrificio; detenerlo requiere precisión en gestión de recursos.",
            featured_character_id="mtg_seraphina_vale",
            boss_character_id="mtg_veyron_rift",
            gate_source_level=14,
            tomes_to_break_gate=GATE_TOMES_BY_SOURCE_LEVEL[14],
            completion_title_badge_id="ttl_mtg_rift_sealer",
        ),
        StoryChapterDefinition(
            chapter_id="mtg_ch_4",
            tcg_id="magic",
            chapter_number=4,
            title="Acto IV: Raíces del Bosque Eterno",
            min_level=16,
            max_level=20,
            synopsis="El Anciano Thalor abre los senderos primordiales para enseñarte aceleración arcana y visión estratégica multiversal.",
            featured_character_id="mtg_veyron_rift",
            boss_character_id="mtg_elder_thalor",
            gate_source_level=19,
            tomes_to_break_gate=GATE_TOMES_BY_SOURCE_LEVEL[19],
            completion_title_badge_id="ttl_mtg_grove_warden",
        ),
        StoryChapterDefinition(
            chapter_id="mtg_ch_5",
            tcg_id="magic",
            chapter_number=5,
            title="Acto V: El Cónclave de los Cinco Soles",
            min_level=21,
            max_level=25,
            synopsis="Los Archimagus de todos los planos disputan la Convergencia Mayor en duelos suizos de máxima exigencia táctica.",
            featured_character_id="mtg_elder_thalor",
            boss_character_id="mtg_seraphina_vale",
            gate_source_level=24,
            tomes_to_break_gate=GATE_TOMES_BY_SOURCE_LEVEL[24],
            completion_title_badge_id="ttl_mtg_nexus_champion",
        ),
        StoryChapterDefinition(
            chapter_id="mtg_ch_6",
            tcg_id="magic",
            chapter_number=6,
            title="Acto VI: La Convergencia Infinita",
            min_level=26,
            max_level=30,
            synopsis="Frente a Aurelion, Arquitecto Eterno, veinte Grimorios Planares abren la prueba final hacia el rango de Planeswalker Mítico.",
            featured_character_id="mtg_elder_thalor",
            boss_character_id="mtg_aurelion_eternal",
            gate_source_level=29,
            tomes_to_break_gate=GATE_TOMES_BY_SOURCE_LEVEL[29],
            completion_title_badge_id="ttl_mtg_eternal_walker",
        ),
    ],
    "pokemon": [
        StoryChapterDefinition(
            chapter_id="pkm_ch_1",
            tcg_id="pokemon",
            chapter_number=1,
            title="Acto I: Salida desde Ruta 1",
            min_level=0,
            max_level=5,
            synopsis="El Prof. Cedro registra tu licencia de Liga y enfrentas el ritmo eléctrico de Maya Solís en tu primer estadio oficial.",
            featured_character_id="pkm_prof_cedro",
            boss_character_id="pkm_maya_solis",
            gate_source_level=4,
            tomes_to_break_gate=GATE_TOMES_BY_SOURCE_LEVEL[4],
            completion_title_badge_id="ttl_pkm_spark_sprinter",
        ),
        StoryChapterDefinition(
            chapter_id="pkm_ch_2",
            tcg_id="pokemon",
            chapter_number=2,
            title="Acto II: Escarcha sobre la Banca",
            min_level=6,
            max_level=10,
            synopsis="En la arena invernal, Liam Frost bloquea los relevos descuidados y obliga a dominar la rotación entre Activo y Banca.",
            featured_character_id="pkm_maya_solis",
            boss_character_id="pkm_liam_frost",
            gate_source_level=9,
            tomes_to_break_gate=GATE_TOMES_BY_SOURCE_LEVEL[9],
            completion_title_badge_id="ttl_pkm_bench_tactician",
        ),
        StoryChapterDefinition(
            chapter_id="pkm_ch_3",
            tcg_id="pokemon",
            chapter_number=3,
            title="Acto III: Operación Eclipse Regional",
            min_level=11,
            max_level=15,
            synopsis="El Comandante Zarek y el Sindicato Eclipse sabotean estadios regionales con mazos de disrupción de mano y descarte de Energías.",
            featured_character_id="pkm_liam_frost",
            boss_character_id="pkm_cmdr_zarek",
            gate_source_level=14,
            tomes_to_break_gate=GATE_TOMES_BY_SOURCE_LEVEL[14],
            completion_title_badge_id="ttl_pkm_eclipse_breaker",
        ),
        StoryChapterDefinition(
            chapter_id="pkm_ch_4",
            tcg_id="pokemon",
            chapter_number=4,
            title="Acto IV: Crónicas de la Campeona Áurea",
            min_level=16,
            max_level=20,
            synopsis="Cintia Áurea entrena tu planificación del mapa de seis Premios y las secuencias óptimas de remontada.",
            featured_character_id="pkm_cmdr_zarek",
            boss_character_id="pkm_cintia_aurea",
            gate_source_level=19,
            tomes_to_break_gate=GATE_TOMES_BY_SOURCE_LEVEL[19],
            completion_title_badge_id="ttl_pkm_myth_seeker",
        ),
        StoryChapterDefinition(
            chapter_id="pkm_ch_5",
            tcg_id="pokemon",
            chapter_number=5,
            title="Acto V: Estadio del Alto Mando",
            min_level=21,
            max_level=25,
            synopsis="Las llaves continentales reúnen a los Maestros de Liga en combates de precisión donde cada Premio define el pase a la Cumbre.",
            featured_character_id="pkm_cintia_aurea",
            boss_character_id="pkm_liam_frost",
            gate_source_level=24,
            tomes_to_break_gate=GATE_TOMES_BY_SOURCE_LEVEL[24],
            completion_title_badge_id="ttl_pkm_league_finalist",
        ),
        StoryChapterDefinition(
            chapter_id="pkm_ch_6",
            tcg_id="pokemon",
            chapter_number=6,
            title="Acto VI: Final en la Cumbre Mundial",
            min_level=26,
            max_level=30,
            synopsis="Con veinte Manuales de Liga en tu poder, entras al estadio central para desafiar al Monarca Invicto Leo Magnus por el título mundial.",
            featured_character_id="pkm_cintia_aurea",
            boss_character_id="pkm_leo_magnus",
            gate_source_level=29,
            tomes_to_break_gate=GATE_TOMES_BY_SOURCE_LEVEL[29],
            completion_title_badge_id="ttl_pkm_world_monarch",
        ),
    ],
}


def _build_missions_for_tcg(
    tcg_id: SupportedNarrativeTcg,
    prefix: str,
    chapters: list[StoryChapterDefinition],
) -> list[LevelMissionDefinition]:
    """Genera las 18 misiones estructuradas (3 por capítulo: 2 operativas + 1 Jefe/Gate con Tomos)."""
    missions: list[LevelMissionDefinition] = []
    operative_specs = [
        # (chapter_num, min_req_lv, event_a, count_a, title_a, xp_a, event_b, count_b, title_b, xp_b, boss_xp)
        (1, 0, "duel_completed", 2, "Primeros Pasos en la Arena", 450, "cards_played", 10, "Despliegue Inicial", 900, 1800),
        (2, 6, "chain_or_response_resolved", 5, "Lectura de Respuestas", 3200, "deck_lab_simulation", 1, "Calibración en Laboratorio", 4500, 6500),
        (3, 11, "custom_deck_victory", 2, "Identidad Propia de Mazo", 9500, "comeback_victory", 1, "Firme ante la Adversidad", 12000, 16000),
        (4, 16, "what_if_branch_completed", 2, "Visión de Líneas Futuras", 18000, "win_streak_reached", 3, "Racha de Maestría", 22000, 28000),
        (5, 21, "tournament_match_won", 3, "Temple de Semifinalista", 32000, "high_life_victory", 2, "Dominio Contundente", 38000, 48000),
        (6, 26, "elite_ai_victory", 3, "Asalto a la Cumbre", 55000, "flawless_sequence_logged", 2, "Ejecución de Campeonato", 65000, 95000),
    ]

    for idx, ch in enumerate(chapters):
        ch_num, req_lv, ev_a, cnt_a, ttl_a, xp_a, ev_b, cnt_b, ttl_b, xp_b, boss_xp = operative_specs[idx]
        missions.append(
            LevelMissionDefinition(
                mission_id=f"{prefix}_m_ch{ch_num}_op1",
                tcg_id=tcg_id,
                chapter_number=ch_num,
                required_level=req_lv,
                gate_for_source_level=None,
                title=ttl_a,
                description=f"Completa el objetivo '{ev_a}' ({cnt_a}) durante el {ch.title}.",
                event_key=ev_a,
                target_count=cnt_a,
                xp_reward=xp_a,
                tomes_reward=0,
            )
        )
        missions.append(
            LevelMissionDefinition(
                mission_id=f"{prefix}_m_ch{ch_num}_op2",
                tcg_id=tcg_id,
                chapter_number=ch_num,
                required_level=req_lv + 1,
                gate_for_source_level=None,
                title=ttl_b,
                description=f"Completa el objetivo táctico '{ev_b}' ({cnt_b}) en el {ch.title}.",
                event_key=ev_b,
                target_count=cnt_b,
                xp_reward=xp_b,
                tomes_reward=0,
            )
        )
        missions.append(
            LevelMissionDefinition(
                mission_id=f"{prefix}_m_ch{ch_num}_boss",
                tcg_id=tcg_id,
                chapter_number=ch_num,
                required_level=ch.gate_source_level,
                gate_for_source_level=ch.gate_source_level,
                title=f"Prueba de Ascenso — {ch.title}",
                description=f"Vence al jefe de capítulo ({ch.boss_character_id}) para obtener los Tomos de ascenso y desbloquear el siguiente rango.",
                event_key=f"boss_defeated:{ch.boss_character_id}",
                target_count=3 if ch_num == 6 else 1,  # Cap. VI es serie Bo3 contra el Soberano Nv. 30
                xp_reward=boss_xp,
                tomes_reward=ch.tomes_to_break_gate,
                cosmetic_reward_id=ch.completion_title_badge_id,
            )
        )

    return missions


MISSIONS_BY_TCG: dict[str, list[LevelMissionDefinition]] = {
    "duel_monsters": _build_missions_for_tcg("duel_monsters", "dm", STORY_CHAPTERS_BY_TCG["duel_monsters"]),
    "magic": _build_missions_for_tcg("magic", "mtg", STORY_CHAPTERS_BY_TCG["magic"]),
    "pokemon": _build_missions_for_tcg("pokemon", "pkm", STORY_CHAPTERS_BY_TCG["pokemon"]),
}


def get_story_chapters_for_tcg(tcg_id: str) -> list[StoryChapterDefinition]:
    chapters = STORY_CHAPTERS_BY_TCG.get(tcg_id)
    if chapters is None:
        raise ValueError(f"TCG '{tcg_id}' no tiene capítulos de historia registrados.")
    return list(chapters)


def get_missions_for_tcg(tcg_id: str) -> list[LevelMissionDefinition]:
    missions = MISSIONS_BY_TCG.get(tcg_id)
    if missions is None:
        raise ValueError(f"TCG '{tcg_id}' no tiene misiones registradas.")
    return list(missions)


def get_mission_by_id(tcg_id: str, mission_id: str) -> LevelMissionDefinition:
    for mission in get_missions_for_tcg(tcg_id):
        if mission.mission_id == mission_id:
            return mission
    raise KeyError(f"Misión '{mission_id}' no encontrada en '{tcg_id}'.")


def list_gate_missions_for_level(tcg_id: str, source_level: int) -> list[LevelMissionDefinition]:
    return [
        m for m in get_missions_for_tcg(tcg_id) if m.gate_for_source_level == source_level
    ]