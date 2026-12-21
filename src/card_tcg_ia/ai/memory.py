# free signals: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

import json
import time
from typing import Any

from card_tcg_ia.ai.models import (
    OpponentScoutingReport,
    OrbVisualState,
    PlayerLearningProfile,
    TokenUsageMetrics,
    TournamentRoundInsight,
)
from card_tcg_ia.config import AppSettings, get_settings

try:
    import psycopg
except ImportError:  # pragma: no cover
    psycopg = None  # type: ignore[assignment]

try:
    import redis
except ImportError:  # pragma: no cover
    redis = None  # type: ignore[assignment]


def _normalize_pg_dsn(database_url: str) -> str:
    """Convierte URLs estilo SQLAlchemy (`postgresql+psycopg://`) a DSN nativo de psycopg."""
    if database_url.startswith("postgresql+psycopg://"):
        return database_url.replace("postgresql+psycopg://", "postgresql://", 1)
    return database_url


def _merge_unique(existing: list[str], incoming: list[str], max_items: int = 8) -> list[str]:
    merged: list[str] = []
    for item in incoming + existing:
        clean = item.strip()
        if clean and clean not in merged:
            merged.append(clean)
        if len(merged) >= max_items:
            break
    return merged


class CoachMemoryStore:
    """
    Almacén híbrido (PostgreSQL + Redis con respaldo en RAM) para:
    1. Caché táctica por hash de tablero y guardrails de cuota/cooldown en Redis.
    2. Perfil evolutivo del jugador por TCG (`ai_player_profiles`).
    3. Scouting acumulado del rival (`ai_opponent_scouting`).
    4. Aprendizaje por ronda de torneo (`ai_tournament_insights`).
    5. Telemetría histórica de tokens, costos y latencia (`ai_telemetry`).
    """

    def __init__(
        self,
        settings: AppSettings | None = None,
        *,
        enable_external_io: bool = True,
    ) -> None:
        self.settings = settings or get_settings()
        self.enable_external_io = enable_external_io
        self._pg_dsn = _normalize_pg_dsn(self.settings.database_url)

        self._ram_cache: dict[str, str] = {}
        self._ram_duel_calls: dict[str, int] = {}
        self._ram_cooldown_until: dict[str, float] = {}
        self._ram_profiles: dict[tuple[str, str], PlayerLearningProfile] = {}
        self._ram_scouting: dict[tuple[str, str, str], OpponentScoutingReport] = {}
        self._ram_tournaments: list[TournamentRoundInsight] = []
        self._ram_telemetry: list[dict[str, Any]] = []

    def _redis_client(self) -> Any | None:
        if not self.enable_external_io or redis is None:
            return None
        try:
            return redis.Redis.from_url(
                self.settings.redis_url,
                decode_responses=True,
                socket_connect_timeout=0.8,
            )
        except Exception:
            return None

    # ------------------------------------------------------------------
    # CACHÉ TÁCTICA Y GUARDRAILS DE CUOTA / COOLDOWN (REDIS -> RAM)
    # ------------------------------------------------------------------
    def get_cached_advice(self, cache_key: str) -> dict[str, Any] | None:
        raw: str | None = None
        client = self._redis_client()
        if client is not None:
            try:
                val = client.get(f"tcg:ai:advice:{cache_key}")
                if isinstance(val, str):
                    raw = val
            except Exception:
                raw = None

        if raw is None:
            raw = self._ram_cache.get(cache_key)

        if not raw:
            return None
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else None
        except json.JSONDecodeError:
            return None

    def set_cached_advice(
        self,
        cache_key: str,
        payload: dict[str, Any],
        ttl_seconds: int = 45,
    ) -> None:
        serialized = json.dumps(payload, ensure_ascii=False, default=str)
        self._ram_cache[cache_key] = serialized
        client = self._redis_client()
        if client is not None:
            try:
                client.setex(f"tcg:ai:advice:{cache_key}", max(5, ttl_seconds), serialized)
            except Exception:
                pass

    def get_duel_llm_call_count(self, game_id: str) -> int:
        client = self._redis_client()
        if client is not None:
            try:
                val = client.get(f"tcg:ai:duel_calls:{game_id}")
                if val is not None:
                    count = int(val)
                    self._ram_duel_calls[game_id] = count
                    return count
            except Exception:
                pass
        return self._ram_duel_calls.get(game_id, 0)

    def increment_duel_llm_call_count(self, game_id: str, ttl_seconds: int = 7200) -> int:
        new_count = self._ram_duel_calls.get(game_id, 0) + 1
        self._ram_duel_calls[game_id] = new_count
        client = self._redis_client()
        if client is not None:
            try:
                rkey = f"tcg:ai:duel_calls:{game_id}"
                new_count = int(client.incr(rkey))
                client.expire(rkey, ttl_seconds)
                self._ram_duel_calls[game_id] = new_count
            except Exception:
                pass
        return new_count

    def is_in_cooldown(self, scope_key: str) -> bool:
        now = time.monotonic()
        client = self._redis_client()
        if client is not None:
            try:
                if client.exists(f"tcg:ai:cooldown:{scope_key}"):
                    return True
            except Exception:
                pass
        until = self._ram_cooldown_until.get(scope_key, 0.0)
        return now < until

    def mark_cooldown(self, scope_key: str, cooldown_seconds: int) -> None:
        if cooldown_seconds <= 0:
            return
        self._ram_cooldown_until[scope_key] = time.monotonic() + float(cooldown_seconds)
        client = self._redis_client()
        if client is not None:
            try:
                client.setex(f"tcg:ai:cooldown:{scope_key}", cooldown_seconds, "1")
            except Exception:
                pass

    # ------------------------------------------------------------------
    # PERFIL DE APRENDIZAJE DEL JUGADOR
    # ------------------------------------------------------------------
    def get_player_profile(self, player_key: str, tcg_id: str) -> PlayerLearningProfile:
        key = (player_key, tcg_id)
        if self.enable_external_io and psycopg is not None:
            try:
                with psycopg.connect(self._pg_dsn, connect_timeout=1) as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            SELECT playstyle, matches_analyzed, wins_count, draws_count,
                                   suggestions_offered, suggestions_followed,
                                   preferred_archetypes, recurring_mistakes,
                                   tactical_strengths, win_rate, summary_memo
                            FROM ai_player_profiles
                            WHERE player_key = %s AND tcg_id = %s
                            """,
                            (player_key, tcg_id),
                        )
                        row = cur.fetchone()
                        if row:
                            profile = PlayerLearningProfile(
                                player_key=player_key,
                                tcg_id=tcg_id,
                                playstyle=str(row[0]),
                                matches_analyzed=int(row[1]),
                                wins_count=int(row[2]),
                                draws_count=int(row[3]),
                                suggestions_offered=int(row[4]),
                                suggestions_followed=int(row[5]),
                                preferred_archetypes=list(row[6] or []),
                                recurring_mistakes=list(row[7] or []),
                                tactical_strengths=list(row[8] or []),
                                win_rate=float(row[9]),
                                summary_memo=str(row[10] or ""),
                            )
                            self._ram_profiles[key] = profile
                            return profile
            except Exception:
                pass

        return self._ram_profiles.get(
            key,
            PlayerLearningProfile(player_key=player_key, tcg_id=tcg_id),
        )

    def upsert_player_profile(self, profile: PlayerLearningProfile) -> PlayerLearningProfile:
        self._ram_profiles[(profile.player_key, profile.tcg_id)] = profile
        if self.enable_external_io and psycopg is not None:
            try:
                with psycopg.connect(self._pg_dsn, connect_timeout=1) as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            INSERT INTO ai_player_profiles (
                                player_key, tcg_id, playstyle, matches_analyzed,
                                wins_count, draws_count, suggestions_offered,
                                suggestions_followed, preferred_archetypes,
                                recurring_mistakes, tactical_strengths,
                                win_rate, summary_memo, updated_at
                            ) VALUES (
                                %s, %s, %s, %s, %s, %s, %s, %s,
                                %s::jsonb, %s::jsonb, %s::jsonb, %s, %s, NOW()
                            )
                            ON CONFLICT (player_key, tcg_id) DO UPDATE SET
                                playstyle = EXCLUDED.playstyle,
                                matches_analyzed = EXCLUDED.matches_analyzed,
                                wins_count = EXCLUDED.wins_count,
                                draws_count = EXCLUDED.draws_count,
                                suggestions_offered = EXCLUDED.suggestions_offered,
                                suggestions_followed = EXCLUDED.suggestions_followed,
                                preferred_archetypes = EXCLUDED.preferred_archetypes,
                                recurring_mistakes = EXCLUDED.recurring_mistakes,
                                tactical_strengths = EXCLUDED.tactical_strengths,
                                win_rate = EXCLUDED.win_rate,
                                summary_memo = EXCLUDED.summary_memo,
                                updated_at = NOW()
                            """,
                            (
                                profile.player_key,
                                profile.tcg_id,
                                profile.playstyle,
                                profile.matches_analyzed,
                                profile.wins_count,
                                profile.draws_count,
                                profile.suggestions_offered,
                                profile.suggestions_followed,
                                json.dumps(profile.preferred_archetypes, ensure_ascii=False),
                                json.dumps(profile.recurring_mistakes, ensure_ascii=False),
                                json.dumps(profile.tactical_strengths, ensure_ascii=False),
                                profile.win_rate,
                                profile.summary_memo,
                            ),
                        )
                    conn.commit()
            except Exception:
                pass
        return profile

    def record_match_learning(
        self,
        *,
        player_key: str,
        opponent_key: str,
        tcg_id: str,
        won: bool,
        is_draw: bool = False,
        detected_playstyle: str | None = None,
        player_archetype: str | None = None,
        opponent_archetype: str | None = None,
        new_mistakes: list[str] | None = None,
        new_strengths: list[str] | None = None,
        opponent_patterns: list[str] | None = None,
        opponent_threats: list[str] | None = None,
        followed_suggestions_delta: int = 0,
        summary_memo: str = "",
    ) -> tuple[PlayerLearningProfile, OpponentScoutingReport]:
        """Actualiza con contadores exactos lo aprendido del jugador y del rival al cerrar un duelo."""
        profile = self.get_player_profile(player_key, tcg_id)

        # Migrar perfiles antiguos si matches_analyzed > 0 pero wins_count aún era 0 con win_rate > 0
        if profile.matches_analyzed > 0 and profile.wins_count == 0 and profile.win_rate > 0.0:
            profile.wins_count = round((profile.win_rate / 100.0) * profile.matches_analyzed)

        profile.matches_analyzed += 1
        if is_draw:
            profile.draws_count += 1
        elif won:
            profile.wins_count += 1

        profile.win_rate = round((profile.wins_count / profile.matches_analyzed) * 100.0, 2)

        if detected_playstyle:
            profile.playstyle = detected_playstyle
        if player_archetype:
            profile.preferred_archetypes = _merge_unique(
                profile.preferred_archetypes, [player_archetype]
            )
        if new_mistakes:
            profile.recurring_mistakes = _merge_unique(profile.recurring_mistakes, new_mistakes)
        if new_strengths:
            profile.tactical_strengths = _merge_unique(profile.tactical_strengths, new_strengths)
        if followed_suggestions_delta > 0:
            profile.suggestions_followed = min(
                max(profile.suggestions_offered, profile.suggestions_followed + followed_suggestions_delta),
                profile.suggestions_followed + followed_suggestions_delta,
            )
        if summary_memo:
            profile.summary_memo = summary_memo
        self.upsert_player_profile(profile)

        scouting = self.get_opponent_scouting(player_key, opponent_key, tcg_id)
        prior_recorded = scouting.wins_against + scouting.losses_against + scouting.draws_against
        if is_draw:
            scouting.draws_against += 1
        elif won:
            scouting.wins_against += 1
        else:
            scouting.losses_against += 1
        scouting.encounters = max(scouting.encounters if prior_recorded > 0 else 0, prior_recorded) + 1

        if opponent_archetype and opponent_archetype != "unknown":
            scouting.detected_archetype = opponent_archetype
        if opponent_patterns:
            scouting.observed_patterns = _merge_unique(
                scouting.observed_patterns, opponent_patterns
            )
        if opponent_threats:
            scouting.key_threat_cards = _merge_unique(scouting.key_threat_cards, opponent_threats)
        self.upsert_opponent_scouting(scouting)

        return profile, scouting

    # ------------------------------------------------------------------
    # SCOUTING DEL RIVAL
    # ------------------------------------------------------------------
    def get_opponent_scouting(
        self,
        player_key: str,
        opponent_key: str,
        tcg_id: str,
    ) -> OpponentScoutingReport:
        key = (player_key, opponent_key, tcg_id)
        if self.enable_external_io and psycopg is not None:
            try:
                with psycopg.connect(self._pg_dsn, connect_timeout=1) as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            SELECT encounters, wins_against, losses_against, draws_against,
                                   detected_archetype, aggression_score,
                                   observed_patterns, key_threat_cards, counter_strategy
                            FROM ai_opponent_scouting
                            WHERE player_key = %s AND opponent_key = %s AND tcg_id = %s
                            """,
                            (player_key, opponent_key, tcg_id),
                        )
                        row = cur.fetchone()
                        if row:
                            report = OpponentScoutingReport(
                                player_key=player_key,
                                opponent_key=opponent_key,
                                tcg_id=tcg_id,
                                encounters=int(row[0]),
                                wins_against=int(row[1]),
                                losses_against=int(row[2]),
                                draws_against=int(row[3]),
                                detected_archetype=str(row[4]),
                                aggression_score=float(row[5]),
                                observed_patterns=list(row[6] or []),
                                key_threat_cards=list(row[7] or []),
                                counter_strategy=str(row[8] or ""),
                            )
                            self._ram_scouting[key] = report
                            return report
            except Exception:
                pass

        return self._ram_scouting.get(
            key,
            OpponentScoutingReport(
                player_key=player_key,
                opponent_key=opponent_key,
                tcg_id=tcg_id,
            ),
        )

    def upsert_opponent_scouting(self, report: OpponentScoutingReport) -> OpponentScoutingReport:
        self._ram_scouting[(report.player_key, report.opponent_key, report.tcg_id)] = report
        if self.enable_external_io and psycopg is not None:
            try:
                with psycopg.connect(self._pg_dsn, connect_timeout=1) as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            INSERT INTO ai_opponent_scouting (
                                player_key, opponent_key, tcg_id, encounters,
                                wins_against, losses_against, draws_against,
                                detected_archetype, aggression_score,
                                observed_patterns, key_threat_cards,
                                counter_strategy, updated_at
                            ) VALUES (
                                %s, %s, %s, %s, %s, %s, %s, %s, %s,
                                %s::jsonb, %s::jsonb, %s, NOW()
                            )
                            ON CONFLICT (player_key, opponent_key, tcg_id) DO UPDATE SET
                                encounters = EXCLUDED.encounters,
                                wins_against = EXCLUDED.wins_against,
                                losses_against = EXCLUDED.losses_against,
                                draws_against = EXCLUDED.draws_against,
                                detected_archetype = EXCLUDED.detected_archetype,
                                aggression_score = EXCLUDED.aggression_score,
                                observed_patterns = EXCLUDED.observed_patterns,
                                key_threat_cards = EXCLUDED.key_threat_cards,
                                counter_strategy = EXCLUDED.counter_strategy,
                                updated_at = NOW()
                            """,
                            (
                                report.player_key,
                                report.opponent_key,
                                report.tcg_id,
                                report.encounters,
                                report.wins_against,
                                report.losses_against,
                                report.draws_against,
                                report.detected_archetype,
                                report.aggression_score,
                                json.dumps(report.observed_patterns, ensure_ascii=False),
                                json.dumps(report.key_threat_cards, ensure_ascii=False),
                                report.counter_strategy,
                            ),
                        )
                    conn.commit()
            except Exception:
                pass
        return report

    # ------------------------------------------------------------------
    # INSIGHTS DE TORNEO
    # ------------------------------------------------------------------
    def record_tournament_insight(self, insight: TournamentRoundInsight) -> TournamentRoundInsight:
        self._ram_tournaments.append(insight)
        if self.enable_external_io and psycopg is not None:
            try:
                with psycopg.connect(self._pg_dsn, connect_timeout=1) as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            INSERT INTO ai_tournament_insights (
                                tournament_key, player_key, tcg_id, round_number,
                                deck_archetype, opponent_archetype, result,
                                mvp_cards, underperforming_cards,
                                sideboard_recommendations, coach_notes
                            ) VALUES (
                                %s, %s, %s, %s, %s, %s, %s,
                                %s::jsonb, %s::jsonb, %s::jsonb, %s
                            )
                            """,
                            (
                                insight.tournament_key,
                                insight.player_key,
                                insight.tcg_id,
                                insight.round_number,
                                insight.deck_archetype,
                                insight.opponent_archetype,
                                insight.result,
                                json.dumps(insight.mvp_cards, ensure_ascii=False),
                                json.dumps(insight.underperforming_cards, ensure_ascii=False),
                                json.dumps(insight.sideboard_recommendations, ensure_ascii=False),
                                insight.coach_notes,
                            ),
                        )
                    conn.commit()
            except Exception:
                pass
        return insight

    def list_tournament_insights(
        self,
        tournament_key: str,
        player_key: str | None = None,
    ) -> list[TournamentRoundInsight]:
        if self.enable_external_io and psycopg is not None:
            try:
                with psycopg.connect(self._pg_dsn, connect_timeout=1) as conn:
                    with conn.cursor() as cur:
                        if player_key:
                            cur.execute(
                                """
                                SELECT tournament_key, player_key, tcg_id, round_number,
                                       deck_archetype, opponent_archetype, result,
                                       mvp_cards, underperforming_cards,
                                       sideboard_recommendations, coach_notes
                                FROM ai_tournament_insights
                                WHERE tournament_key = %s AND player_key = %s
                                ORDER BY round_number ASC
                                """,
                                (tournament_key, player_key),
                            )
                        else:
                            cur.execute(
                                """
                                SELECT tournament_key, player_key, tcg_id, round_number,
                                       deck_archetype, opponent_archetype, result,
                                       mvp_cards, underperforming_cards,
                                       sideboard_recommendations, coach_notes
                                FROM ai_tournament_insights
                                WHERE tournament_key = %s
                                ORDER BY round_number ASC
                                """,
                                (tournament_key,),
                            )
                        rows = cur.fetchall()
                        if rows:
                            return [
                                TournamentRoundInsight(
                                    tournament_key=str(r[0]),
                                    player_key=str(r[1]),
                                    tcg_id=str(r[2]),
                                    round_number=int(r[3]),
                                    deck_archetype=str(r[4]),
                                    opponent_archetype=str(r[5]),
                                    result=str(r[6]),
                                    mvp_cards=list(r[7] or []),
                                    underperforming_cards=list(r[8] or []),
                                    sideboard_recommendations=list(r[9] or []),
                                    coach_notes=str(r[10] or ""),
                                )
                                for r in rows
                            ]
            except Exception:
                pass

        return [
            item
            for item in self._ram_tournaments
            if item.tournament_key == tournament_key
            and (player_key is None or item.player_key == player_key)
        ]

    # ------------------------------------------------------------------
    # TELEMETRÍA Y RESUMEN DE TOKENS
    # ------------------------------------------------------------------
    def record_telemetry(
        self,
        *,
        game_id: str | None,
        tcg_id: str,
        metrics: TokenUsageMetrics,
        orb_state: OrbVisualState = OrbVisualState.IDLE,
    ) -> None:
        entry = {
            "game_id": game_id,
            "tcg_id": tcg_id,
            "provider_id": metrics.provider_id.value,
            "model_id": metrics.model_id,
            "agent_connector": metrics.agent_connector.value,
            "interaction_mode": metrics.interaction_mode.value,
            "prompt_tokens": metrics.prompt_tokens,
            "completion_tokens": metrics.completion_tokens,
            "cached_tokens": metrics.cached_tokens,
            "reasoning_tokens": metrics.reasoning_tokens,
            "total_tokens": metrics.total_tokens,
            "estimated_cost_usd": metrics.estimated_cost_usd,
            "latency_ms": metrics.latency_ms,
            "fallback_triggered": metrics.fallback_triggered,
            "fallback_reason": metrics.fallback_reason,
            "orb_state": orb_state.value,
        }
        self._ram_telemetry.append(entry)

        if self.enable_external_io and psycopg is not None:
            try:
                with psycopg.connect(self._pg_dsn, connect_timeout=1) as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            INSERT INTO ai_telemetry (
                                game_id, tcg_id, provider_id, model_id,
                                agent_connector, interaction_mode,
                                prompt_tokens, completion_tokens, cached_tokens,
                                reasoning_tokens, total_tokens, estimated_cost_usd,
                                latency_ms, fallback_triggered, fallback_reason, orb_state
                            ) VALUES (
                                %s, %s, %s, %s, %s, %s,
                                %s, %s, %s, %s, %s, %s,
                                %s, %s, %s, %s
                            )
                            """,
                            (
                                game_id,
                                tcg_id,
                                entry["provider_id"],
                                entry["model_id"],
                                entry["agent_connector"],
                                entry["interaction_mode"],
                                entry["prompt_tokens"],
                                entry["completion_tokens"],
                                entry["cached_tokens"],
                                entry["reasoning_tokens"],
                                entry["total_tokens"],
                                entry["estimated_cost_usd"],
                                entry["latency_ms"],
                                entry["fallback_triggered"],
                                entry["fallback_reason"],
                                entry["orb_state"],
                            ),
                        )
                    conn.commit()
            except Exception:
                pass

    def get_telemetry_summary(self) -> dict[str, Any]:
        """Agrega consumo total de tokens, costo estimado, latencia media y tasa de fallback."""
        if self.enable_external_io and psycopg is not None:
            try:
                with psycopg.connect(self._pg_dsn, connect_timeout=1) as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            SELECT COUNT(*),
                                   COALESCE(SUM(prompt_tokens), 0),
                                   COALESCE(SUM(completion_tokens), 0),
                                   COALESCE(SUM(cached_tokens), 0),
                                   COALESCE(SUM(reasoning_tokens), 0),
                                   COALESCE(SUM(total_tokens), 0),
                                   COALESCE(SUM(estimated_cost_usd), 0),
                                   COALESCE(AVG(latency_ms), 0),
                                   COALESCE(SUM(CASE WHEN fallback_triggered THEN 1 ELSE 0 END), 0)
                            FROM ai_telemetry
                            """
                        )
                        row = cur.fetchone()
                        if row and int(row[0]) > 0:
                            calls = int(row[0])
                            fallbacks = int(row[8])
                            return {
                                "source": "postgresql",
                                "total_calls": calls,
                                "prompt_tokens": int(row[1]),
                                "completion_tokens": int(row[2]),
                                "cached_tokens": int(row[3]),
                                "reasoning_tokens": int(row[4]),
                                "total_tokens": int(row[5]),
                                "estimated_cost_usd": round(float(row[6]), 6),
                                "avg_latency_ms": round(float(row[7]), 2),
                                "fallback_calls": fallbacks,
                                "fallback_rate_pct": round((fallbacks / calls) * 100.0, 2),
                            }
            except Exception:
                pass

        calls = len(self._ram_telemetry)
        if calls == 0:
            return {
                "source": "memory",
                "total_calls": 0,
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "cached_tokens": 0,
                "reasoning_tokens": 0,
                "total_tokens": 0,
                "estimated_cost_usd": 0.0,
                "avg_latency_ms": 0.0,
                "fallback_calls": 0,
                "fallback_rate_pct": 0.0,
            }

        fallbacks = sum(1 for item in self._ram_telemetry if item["fallback_triggered"])
        return {
            "source": "memory",
            "total_calls": calls,
            "prompt_tokens": sum(int(i["prompt_tokens"]) for i in self._ram_telemetry),
            "completion_tokens": sum(int(i["completion_tokens"]) for i in self._ram_telemetry),
            "cached_tokens": sum(int(i["cached_tokens"]) for i in self._ram_telemetry),
            "reasoning_tokens": sum(int(i["reasoning_tokens"]) for i in self._ram_telemetry),
            "total_tokens": sum(int(i["total_tokens"]) for i in self._ram_telemetry),
            "estimated_cost_usd": round(
                sum(float(i["estimated_cost_usd"]) for i in self._ram_telemetry), 6
            ),
            "avg_latency_ms": round(
                sum(float(i["latency_ms"]) for i in self._ram_telemetry) / calls, 2
            ),
            "fallback_calls": fallbacks,
            "fallback_rate_pct": round((fallbacks / calls) * 100.0, 2),
        }