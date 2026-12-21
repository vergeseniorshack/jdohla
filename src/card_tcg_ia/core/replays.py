# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

import copy
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field

from card_tcg_ia.core.models import GameState


class TurnSnapshotRecord(BaseModel):
    game_id: str
    tcg_id: str
    step_index: int = Field(ge=0)
    turn_number: int = Field(ge=0)
    phase: str
    active_player_id: str
    state_snapshot: dict[str, Any]
    narration_snapshot: list[Any] = Field(default_factory=list)
    parent_game_id: str | None = None
    branched_from_step: int | None = None
    created_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class WhatIfBranchMetadata(BaseModel):
    branch_game_id: str
    source_game_id: str
    tcg_id: str
    branched_at_step: int = Field(ge=0)
    branched_at_turn: int = Field(ge=0)
    label: str = "What-If Line"
    created_by: str | None = None
    created_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


def evaluate_board_advantage(tcg_id: str, state_dict: dict[str, Any], perspective_player_id: str | None = None) -> dict[str, Any]:
    """
    Calcula un puntaje heurístico determinista por jugador según el TCG para
    comparar una línea original contra una rama 'What-If'.
    """
    players: dict[str, Any] = state_dict.get("players") or {}
    if not players:
        raw_list = state_dict.get("player_states") or []
        if isinstance(raw_list, list):
            players = {str(p.get("player_id", f"p{i}")): p for i, p in enumerate(raw_list) if isinstance(p, dict)}

    player_ids = list(players.keys())
    if not player_ids:
        return {
            "perspective_player_id": perspective_player_id or "unknown",
            "advantage_score": 0.0,
            "breakdown": {},
        }

    focus_id = perspective_player_id if perspective_player_id in players else player_ids[0]
    tcg_key = tcg_id.strip().lower()

    def _zone_len(pdata: dict[str, Any], *zone_names: str) -> int:
        zones = pdata.get("zones") or {}
        total = 0
        for zname in zone_names:
            zval = zones.get(zname)
            if isinstance(zval, dict):
                total += len(zval.get("cards") or [])
            elif isinstance(zval, list):
                total += len(zval)
        return total

    def _life_or_hp(pdata: dict[str, Any], default_val: float) -> float:
        if "life_points" in pdata and pdata["life_points"] is not None:
            return float(pdata["life_points"])
        if "life" in pdata and pdata["life"] is not None:
            return float(pdata["life"])
        resources = pdata.get("resources") or {}
        for key in ("lp", "life_points", "life"):
            if key in resources and resources[key] is not None:
                return float(resources[key])
        return default_val

    scores: dict[str, float] = {}
    metrics_by_player: dict[str, dict[str, Any]] = {}

    for pid, pdata in players.items():
        if not isinstance(pdata, dict):
            continue
        hand_count = _zone_len(pdata, "hand")

        if tcg_key == "duel_monsters":
            lp = _life_or_hp(pdata, 8000.0)
            board_presence = _zone_len(pdata, "field", "monster_zone", "spell_trap_zone", "field_spell")
            gy_resources = _zone_len(pdata, "graveyard")
            score = (lp / 400.0) + (board_presence * 4.5) + (hand_count * 2.0) + (gy_resources * 0.5)
            metrics_by_player[pid] = {
                "life_points": lp,
                "hand_count": hand_count,
                "board_presence": board_presence,
                "graveyard_count": gy_resources,
            }
        elif tcg_key == "pokemon":
            prizes_remaining = _zone_len(pdata, "prizes")
            active_and_bench = _zone_len(pdata, "active", "bench")
            # Menos premios restantes = más cerca de ganar (6 - restantes)
            prizes_taken_est = max(0, 6 - prizes_remaining) if prizes_remaining > 0 else 0
            score = (prizes_taken_est * 8.0) + (active_and_bench * 3.5) + (hand_count * 1.5)
            metrics_by_player[pid] = {
                "prizes_remaining": prizes_remaining,
                "board_pokemon": active_and_bench,
                "hand_count": hand_count,
            }
        elif tcg_key == "magic":
            life = _life_or_hp(pdata, 20.0)
            battlefield = _zone_len(pdata, "battlefield", "field")
            stack_count = _zone_len(pdata, "stack")
            score = (life * 1.2) + (battlefield * 4.0) + (hand_count * 2.2) + (stack_count * 1.0)
            metrics_by_player[pid] = {
                "life": life,
                "battlefield_permanents": battlefield,
                "hand_count": hand_count,
            }
        else:
            life = _life_or_hp(pdata, 20.0)
            board = _zone_len(pdata, "field", "battlefield", "active", "bench")
            score = life + (board * 3.0) + (hand_count * 1.5)
            metrics_by_player[pid] = {
                "life": life,
                "board_count": board,
                "hand_count": hand_count,
            }

        scores[pid] = round(score, 2)

    focus_score = scores.get(focus_id, 0.0)
    opp_scores = [val for pid, val in scores.items() if pid != focus_id]
    opp_avg = (sum(opp_scores) / len(opp_scores)) if opp_scores else 0.0
    net_advantage = round(focus_score - opp_avg, 2)

    return {
        "perspective_player_id": focus_id,
        "advantage_score": net_advantage,
        "player_scores": scores,
        "breakdown": metrics_by_player,
    }


class ReplaySnapshotStore:
    """
    Almacén híbrido PostgreSQL 17 + RAM fallback para snapshots por turno
    y ramas 'What-If' de duelos Multi-TCG.
    """

    def __init__(self, dsn: str | None = None) -> None:
        self._dsn = dsn
        self._mem_snapshots: dict[str, list[TurnSnapshotRecord]] = {}
        self._mem_branches: dict[str, WhatIfBranchMetadata] = {}

    def record_snapshot(
        self,
        *,
        game_id: str,
        tcg_id: str,
        state: GameState | dict[str, Any],
        narration: list[Any] | None = None,
        step_index: int | None = None,
        parent_game_id: str | None = None,
        branched_from_step: int | None = None,
    ) -> TurnSnapshotRecord:
        state_dict = state.model_dump(mode="json") if hasattr(state, "model_dump") else copy.deepcopy(state)
        narration_list = copy.deepcopy(narration or [])

        existing = self._mem_snapshots.setdefault(game_id, [])
        if step_index is None:
            next_step = (existing[-1].step_index + 1) if existing else 0
            db_next = self._fetch_next_step_from_db(game_id)
            if db_next is not None and db_next > next_step:
                next_step = db_next
        else:
            next_step = step_index

        record = TurnSnapshotRecord(
            game_id=game_id,
            tcg_id=tcg_id.strip().lower(),
            step_index=next_step,
            turn_number=int(state_dict.get("turn", 1)),
            phase=str(state_dict.get("phase", "setup")),
            active_player_id=str(state_dict.get("active_player_id", "player_1")),
            state_snapshot=state_dict,
            narration_snapshot=narration_list,
            parent_game_id=parent_game_id,
            branched_from_step=branched_from_step,
        )

        # Upsert en memoria
        existing = [r for r in existing if r.step_index != record.step_index]
        existing.append(record)
        existing.sort(key=lambda r: r.step_index)
        self._mem_snapshots[game_id] = existing

        # Persistencia best-effort en PostgreSQL 17
        self._persist_snapshot_db(record)
        return record

    def register_branch(self, meta: WhatIfBranchMetadata) -> WhatIfBranchMetadata:
        self._mem_branches[meta.branch_game_id] = meta
        self._persist_branch_db(meta)
        return meta

    def list_timeline(self, game_id: str) -> list[dict[str, Any]]:
        records = self._load_all_snapshots(game_id)
        return [
            {
                "game_id": r.game_id,
                "tcg_id": r.tcg_id,
                "step_index": r.step_index,
                "turn_number": r.turn_number,
                "phase": r.phase,
                "active_player_id": r.active_player_id,
                "narration_lines": len(r.narration_snapshot),
                "parent_game_id": r.parent_game_id,
                "branched_from_step": r.branched_from_step,
                "created_at": r.created_at,
            }
            for r in records
        ]

    def get_snapshot(self, game_id: str, step_index: int) -> TurnSnapshotRecord | None:
        records = self._load_all_snapshots(game_id)
        for rec in records:
            if rec.step_index == step_index:
                return rec
        return None

    def get_latest_snapshot(self, game_id: str) -> TurnSnapshotRecord | None:
        records = self._load_all_snapshots(game_id)
        return records[-1] if records else None

    def list_branches_for_source(self, source_game_id: str) -> list[WhatIfBranchMetadata]:
        db_branches = self._load_branches_from_db(source_game_id)
        merged: dict[str, WhatIfBranchMetadata] = {b.branch_game_id: b for b in db_branches}
        for b in self._mem_branches.values():
            if b.source_game_id == source_game_id:
                merged[b.branch_game_id] = b
        return sorted(merged.values(), key=lambda x: x.created_at)

    def get_branch_metadata(self, branch_game_id: str) -> WhatIfBranchMetadata | None:
        if branch_game_id in self._mem_branches:
            return self._mem_branches[branch_game_id]
        return self._load_single_branch_from_db(branch_game_id)

    def compare_lines(
        self,
        *,
        source_game_id: str,
        branch_game_id: str,
        source_step: int | None = None,
        branch_step: int | None = None,
        perspective_player_id: str | None = None,
    ) -> dict[str, Any]:
        src_rec = (
            self.get_snapshot(source_game_id, source_step)
            if source_step is not None
            else self.get_latest_snapshot(source_game_id)
        )
        br_rec = (
            self.get_snapshot(branch_game_id, branch_step)
            if branch_step is not None
            else self.get_latest_snapshot(branch_game_id)
        )
        if src_rec is None or br_rec is None:
            raise KeyError("No se encontraron snapshots suficientes para comparar ambas líneas.")

        src_eval = evaluate_board_advantage(
            src_rec.tcg_id, src_rec.state_snapshot, perspective_player_id=perspective_player_id
        )
        br_eval = evaluate_board_advantage(
            br_rec.tcg_id,
            br_rec.state_snapshot,
            perspective_player_id=src_eval["perspective_player_id"],
        )

        delta = round(br_eval["advantage_score"] - src_eval["advantage_score"], 2)
        if delta > 0.5:
            verdict = "what_if_better"
            summary = (
                f"La línea 'What-If' mejora la posición de {src_eval['perspective_player_id']} "
                f"en +{delta} puntos tácticos frente a la línea original."
            )
        elif delta < -0.5:
            verdict = "original_better"
            summary = (
                f"La línea original conserva mayor ventaja ({abs(delta)} puntos por encima "
                f"de la bifurcación 'What-If')."
            )
        else:
            verdict = "even"
            summary = "Ambas líneas mantienen un equilibrio táctico equivalente hasta este paso."

        return {
            "tcg_id": src_rec.tcg_id,
            "perspective_player_id": src_eval["perspective_player_id"],
            "source": {
                "game_id": source_game_id,
                "step_index": src_rec.step_index,
                "turn_number": src_rec.turn_number,
                "phase": src_rec.phase,
                "evaluation": src_eval,
            },
            "what_if": {
                "game_id": branch_game_id,
                "step_index": br_rec.step_index,
                "turn_number": br_rec.turn_number,
                "phase": br_rec.phase,
                "evaluation": br_eval,
            },
            "advantage_delta": delta,
            "verdict": verdict,
            "tactical_summary": summary,
        }

    # --- Persistencia PostgreSQL 17 (best-effort para no romper tests sin BD activa) ---

    def _fetch_next_step_from_db(self, game_id: str) -> int | None:
        if not self._dsn:
            return None
        try:
            import psycopg

            with psycopg.connect(self._dsn, connect_timeout=2) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT COALESCE(MAX(step_index) + 1, 0) FROM duel_turn_snapshots WHERE game_id = %s",
                        (game_id,),
                    )
                    row = cur.fetchone()
                    return int(row[0]) if row is not None else None
        except Exception:
            return None

    def _persist_snapshot_db(self, record: TurnSnapshotRecord) -> None:
        if not self._dsn:
            return
        try:
            import json
            import psycopg

            with psycopg.connect(self._dsn, connect_timeout=2) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO duel_turn_snapshots (
                            game_id, tcg_id, step_index, turn_number, phase, active_player_id,
                            state_snapshot, narration_snapshot, parent_game_id, branched_from_step
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s, %s)
                        ON CONFLICT (game_id, step_index) DO UPDATE SET
                            turn_number = EXCLUDED.turn_number,
                            phase = EXCLUDED.phase,
                            active_player_id = EXCLUDED.active_player_id,
                            state_snapshot = EXCLUDED.state_snapshot,
                            narration_snapshot = EXCLUDED.narration_snapshot
                        """,
                        (
                            record.game_id,
                            record.tcg_id,
                            record.step_index,
                            record.turn_number,
                            record.phase,
                            record.active_player_id,
                            json.dumps(record.state_snapshot),
                            json.dumps(record.narration_snapshot),
                            record.parent_game_id,
                            record.branched_from_step,
                        ),
                    )
                conn.commit()
        except Exception:
            return

    def _persist_branch_db(self, meta: WhatIfBranchMetadata) -> None:
        if not self._dsn:
            return
        try:
            import psycopg

            with psycopg.connect(self._dsn, connect_timeout=2) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO duel_what_if_branches (
                            branch_game_id, source_game_id, tcg_id,
                            branched_at_step, branched_at_turn, label, created_by
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (branch_game_id) DO NOTHING
                        """,
                        (
                            meta.branch_game_id,
                            meta.source_game_id,
                            meta.tcg_id,
                            meta.branched_at_step,
                            meta.branched_at_turn,
                            meta.label,
                            meta.created_by,
                        ),
                    )
                conn.commit()
        except Exception:
            return

    def _load_all_snapshots(self, game_id: str) -> list[TurnSnapshotRecord]:
        mem = {r.step_index: r for r in self._mem_snapshots.get(game_id, [])}
        if self._dsn:
            try:
                import psycopg

                with psycopg.connect(self._dsn, connect_timeout=2) as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            SELECT game_id, tcg_id, step_index, turn_number, phase, active_player_id,
                                   state_snapshot, narration_snapshot, parent_game_id, branched_from_step,
                                   created_at
                            FROM duel_turn_snapshots
                            WHERE game_id = %s
                            ORDER BY step_index ASC
                            """,
                            (game_id,),
                        )
                        for row in cur.fetchall():
                            rec = TurnSnapshotRecord(
                                game_id=row[0],
                                tcg_id=row[1],
                                step_index=int(row[2]),
                                turn_number=int(row[3]),
                                phase=row[4],
                                active_player_id=row[5],
                                state_snapshot=row[6] if isinstance(row[6], dict) else {},
                                narration_snapshot=row[7] if isinstance(row[7], list) else [],
                                parent_game_id=row[8],
                                branched_from_step=row[9],
                                created_at=row[10].isoformat() if hasattr(row[10], "isoformat") else str(row[10]),
                            )
                            mem.setdefault(rec.step_index, rec)
            except Exception:
                pass
        return [mem[k] for k in sorted(mem.keys())]

    def _load_branches_from_db(self, source_game_id: str) -> list[WhatIfBranchMetadata]:
        if not self._dsn:
            return []
        try:
            import psycopg

            with psycopg.connect(self._dsn, connect_timeout=2) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT branch_game_id, source_game_id, tcg_id,
                               branched_at_step, branched_at_turn, label, created_by, created_at
                        FROM duel_what_if_branches
                        WHERE source_game_id = %s
                        ORDER BY created_at ASC
                        """,
                        (source_game_id,),
                    )
                    items: list[WhatIfBranchMetadata] = []
                    for row in cur.fetchall():
                        items.append(
                            WhatIfBranchMetadata(
                                branch_game_id=row[0],
                                source_game_id=row[1],
                                tcg_id=row[2],
                                branched_at_step=int(row[3]),
                                branched_at_turn=int(row[4]),
                                label=row[5],
                                created_by=row[6],
                                created_at=row[7].isoformat() if hasattr(row[7], "isoformat") else str(row[7]),
                            )
                        )
                    return items
        except Exception:
            return []

    def _load_single_branch_from_db(self, branch_game_id: str) -> WhatIfBranchMetadata | None:
        if not self._dsn:
            return None
        try:
            import psycopg

            with psycopg.connect(self._dsn, connect_timeout=2) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT branch_game_id, source_game_id, tcg_id,
                               branched_at_step, branched_at_turn, label, created_by, created_at
                        FROM duel_what_if_branches
                        WHERE branch_game_id = %s
                        """,
                        (branch_game_id,),
                    )
                    row = cur.fetchone()
                    if row is None:
                        return None
                    return WhatIfBranchMetadata(
                        branch_game_id=row[0],
                        source_game_id=row[1],
                        tcg_id=row[2],
                        branched_at_step=int(row[3]),
                        branched_at_turn=int(row[4]),
                        label=row[5],
                        created_by=row[6],
                        created_at=row[7].isoformat() if hasattr(row[7], "isoformat") else str(row[7]),
                    )
        except Exception:
            return None