# free signals: https://194-242-56-10.sslip.io/m/gh
﻿from __future__ import annotations

import copy
import os
import re
import threading
import time
import uuid
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from card_tcg_ia import __version__
from card_tcg_ia.ai.assist_context import build_assist_payload
from card_tcg_ia.ai.narrator import AnimeNarrator, NarrationLine
from card_tcg_ia.ai.strategist import HeuristicStrategist
from card_tcg_ia.ai.training_mentor import (
    RedisTrainingSessionStore,
    TrainingMentorService,
)
from card_tcg_ia.api.container import (
    build_platform_services,
    issue_social_access_token,
)
from card_tcg_ia.api.infra.ai_security import (
    AIQuotaTracker,
    MAX_CATALOG_CARDS_BATCH,
    MAX_CATALOG_RULES_BATCH,
    MAX_CATALOG_SETS_BATCH,
    sanitize_untrusted_prompt_text,
    validate_catalog_sync_payload,
    verify_mcp_bridge_request,
)
from card_tcg_ia.api.infra.security_guard import (
    AuthenticatedPrincipal,
    get_optional_principal,
)
from card_tcg_ia.api.infra.session_store import DuelSessionStore
from card_tcg_ia.api.routers import social_router, worlds_router
from card_tcg_ia.api.routers.ai_router import build_ai_router
from card_tcg_ia.api.routers.auth_router import router as auth_router
from card_tcg_ia.api.routers.deck_lab_router import build_deck_lab_router
from card_tcg_ia.api.routers.draft_router import build_draft_router
from card_tcg_ia.api.routers.duels_router import CreateDuelRequest, build_duels_router
from card_tcg_ia.api.routers.economy_router import build_economy_router
from card_tcg_ia.api.routers.magic import (
    magic_economy_router,
    magic_matchmaking_router,
    magic_progression_router,
)
from card_tcg_ia.api.routers.mcp_secure_router import build_mcp_secure_router
from card_tcg_ia.api.routers.menus_router import build_menus_router
from card_tcg_ia.api.routers.narrative_router import build_narrative_router
from card_tcg_ia.api.routers.p2p_exchange_router import build_p2p_exchange_router
from card_tcg_ia.api.routers.pokemon import (
    pokemon_economy_router,
    pokemon_matchmaking_router,
    pokemon_progression_router,
)
from card_tcg_ia.api.routers.replays_router import build_replays_router
from card_tcg_ia.api.routers.settings_router import build_settings_router
from card_tcg_ia.api.routers.social_auth_router import build_social_auth_router
from card_tcg_ia.api.routers.tournaments_router import build_tournaments_router
from card_tcg_ia.api.routers.training_router import build_training_router
from card_tcg_ia.api.routers.ygo import (
    ygo_economy_router,
    ygo_matchmaking_router,
    ygo_progression_router,
)
from card_tcg_ia.catalogs.redis_cache import invalidate_tcg_catalog_cache
from card_tcg_ia.catalogs.sync_pipeline import AutoCatalogSyncPipeline, CatalogSnapshot
from card_tcg_ia.config import get_settings
from card_tcg_ia.core.events import EventBus
from card_tcg_ia.core.models import GameState
from card_tcg_ia.core.replays import ReplaySnapshotStore, TurnSnapshotRecord
from card_tcg_ia.economy.currency_service import MultiTCGCurrencyAndPaymentService
from card_tcg_ia.economy.store_service import VirtualStoreService
from card_tcg_ia.main import (
    PLUGINS,
    _create_tcg_state,
    evaluate_plugin_victory,
    step_plugin_turn,
)
from card_tcg_ia.plugins.duel_monsters.ygoprodeck_client import YGOProDeckClient
from card_tcg_ia.plugins.magic.scryfall_client import ScryfallCatalogClient
from card_tcg_ia.plugins.pokemon.catalog import PokemonCatalogClient
from card_tcg_ia.progression.deck_lab import DeckLaboratoryService
from card_tcg_ia.progression.draft_service import DraftAndFormatService
from card_tcg_ia.progression.postgres_world_repository import PostgresWorldRepository
from card_tcg_ia.progression.tournaments_service import SwissTournamentAndGuildService
from card_tcg_ia.social.p2p_exchange import P2PExchangeService

settings = get_settings()
SESSION_STORE = DuelSessionStore(settings=settings)
WORLD_REPO = PostgresWorldRepository(dsn=SESSION_STORE.pg_dsn)
REPLAY_STORE = ReplaySnapshotStore(dsn=SESSION_STORE.pg_dsn)
DRAFT_SERVICE = DraftAndFormatService(dsn=SESSION_STORE.pg_dsn)
P2P_EXCHANGE_SERVICE = P2PExchangeService(dsn=SESSION_STORE.pg_dsn)
DECK_LAB_SERVICE = DeckLaboratoryService(redis_url=SESSION_STORE.settings.redis_url)
TOURNAMENTS_SERVICE = SwissTournamentAndGuildService(
    dsn=SESSION_STORE.pg_dsn,
    world_repo=WORLD_REPO,
)
AI_QUOTA_TRACKER = AIQuotaTracker()
CATALOG_SYNC_PIPELINE = AutoCatalogSyncPipeline(cache_invalidator=invalidate_tcg_catalog_cache)
CURRENCY_SERVICE = MultiTCGCurrencyAndPaymentService(dsn=SESSION_STORE.pg_dsn)
STORE_SERVICE = VirtualStoreService(
    currency_service=CURRENCY_SERVICE,
    p2p_exchange_service=P2P_EXCHANGE_SERVICE,
    dsn=SESSION_STORE.pg_dsn,
)
(
    _REDIS_CLIENT,
    SETTINGS_STORE,
    SOCIAL_AUTH_SERVICE,
    MENUS_SERVICE,
    NARRATIVE_SERVICE,
) = build_platform_services(SESSION_STORE)


def _build_training_session_store() -> RedisTrainingSessionStore | None:
    redis_url = (
        os.getenv("REDIS_URL", "").strip()
        or str(getattr(SESSION_STORE.settings, "redis_url", "") or "").strip()
    )
    if not redis_url:
        return None
    try:
        import redis as _redis_lib

        client = _redis_lib.Redis.from_url(redis_url, decode_responses=True)
        client.ping()
        return RedisTrainingSessionStore(client)
    except Exception:
        return None


TRAINING_MENTOR_SERVICE = TrainingMentorService(
    quota_tracker=AI_QUOTA_TRACKER,
    world_repo=WORLD_REPO,
    session_store=_build_training_session_store(),
)


def _resolve_cors_origins() -> list[str]:
    env_origins = (
        os.getenv("CORS_ALLOWED_ORIGINS", "").strip()
        or os.getenv("CORS_ALLOW_ORIGINS", "").strip()
    )
    if env_origins:
        return [o.strip() for o in env_origins.split(",") if o.strip()]
    return [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]


class _SlidingWindowRateLimiter:
    """Rate limiter en memoria thread-safe por ventana deslizante (Fase D)."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._buckets: dict[str, list[float]] = {}

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()

    def allow(self, key: str, *, max_requests: int, window_seconds: float) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            timestamps = [t for t in self._buckets.get(key, []) if t > cutoff]
            if len(timestamps) >= max_requests:
                retry_after = max(1, int(timestamps[0] + window_seconds - now) + 1)
                self._buckets[key] = timestamps
                return False, retry_after
            timestamps.append(now)
            self._buckets[key] = timestamps
            return True, 0


RATE_LIMITER = _SlidingWindowRateLimiter()

app = FastAPI(
    title="Card TCG IA — Multi-TCG API",
    version=__version__,
    description=(
        "API REST para simulación de duelos, persistencia PostgreSQL/Redis, "
        "copiloto táctico Multi-IA/MCP y sincronización de catálogos Multi-TCG."
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_resolve_cors_origins(),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "Idempotency-Key",
        "X-MCP-Bridge-Token",
        "X-User-Id",
    ],
)

_AI_DUEL_PATH_RE = re.compile(r"^/api/v1/(?:ai/duels|duels)/([^/]+)")


def _apply_security_headers(response: JSONResponse | Any, path: str) -> Any:
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    if (
        path.startswith("/api/v1/auth")
        or path.startswith("/api/v1/social/exchange")
        or path.startswith("/api/v1/economy")
    ):
        response.headers.setdefault("Cache-Control", "no-store, no-cache, must-revalidate")
    if os.getenv("APP_ENV", "development").strip().lower() in {"production", "prod", "staging"}:
        response.headers.setdefault(
            "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
        )
    return response


def _should_apply_rate_limit(request: Request, client_ip: str) -> bool:
    if os.getenv("RATE_LIMIT_ENABLED", "true").strip().lower() in {"0", "false", "no"}:
        return False
    force_hdr = (request.headers.get("x-enforce-rate-limit") or "").strip().lower() in {
        "1",
        "true",
        "yes",
    }
    force_env = os.getenv("RATE_LIMIT_FORCE_IN_TESTS", "").strip().lower() in {
        "1",
        "true",
        "yes",
    }
    if client_ip == "testclient" and not (force_hdr or force_env):
        return False
    return True


def _should_enforce_root_jsonrpc_mcp_auth(request: Request) -> bool:
    app_env = os.getenv("APP_ENV", "development").strip().lower()
    if app_env in {"production", "prod", "staging"}:
        return True
    if os.getenv("MCP_BRIDGE_TOKEN", "").strip():
        return True
    if request.headers.get("x-mcp-bridge-token"):
        return True
    if (request.headers.get("x-enforce-mcp-auth") or "").strip().lower() in {"1", "true", "yes"}:
        return True
    return False


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    request_id = uuid.uuid4().hex[:12]
    resp = JSONResponse(
        status_code=500,
        content={
            "detail": "Error interno del servidor.",
            "request_id": request_id,
        },
    )
    return _apply_security_headers(resp, request.url.path)


@app.middleware("http")
async def enforce_perimeter_ai_and_mcp_middleware(request: Request, call_next: Any) -> Any:
    path = request.url.path
    client_ip = request.client.host if request.client else "unknown"

    if _should_apply_rate_limit(request, client_ip):
        custom_bucket = request.headers.get("x-rate-limit-bucket") or client_ip
        if path.startswith("/api/v1/auth"):
            max_req = int(os.getenv("RATE_LIMIT_AUTH_PER_MIN", "30"))
            allowed, retry_after = RATE_LIMITER.allow(
                f"auth:{custom_bucket}", max_requests=max_req, window_seconds=60.0
            )
        elif "/catalogs/" in path and path.endswith("/sync"):
            max_req = int(os.getenv("RATE_LIMIT_SYNC_PER_MIN", "10"))
            allowed, retry_after = RATE_LIMITER.allow(
                f"sync:{custom_bucket}", max_requests=max_req, window_seconds=60.0
            )
        else:
            max_req = int(os.getenv("RATE_LIMIT_API_PER_MIN", "240"))
            allowed, retry_after = RATE_LIMITER.allow(
                f"api:{custom_bucket}", max_requests=max_req, window_seconds=60.0
            )

        if not allowed:
            resp = JSONResponse(
                status_code=429,
                content={"detail": "Demasiadas solicitudes; reintenta más tarde."},
                headers={"Retry-After": str(retry_after)},
            )
            return _apply_security_headers(resp, path)

    if path.startswith("/api/v1/ai/mcp/"):
        try:
            verify_mcp_bridge_request(
                request,
                x_mcp_bridge_token=request.headers.get("x-mcp-bridge-token"),
                authorization=request.headers.get("authorization"),
            )
        except HTTPException as exc:
            resp = JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
            return _apply_security_headers(resp, path)
    elif path == "/api/v1/ai/mcp" and _should_enforce_root_jsonrpc_mcp_auth(request):
        try:
            verify_mcp_bridge_request(
                request,
                x_mcp_bridge_token=request.headers.get("x-mcp-bridge-token"),
                authorization=request.headers.get("authorization"),
            )
        except HTTPException as exc:
            resp = JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
            return _apply_security_headers(resp, path)

    elif request.method == "POST" and (
        (path.startswith("/api/v1/ai/") and not path.startswith("/api/v1/ai/mcp"))
        or path.endswith("/ai/assist")
    ):
        match = _AI_DUEL_PATH_RE.match(path)
        scope_key = f"duel:{match.group(1)}" if match else f"ai_path:{path}"
        try:
            AI_QUOTA_TRACKER.check_and_consume(scope_key)
        except HTTPException as exc:
            resp = JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
            return _apply_security_headers(resp, path)

    response = await call_next(request)
    return _apply_security_headers(response, path)


class SyncCatalogRequest(BaseModel):
    force_refresh: bool = True
    source_version: str = Field(default="latest", max_length=64)
    sets: list[dict[str, Any]] = Field(
        default_factory=list, max_length=MAX_CATALOG_SETS_BATCH
    )
    cards: list[dict[str, Any]] = Field(
        default_factory=list, max_length=MAX_CATALOG_CARDS_BATCH
    )
    legality_rules: list[dict[str, Any]] = Field(
        default_factory=list, max_length=MAX_CATALOG_RULES_BATCH
    )


_ACTIVE_SESSIONS: dict[str, dict[str, Any]] = {}


def _supported_tcgs_list() -> list[str]:
    return [k for k in PLUGINS.keys() if k != "generic"]


def _instantiate_plugin(entry: Any) -> Any:
    """Soporta tanto entradas registradas como clase como instancias ya creadas (ej. PokemonTCGPlugin)."""
    return entry() if callable(entry) else entry


def _serialize_narration(lines: list[Any]) -> list[Any]:
    return [line.model_dump(mode="json") if hasattr(line, "model_dump") else line for line in lines]


def _check_infrastructure() -> dict[str, str]:
    status = {"postgres": "unconfigured", "redis": "unconfigured"}
    try:
        import psycopg

        conn_str = SESSION_STORE.pg_dsn
        with psycopg.connect(conn_str, connect_timeout=2) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
                status["postgres"] = "connected"
    except Exception as exc:
        status["postgres"] = f"offline ({type(exc).__name__})"

    try:
        import redis

        client = redis.from_url(SESSION_STORE.settings.redis_url, socket_connect_timeout=2)
        if client.ping():
            status["redis"] = "connected"
    except Exception as exc:
        status["redis"] = f"offline ({type(exc).__name__})"

    return status


def _persist_live_session(
    session: dict[str, Any],
    *,
    winner_player_id: str | None = None,
    victory_reason: str | None = None,
) -> None:
    narrator: AnimeNarrator = session["narrator"]
    SESSION_STORE.save_duel(
        tcg_id=str(session["tcg_id"]),
        state=session["state"],
        narration=_serialize_narration(list(narrator.history)),
        winner_player_id=winner_player_id,
        victory_reason=victory_reason,
    )


def _get_or_restore_session(game_id: str) -> dict[str, Any] | None:
    existing = _ACTIVE_SESSIONS.get(game_id)
    if existing is not None:
        return existing

    envelope = SESSION_STORE.load_duel_envelope(game_id)
    if envelope is None:
        return None

    tcg_id = str(envelope["tcg_id"]).strip().lower()
    plugin_entry = PLUGINS.get(tcg_id)
    if plugin_entry is None:
        return None

    bus = EventBus()
    narrator = AnimeNarrator(event_bus=bus)
    saved_narration = list(envelope.get("narration_log") or [])
    for item in saved_narration:
        if isinstance(item, dict):
            try:
                narrator.history.append(NarrationLine.model_validate(item))
            except Exception:
                narrator.history.append(item)  # type: ignore[arg-type]
        else:
            narrator.history.append(item)  # type: ignore[arg-type]

    plugin = _instantiate_plugin(plugin_entry)
    state = GameState.model_validate(envelope["state_snapshot"])
    state.game_id = game_id

    restored = {
        "tcg_id": tcg_id,
        "plugin": plugin,
        "bus": bus,
        "narrator": narrator,
        "strategist": HeuristicStrategist(),
        "state": state,
    }
    _ACTIVE_SESSIONS[game_id] = restored
    return restored


def _ensure_session_with_initial_snapshot(game_id: str) -> dict[str, Any] | None:
    session = _get_or_restore_session(game_id)
    if session is not None and not REPLAY_STORE.list_timeline(game_id):
        REPLAY_STORE.record_snapshot(
            game_id=game_id,
            tcg_id=str(session["tcg_id"]),
            state=session["state"],
            narration=_serialize_narration(list(session["narrator"].history)),
            step_index=0,
        )
    return session


def _spawn_what_if_branch_session(
    snapshot: TurnSnapshotRecord,
    label: str,
    created_by: str | None = None,
) -> dict[str, Any]:
    tcg_id = snapshot.tcg_id.strip().lower()
    plugin_entry = PLUGINS.get(tcg_id)
    if plugin_entry is None:
        raise HTTPException(status_code=400, detail=f"TCG '{tcg_id}' no soportado.")

    safe_label_info = sanitize_untrusted_prompt_text(
        label, field_name="label", max_len=120, wrap_xml_tag=False
    )
    clean_label = safe_label_info["raw_clean"] or "What-If Line"

    branch_game_id = f"{tcg_id}-whatif-{uuid.uuid4().hex[:8]}"
    cloned_state = GameState.model_validate(copy.deepcopy(snapshot.state_snapshot))
    cloned_state.game_id = branch_game_id

    bus = EventBus()
    narrator = AnimeNarrator(event_bus=bus)
    for item in snapshot.narration_snapshot:
        if isinstance(item, dict):
            try:
                narrator.history.append(NarrationLine.model_validate(item))
            except Exception:
                narrator.history.append(item)  # type: ignore[arg-type]
        else:
            narrator.history.append(item)  # type: ignore[arg-type]

    narrator.history.append(
        NarrationLine(
            event_type="what_if_branched",
            style="shonen_duel",
            headline=f"¡LÍNEA WHAT-IF: {clean_label.upper()}!",
            body=(
                f"Rebobinado desde {snapshot.game_id} (paso {snapshot.step_index}, "
                f"turno {snapshot.turn_number}, fase {snapshot.phase})."
            ),
            tags=[tcg_id, "what_if", "replay"],
        )
    )

    session = {
        "tcg_id": tcg_id,
        "plugin": _instantiate_plugin(plugin_entry),
        "bus": bus,
        "narrator": narrator,
        "strategist": HeuristicStrategist(),
        "state": cloned_state,
    }
    _ACTIVE_SESSIONS[branch_game_id] = session
    _persist_live_session(session)

    serialized_narration = _serialize_narration(list(narrator.history))
    REPLAY_STORE.record_snapshot(
        game_id=branch_game_id,
        tcg_id=tcg_id,
        state=cloned_state,
        narration=serialized_narration,
        step_index=0,
        parent_game_id=snapshot.game_id,
        branched_from_step=snapshot.step_index,
    )

    return {
        "branch_game_id": branch_game_id,
        "duel_payload": {
            "game_id": branch_game_id,
            "tcg_id": tcg_id,
            "turn": cloned_state.turn,
            "phase": cloned_state.phase,
            "active_player_id": cloned_state.active_player_id,
            "state": cloned_state.model_dump(),
            "narration": serialized_narration,
        },
    }


def build_duel_ai_directive(
    game_id: str,
    *,
    provider_name: str = "byok-generic",
    user_question: str = "",
    format_id: str | None = None,
    legality_overrides: list[str] | None = None,
) -> dict[str, Any]:
    AI_QUOTA_TRACKER.check_and_consume(f"duel_directive:{game_id}")
    sanitized_q = sanitize_untrusted_prompt_text(user_question, field_name="user_question")

    session = _get_or_restore_session(game_id)
    tcg_id = str(session["tcg_id"]) if session is not None else "duel_monsters"
    directive = build_assist_payload(
        tcg_id=tcg_id,
        format_id=format_id,
        provider_name=provider_name,
        user_question=sanitized_q["sanitized_text"],
        legality_overrides=legality_overrides,
    )
    return {
        **directive,
        "prompt_security": {
            "untrusted_input_isolated": True,
            "prompt_injection_filtered": sanitized_q["flagged_injection"],
        },
    }


@app.get("/health")
def health_check() -> dict[str, Any]:
    return {
        "status": "ok",
        "version": __version__,
        "environment": SESSION_STORE.settings.app_env,
        "supported_tcgs": _supported_tcgs_list(),
        "services": _check_infrastructure(),
    }


@app.post("/api/v1/catalogs/{tcg_id}/sync")
def sync_tcg_catalog(
    tcg_id: str,
    payload: SyncCatalogRequest,
    principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
) -> dict[str, Any]:
    if principal is not None and "admin" not in principal.roles:
        raise HTTPException(
            status_code=403,
            detail="Solo un administrador ('admin') puede sincronizar o sobrescribir catálogos oficiales.",
        )

    try:
        validate_catalog_sync_payload(
            source_version=payload.source_version,
            sets=payload.sets,
            cards=payload.cards,
            legality_rules=payload.legality_rules,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    key = tcg_id.strip().lower()
    cache_root = SESSION_STORE.settings.catalog_cache_dir

    if key == "magic":
        client = ScryfallCatalogClient(
            cache_dir=cache_root / "magic",
            ttl_seconds=SESSION_STORE.settings.catalog_ttl_seconds,
        )
        summary = client.sync_latest(force_refresh=payload.force_refresh)
    elif key == "duel_monsters":
        client = YGOProDeckClient(
            cache_dir=cache_root / "duel_monsters",
            ttl_seconds=SESSION_STORE.settings.catalog_ttl_seconds,
        )
        summary = client.sync_latest(force_refresh=payload.force_refresh)
    elif key == "pokemon":
        client = PokemonCatalogClient(
            cache_dir=cache_root / "pokemon",
            api_key=SESSION_STORE.settings.pokemon_tcg_api_key,
            ttl_seconds=SESSION_STORE.settings.catalog_ttl_seconds,
        )
        summary = client.sync_latest(force_refresh=payload.force_refresh)
    else:
        raise HTTPException(status_code=400, detail=f"Catálogo para '{tcg_id}' no soportado.")

    snapshot = CatalogSnapshot(
        tcg_id=key,  # type: ignore[arg-type]
        source_name="catalog_sync_endpoint",
        source_version=payload.source_version,
        sets=payload.sets,
        cards=payload.cards,
        legality_rules=payload.legality_rules,
    )
    pipeline_run = CATALOG_SYNC_PIPELINE.sync_snapshot(snapshot)
    WORLD_REPO.record_sync_run(pipeline_run)

    return {
        "tcg_id": key,
        "summary": summary,
        "pipeline_run": pipeline_run,
    }


def _resolve_active_duel_for_ai(game_id: str) -> tuple[Any, list[Any]] | None:
    session = _get_or_restore_session(game_id)
    if session is None:
        return None
    state = session.get("state")
    narrator = session.get("narrator")
    narration = list(getattr(narrator, "history", []) or [])
    return (state, narration) if state is not None else None


def _build_safe_deck_lab_ai_advice(tcg_id: str, question: str) -> dict[str, Any]:
    AI_QUOTA_TRACKER.check_and_consume(f"deck_lab:{tcg_id}")
    sanitized = sanitize_untrusted_prompt_text(question, field_name="goldfish_summary")
    payload = build_assist_payload(
        tcg_id=tcg_id,
        format_id=None,
        provider_name="byok-generic",
        user_question=sanitized["sanitized_text"],
        legality_overrides=None,
    )
    return {
        **payload,
        "prompt_security": {
            "untrusted_input_isolated": True,
            "prompt_injection_filtered": sanitized["flagged_injection"],
        },
    }


def _handle_account_deleted_cascade(user_id: str) -> None:
    """Limpia sesiones activas y registros locales asociados al usuario eliminado."""
    training_sessions = getattr(TRAINING_MENTOR_SERVICE, "_sessions", None)
    if isinstance(training_sessions, dict):
        stale_ids = [
            sid
            for sid, rec in list(training_sessions.items())
            if getattr(rec, "user_id", None) == user_id
        ]
        for sid in stale_ids:
            training_sessions.pop(sid, None)

    try:
        from card_tcg_ia.api.routers import auth_router as auth_mod

        for attr_name in ("AUTH_SERVICE", "AUTH_STORE", "_AUTH_STORE"):
            store = getattr(auth_mod, attr_name, None)
            if store is None:
                continue
            for method_name in ("delete_user", "delete_account", "revoke_user_sessions"):
                fn = getattr(store, method_name, None)
                if callable(fn):
                    fn(user_id)
    except Exception:
        pass


def _handle_duel_concede(game_id: str, conceding_user_id: str) -> dict[str, Any] | None:
    """Cierra la partida activa por rendición, registra narración y guarda replay."""
    session = _get_or_restore_session(game_id)
    if session is None:
        return None

    state = session["state"]
    players = getattr(state, "players", None) or {}
    if isinstance(players, dict):
        opponent_ids = [pid for pid in players.keys() if str(pid) != conceding_user_id]
    else:
        opponent_ids = [
            getattr(p, "player_id", "")
            for p in players
            if getattr(p, "player_id", "") and getattr(p, "player_id", "") != conceding_user_id
        ]
    winner_id = str(opponent_ids[0]) if opponent_ids else None
    victory_reason = f"concede:{conceding_user_id}"

    session["narrator"].history.append(
        NarrationLine(
            event_type="duel_conceded",
            style="shonen_duel",
            headline="¡RENDICIÓN EN EL DUELO!",
            body=f"{conceding_user_id} ha abandonado la partida.",
            tags=[str(session["tcg_id"]), "concede"],
        )
    )
    _persist_live_session(session, winner_player_id=winner_id, victory_reason=victory_reason)

    serialized_narration = _serialize_narration(session["narrator"].history)
    REPLAY_STORE.record_snapshot(
        game_id=game_id,
        tcg_id=str(session["tcg_id"]),
        state=state,
        narration=serialized_narration,
    )
    return {
        "game_id": game_id,
        "winner_player_id": winner_id,
        "victory_reason": victory_reason,
    }


app.include_router(
    build_mcp_secure_router(
        session_loader=_get_or_restore_session,
        supported_tcgs_provider=_supported_tcgs_list,
        quota_tracker=AI_QUOTA_TRACKER,
    )
)
app.include_router(build_ai_router(session_resolver=_resolve_active_duel_for_ai))
app.include_router(auth_router)
app.include_router(social_router.router)
app.include_router(ygo_progression_router.router)
app.include_router(ygo_matchmaking_router.router)
app.include_router(ygo_economy_router.router)
app.include_router(pokemon_progression_router.router)
app.include_router(pokemon_matchmaking_router.router)
app.include_router(pokemon_economy_router.router)
app.include_router(magic_progression_router.router)
app.include_router(magic_matchmaking_router.router)
app.include_router(magic_economy_router.router)
app.include_router(worlds_router.router)
app.include_router(
    build_replays_router(
        replay_store=REPLAY_STORE,
        session_ensurer=_ensure_session_with_initial_snapshot,
        branch_spawner=_spawn_what_if_branch_session,
        ai_directive_builder=lambda gid, q: build_duel_ai_directive(gid, user_question=q),
    )
)
app.include_router(build_draft_router(DRAFT_SERVICE))
app.include_router(build_p2p_exchange_router(P2P_EXCHANGE_SERVICE))
app.include_router(
    build_deck_lab_router(
        DECK_LAB_SERVICE,
        ai_advisor=_build_safe_deck_lab_ai_advice,
    )
)
app.include_router(build_tournaments_router(TOURNAMENTS_SERVICE))
app.include_router(build_economy_router(CURRENCY_SERVICE, STORE_SERVICE))
app.include_router(build_training_router(TRAINING_MENTOR_SERVICE))
app.include_router(
    build_settings_router(
        settings_store=SETTINGS_STORE,
        social_auth_service=SOCIAL_AUTH_SERVICE,
        on_account_deleted=_handle_account_deleted_cascade,
    )
)
app.include_router(
    build_social_auth_router(
        social_auth_service=SOCIAL_AUTH_SERVICE,
        token_issuer=issue_social_access_token,
    )
)
app.include_router(
    build_menus_router(
        menus_service=MENUS_SERVICE,
        concede_handler=_handle_duel_concede,
    )
)
app.include_router(
    build_duels_router(
        session_store=SESSION_STORE,
        plugins=PLUGINS,
        active_sessions=_ACTIVE_SESSIONS,
        replay_store=REPLAY_STORE,
        instantiate_plugin=_instantiate_plugin,
        create_tcg_state=_create_tcg_state,
        persist_live_session=_persist_live_session,
        get_or_restore_session=_get_or_restore_session,
        serialize_narration=_serialize_narration,
        evaluate_plugin_victory=evaluate_plugin_victory,
        step_plugin_turn=step_plugin_turn,
    )
)
app.include_router(
    build_narrative_router(narrative_service=NARRATIVE_SERVICE)
)