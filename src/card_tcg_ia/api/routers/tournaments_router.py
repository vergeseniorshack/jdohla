# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field

from card_tcg_ia.api.infra.idempotency import (
    MAX_BANLIST_ITEMS,
    MAX_DECK_PAYLOAD_CARDS,
    IdempotencyContext,
    IdempotencyStore,
    get_default_idempotency_store,
    get_idempotency_context,
)
from card_tcg_ia.api.infra.security_guard import (
    AuthenticatedPrincipal,
    assert_actor_matches_principal,
    get_optional_principal,
)
from card_tcg_ia.progression.tournaments_service import (
    GuildKind,
    SupportedTournamentTCG,
    SwissTournamentAndGuildService,
)


class CreateGuildRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    tag: str = Field(min_length=2, max_length=12)
    kind: GuildKind = "clan"
    primary_tcg_id: SupportedTournamentTCG
    owner_user_id: str = Field(min_length=2, max_length=64)
    region: str = Field(default="GLOBAL", max_length=64)
    description: str = Field(default="", max_length=400)


class JoinGuildRequest(BaseModel):
    user_id: str = Field(min_length=2, max_length=64)


class UpdateGuildRoleRequest(BaseModel):
    acting_user_id: str = Field(min_length=2, max_length=64)
    target_user_id: str = Field(min_length=2, max_length=64)
    new_role: Literal["officer", "member"]


class CreateSwissTournamentRequest(BaseModel):
    tcg_id: SupportedTournamentTCG
    name: str = Field(min_length=3, max_length=140)
    organizer_user_id: str = Field(min_length=2, max_length=64)
    guild_id: str | None = None
    format_id: str = Field(default="standard", max_length=64)
    max_players: int = Field(default=32, ge=2, le=512)
    swiss_rounds: int | None = Field(default=None, ge=1, le=15)
    top_cut_size: int = Field(default=0)
    min_deck_size: int | None = Field(default=None, ge=1, le=MAX_DECK_PAYLOAD_CARDS)
    max_deck_size: int | None = Field(default=None, ge=1, le=MAX_DECK_PAYLOAD_CARDS)
    max_copies_per_card: int | None = Field(default=None, ge=1, le=99)
    banned_cards: list[str] = Field(default_factory=list, max_length=MAX_BANLIST_ITEMS)
    rotated_cards: list[str] = Field(default_factory=list, max_length=MAX_BANLIST_ITEMS)


class RegisterTournamentDeckRequest(BaseModel):
    user_id: str = Field(min_length=2, max_length=64)
    deck_cards: list[str] = Field(min_length=1, max_length=MAX_DECK_PAYLOAD_CARDS)
    archetype_name: str = Field(default="Rogue", max_length=120)
    guild_id: str | None = None


class VerifyLockedDeckRequest(BaseModel):
    user_id: str = Field(min_length=2, max_length=64)
    presented_deck_cards: list[str] = Field(min_length=1, max_length=MAX_DECK_PAYLOAD_CARDS)


class DropTournamentPlayerRequest(BaseModel):
    user_id: str = Field(min_length=2, max_length=64)


class ReportPairingResultRequest(BaseModel):
    player1_games: int = Field(ge=0, le=5)
    player2_games: int = Field(ge=0, le=5)
    draws: int = Field(default=0, ge=0, le=5)


def _is_guild_staff(
    service: SwissTournamentAndGuildService,
    guild_id: str | None,
    user_id: str,
) -> bool:
    if not guild_id:
        return False
    try:
        summary = service.get_guild_summary(guild_id)
    except KeyError:
        return False
    for m in summary.get("members", []):
        if m.get("user_id") == user_id and m.get("role") in {"leader", "officer"}:
            return True
    return False


def build_tournaments_router(
    service: SwissTournamentAndGuildService,
    idempotency_store: IdempotencyStore | None = None,
) -> APIRouter:
    router = APIRouter(prefix="/api/v1/tournaments", tags=["guilds-and-swiss-tournaments"])
    idem_store = idempotency_store or get_default_idempotency_store()

    # --- Clanes / Tiendas Locales (LGS) ---

    @router.post("/guilds")
    def create_clan_or_lgs(
        payload: CreateGuildRequest,
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
    ) -> dict[str, Any]:
        assert_actor_matches_principal(
            principal, payload.owner_user_id, action_label="fundar un clan o tienda LGS"
        )
        try:
            return service.create_guild(
                name=payload.name,
                tag=payload.tag,
                kind=payload.kind,
                primary_tcg_id=payload.primary_tcg_id,
                owner_user_id=payload.owner_user_id,
                region=payload.region,
                description=payload.description,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.get("/guilds")
    def list_clans_and_lgs(
        kind: str | None = Query(default=None),
        tcg_id: str | None = Query(default=None),
    ) -> dict[str, Any]:
        items = service.list_guilds(kind=kind, tcg_id=tcg_id)
        return {"count": len(items), "guilds": items}

    @router.get("/guilds/{guild_id}")
    def get_clan_or_lgs_detail(guild_id: str) -> dict[str, Any]:
        try:
            return service.get_guild_summary(guild_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @router.post("/guilds/{guild_id}/join")
    def join_clan_or_lgs(
        guild_id: str,
        payload: JoinGuildRequest,
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
    ) -> dict[str, Any]:
        assert_actor_matches_principal(
            principal, payload.user_id, action_label="unirse a un clan o tienda LGS"
        )
        try:
            return service.join_guild(guild_id, payload.user_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/guilds/{guild_id}/roles")
    def update_clan_member_role(
        guild_id: str,
        payload: UpdateGuildRoleRequest,
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
    ) -> dict[str, Any]:
        assert_actor_matches_principal(
            principal, payload.acting_user_id, action_label="modificar rangos del clan/LGS"
        )
        try:
            return service.update_member_role(
                guild_id,
                acting_user_id=payload.acting_user_id,
                target_user_id=payload.target_user_id,
                new_role=payload.new_role,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    # --- Torneos Suizos + Top Cut + Decklist Lock ---

    @router.post("")
    def create_swiss_tournament(
        payload: CreateSwissTournamentRequest,
        response: Response,
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
        idem_ctx: IdempotencyContext = Depends(get_idempotency_context),
    ) -> dict[str, Any]:
        actor = assert_actor_matches_principal(
            principal, payload.organizer_user_id, action_label="crear un torneo Suizo"
        )
        if principal is not None and payload.guild_id and not principal.is_admin_or_judge:
            if not _is_guild_staff(service, payload.guild_id, principal.user_id):
                raise HTTPException(
                    status_code=403,
                    detail="Solo el líder u oficiales del clan/LGS pueden organizar torneos oficiales en su nombre.",
                )

        def _op() -> dict[str, Any]:
            try:
                trn = service.create_tournament(
                    tcg_id=payload.tcg_id,
                    name=payload.name,
                    organizer_user_id=payload.organizer_user_id,
                    guild_id=payload.guild_id,
                    format_id=payload.format_id,
                    max_players=payload.max_players,
                    swiss_rounds=payload.swiss_rounds,
                    top_cut_size=payload.top_cut_size,
                    min_deck_size=payload.min_deck_size,
                    max_deck_size=payload.max_deck_size,
                    max_copies_per_card=payload.max_copies_per_card,
                    banned_cards=payload.banned_cards,
                    rotated_cards=payload.rotated_cards,
                )
            except KeyError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            return service.get_tournament_overview(trn.tournament_id)

        return idem_store.execute(
            ctx=idem_ctx,
            endpoint_scope="tournaments:create",
            actor_id=actor,
            payload=payload,
            response=response,
            operation=_op,
        )

    @router.get("/{tournament_id}")
    def get_swiss_tournament(tournament_id: str) -> dict[str, Any]:
        try:
            return service.get_tournament_overview(tournament_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @router.post("/{tournament_id}/register")
    def register_player_with_locked_deck(
        tournament_id: str,
        payload: RegisterTournamentDeckRequest,
        response: Response,
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
        idem_ctx: IdempotencyContext = Depends(get_idempotency_context),
    ) -> dict[str, Any]:
        actor = assert_actor_matches_principal(
            principal, payload.user_id, action_label="inscribir mazo en torneo"
        )

        def _op() -> dict[str, Any]:
            try:
                res = service.register_player_with_deck_lock(
                    tournament_id,
                    user_id=payload.user_id,
                    deck_cards=payload.deck_cards,
                    archetype_name=payload.archetype_name,
                    guild_id=payload.guild_id,
                )
            except KeyError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc

            if not res["is_legal"]:
                raise HTTPException(status_code=422, detail=res)
            return res

        return idem_store.execute(
            ctx=idem_ctx,
            endpoint_scope=f"tournaments:register:{tournament_id}",
            actor_id=actor,
            payload=payload,
            response=response,
            operation=_op,
        )

    @router.post("/{tournament_id}/verify-deck")
    def verify_player_locked_deck(
        tournament_id: str, payload: VerifyLockedDeckRequest
    ) -> dict[str, Any]:
        try:
            return service.verify_locked_deck_for_match(
                tournament_id,
                user_id=payload.user_id,
                presented_deck_cards=payload.presented_deck_cards,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/{tournament_id}/drop")
    def drop_tournament_player(
        tournament_id: str,
        payload: DropTournamentPlayerRequest,
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
    ) -> dict[str, Any]:
        if principal is not None and not principal.is_admin_or_judge:
            overview = service.get_tournament_overview(tournament_id)
            is_to = principal.user_id == overview["organizer_user_id"]
            if principal.user_id != payload.user_id and not is_to:
                raise HTTPException(
                    status_code=403,
                    detail="Solo el propio jugador o el organizador del torneo pueden procesar un drop.",
                )
        try:
            return service.drop_player(tournament_id, payload.user_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/{tournament_id}/next-round")
    def start_or_advance_tournament_round(
        tournament_id: str,
        response: Response,
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
        idem_ctx: IdempotencyContext = Depends(get_idempotency_context),
    ) -> dict[str, Any]:
        actor_id = principal.user_id if principal is not None else "anonymous_to"
        if principal is not None and not principal.is_admin_or_judge:
            try:
                overview = service.get_tournament_overview(tournament_id)
            except KeyError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc

            is_organizer = principal.user_id == overview["organizer_user_id"]
            is_staff = _is_guild_staff(service, overview.get("guild_id"), principal.user_id)
            if not (is_organizer or is_staff):
                raise HTTPException(
                    status_code=403,
                    detail="Solo el organizador, oficiales del clan/LGS o jueces pueden avanzar rondas.",
                )

        def _op() -> dict[str, Any]:
            try:
                return service.start_or_advance_round(tournament_id)
            except KeyError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc

        return idem_store.execute(
            ctx=idem_ctx,
            endpoint_scope=f"tournaments:next-round:{tournament_id}",
            actor_id=actor_id,
            payload={"tournament_id": tournament_id},
            response=response,
            operation=_op,
        )

    @router.post("/{tournament_id}/pairings/{pairing_id}/report")
    def report_tournament_pairing_result(
        tournament_id: str,
        pairing_id: str,
        payload: ReportPairingResultRequest,
        response: Response,
        principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
        idem_ctx: IdempotencyContext = Depends(get_idempotency_context),
    ) -> dict[str, Any]:
        actor_id = principal.user_id if principal is not None else "anonymous_reporter"
        if principal is not None and not principal.is_admin_or_judge:
            try:
                overview = service.get_tournament_overview(tournament_id)
            except KeyError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc

            pairing = next(
                (p for p in overview["pairings"] if p["pairing_id"] == pairing_id),
                None,
            )
            if pairing is None:
                raise HTTPException(
                    status_code=404,
                    detail=f"Mesa/pairing '{pairing_id}' no encontrada en '{tournament_id}'.",
                )

            is_organizer = principal.user_id == overview["organizer_user_id"]
            is_staff = _is_guild_staff(service, overview.get("guild_id"), principal.user_id)
            is_table_player = principal.user_id in {
                pairing.get("player1_user_id"),
                pairing.get("player2_user_id"),
            }
            if not (is_organizer or is_staff or is_table_player):
                raise HTTPException(
                    status_code=403,
                    detail="No estás autorizado para reportar el marcador de una mesa ajena.",
                )

        def _op() -> dict[str, Any]:
            try:
                return service.report_match_result_idempotent(
                    tournament_id,
                    pairing_id,
                    player1_games=payload.player1_games,
                    player2_games=payload.player2_games,
                    draws=payload.draws,
                )
            except KeyError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
            except ValueError as exc:
                status_code = 409 if "Conflicto de liquidación" in str(exc) else 400
                raise HTTPException(status_code=status_code, detail=str(exc)) from exc

        return idem_store.execute(
            ctx=idem_ctx,
            endpoint_scope=f"tournaments:report:{tournament_id}:{pairing_id}",
            actor_id=actor_id,
            payload=payload,
            response=response,
            operation=_op,
        )

    @router.get("/{tournament_id}/standings")
    def get_tournament_standings(tournament_id: str) -> dict[str, Any]:
        try:
            standings = service.compute_standings(tournament_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return {
            "tournament_id": tournament_id,
            "count": len(standings),
            "standings": standings,
        }

    @router.get("/{tournament_id}/metagame")
    def get_tournament_metagame_report(tournament_id: str) -> dict[str, Any]:
        try:
            return service.get_metagame_report(tournament_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    return router