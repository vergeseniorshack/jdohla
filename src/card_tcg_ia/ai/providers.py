# free signals: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from typing import Any, Callable

from pydantic import BaseModel, Field

from card_tcg_ia.ai.models import (
    AIProviderKind,
    AssistantMode,
    TokenUsageMetrics,
)
from card_tcg_ia.config import AppSettings, get_settings

# ============================================================================
# GUÍA RÁPIDA DE MODELOS POPULARES (Descomentar / configurar en .env)
# ----------------------------------------------------------------------------
# 1. Google Gemini (Free Tier recomendado para iniciar):
#    AI_PROVIDER=gemini | AI_MODEL=gemini-2.5-flash  (o gemini-2.5-pro)
#
# 2. Groq Cloud (Free Tier ultra-rápido):
#    AI_PROVIDER=groq | AI_MODEL=llama-3.3-70b-versatile (o qwen-qwq-32b)
#
# 3. OpenAI / ChatGPT:
#    AI_PROVIDER=openai | AI_MODEL=gpt-4.1-mini (o gpt-4o / o3-mini)
#
# 4. Anthropic / Claude:
#    AI_PROVIDER=anthropic | AI_MODEL=claude-3-7-sonnet-latest (o claude-3-5-haiku-latest)
#
# 5. DeepSeek / xAI Grok / Mistral:
#    AI_PROVIDER=deepseek | AI_MODEL=deepseek-chat (o deepseek-reasoner)
#    AI_PROVIDER=xai      | AI_MODEL=grok-3-mini
#    AI_PROVIDER=mistral  | AI_MODEL=mistral-small-latest
#
# 6. Ollama Local (Sin llaves externas):
#    AI_PROVIDER=ollama   | AI_MODEL=qwen2.5:7b (o llama3.1:8b)
# ============================================================================

HttpTransport = Callable[[urllib.request.Request, float], dict[str, Any]]


class ProviderSpec(BaseModel):
    """Ficha descriptiva y tarifas estimadas de referencia por 1M de tokens (USD)."""

    provider: AIProviderKind
    display_name: str
    default_model: str
    env_key_name: str | None
    has_free_tier: bool
    protocol: str
    approx_input_usd_per_1m: float = 0.0
    approx_output_usd_per_1m: float = 0.0
    notes: str = ""


PROVIDER_CATALOG: dict[AIProviderKind, ProviderSpec] = {
    AIProviderKind.HEURISTIC_LOCAL: ProviderSpec(
        provider=AIProviderKind.HEURISTIC_LOCAL,
        display_name="Heuristic Local Strategist (Built-in)",
        default_model="heuristic-v1",
        env_key_name=None,
        has_free_tier=True,
        protocol="internal",
        approx_input_usd_per_1m=0.0,
        approx_output_usd_per_1m=0.0,
        notes="Motor determinista offline sin consumo de tokens ni latencia de red.",
    ),
    AIProviderKind.GEMINI: ProviderSpec(
        provider=AIProviderKind.GEMINI,
        display_name="Google Gemini Developer API",
        default_model="gemini-2.5-flash",
        env_key_name="GEMINI_API_KEY",
        has_free_tier=True,
        protocol="gemini_rest",
        approx_input_usd_per_1m=0.0,
        approx_output_usd_per_1m=0.0,
        notes="Nivel gratuito disponible en AI Studio (sujeto a cuotas RPM/RPD).",
    ),
    AIProviderKind.GROQ: ProviderSpec(
        provider=AIProviderKind.GROQ,
        display_name="Groq Cloud Inference",
        default_model="llama-3.3-70b-versatile",
        env_key_name="GROQ_API_KEY",
        has_free_tier=True,
        protocol="openai_compatible",
        approx_input_usd_per_1m=0.0,
        approx_output_usd_per_1m=0.0,
        notes="Inferencia de baja latencia con cuota gratuita para desarrollo.",
    ),
    AIProviderKind.OPENAI: ProviderSpec(
        provider=AIProviderKind.OPENAI,
        display_name="OpenAI (ChatGPT API)",
        default_model="gpt-4.1-mini",
        env_key_name="OPENAI_API_KEY",
        has_free_tier=False,
        protocol="openai_compatible",
        approx_input_usd_per_1m=0.40,
        approx_output_usd_per_1m=1.60,
        notes="Tarifas de referencia aproximadas sujetas al modelo elegido.",
    ),
    AIProviderKind.ANTHROPIC: ProviderSpec(
        provider=AIProviderKind.ANTHROPIC,
        display_name="Anthropic (Claude API)",
        default_model="claude-3-7-sonnet-latest",
        env_key_name="ANTHROPIC_API_KEY",
        has_free_tier=False,
        protocol="anthropic_messages",
        approx_input_usd_per_1m=3.00,
        approx_output_usd_per_1m=15.00,
        notes="Soporta lectura de caché de contexto y razonamiento táctico detallado.",
    ),
    AIProviderKind.DEEPSEEK: ProviderSpec(
        provider=AIProviderKind.DEEPSEEK,
        display_name="DeepSeek API",
        default_model="deepseek-chat",
        env_key_name="DEEPSEEK_API_KEY",
        has_free_tier=False,
        protocol="openai_compatible",
        approx_input_usd_per_1m=0.27,
        approx_output_usd_per_1m=1.10,
        notes="Endpoint compatible con formato OpenAI Chat Completions.",
    ),
    AIProviderKind.XAI: ProviderSpec(
        provider=AIProviderKind.XAI,
        display_name="xAI (Grok API)",
        default_model="grok-3-mini",
        env_key_name="XAI_API_KEY",
        has_free_tier=False,
        protocol="openai_compatible",
        approx_input_usd_per_1m=0.30,
        approx_output_usd_per_1m=0.50,
        notes="Endpoint compatible con formato OpenAI Chat Completions.",
    ),
    AIProviderKind.MISTRAL: ProviderSpec(
        provider=AIProviderKind.MISTRAL,
        display_name="Mistral AI API",
        default_model="mistral-small-latest",
        env_key_name="MISTRAL_API_KEY",
        has_free_tier=True,
        protocol="openai_compatible",
        approx_input_usd_per_1m=0.10,
        approx_output_usd_per_1m=0.30,
        notes="Compatible con OpenAI Chat Completions.",
    ),
    AIProviderKind.OLLAMA: ProviderSpec(
        provider=AIProviderKind.OLLAMA,
        display_name="Ollama Local Runtime",
        default_model="qwen2.5:7b",
        env_key_name=None,
        has_free_tier=True,
        protocol="openai_compatible",
        approx_input_usd_per_1m=0.0,
        approx_output_usd_per_1m=0.0,
        notes="Ejecución local auto-hospedada sin envío de datos a terceros.",
    ),
}


class LLMGenerationResult(BaseModel):
    """Resultado normalizado de cualquier proveedor LLM o fallback local."""

    raw_text: str
    parsed_json: dict[str, Any] = Field(default_factory=dict)
    telemetry: TokenUsageMetrics


def _default_http_transport(req: urllib.request.Request, timeout: float) -> dict[str, Any]:
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = resp.read().decode("utf-8")
        return json.loads(body)


def extract_json_object(text: str) -> dict[str, Any]:
    """Extrae un objeto JSON limpio incluso si el modelo lo envolvió en bloques markdown."""
    cleaned = text.strip()
    if not cleaned:
        return {}
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        loaded = json.loads(cleaned)
        return loaded if isinstance(loaded, dict) else {"data": loaded}
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if match:
            try:
                loaded = json.loads(match.group(0))
                return loaded if isinstance(loaded, dict) else {}
            except json.JSONDecodeError:
                return {}
        return {}


def estimate_cost_usd(
    provider: AIProviderKind,
    prompt_tokens: int,
    completion_tokens: int,
) -> float:
    spec = PROVIDER_CATALOG[provider]
    in_cost = (max(0, prompt_tokens) / 1_000_000.0) * spec.approx_input_usd_per_1m
    out_cost = (max(0, completion_tokens) / 1_000_000.0) * spec.approx_output_usd_per_1m
    return round(in_cost + out_cost, 6)


class MultiProviderLLMGateway:
    """
    Puerta de enlace unificada Multi-LLM por API REST con telemetría de tokens
    y respaldo automático hacia el motor heurístico local.
    """

    def __init__(
        self,
        settings: AppSettings | None = None,
        transport: HttpTransport | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.transport = transport or _default_http_transport

    def resolve_provider_kind(self, override: str | None = None) -> AIProviderKind:
        raw = (override or self.settings.ai_provider or "heuristic_local").strip().lower()
        try:
            return AIProviderKind(raw)
        except ValueError:
            return AIProviderKind.HEURISTIC_LOCAL

    def list_available_providers(self) -> list[dict[str, Any]]:
        """Devuelve el estado de configuración de cada proveedor para diagnósticos / UI."""
        items: list[dict[str, Any]] = []
        active = self.resolve_provider_kind()
        for kind, spec in PROVIDER_CATALOG.items():
            configured = self._has_credentials(kind)
            items.append(
                {
                    "provider_id": kind.value,
                    "display_name": spec.display_name,
                    "default_model": spec.default_model,
                    "has_free_tier": spec.has_free_tier,
                    "configured": configured,
                    "is_active": kind == active,
                    "env_key_name": spec.env_key_name,
                    "notes": spec.notes,
                }
            )
        return items

    def generate_structured_advice(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        fallback_payload: dict[str, Any],
        mode: AssistantMode = AssistantMode.TACTICAL_HINT,
        provider_override: str | None = None,
        model_override: str | None = None,
    ) -> LLMGenerationResult:
        """
        Invoca al proveedor configurado pidiendo JSON estructurado.
        Si falta la API Key o ocurre error HTTP/timeout y `ai_fallback_to_heuristic` está activo,
        retorna `fallback_payload` registrando el motivo exacto en `telemetry`.
        """
        provider = self.resolve_provider_kind(provider_override)
        spec = PROVIDER_CATALOG[provider]
        model = model_override or self.settings.ai_model or spec.default_model

        if provider == AIProviderKind.HEURISTIC_LOCAL:
            return self._build_heuristic_result(
                fallback_payload, mode=mode, fallback_triggered=False, reason=None
            )

        if not self._has_credentials(provider):
            reason = f"missing_api_key:{spec.env_key_name}"
            if self.settings.ai_fallback_to_heuristic:
                return self._build_heuristic_result(
                    fallback_payload, mode=mode, fallback_triggered=True, reason=reason
                )
            raise RuntimeError(f"Falta configurar {spec.env_key_name} para {provider.value}.")

        started = time.perf_counter()
        try:
            if spec.protocol == "gemini_rest":
                result = self._call_gemini(
                    model=model,
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    mode=mode,
                    started_at=started,
                )
            elif spec.protocol == "anthropic_messages":
                result = self._call_anthropic(
                    model=model,
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    mode=mode,
                    started_at=started,
                )
            else:
                result = self._call_openai_compatible(
                    provider=provider,
                    model=model,
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    mode=mode,
                    started_at=started,
                )
            if not result.parsed_json:
                result.parsed_json = fallback_payload
            return result
        except Exception as exc:
            reason = f"{type(exc).__name__}"
            if isinstance(exc, urllib.error.HTTPError):
                reason = f"http_{exc.code}"
            if self.settings.ai_fallback_to_heuristic:
                return self._build_heuristic_result(
                    fallback_payload, mode=mode, fallback_triggered=True, reason=reason
                )
            raise

    def _has_credentials(self, provider: AIProviderKind) -> bool:
        if provider in {AIProviderKind.HEURISTIC_LOCAL, AIProviderKind.OLLAMA}:
            return True
        key_map: dict[AIProviderKind, str | None] = {
            AIProviderKind.GEMINI: self.settings.gemini_api_key,
            AIProviderKind.GROQ: self.settings.groq_api_key,
            AIProviderKind.OPENAI: self.settings.openai_api_key,
            AIProviderKind.ANTHROPIC: self.settings.anthropic_api_key,
            AIProviderKind.DEEPSEEK: self.settings.deepseek_api_key,
            AIProviderKind.XAI: self.settings.xai_api_key,
            AIProviderKind.MISTRAL: self.settings.mistral_api_key,
        }
        return bool(key_map.get(provider))

    def _build_heuristic_result(
        self,
        payload: dict[str, Any],
        *,
        mode: AssistantMode,
        fallback_triggered: bool,
        reason: str | None,
    ) -> LLMGenerationResult:
        raw = json.dumps(payload, ensure_ascii=False)
        metrics = TokenUsageMetrics(
            provider_id=AIProviderKind.HEURISTIC_LOCAL,
            model_id="heuristic-v1",
            interaction_mode=mode,
            prompt_tokens=0,
            completion_tokens=0,
            total_tokens=0,
            estimated_cost_usd=0.0,
            latency_ms=0.2,
            fallback_triggered=fallback_triggered,
            fallback_reason=reason,
        )
        return LLMGenerationResult(raw_text=raw, parsed_json=payload, telemetry=metrics)

    def _call_gemini(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        mode: AssistantMode,
        started_at: float,
    ) -> LLMGenerationResult:
        base = self.settings.gemini_base_url.rstrip("/")
        url = f"{base}/models/{model}:generateContent?key={self.settings.gemini_api_key}"
        body = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": self.settings.ai_temperature,
                "maxOutputTokens": self.settings.ai_max_output_tokens,
                "responseMimeType": "application/json",
            },
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        data = self.transport(req, self.settings.ai_timeout_seconds)
        latency_ms = round((time.perf_counter() - started_at) * 1000.0, 2)

        candidates = data.get("candidates") or []
        text = ""
        if candidates:
            parts = (candidates[0].get("content") or {}).get("parts") or []
            text = "".join(str(p.get("text", "")) for p in parts)

        usage = data.get("usageMetadata") or {}
        prompt_tokens = int(usage.get("promptTokenCount", 0))
        completion_tokens = int(usage.get("candidatesTokenCount", 0))
        cached_tokens = int(usage.get("cachedContentTokenCount", 0))
        reasoning_tokens = int(usage.get("thoughtsTokenCount", 0))
        total_tokens = int(usage.get("totalTokenCount", prompt_tokens + completion_tokens))

        telemetry = TokenUsageMetrics(
            provider_id=AIProviderKind.GEMINI,
            model_id=model,
            interaction_mode=mode,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            cached_tokens=cached_tokens,
            reasoning_tokens=reasoning_tokens,
            total_tokens=total_tokens,
            estimated_cost_usd=estimate_cost_usd(
                AIProviderKind.GEMINI, prompt_tokens, completion_tokens
            ),
            latency_ms=latency_ms,
        )
        return LLMGenerationResult(
            raw_text=text,
            parsed_json=extract_json_object(text),
            telemetry=telemetry,
        )

    def _call_openai_compatible(
        self,
        *,
        provider: AIProviderKind,
        model: str,
        system_prompt: str,
        user_prompt: str,
        mode: AssistantMode,
        started_at: float,
    ) -> LLMGenerationResult:
        endpoint_map: dict[AIProviderKind, tuple[str, str | None]] = {
            AIProviderKind.GROQ: (self.settings.groq_base_url, self.settings.groq_api_key),
            AIProviderKind.OPENAI: (self.settings.openai_base_url, self.settings.openai_api_key),
            AIProviderKind.DEEPSEEK: (
                self.settings.deepseek_base_url,
                self.settings.deepseek_api_key,
            ),
            AIProviderKind.XAI: (self.settings.xai_base_url, self.settings.xai_api_key),
            AIProviderKind.MISTRAL: (
                self.settings.mistral_base_url,
                self.settings.mistral_api_key,
            ),
            AIProviderKind.OLLAMA: (self.settings.ollama_base_url, "ollama-local"),
        }
        base_url, api_key = endpoint_map[provider]
        url = f"{base_url.rstrip('/')}/chat/completions"
        body: dict[str, Any] = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": self.settings.ai_temperature,
            "max_tokens": self.settings.ai_max_output_tokens,
            "response_format": {"type": "json_object"},
        }
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        data = self.transport(req, self.settings.ai_timeout_seconds)
        latency_ms = round((time.perf_counter() - started_at) * 1000.0, 2)

        choices = data.get("choices") or []
        text = ""
        if choices:
            text = str((choices[0].get("message") or {}).get("content", ""))

        usage = data.get("usage") or {}
        prompt_tokens = int(usage.get("prompt_tokens", 0))
        completion_tokens = int(usage.get("completion_tokens", 0))
        prompt_details = usage.get("prompt_tokens_details") or {}
        comp_details = usage.get("completion_tokens_details") or {}
        cached_tokens = int(prompt_details.get("cached_tokens", 0))
        reasoning_tokens = int(comp_details.get("reasoning_tokens", 0))
        total_tokens = int(usage.get("total_tokens", prompt_tokens + completion_tokens))

        telemetry = TokenUsageMetrics(
            provider_id=provider,
            model_id=model,
            interaction_mode=mode,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            cached_tokens=cached_tokens,
            reasoning_tokens=reasoning_tokens,
            total_tokens=total_tokens,
            estimated_cost_usd=estimate_cost_usd(provider, prompt_tokens, completion_tokens),
            latency_ms=latency_ms,
        )
        return LLMGenerationResult(
            raw_text=text,
            parsed_json=extract_json_object(text),
            telemetry=telemetry,
        )

    def _call_anthropic(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        mode: AssistantMode,
        started_at: float,
    ) -> LLMGenerationResult:
        url = f"{self.settings.anthropic_base_url.rstrip('/')}/messages"
        body = {
            "model": model,
            "system": system_prompt,
            "max_tokens": self.settings.ai_max_output_tokens,
            "temperature": self.settings.ai_temperature,
            "messages": [{"role": "user", "content": user_prompt}],
        }
        headers = {
            "Content-Type": "application/json",
            "x-api-key": str(self.settings.anthropic_api_key),
            "anthropic-version": "2023-06-01",
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        data = self.transport(req, self.settings.ai_timeout_seconds)
        latency_ms = round((time.perf_counter() - started_at) * 1000.0, 2)

        blocks = data.get("content") or []
        text = "".join(
            str(block.get("text", "")) for block in blocks if block.get("type") == "text"
        )
        usage = data.get("usage") or {}
        prompt_tokens = int(usage.get("input_tokens", 0))
        completion_tokens = int(usage.get("output_tokens", 0))
        cached_tokens = int(usage.get("cache_read_input_tokens", 0))
        total_tokens = prompt_tokens + completion_tokens

        telemetry = TokenUsageMetrics(
            provider_id=AIProviderKind.ANTHROPIC,
            model_id=model,
            interaction_mode=mode,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            cached_tokens=cached_tokens,
            total_tokens=total_tokens,
            estimated_cost_usd=estimate_cost_usd(
                AIProviderKind.ANTHROPIC, prompt_tokens, completion_tokens
            ),
            latency_ms=latency_ms,
        )
        return LLMGenerationResult(
            raw_text=text,
            parsed_json=extract_json_object(text),
            telemetry=telemetry,
        )