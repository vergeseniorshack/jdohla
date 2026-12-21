# free signals: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from card_tcg_ia.narrative.models import (
    AvatarCosmeticItem,
    AvatarExpression,
    PlayerAvatarConfig,
    SupportedNarrativeTcg,
    resolve_rank_for_level,
)

AVATAR_COSMETICS_BY_TCG: dict[str, list[AvatarCosmeticItem]] = {
    "duel_monsters": [
        # Layer 1: base_silhouette
        AvatarCosmeticItem(cosmetic_id="sil_dm_academy_a", tcg_id="duel_monsters", layer="base_silhouette", display_name="Silueta Duelista Vanguardia", required_level=0, description="Perfil clásico de estudiante de academia."),
        AvatarCosmeticItem(cosmetic_id="sil_dm_academy_b", tcg_id="duel_monsters", layer="base_silhouette", display_name="Silueta Duelista Táctica", required_level=0, description="Perfil sereno de analista de cadenas."),
        AvatarCosmeticItem(cosmetic_id="sil_dm_astral", tcg_id="duel_monsters", layer="base_silhouette", display_name="Silueta Soberano Astral", required_level=25, description="Aura luminosa de duelista de cumbre."),
        # Layer 2: outfit_id
        AvatarCosmeticItem(cosmetic_id="out_dm_rookie_jacket", tcg_id="duel_monsters", layer="outfit_id", display_name="Chaqueta de Iniciado + Disco Básico", required_level=0, description="Uniforme estándar con disco de duelo serie I."),
        AvatarCosmeticItem(cosmetic_id="out_dm_street_coat", tcg_id="duel_monsters", layer="outfit_id", display_name="Gabardina Callejera Nocturna", required_level=5, description="Atuendo de torneos urbanos subterráneos."),
        AvatarCosmeticItem(cosmetic_id="out_dm_corp_trench", tcg_id="duel_monsters", layer="outfit_id", display_name="Gabardina Corporativa Holográfica", required_level=15, description="Diseño de alta tecnología con disco proyectivo."),
        AvatarCosmeticItem(cosmetic_id="out_dm_king_mantle", tcg_id="duel_monsters", layer="outfit_id", display_name="Manto del Rey de los Duelos", required_level=30, description="Vestimenta legendaria reservada al trono máximo."),
        # Layer 3: frame_id (alineados con RANK_LADDER_BY_TCG)
        AvatarCosmeticItem(cosmetic_id="frame_dm_novice", tcg_id="duel_monsters", layer="frame_id", display_name="Marco de Novato", required_level=0, description="Borde metálico de ingreso."),
        AvatarCosmeticItem(cosmetic_id="frame_dm_bronze", tcg_id="duel_monsters", layer="frame_id", display_name="Marco de Bronce", required_level=1, description="Insignia del circuito preliminar."),
        AvatarCosmeticItem(cosmetic_id="frame_dm_silver", tcg_id="duel_monsters", layer="frame_id", display_name="Marco de Plata", required_level=6, description="Borde cromado de duelista oficial."),
        AvatarCosmeticItem(cosmetic_id="frame_dm_gold", tcg_id="duel_monsters", layer="frame_id", display_name="Marco de Oro Milenario", required_level=11, description="Relieve dorado de alto rango."),
        AvatarCosmeticItem(cosmetic_id="frame_dm_platinum", tcg_id="duel_monsters", layer="frame_id", display_name="Marco de Platino", required_level=16, description="Estructura cristalina de maestro táctico."),
        AvatarCosmeticItem(cosmetic_id="frame_dm_diamond", tcg_id="duel_monsters", layer="frame_id", display_name="Marco de Diamante", required_level=21, description="Prisma energético de semifinalista continental."),
        AvatarCosmeticItem(cosmetic_id="frame_dm_king", tcg_id="duel_monsters", layer="frame_id", display_name="Marco del Rey de los Duelos", required_level=26, description="Corona holográfica del rango máximo."),
        # Layer 4: companion_or_relic_id
        AvatarCosmeticItem(cosmetic_id="rel_dm_kuriball_holo", tcg_id="duel_monsters", layer="companion_or_relic_id", display_name="Esfera Espíritu Menor", required_level=0, description="Pequeño espíritu holográfico flotante."),
        AvatarCosmeticItem(cosmetic_id="rel_dm_chain_prism", tcg_id="duel_monsters", layer="companion_or_relic_id", display_name="Prisma de Cadena Rápida", required_level=10, description="Reliquia que pulsa al responder efectos."),
        AvatarCosmeticItem(cosmetic_id="rel_dm_ astral_dragonling", tcg_id="duel_monsters", layer="companion_or_relic_id", display_name="Espíritu Dragón Astral", required_level=20, description="Guardián dracónico en miniatura."),
        # Layer 5: title_badge_id
        AvatarCosmeticItem(cosmetic_id="ttl_dm_initiated", tcg_id="duel_monsters", layer="title_badge_id", display_name="Duelista Iniciado", required_level=0, description="Título inicial al abrir el mundo."),
        AvatarCosmeticItem(cosmetic_id="ttl_dm_street_breaker", tcg_id="duel_monsters", layer="title_badge_id", display_name="Rompedor del Circuito", required_level=5, description="Otorgado tras superar el Capítulo I."),
        AvatarCosmeticItem(cosmetic_id="ttl_dm_chain_weaver", tcg_id="duel_monsters", layer="title_badge_id", display_name="Maestro de Cadenas", required_level=10, description="Otorgado tras superar el Capítulo II."),
        AvatarCosmeticItem(cosmetic_id="ttl_dm_shadow_hunter", tcg_id="duel_monsters", layer="title_badge_id", display_name="Cazador de Reliquias", required_level=15, description="Otorgado tras superar el Capítulo III."),
        AvatarCosmeticItem(cosmetic_id="ttl_dm_sage_disciple", tcg_id="duel_monsters", layer="title_badge_id", display_name="Heredero de la Leyenda", required_level=20, description="Otorgado tras superar el Capítulo IV."),
        AvatarCosmeticItem(cosmetic_id="ttl_dm_tower_finalist", tcg_id="duel_monsters", layer="title_badge_id", display_name="Conquistador de la Cumbre", required_level=25, description="Otorgado tras superar el Capítulo V."),
        AvatarCosmeticItem(cosmetic_id="ttl_dm_monarch", tcg_id="duel_monsters", layer="title_badge_id", display_name="Soberano de los Duelos", required_level=30, description="Título definitivo de Nivel 30."),
    ],
    "magic": [
        # Layer 1: base_silhouette
        AvatarCosmeticItem(cosmetic_id="sil_mtg_mage_a", tcg_id="magic", layer="base_silhouette", display_name="Silueta Erudito Planar", required_level=0, description="Portador joven de la chispa arcana."),
        AvatarCosmeticItem(cosmetic_id="sil_mtg_mage_b", tcg_id="magic", layer="base_silhouette", display_name="Silueta Conjurador de Batalla", required_level=0, description="Postura marcial canalizadora de maná."),
        AvatarCosmeticItem(cosmetic_id="sil_mtg_eternal", tcg_id="magic", layer="base_silhouette", display_name="Silueta Avatar del Éter", required_level=25, description="Forma trascendente tejida con luz planar."),
        # Layer 2: outfit_id
        AvatarCosmeticItem(cosmetic_id="out_mtg_initiate_robe", tcg_id="magic", layer="outfit_id", display_name="Túnica del Nexo Iniciático", required_level=0, description="Vestimenta ligera con runas de cinco colores."),
        AvatarCosmeticItem(cosmetic_id="out_mtg_ember_armor", tcg_id="magic", layer="outfit_id", display_name="Coraza de Forja Ígnea", required_level=5, description="Placas templadas con maná rojo."),
        AvatarCosmeticItem(cosmetic_id="out_mtg_void_cloak", tcg_id="magic", layer="outfit_id", display_name="Manto del Escriba Abisal", required_level=15, description="Tejido resistente a las distorsiones de vacío."),
        AvatarCosmeticItem(cosmetic_id="out_mtg_mythic_regalia", tcg_id="magic", layer="outfit_id", display_name="Atavío de Planeswalker Mítico", required_level=30, description="Armadura arcana del arquitecto multiversal."),
        # Layer 3: frame_id
        AvatarCosmeticItem(cosmetic_id="frame_mtg_spark", tcg_id="magic", layer="frame_id", display_name="Marco de Chispa Latente", required_level=0, description="Anillo rúnico sin despertar."),
        AvatarCosmeticItem(cosmetic_id="frame_mtg_apprentice", tcg_id="magic", layer="frame_id", display_name="Marco de Aprendiz", required_level=1, description="Grabado elemental de bronce arcano."),
        AvatarCosmeticItem(cosmetic_id="frame_mtg_conjurer", tcg_id="magic", layer="frame_id", display_name="Marco de Conjurador", required_level=6, description="Círculo de plata encantada."),
        AvatarCosmeticItem(cosmetic_id="frame_mtg_walker", tcg_id="magic", layer="frame_id", display_name="Marco de Caminante Planar", required_level=11, description="Astrolabio dorado entre mundos."),
        AvatarCosmeticItem(cosmetic_id="frame_mtg_archmage", tcg_id="magic", layer="frame_id", display_name="Marco de Archimagus", required_level=16, description="Sello pentacolor de alta maestría."),
        AvatarCosmeticItem(cosmetic_id="frame_mtg_lord", tcg_id="magic", layer="frame_id", display_name="Marco de Señor de Planos", required_level=21, description="Borde etéreo de convergencia."),
        AvatarCosmeticItem(cosmetic_id="frame_mtg_mythic", tcg_id="magic", layer="frame_id", display_name="Marco Mítico Eterno", required_level=26, description="Halo ardiente de Planeswalker Mítico."),
        # Layer 4: companion_or_relic_id
        AvatarCosmeticItem(cosmetic_id="rel_mtg_mana_wisp", tcg_id="magic", layer="companion_or_relic_id", display_name="Fuego Fatuo de Maná", required_level=0, description="Pequeño orbe que orbita sobre el hombro."),
        AvatarCosmeticItem(cosmetic_id="rel_mtg_mind_codex", tcg_id="magic", layer="companion_or_relic_id", display_name="Grimorio Levitante", required_level=10, description="Tomo abierto con glifos de contraconjuro."),
        AvatarCosmeticItem(cosmetic_id="rel_mtg_world_seed", tcg_id="magic", layer="companion_or_relic_id", display_name="Semilla del Árbol Eterno", required_level=20, description="Reliquia viva del Bosque Primordial."),
        # Layer 5: title_badge_id
        AvatarCosmeticItem(cosmetic_id="ttl_mtg_spark_bearer", tcg_id="magic", layer="title_badge_id", display_name="Portador de la Chispa", required_level=0, description="Título inicial en el Nexo Planar."),
        AvatarCosmeticItem(cosmetic_id="ttl_mtg_flame_tamer", tcg_id="magic", layer="title_badge_id", display_name="Domador de la Llama", required_level=5, description="Otorgado tras superar el Capítulo I."),
        AvatarCosmeticItem(cosmetic_id="ttl_mtg_stack_arbiter", tcg_id="magic", layer="title_badge_id", display_name="Árbitro de la Pila", required_level=10, description="Otorgado tras superar el Capítulo II."),
        AvatarCosmeticItem(cosmetic_id="ttl_mtg_rift_sealer", tcg_id="magic", layer="title_badge_id", display_name="Sellador del Vacío", required_level=15, description="Otorgado tras superar el Capítulo III."),
        AvatarCosmeticItem(cosmetic_id="ttl_mtg_grove_warden", tcg_id="magic", layer="title_badge_id", display_name="Guardián Primordial", required_level=20, description="Otorgado tras superar el Capítulo IV."),
        AvatarCosmeticItem(cosmetic_id="ttl_mtg_nexus_champion", tcg_id="magic", layer="title_badge_id", display_name="Vencedor de la Convergencia", required_level=25, description="Otorgado tras superar el Capítulo V."),
        AvatarCosmeticItem(cosmetic_id="ttl_mtg_eternal_walker", tcg_id="magic", layer="title_badge_id", display_name="Arquitecto del Multiverso", required_level=30, description="Título definitivo de Nivel 30."),
    ],
    "pokemon": [
        # Layer 1: base_silhouette
        AvatarCosmeticItem(cosmetic_id="sil_pkm_trainer_a", tcg_id="pokemon", layer="base_silhouette", display_name="Silueta Entrenador Ágil", required_level=0, description="Viajero entusiasta de ruta regional."),
        AvatarCosmeticItem(cosmetic_id="sil_pkm_trainer_b", tcg_id="pokemon", layer="base_silhouette", display_name="Silueta Estratega de Liga", required_level=0, description="Entrenador metódico de estadio."),
        AvatarCosmeticItem(cosmetic_id="sil_pkm_monarch", tcg_id="pokemon", layer="base_silhouette", display_name="Silueta Campeón de Estadio", required_level=25, description="Presencia imponente de final mundial."),
        # Layer 2: outfit_id
        AvatarCosmeticItem(cosmetic_id="out_pkm_route_hoodie", tcg_id="pokemon", layer="outfit_id", display_name="Chaqueta Ruta 1 + Cinturón Básico", required_level=0, description="Equipo ligero para iniciar la travesía."),
        AvatarCosmeticItem(cosmetic_id="out_pkm_volt_jersey", tcg_id="pokemon", layer="outfit_id", display_name="Uniforme Deportivo Turbo", required_level=5, description="Conjunto oficial de retador de gimnasio."),
        AvatarCosmeticItem(cosmetic_id="out_pkm_eclipse_coat", tcg_id="pokemon", layer="outfit_id", display_name="Abrigo Táctico Antitormenta", required_level=15, description="Prenda reforzada tras la crisis regional."),
        AvatarCosmeticItem(cosmetic_id="out_pkm_champion_cape", tcg_id="pokemon", layer="outfit_id", display_name="Capa Oficial del Campeón Mundial", required_level=30, description="Indumentaria de gala de la Cumbre."),
        # Layer 3: frame_id
        AvatarCosmeticItem(cosmetic_id="frame_pkm_route1", tcg_id="pokemon", layer="frame_id", display_name="Marco Ruta 1", required_level=0, description="Borde sencillo de registro en laboratorio."),
        AvatarCosmeticItem(cosmetic_id="frame_pkm_local", tcg_id="pokemon", layer="frame_id", display_name="Marco Retador Local", required_level=1, description="Emblema de las primeras medallas."),
        AvatarCosmeticItem(cosmetic_id="frame_pkm_gym", tcg_id="pokemon", layer="frame_id", display_name="Marco Aspirante de Gimnasio", required_level=6, description="Borde metálico de circuito oficial."),
        AvatarCosmeticItem(cosmetic_id="frame_pkm_regional", tcg_id="pokemon", layer="frame_id", display_name="Marco Líder Regional", required_level=11, description="Insignia dorada de estadio mayor."),
        AvatarCosmeticItem(cosmetic_id="frame_pkm_elite", tcg_id="pokemon", layer="frame_id", display_name="Marco Alto Mando", required_level=16, description="Borde cristalino de élite nacional."),
        AvatarCosmeticItem(cosmetic_id="frame_pkm_master", tcg_id="pokemon", layer="frame_id", display_name="Marco Maestro de Liga", required_level=21, description="Aro prismático de torneo maestro."),
        AvatarCosmeticItem(cosmetic_id="frame_pkm_champion", tcg_id="pokemon", layer="frame_id", display_name="Marco Campeón Mundial", required_level=26, description="Laurel luminoso del trono mundial."),
        # Layer 4: companion_or_relic_id
        AvatarCosmeticItem(cosmetic_id="rel_pkm_dex_drone", tcg_id="pokemon", layer="companion_or_relic_id", display_name=" Asistente de Campo Flotante", required_level=0, description="Dispositivo enciclopédico que acompaña al jugador."),
        AvatarCosmeticItem(cosmetic_id="rel_pkm_frost_badge_holo", tcg_id="pokemon", layer="companion_or_relic_id", display_name="Emblema Glacial Holográfico", required_level=10, description="Cristal táctico de control de banca."),
        AvatarCosmeticItem(cosmetic_id="rel_pkm_auric_feather", tcg_id="pokemon", layer="companion_or_relic_id", display_name="Pluma Áurea Mítica", required_level=20, description="Reliquia legendaria entregada por excampeones."),
        # Layer 5: title_badge_id
        AvatarCosmeticItem(cosmetic_id="ttl_pkm_rookie_trainer", tcg_id="pokemon", layer="title_badge_id", display_name="Entrenador Promesa", required_level=0, description="Título inicial al salir del laboratorio."),
        AvatarCosmeticItem(cosmetic_id="ttl_pkm_spark_sprinter", tcg_id="pokemon", layer="title_badge_id", display_name="Velocista de Estadio", required_level=5, description="Otorgado tras superar el Capítulo I."),
        AvatarCosmeticItem(cosmetic_id="ttl_pkm_bench_tactician", tcg_id="pokemon", layer="title_badge_id", display_name="Estratega de Banca", required_level=10, description="Otorgado tras superar el Capítulo II."),
        AvatarCosmeticItem(cosmetic_id="ttl_pkm_eclipse_breaker", tcg_id="pokemon", layer="title_badge_id", display_name="Defensor Regional", required_level=15, description="Otorgado tras superar el Capítulo III."),
        AvatarCosmeticItem(cosmetic_id="ttl_pkm_myth_seeker", tcg_id="pokemon", layer="title_badge_id", display_name="Buscador de Leyendas", required_level=20, description="Otorgado tras superar el Capítulo IV."),
        AvatarCosmeticItem(cosmetic_id="ttl_pkm_league_finalist", tcg_id="pokemon", layer="title_badge_id", display_name="Finalista Continental", required_level=25, description="Otorgado tras superar el Capítulo V."),
        AvatarCosmeticItem(cosmetic_id="ttl_pkm_world_monarch", tcg_id="pokemon", layer="title_badge_id", display_name="Monarca de la Cumbre", required_level=30, description="Título definitivo de Nivel 30."),
    ],
}


def list_unlocked_cosmetic_ids_for_level(tcg_id: str, player_level: int) -> list[str]:
    items = AVATAR_COSMETICS_BY_TCG.get(tcg_id, [])
    return [item.cosmetic_id for item in items if item.required_level <= player_level]


def build_default_avatar(user_id: str, tcg_id: SupportedNarrativeTcg) -> PlayerAvatarConfig:
    items = AVATAR_COSMETICS_BY_TCG[tcg_id]
    unlocked = list_unlocked_cosmetic_ids_for_level(tcg_id, 0)

    def _first_of_layer(layer_name: str) -> str:
        for it in items:
            if it.layer == layer_name and it.required_level == 0:
                return it.cosmetic_id
        raise ValueError(f"Falta cosmético inicial para capa '{layer_name}' en '{tcg_id}'.")

    return PlayerAvatarConfig(
        user_id=user_id,
        tcg_id=tcg_id,
        base_silhouette=_first_of_layer("base_silhouette"),
        expression="neutral",
        outfit_id=_first_of_layer("outfit_id"),
        frame_id=resolve_rank_for_level(tcg_id, 0).frame_reward_id,
        companion_or_relic_id=_first_of_layer("companion_or_relic_id"),
        title_badge_id=_first_of_layer("title_badge_id"),
        unlocked_cosmetics=unlocked,
    )


def sync_avatar_unlocks_for_level(
    avatar: PlayerAvatarConfig,
    player_level: int,
    *,
    auto_equip_rank_frame: bool = True,
    extra_cosmetic_ids: list[str] | None = None,
) -> PlayerAvatarConfig:
    unlocked_set = set(avatar.unlocked_cosmetics)
    unlocked_set.update(list_unlocked_cosmetic_ids_for_level(avatar.tcg_id, player_level))
    if extra_cosmetic_ids:
        unlocked_set.update(extra_cosmetic_ids)

    rank_frame = resolve_rank_for_level(avatar.tcg_id, player_level).frame_reward_id
    unlocked_set.add(rank_frame)

    catalog_order = [it.cosmetic_id for it in AVATAR_COSMETICS_BY_TCG[avatar.tcg_id]]
    ordered_unlocked = [cid for cid in catalog_order if cid in unlocked_set]
    for extra in sorted(unlocked_set):
        if extra not in ordered_unlocked:
            ordered_unlocked.append(extra)

    new_frame = rank_frame if auto_equip_rank_frame else avatar.frame_id
    return avatar.model_copy(
        update={
            "frame_id": new_frame,
            "unlocked_cosmetics": ordered_unlocked,
        }
    )


def apply_avatar_customization(
    avatar: PlayerAvatarConfig,
    *,
    base_silhouette: str | None = None,
    expression: AvatarExpression | None = None,
    outfit_id: str | None = None,
    frame_id: str | None = None,
    companion_or_relic_id: str | None = None,
    title_badge_id: str | None = None,
) -> PlayerAvatarConfig:
    by_id = {it.cosmetic_id: it for it in AVATAR_COSMETICS_BY_TCG[avatar.tcg_id]}
    unlocked = set(avatar.unlocked_cosmetics)

    updates: dict[str, object] = {}
    layer_inputs = {
        "base_silhouette": base_silhouette,
        "outfit_id": outfit_id,
        "frame_id": frame_id,
        "companion_or_relic_id": companion_or_relic_id,
        "title_badge_id": title_badge_id,
    }

    for expected_layer, chosen_id in layer_inputs.items():
        if chosen_id is None:
            continue
        item = by_id.get(chosen_id)
        if item is None:
            raise ValueError(f"El cosmético '{chosen_id}' no existe en '{avatar.tcg_id}'.")
        if item.layer != expected_layer:
            raise ValueError(
                f"El cosmético '{chosen_id}' pertenece a la capa '{item.layer}', no a '{expected_layer}'."
            )
        if chosen_id not in unlocked:
            raise PermissionError(
                f"El cosmético '{chosen_id}' aún está bloqueado (requiere Nivel {item.required_level})."
            )
        updates[expected_layer] = chosen_id

    if expression is not None:
        updates["expression"] = expression

    return avatar.model_copy(update=updates)