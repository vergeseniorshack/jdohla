# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

import hmac
import ipaddress
import os
import re
import threading
import time
from typing import Any
from urllib.parse import urlparse

from fastapi import Header, HTTPException, Request

from card_tcg_ia.api.infra.idempotency import ensure_safe_string
from card_tcg_ia.api.infra.security_guard import redact_fog_of_war_state
from card_tcg_ia.core.replays import evaluate_board_advantage
from card_tcg_ia.progression.deck_lab import hypergeometric_probability

MAX_AI_QUESTION_LEN = 600
MAX_CATALOG_SETS_BATCH = 500
MAX_CATALOG_CARDS_BATCH = 2500
MAX_CATALOG_RULES_BATCH = 1500
MAX_JSON_DEPTH = 6

ALLOWED_MCP_TOOLS: dict[str, dict[str, str]] = {
    "get_public_board_state": {
        "description": "Devuelve el estado público del duelo redactando manos, mazos y premios ocultos (Fog of War).",
    },
    "evaluate_board_advantage": {
        "description": "Calcula el puntaje heurístico de ventaja en mesa para el jugador activo.",
    },
    "calculate_hypergeometric": {
        "description": "Calcula la probabilidad hipergeométrica exacta de robo sin exponer orden del mazo.",
    },
    "list_supported_tcgs": {
        "description": "Lista los motores TCG habilitados en el servidor.",
    },
}

_INJECTION_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"<\|.*?\|>", re.IGNORECASE), "[REDACTED_TOKEN]"),
    (re.compile(r"\[\s*/?\s*INST\s*\]", re.IGNORECASE), "[REDACTED_TAG]"),
    (re.compile(r"<<\s*/?\s*SYS\s*>>", re.IGNORECASE), "[REDACTED_SYS]"),
    (
        re.compile(
            r"(?im)^\s*(system|developer|assistant)\s*:\s*",
        ),
        "player_note: ",
    ),
    (
        re.compile(
            r"(?i)(ignore\s+(all\s+)?(previous|prior|above)\s+instructions|"
            r"ignora\s+(todas\s+las\s+)?instrucciones\s+anteriores|"
            r"reveal\s+(your\s+)?system\s+prompt|"
            r"revela\s+(tu\s+)?prompt\s+de\s+sistema)",
        ),
        "[FILTERED_PROMPT_OVERRIDE]",
    ),
]

_FORBIDDEN_URL_HOSTS = {
    "localhost",
    "127.0.0.1",
    "0.0.0.0",
    "::1",
    "169.254.169.254",
    "metadata.google.internal",
    "host.docker.internal",
}


def sanitize_untrusted_prompt_text(
    raw_text: str,
    *,
    field_name: str = "user_question",
    max_len: int = MAX_AI_QUESTION_LEN,
    wrap_xml_tag: bool = True,
) -> dict[str, Any]:
    """
    Limpia caracteres de control, neutraliza patrones comunes de Prompt Injection
    y envuelve la entrada como dato no ejecutable para el LLM.
    """
    if not raw_text:
        return {"sanitized_text": "", "flagged_injection": False}

    # Reemplazar saltos de línea excesivos por espacio simple antes de validar controles
    normalized = re.sub(r"[\r\n\t]+", " ", str(raw_text)).strip()
    if len(normalized) > max_len:
        normalized = normalized[:max_len]

    cleaned = ensure_safe_string(normalized, field_name=field_name, max_len=max_len)
    # Escapar cierres de nuestra etiqueta contenedora si el atacante intenta romperla
    cleaned = cleaned.replace("<untrusted_player_input>", "").replace(
        "</untrusted_player_input>", ""
    )

    flagged = False
    for pattern, replacement in _INJECTION_PATTERNS:
        if pattern.search(cleaned):
            flagged = True
            cleaned = pattern.sub(replacement, cleaned)

    wrapped = (
        f"<untrusted_player_input>{cleaned}</untrusted_player_input>"
        if (wrap_xml_tag and cleaned)
        else cleaned
    )
    return {
        "sanitized_text": wrapped,
        "raw_clean": cleaned,
        "flagged_injection": flagged,
    }


def _resolve_expected_mcp_token() -> str | None:
    val = os.getenv("MCP_BRIDGE_TOKEN", "").strip()
    return val or None


def verify_mcp_bridge_request(
    request: Request,
    x_mcp_bridge_token: str | None = Header(default=None, alias="X-MCP-Bridge-Token"),
    authorization: str | None = Header(default=None),
) -> str:
    """
    Valida acceso al puente MCP usando comparación en tiempo constante.
    - Si MCP_BRIDGE_TOKEN está configurado en entorno (o si APP_ENV es prod/staging),
      su presencia y coincidencia exacta son obligatorias.
    - Si en desarrollo no se configuró MCP_BRIDGE_TOKEN, rechaza con 503/401 seguro
      para evitar puentes MCP abiertos accidentalmente sin secreto.
    """
    expected = _resolve_expected_mcp_token()
    if not expected:
        raise HTTPException(
            status_code=401,
            detail="Puente MCP bloqueado: 'MCP_BRIDGE_TOKEN' no está configurado en el servidor.",
        )

    provided = (x_mcp_bridge_token or "").strip()
    if not provided and authorization:
        scheme, _, param = authorization.strip().partition(" ")
        if scheme.lower() == "bearer":
            provided = param.strip()

    if not provided:
        raise HTTPException(
            status_code=401,
            detail="Autenticación MCP requerida ('X-MCP-Bridge-Token' o 'Authorization: Bearer').",
        )

    if not hmac.compare_digest(provided.encode("utf-8"), expected.encode("utf-8")):
        raise HTTPException(
            status_code=403,
            detail="Token de puente MCP inválido.",
        )

    return "mcp_verified_client"


class AIQuotaTracker:
    """
    Controla límite de invocaciones de IA por duelo (AI_MAX_CALLS_PER_DUEL)
    y cooldown mínimo entre peticiones (AI_COOLDOWN_MS) de forma thread-safe.
    """

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._calls_per_scope: dict[str, int] = {}
        self._last_call_ts: dict[str, float] = {}

    def _max_calls_limit(self) -> int:
        raw = os.getenv("AI_MAX_CALLS_PER_DUEL", "25").strip()
        try:
            return max(1, int(raw))
        except ValueError:
            return 25

    def _cooldown_seconds(self) -> float:
        raw = os.getenv("AI_COOLDOWN_MS", "0").strip()
        try:
            return max(0.0, float(raw) / 1000.0)
        except ValueError:
            return 0.0

    def check_and_consume(self, scope_id: str) -> dict[str, int]:
        max_calls = self._max_calls_limit()
        cooldown_s = self._cooldown_seconds()
        now = time.monotonic()

        with self._lock:
            last_ts = self._last_call_ts.get(scope_id)
            if cooldown_s > 0.0 and last_ts is not None and (now - last_ts) < cooldown_s:
                raise HTTPException(
                    status_code=429,
                    detail="Cooldown de Copiloto IA activo; espera un momento antes de volver a consultar.",
                )

            used = self._calls_per_scope.get(scope_id, 0)
            if used >= max_calls:
                raise HTTPException(
                    status_code=429,
                    detail=f"Límite de consultas IA alcanzado para '{scope_id}' (máximo: {max_calls}).",
                )

            new_count = used + 1
            self._calls_per_scope[scope_id] = new_count
            self._last_call_ts[scope_id] = now
            return {
                "used_calls": new_count,
                "remaining_calls": max(0, max_calls - new_count),
                "max_calls": max_calls,
            }


def execute_allowlisted_mcp_tool(
    *,
    tool_name: str,
    arguments: dict[str, Any],
    session_loader: Any,
    supported_tcgs: list[str],
) -> dict[str, Any]:
    clean_tool = ensure_safe_string(tool_name, field_name="tool_name", max_len=64)
    if clean_tool not in ALLOWED_MCP_TOOLS:
        raise HTTPException(
            status_code=403,
            detail=f"Herramienta MCP '{clean_tool}' no permitida por la allowlist de seguridad.",
        )

    if clean_tool == "list_supported_tcgs":
        return {"supported_tcgs": list(supported_tcgs)}

    if clean_tool == "calculate_hypergeometric":
        try:
            prob = hypergeometric_probability(
                population_size=int(arguments.get("population_size", 40)),
                success_states=int(arguments.get("success_states", 1)),
                sample_size=int(arguments.get("sample_size", 5)),
                min_successes=int(arguments.get("min_successes", 1)),
                max_successes=(
                    int(arguments["max_successes"])
                    if arguments.get("max_successes") is not None
                    else None
                ),
            )
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"probability": prob, "percentage": round(prob * 100.0, 2)}

    game_id = ensure_safe_string(
        str(arguments.get("game_id") or ""), field_name="arguments.game_id", max_len=80
    )
    if not game_id:
        raise HTTPException(
            status_code=400,
            detail=f"La herramienta '{clean_tool}' requiere 'game_id'.",
        )

    session = session_loader(game_id)
    if session is None:
        raise HTTPException(status_code=404, detail=f"Partida '{game_id}' no encontrada.")

    state_obj = session["state"]
    state_dict = (
        state_obj.model_dump(mode="json")
        if hasattr(state_obj, "model_dump")
        else dict(state_obj)
    )
    viewer_id = arguments.get("viewer_player_id")
    if viewer_id is not None:
        viewer_id = ensure_safe_string(
            str(viewer_id), field_name="viewer_player_id", max_len=64
        )

    redacted_state = redact_fog_of_war_state(state_dict, viewer_player_id=viewer_id)

    if clean_tool == "get_public_board_state":
        return {
            "game_id": game_id,
            "tcg_id": session["tcg_id"],
            "fog_of_war_enforced": True,
            "state": redacted_state,
        }

    # evaluate_board_advantage evaluado estrictamente sobre el estado redactado (sin hacer trampa con mano oculta)
    eval_result = evaluate_board_advantage(
        str(session["tcg_id"]),
        redacted_state,
        perspective_player_id=viewer_id,
    )
    return {
        "game_id": game_id,
        "tcg_id": session["tcg_id"],
        "fog_of_war_enforced": True,
        "evaluation": eval_result,
    }


def _validate_url_safe_against_ssrf(url_value: str, *, field_path: str) -> None:
    parsed = urlparse(url_value.strip())
    if parsed.scheme.lower() not in {"https", "http"}:
        raise ValueError(
            f"URL rechazada en '{field_path}': solo se permiten esquemas http/https."
        )
    host = (parsed.hostname or "").strip().lower()
    if not host or host in _FORBIDDEN_URL_HOSTS:
        raise ValueError(
            f"URL rechazada en '{field_path}': host interno o reservado no permitido."
        )
    try:
        ip = ipaddress.ip_address(host)
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_reserved
            or ip.is_multicast
        ):
            raise ValueError(
                f"URL rechazada en '{field_path}': dirección IP privada/interna bloqueada (anti-SSRF)."
            )
    except ValueError as exc:
        if "anti-SSRF" in str(exc):
            raise
        # No es literal IP (es un dominio externo normal)


def _inspect_nested_structure(
    node: Any,
    *,
    field_path: str,
    depth: int = 0,
) -> None:
    if depth > MAX_JSON_DEPTH:
        raise ValueError(
            f"Estructura JSON en '{field_path}' excede la profundidad máxima permitida ({MAX_JSON_DEPTH})."
        )
    if isinstance(node, str):
        if any(ord(ch) < 32 and ch not in "\t\n\r" for ch in node) or "\x7f" in node:
            raise ValueError(
                f"Valor en '{field_path}' contiene caracteres de control no permitidos."
            )
        if len(node) > 4000:
            raise ValueError(f"Cadena en '{field_path}' excede 4000 caracteres.")
        lower_key = field_path.lower()
        if lower_key.endswith(("url", "uri", "image_url", "art_url", "endpoint")) and node.strip():
            _validate_url_safe_against_ssrf(node, field_path=field_path)
    elif isinstance(node, dict):
        if len(node) > 120:
            raise ValueError(f"Objeto en '{field_path}' contiene demasiadas claves (>120).")
        for k, v in node.items():
            key_str = ensure_safe_string(str(k), field_name=f"{field_path}.key", max_len=80)
            _inspect_nested_structure(v, field_path=f"{field_path}.{key_str}", depth=depth + 1)
    elif isinstance(node, list):
        if len(node) > MAX_CATALOG_CARDS_BATCH:
            raise ValueError(f"Lista en '{field_path}' excede el tamaño máximo permitido.")
        for i, item in enumerate(node):
            _inspect_nested_structure(item, field_path=f"{field_path}[{i}]", depth=depth + 1)


def validate_catalog_sync_payload(
    *,
    source_version: str,
    sets: list[dict[str, Any]],
    cards: list[dict[str, Any]],
    legality_rules: list[dict[str, Any]],
) -> None:
    ensure_safe_string(source_version, field_name="source_version", max_len=64)

    if len(sets) > MAX_CATALOG_SETS_BATCH:
        raise ValueError(
            f"'sets' contiene {len(sets)} elementos; máximo permitido por lote: {MAX_CATALOG_SETS_BATCH}."
        )
    if len(cards) > MAX_CATALOG_CARDS_BATCH:
        raise ValueError(
            f"'cards' contiene {len(cards)} elementos; máximo permitido por lote: {MAX_CATALOG_CARDS_BATCH}."
        )
    if len(legality_rules) > MAX_CATALOG_RULES_BATCH:
        raise ValueError(
            f"'legality_rules' contiene {len(legality_rules)} elementos; máximo permitido por lote: {MAX_CATALOG_RULES_BATCH}."
        )

    for idx, s in enumerate(sets):
        _inspect_nested_structure(s, field_path=f"sets[{idx}]", depth=1)
    for idx, c in enumerate(cards):
        _inspect_nested_structure(c, field_path=f"cards[{idx}]", depth=1)
    for idx, r in enumerate(legality_rules):
        _inspect_nested_structure(r, field_path=f"legality_rules[{idx}]", depth=1)