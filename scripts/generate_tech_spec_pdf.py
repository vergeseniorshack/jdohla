# free signals: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def build_pdf(output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=letter,
        leftMargin=0.75 * inch,
        rightMargin=0.75 * inch,
        topMargin=0.75 * inch,
        bottomMargin=0.75 * inch,
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "DocTitle",
        parent=styles["Heading1"],
        fontSize=18,
        leading=22,
        textColor=colors.HexColor("#0F172A"),
        spaceAfter=6,
    )
    subtitle_style = ParagraphStyle(
        "DocSubtitle",
        parent=styles["Normal"],
        fontSize=10,
        leading=14,
        textColor=colors.HexColor("#475569"),
        spaceAfter=14,
    )
    h2_style = ParagraphStyle(
        "SectionHeading",
        parent=styles["Heading2"],
        fontSize=13,
        leading=17,
        textColor=colors.HexColor("#1E3A8A"),
        spaceBefore=12,
        spaceAfter=6,
    )
    body_style = ParagraphStyle(
        "BodyCopy",
        parent=styles["Normal"],
        fontSize=9.5,
        leading=13.5,
        textColor=colors.HexColor("#1E293B"),
        spaceAfter=6,
    )

    story = [
        Paragraph("Card TCG IA — Technical Backend Specification", title_style),
        Paragraph(
            "Version 0.2.0a1 | Stack: Python 3.13, FastAPI, PostgreSQL 17, Redis 7, Docker Compose",
            subtitle_style,
        ),
        Paragraph("1. Core Engines & Multi-TCG Architecture", h2_style),
        Paragraph(
            "The backend unifies Duel Monsters, Pokemon TCG, and Magic: The Gathering under a shared "
            "GameEngine, EventBus, and Pydantic state model layer (`src/card_tcg_ia/core/` and `plugins/`), "
            "exposed through FastAPI (`src/card_tcg_ia/api/app.py`) and interactive CLI tools.",
            body_style,
        ),
        Paragraph("2. AI Tactical Copilot, Multi-LLM Gateway, Agents & MCP", h2_style),
        Paragraph(
            "The `src/card_tcg_ia/ai/` package and `src/card_tcg_ia/api/ai_router.py` provide tactical "
            "guidance, token budget estimation, guardrail enforcement (`ai_cooldown_seconds`, "
            "`ai_max_calls_per_duel`), and external integrations:",
            body_style,
        ),
    ]

    ai_modules_data = [
        ["Module / Endpoint", "Responsibility"],
        ["ai/providers.py", "MultiProviderLLMGateway supporting heuristic_local, Gemini, Groq, OpenAI, Anthropic, DeepSeek, xAI, Mistral, and Ollama with safe fallback."],
        ["ai/agents.py", "ExternalAgentHub (Perplexity, Devin, OpenAI Agent) and MCPAgentBridge (JSON-RPC 2.0 for Claude Code / Cowork)."],
        ["ai/tcg_prompts.py", "Compact board digest builder, state hashing for cache keys, and TCG-specific tactical prompts."],
        ["ai/memory.py", "CoachMemoryStore managing Redis cache/cooldowns/call caps and PostgreSQL ai_* tables."],
        ["ai/copilot.py", "TacticalCopilotEngine combining heuristic validation, memory context, guardrails, and OrbVisualState."],
        ["api/ai_router.py", "REST & MCP routes under /api/v1/ai/* and /api/v1/duels/{game_id}/ai/*."],
    ]
    t_ai = Table(ai_modules_data, colWidths=[1.8 * inch, 5.2 * inch])
    t_ai.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A8A")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(t_ai)
    story.append(Spacer(1, 10))

    story.append(Paragraph("3. Hybrid Persistence: PostgreSQL 17 & Redis 7", h2_style))
    story.append(
        Paragraph(
            "Duel sessions (`DuelSessionStore` in `src/card_tcg_ia/api/session_store.py`) write snapshots "
            "to Redis 7 (`tcg:duel:session:{game_id}`) for low-latency access and persist them in PostgreSQL 17 "
            "(`duel_sessions`) for durable rehydration across container restarts.",
            body_style,
        )
    )

    schema_data = [
        ["Table / Store", "Purpose & Key Fields"],
        ["duel_sessions", "Persists game_id, tcg_id, turn, phase, active_player_id, winner_player_id, victory_reason, state_snapshot, and narration_log."],
        ["ai_player_profiles", "Stores player_key, tcg_id, playstyle, matches_analyzed, wins_count, draws_count, win_rate, and suggestions metrics."],
        ["ai_opponent_scouting", "Tracks encounters, wins_against, losses_against, draws_against, detected_archetype, and threat patterns."],
        ["ai_tournament_insights", "Records per-round tournament results, MVP/underperforming cards, sideboard notes, and coach_notes."],
        ["ai_telemetry", "Logs provider_id, model_id, agent_connector, prompt/completion/total tokens, cost, latency_ms, fallback_triggered, and orb_state."],
    ]
    t_db = Table(schema_data, colWidths=[1.8 * inch, 5.2 * inch])
    t_db.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(t_db)

    doc.build(story)


if __name__ == "__main__":
    build_pdf(Path("docs/Card TCG IA — Technical Backend Specification.pdf"))
    print("Updated PDF successfully.")