# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from card_tcg_ia.api.app import RATE_LIMITER, app

client = TestClient(app, raise_server_exceptions=False)


def test_security_headers_and_no_store_on_sensitive_routes(monkeypatch) -> None:
    health = client.get("/health")
    assert health.status_code == 200
    assert health.headers.get("x-content-type-options") == "nosniff"
    assert health.headers.get("x-frame-options") == "DENY"
    assert health.headers.get("referrer-policy") == "strict-origin-when-cross-origin"
    assert "camera=()" in (health.headers.get("permissions-policy") or "")

    # Rutas financieras/P2P deben incluir Cache-Control: no-store
    inv = client.get(
        "/api/v1/social/exchange/inventory/demo_user",
        params={"tcg_id": "magic"},
    )
    assert inv.status_code == 200
    assert "no-store" in (inv.headers.get("cache-control") or "")

    # En producción se activa HSTS automáticamente
    monkeypatch.setenv("APP_ENV", "production")
    prod_health = client.get("/health")
    assert "max-age=31536000" in (prod_health.headers.get("strict-transport-security") or "")


def test_perimeter_rate_limiter_blocks_burst_with_retry_after(monkeypatch) -> None:
    RATE_LIMITER.reset()
    monkeypatch.setenv("RATE_LIMIT_API_PER_MIN", "3")
    bucket_id = f"attacker-ip-{uuid.uuid4().hex[:6]}"
    headers = {
        "X-Enforce-Rate-Limit": "true",
        "X-Rate-Limit-Bucket": bucket_id,
    }

    for _ in range(3):
        ok_resp = client.get("/health", headers=headers)
        assert ok_resp.status_code == 200

    blocked = client.get("/health", headers=headers)
    assert blocked.status_code == 429
    assert blocked.headers.get("retry-after") is not None
    assert blocked.headers.get("x-content-type-options") == "nosniff"


def test_root_jsonrpc_mcp_locked_down_in_production_without_token(monkeypatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("MCP_BRIDGE_TOKEN", raising=False)

    resp = client.post(
        "/api/v1/ai/mcp",
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
    )
    assert resp.status_code == 401