# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
﻿from pydantic import BaseModel, Field
from card_tcg_ia.core.events import EventBus, GameEvent


class NarrationLine(BaseModel):
    """Línea narrativa generada a partir de un evento de la partida."""

    event_type: str
    style: str = "shonen_duel"
    headline: str
    body: str
    tags: list[str] = Field(default_factory=list)


_SUMMON_LABELS: dict[str, str] = {
    "normal_summon": "INVOCACIÓN NORMAL",
    "tribute_summon": "INVOCACIÓN AVANZADA",
    "ritual_summon": "INVOCACIÓN DE RITUAL",
    "fusion_summon": "INVOCACIÓN DE FUSIÓN",
    "synchro_summon": "INVOCACIÓN DE SINCRONÍA",
    "xyz_summon": "INVOCACIÓN XYZ",
    "pendulum_summon": "INVOCACIÓN PÉNDULO",
    "link_summon": "INVOCACIÓN DE ENLACE",
}


class AnimeNarrator:
    """Traduce eventos de GameEngine y plugins TCG en anuncios y narración dramática estilo anime."""

    def __init__(self, event_bus: EventBus, style: str = "shonen_duel") -> None:
        self.event_bus = event_bus
        self.style = style
        self.history: list[NarrationLine] = []
        self._register_handlers()

    def _register_handlers(self) -> None:
        for event_type in (
            # Núcleo y Duel Monsters
            "TURN_STARTED",
            "PHASE_CHANGED",
            "CARD_DRAWN",
            "CARD_PLAYED",
            "DECK_EMPTY",
            "TURN_ENDED",
            "DAMAGE_DEALT",
            "GAME_OVER",
            "MONSTER_SUMMONED",
            "CARD_SET",
            "SPELL_TRAP_ACTIVATED",
            "TOKEN_CREATED",
            "EGYPTIAN_GOD_EFFECT",
            "CHAIN_LINK_ADDED",
            "CHAIN_RESOLVED",
            "CARD_EFFECT_RESOLVED",
            "EXTRA_MONSTER_PLACED",
            "PENDULUM_SCALE_SET",
            "XYZ_MATERIAL_DETACHED",
            "POSITION_CHANGED",
            "PHASE_TRIGGER_ACTIVATED",
            "BATTLE_TRIGGER_ACTIVATED",
            # Pokémon TCG
            "MULLIGAN_DECLARED",
            "OPENING_SETUP_READY",
            "POKEMON_PLAYED",
            "POKEMON_EVOLVED",
            "ENERGY_ATTACHED",
            "TRAINER_PLAYED",
            "TOOL_ATTACHED",
            "ABILITY_USED",
            "POKEMON_RETREATED",
            "POKEMON_ATTACKED",
            "POKEMON_KNOCKED_OUT",
            "PRIZE_TAKEN",
            "SPECIAL_CONDITION_DAMAGE",
            "CONFUSION_SELF_DAMAGE",
            # Magic: The Gathering
            "magic_game_initialized",
            "magic_mana_added",
            "magic_stack_pushed",
            "magic_stack_resolved",
            "magic_phase_advanced",
            "magic_priority_passed",
            "magic_attackers_declared",
            "magic_blockers_declared",
            "magic_combat_resolved",
        ):
            self.event_bus.subscribe(event_type, self._handle_event)

    def _handle_event(self, event: GameEvent) -> None:
        line = self.narrate(event)
        self.history.append(line)

    def narrate(self, event: GameEvent) -> NarrationLine:
        actor = event.payload.get("actor_name") or event.actor_id or "El jugador"
        payload = event.payload

        if event.event_type == "GAME_OVER":
            winner_id = payload.get("winner_id", actor)
            loser_id = payload.get("loser_id", "el rival")
            reason = str(payload.get("reason", "lp_zero"))
            if reason == "all_prizes_taken":
                body = f"¡{winner_id} toma su última Carta de Premio y conquista el combate Pokémon contra {loser_id}!"
                headline = "¡COMBATE POKÉMON DECIDIDO!"
            elif reason == "no_pokemon_in_play":
                body = f"{loser_id} se queda sin Pokémon en combate. ¡{winner_id} se lleva la victoria!"
                headline = "¡COMBATE POKÉMON DECIDIDO!"
            elif reason == "deck_out":
                body = f"{loser_id} no puede robar al inicio del turno. ¡{winner_id} gana por agotamiento de mazo!"
                headline = "¡VICTORIA POR DECK-OUT!"
            else:
                body = f"Los LP de {loser_id} llegan a 0. ¡{winner_id} se alza con la victoria!"
                headline = "¡DUELO DECIDIDO!"
            return NarrationLine(
                event_type=event.event_type,
                style=self.style,
                headline=headline,
                body=body,
                tags=["fin", "victoria", reason],
            )

        # --- Eventos de Magic: The Gathering ---
        if event.event_type == "magic_game_initialized":
            phase = str(payload.get("phase", "beginning")).upper()
            step = str(payload.get("step", "untap")).upper()
            return NarrationLine(
                event_type=event.event_type,
                style=self.style,
                headline="¡DUELO DE PLANESWALKERS INICIADO!",
                body=f"Las líneas ley despiertan en {phase} ({step}). ¡{actor} toma la prioridad inicial!",
                tags=["magic", "setup"],
            )

        if event.event_type == "magic_mana_added":
            pid = payload.get("player_id", actor)
            mana = payload.get("mana") or {}
            mana_desc = ", ".join(f"{amt}{col}" for col, amt in mana.items() if amt > 0) or "maná"
            return NarrationLine(
                event_type=event.event_type,
                style=self.style,
                headline="¡CANALIZACIÓN DE MANÁ!",
                body=f"{pid} extrae energía de la tierra y añade {mana_desc} a su reserva de maná.",
                tags=["magic", "mana"],
            )

        if event.event_type == "magic_stack_pushed":
            name = payload.get("name", "un hechizo")
            kind = str(payload.get("kind", "spell")).upper()
            depth = payload.get("stack_depth", 1)
            ctrl = payload.get("controller_id", actor)
            return NarrationLine(
                event_type=event.event_type,
                style=self.style,
                headline=f"¡A LA PILA ({kind}) — NIVEL {depth}!",
                body=f"¡{ctrl} lanza {name} a la Pila! ¿Habrá respuesta antes de que se resuelva?",
                tags=["magic", "stack"],
            )

        if event.event_type == "magic_stack_resolved":
            name = payload.get("name", "el hechizo")
            rem = payload.get("remaining_stack", 0)
            return NarrationLine(
                event_type=event.event_type,
                style=self.style,
                headline=f"¡SE RESUELVE {str(name).upper()}!",
                body=f"{name} se resuelve desde el tope de la Pila (elementos restantes en pila: {rem}).",
                tags=["magic", "resolucion"],
            )

        if event.event_type == "magic_phase_advanced":
            turn = payload.get("turn", "?")
            phase = str(payload.get("phase", "")).upper()
            step = str(payload.get("step", "")).upper()
            active = payload.get("active_player_id", actor)
            return NarrationLine(
                event_type=event.event_type,
                style=self.style,
                headline=f"TURNO {turn} — {phase} ({step})",
                body=f"La reserva de maná se disipa y la partida avanza a {phase} con prioridad para {active}.",
                tags=["magic", "fase"],
            )
        if event.event_type == "magic_priority_passed":
            pid = payload.get("player_id", actor)
            nxt = payload.get("next_priority_player_id", "el rival")
            all_passed = bool(payload.get("all_passed", False))
            estado = "todos pasaron y se resuelve la pila" if all_passed else f"prioridad pasa a {nxt}"
            return NarrationLine(
                event_type=event.event_type,
                style=self.style,
                headline="¡PASE DE PRIORIDAD!",
                body=f"{pid} cede la prioridad ({estado}).",
                tags=["magic", "prioridad"],
            )

        if event.event_type == "magic_attackers_declared":
            atkers = payload.get("attacker_ids") or []
            active = payload.get("active_player_id", actor)
            lista = ", ".join(str(x) for x in atkers) if atkers else "ninguna criatura"
            return NarrationLine(
                event_type=event.event_type,
                style=self.style,
                headline="¡DECLARACIÓN DE ATACANTES!",
                body=f"¡{active} lanza al ataque a: {lista}!",
                tags=["magic", "combate", "atacantes"],
            )

        if event.event_type == "magic_blockers_declared":
            blk_map = payload.get("blockers") or {}
            total_blk = sum(len(v) for v in blk_map.values() if isinstance(v, list))
            return NarrationLine(
                event_type=event.event_type,
                style=self.style,
                headline="¡DECLARACIÓN DE BLOQUEADORES!",
                body=f"La defensa se organiza en el campo con {total_blk} bloqueador(es) asignado(s).",
                tags=["magic", "combate", "bloqueadores"],
            )

        if event.event_type == "magic_combat_resolved":
            dmg_map = payload.get("damage_to_defenders") or {}
            destroyed = payload.get("destroyed_card_ids") or []
            dmg_txt = ", ".join(f"{k}: {v} daño" for k, v in dmg_map.items() if v > 0) or "sin daño directo a vidas"
            dest_txt = f" Criaturas destruidas: {len(destroyed)}." if destroyed else ""
            return NarrationLine(
                event_type=event.event_type,
                style=self.style,
                headline="¡DAÑO DE COMBATE RESUELTO!",
                body=f"Choque resuelto ({dmg_txt}).{dest_txt}",
                tags=["magic", "combate", "resolucion"],
            )

        # --- Eventos de Pokémon TCG ---
        if event.event_type == "MULLIGAN_DECLARED":
            count = payload.get("mulligans", 1)
            return NarrationLine(
                event_type=event.event_type,
                style=self.style,
                headline="¡MULLIGAN EN MANO INICIAL!",
                body=f"{actor} no encontró Pokémon Básicos y baraja una nueva mano inicial (Mulligan #{count}).",
                tags=["pokemon", "setup"],
            )

        if event.event_type == "OPENING_SETUP_READY":
            prizes = payload.get("prizes_count", 6)
            return NarrationLine(
                event_type=event.event_type,
                style=self.style,
                headline="¡PREPARACIÓN DE COMBATE LISTA!",
                body=f"{actor} despliega su mano inicial y coloca {prizes} Cartas de Premio en la arena.",
                tags=["pokemon", "setup"],
            )

        if event.event_type == "POKEMON_PLAYED":
            cname = payload.get("card_name", "un Pokémon")
            zone = " el Puesto Activo" if payload.get("to_zone") == "active" else " la Banca"
            return NarrationLine(
                event_type=event.event_type,
                style=self.style,
                headline=f"¡{cname.upper()} ENTRA AL CAMPO!",
                body=f"¡Adelante! {actor} envía a {cname} hacia{zone}.",
                tags=["pokemon", "entrada"],
            )

        if event.event_type == "POKEMON_EVOLVED":
            base_name = payload.get("from_pokemon", "su Pokémon")
            evo_name = payload.get("to_pokemon", "su evolución")
            return NarrationLine(
                event_type=event.event_type,
                style=self.style,
                headline=f"¡EVOLUCIÓN A {evo_name.upper()}!",
                body=f"¡Un resplandor envuelve a {base_name}! {actor} lo evoluciona en {evo_name}.",
                tags=["pokemon", "evolucion"],
            )

        if event.event_type == "ENERGY_ATTACHED":
            etype = str(payload.get("energy_type", "básica")).upper()
            target = payload.get("target_pokemon_name", "su Pokémon")
            return NarrationLine(
                event_type=event.event_type,
                style=self.style,
                headline=f"¡ENERGÍA {etype} UNIDA!",
                body=f"{actor} carga energía {etype} sobre {target}, preparando su próximo movimiento.",
                tags=["pokemon", "energia"],
            )

        if event.event_type == "TRAINER_PLAYED":
            cname = payload.get("card_name", "una carta de Entrenador")
            subtype = str(payload.get("subtype", "item")).upper()
            return NarrationLine(
                event_type=event.event_type,
                style=self.style,
                headline=f"¡ENTRENADOR ({subtype}): {cname.upper()}!",
                body=f"{actor} juega {cname} para cambiar el ritmo estratégico del combate.",
                tags=["pokemon", "entrenador"],
            )

        if event.event_type == "TOOL_ATTACHED":
            tname = payload.get("tool_name", "una Herramienta")
            target = payload.get("target_pokemon_name", "su Pokémon")
            return NarrationLine(
                event_type=event.event_type,
                style=self.style,
                headline="¡HERRAMIENTA EQUIPADA!",
                body=f"{actor} equipa {tname} a {target} reforzando sus capacidades.",
                tags=["pokemon", "herramienta"],
            )

        if event.event_type == "ABILITY_USED":
            mon = payload.get("pokemon_name", "El Pokémon")
            ab_name = payload.get("ability_name", "su Habilidad")
            return NarrationLine(
                event_type=event.event_type,
                style=self.style,
                headline=f"¡HABILIDAD: {ab_name.upper()}!",
                body=f"¡{mon} desata su habilidad '{ab_name}' bajo las órdenes de {actor}!",
                tags=["pokemon", "habilidad"],
            )

        if event.event_type == "POKEMON_RETREATED":
            old_mon = payload.get("retreated_pokemon", "su Pokémon")
            new_mon = payload.get("new_active_pokemon", "su relevo")
            return NarrationLine(
                event_type=event.event_type,
                style=self.style,
                headline="¡CAMBIO EN EL PUESTO ACTIVO!",
                body=f"{actor} retira a {old_mon} a la Banca y envía al frente a {new_mon}.",
                tags=["pokemon", "retirada"],
            )

        if event.event_type == "POKEMON_ATTACKED":
            attacker = payload.get("attacker", "El Pokémon")
            atk_name = payload.get("attack_name", "Ataque")
            defender = payload.get("defender", "el rival")
            dmg = payload.get("damage", 0)
            return NarrationLine(
                event_type=event.event_type,
                style=self.style,
                headline=f"¡{attacker.upper()} USA {atk_name.upper()}!",
                body=f"¡Impacto directo sobre {defender} por {dmg} puntos de daño!",
                tags=["pokemon", "ataque"],
            )

        if event.event_type == "POKEMON_KNOCKED_OUT":
            mon = payload.get("pokemon_name", "El Pokémon")
            pval = payload.get("prize_value", 1)
            return NarrationLine(
                event_type=event.event_type,
                style=self.style,
                headline=f"¡{mon.upper()} FUERA DE COMBATE!",
                body=f"¡{mon} cae debilitado! {actor} tiene derecho a tomar {pval} Carta(s) de Premio.",
                tags=["pokemon", "ko"],
            )

        if event.event_type == "PRIZE_TAKEN":
            rem = payload.get("prizes_remaining", "?")
            return NarrationLine(
                event_type=event.event_type,
                style=self.style,
                headline="¡CARTA DE PREMIO TOMADA!",
                body=f"{actor} reclama su premio. ¡Le quedan {rem} premio(s) para ganar!",
                tags=["pokemon", "premio"],
            )

        if event.event_type == "SPECIAL_CONDITION_DAMAGE":
            mon = payload.get("pokemon", "El Pokémon")
            dmg = payload.get("damage", 0)
            return NarrationLine(
                event_type=event.event_type,
                style=self.style,
                headline="¡CHEQUEO POKÉMON!",
                body=f"Las Condiciones Especiales afectan a {mon} por {dmg} de daño entre turnos.",
                tags=["pokemon", "condicion_especial"],
            )

        if event.event_type == "CONFUSION_SELF_DAMAGE":
            mon = payload.get("pokemon", "El Pokémon")
            dmg = payload.get("damage", 30)
            return NarrationLine(
                event_type=event.event_type,
                style=self.style,
                headline="¡CONFUSIÓN EN PLENO ATAQUE!",
                body=f"¡Está tan confundido que {mon} falla y se hiere a sí mismo por {dmg} de daño!",
                tags=["pokemon", "confusion"],
            )

        # --- Eventos de Duel Monsters y Motor Base ---
        if event.event_type == "TOKEN_CREATED":
            card_name = payload.get("card_name", "una Ficha")
            position = payload.get("position", "ATK")
            return NarrationLine(
                event_type=event.event_type,
                style=self.style,
                headline="¡FICHA INVOCADA!",
                body=f"{actor} materializa {card_name} en posición {position}.",
                tags=["token", "ficha"],
            )

        if event.event_type == "EGYPTIAN_GOD_EFFECT":
            card_name = payload.get("card_name", "un Dios Egipcio")
            effect = payload.get("effect", "divine_power")
            return NarrationLine(
                event_type=event.event_type,
                style=self.style,
                headline="¡PODER DIVINO EGIPCIO!",
                body=f"El cielo resuena: {card_name} desata {effect} sobre el duelo.",
                tags=["dios_egipcio", "divino"],
            )

        if event.event_type == "CHAIN_LINK_ADDED":
            link_num = payload.get("chain_link", 1)
            card_name = payload.get("card_name", "un efecto")
            speed = payload.get("spell_speed", 1)
            return NarrationLine(
                event_type=event.event_type,
                style=self.style,
                headline=f"¡ESLABÓN DE CADENA {link_num}!",
                body=f"¡Respuesta inmediata! {actor} encadena {card_name} (Spell Speed {speed}).",
                tags=["cadena", "respuesta"],
            )

        if event.event_type == "CHAIN_RESOLVED":
            count = payload.get("resolved_count", 0)
            return NarrationLine(
                event_type=event.event_type,
                style=self.style,
                headline="¡RESOLUCIÓN DE CADENA!",
                body=f"La secuencia inversa concluye tras resolver {count} eslabón(es) en el campo.",
                tags=["cadena", "resolucion"],
            )

        if event.event_type == "CARD_EFFECT_RESOLVED":
            card_name = payload.get("card_name", "una carta")
            effect_key = payload.get("effect_key", "efecto")
            return NarrationLine(
                event_type=event.event_type,
                style=self.style,
                headline="¡EFECTO RESUELTO!",
                body=f"El poder de {card_name} ({effect_key}) se manifiesta a favor de {actor}.",
                tags=["efecto", "resolucion"],
            )

        if event.event_type == "EXTRA_MONSTER_PLACED":
            card_name = payload.get("card_name", "un monstruo del Deck Extra")
            return NarrationLine(
                event_type=event.event_type,
                style=self.style,
                headline="¡ZONA DE MONSTRUOS EXTRA!",
                body=f"{actor} posiciona a {card_name} en la Zona de Monstruos Extra.",
                tags=["extra_zone", "invocacion"],
            )

        if event.event_type == "PENDULUM_SCALE_SET":
            card_name = payload.get("card_name", "un monstruo Péndulo")
            side = "izquierda" if payload.get("side") == "left" else "derecha"
            scale = payload.get("scale", "?")
            return NarrationLine(
                event_type=event.event_type,
                style=self.style,
                headline=f"¡ESCALA DE PÉNDULO {scale}!",
                body=f"¡El péndulo oscila! {actor} fija a {card_name} en la escala {side} (Escala {scale}).",
                tags=["pendulo", "escala"],
            )

        if event.event_type == "XYZ_MATERIAL_DETACHED":
            xyz_name = payload.get("xyz_card_name", "su monstruo Xyz")
            mat_name = payload.get("material_name", "un material")
            rem = payload.get("remaining_materials", 0)
            return NarrationLine(
                event_type=event.event_type,
                style=self.style,
                headline="¡MATERIAL XYZ DESACOPLADO!",
                body=f"{actor} desacopla {mat_name} de {xyz_name} para liberar su habilidad (restantes: {rem}).",
                tags=["xyz", "material"],
            )

        if event.event_type == "POSITION_CHANGED":
            card_name = payload.get("card_name", "su monstruo")
            from_pos = payload.get("from_position", "ATK")
            to_pos = payload.get("to_position", "DEF")
            return NarrationLine(
                event_type=event.event_type,
                style=self.style,
                headline=f"¡CAMBIO A POSICIÓN {to_pos}!",
                body=f"{actor} cambia tácticamente a {card_name} de {from_pos} a {to_pos}.",
                tags=["posicion", "tactica"],
            )

        if event.event_type == "PHASE_TRIGGER_ACTIVATED":
            card_name = payload.get("card_name", "una carta")
            phase = str(payload.get("phase", "")).upper()
            return NarrationLine(
                event_type=event.event_type,
                style=self.style,
                headline=f"¡EFECTO DE FASE ({phase})!",
                body=f"Al entrar en {phase}, el efecto latente de {card_name} se dispara para {actor}.",
                tags=["trigger", "fase"],
            )

        if event.event_type == "BATTLE_TRIGGER_ACTIVATED":
            card_name = payload.get("card_name", "un monstruo")
            step = str(payload.get("step", "combate")).upper()
            return NarrationLine(
                event_type=event.event_type,
                style=self.style,
                headline=f"¡DISPARADOR DE BATALLA ({step})!",
                body=f"En pleno choque ({step}), {card_name} activa su habilidad de combate.",
                tags=["trigger", "combate"],
            )

        if event.event_type == "CARD_SET":
            card_name = payload.get("card_name", "una carta")
            to_zone = payload.get("zone_label") or payload.get("to_zone", "zona de magias y trampas")
            return NarrationLine(
                event_type=event.event_type,
                style=self.style,
                headline="¡CARTA COLOCADA BOCA ABAJO!",
                body=f"{actor} coloca {card_name} boca abajo en {to_zone}.",
                tags=["colocacion", "sigilo"],
            )

        if event.event_type == "SPELL_TRAP_ACTIVATED":
            card_name = payload.get("card_name", "una carta")
            subtype = str(payload.get("card_subtype", "normal")).upper()
            kind_label = "MÁGICA" if payload.get("card_type") == "spell" else "TRAMPA"
            to_zone = payload.get("zone_label") or payload.get("to_zone", "cementerio")
            return NarrationLine(
                event_type=event.event_type,
                style=self.style,
                headline=f"¡ACTIVACIÓN {kind_label} ({subtype})!",
                body=f"{actor} activa {card_name} y su efecto resuelve hacia {to_zone}.",
                tags=["magia_trampa", "efecto"],
            )

        if event.event_type == "MONSTER_SUMMONED":
            card_name = payload.get("card_name", "un monstruo")
            summon_type = str(payload.get("summon_type", "normal_summon"))
            headline = f"¡{_SUMMON_LABELS.get(summon_type, summon_type.upper())}!"
            position = payload.get("position", "ATK")
            tributes = payload.get("tributes") or []
            tribute_text = f" Tributando a {', '.join(tributes)}." if tributes else ""
            return NarrationLine(
                event_type=event.event_type,
                style=self.style,
                headline=headline,
                body=f"{actor} invoca a {card_name} en posición {position}.{tribute_text}",
                tags=["invocacion", summon_type],
            )

        if event.event_type == "TURN_STARTED":
            turn = payload.get("turn", "?")
            phase = str(payload.get("phase_label") or payload.get("phase", "")).upper()
            return NarrationLine(
                event_type=event.event_type,
                style=self.style,
                headline=f"TURNO {turn} — FASE {phase}",
                body=f"El aire vibra en la arena: {actor} asume el control y el duelo entra en su siguiente acto.",
                tags=["turno", "tension"],
            )

        if event.event_type == "PHASE_CHANGED":
            phase_label = payload.get("phase_label") or str(payload.get("to_phase", "")).upper()
            return NarrationLine(
                event_type=event.event_type,
                style=self.style,
                headline=f"CAMBIO DE FASE: {str(phase_label).upper()}",
                body=f"La tensión sube: {actor} avanza hacia {phase_label} con la mirada fija en su objetivo.",
                tags=["fase", "ritmo"],
            )

        if event.event_type == "CARD_DRAWN":
            card_name = payload.get("card_name", "una carta misteriosa")
            return NarrationLine(
                event_type=event.event_type,
                style=self.style,
                headline="¡ROBO DECISIVO!",
                body=f"Con determinación, {actor} extrae {card_name} del mazo. ¿Será la carta que cambie el destino?",
                tags=["robo", "climax"],
            )

        if event.event_type == "CARD_PLAYED":
            card_name = payload.get("card_name", "una carta")
            to_zone = payload.get("zone_label") or payload.get("to_zone", "campo")
            return NarrationLine(
                event_type=event.event_type,
                style=self.style,
                headline=f"¡ENTRADA EN {str(to_zone).upper()}!",
                body=f"¡Un destello recorre el tablero! {actor} despliega {card_name} en {to_zone} y sacude el combate.",
                tags=["jugada", "impacto"],
            )

        if event.event_type == "DECK_EMPTY":
            return NarrationLine(
                event_type=event.event_type,
                style=self.style,
                headline="¡SIN CARTAS EN EL MAZO!",
                body=f"El mazo de {actor} ha quedado vacío; cada decisión ahora pesa como un abismo.",
                tags=["limite", "dramatico"],
            )

        if event.event_type == "DAMAGE_DEALT":
            card_name = payload.get("card_name", "su carta")
            defender_card_name = payload.get("defender_card_name")
            destroyed_cards = payload.get("destroyed_cards") or []
            damage = payload.get("damage", 0)
            remaining_lp = payload.get("remaining_lp", "?")

            extra = ""
            if destroyed_cards:
                extra = f" Cartas destruidas: {', '.join(destroyed_cards)}."
            elif defender_card_name:
                extra = f" Enfrentó a {defender_card_name}."

            return NarrationLine(
                event_type=event.event_type,
                style=self.style,
                headline=f"¡IMPACTO DE {damage} PTS!",
                body=f"{actor} ataca con {card_name}, causando {damage} de daño.{extra} LP restantes: {remaining_lp}.",
                tags=["combate", "dano"],
            )

        return NarrationLine(
            event_type=event.event_type,
            style=self.style,
            headline="FIN DE TURNO",
            body=f"{actor} cierra su movimiento por ahora, pero la batalla está lejos de terminar.",
            tags=["cierre"],
        )