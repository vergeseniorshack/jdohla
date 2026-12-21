# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

from fastapi.testclient import TestClient

from card_tcg_ia.api.app import app
from card_tcg_ia.api.routers.auth_router import get_account_store
from card_tcg_ia.auth.store import UserAccountStore
from card_tcg_ia.config import AppSettings
from card_tcg_ia.notifications.mailer import NotificationMailer, SMTPConfig, SMTPProviderPreset


def _isolated_client() -> tuple[TestClient, UserAccountStore]:
    settings = AppSettings(
        jwt_secret_key="test-jwt-secret-key-with-at-least-32-bytes",
        master_encryption_key="test-master-vault-key-at-least-32-bytes",
        auth_max_failed_attempts=3,
        auth_lockout_minutes=10,
    )
    mailer = NotificationMailer(config=SMTPConfig.from_provider(SMTPProviderPreset.GMAIL, enabled=False))
    store = UserAccountStore(settings=settings, mailer=mailer, enable_external_io=False)
    app.dependency_overrides[get_account_store] = lambda: store
    return TestClient(app), store


def test_register_login_profile_email_password_and_dashboard_flow() -> None:
    client, store = _isolated_client()
    try:
        reg_resp = client.post(
            "/api/v1/auth/register",
            json={
                "alias": "KaibaCorp_01",
                "first_name": "Seto",
                "last_name": "Kaiba",
                "nationality": "co",
                "birth_date": "1998-10-25",
                "email": "Seto.Kaiba@Example.com",
                "password": "BlueEyes#2026!",
                "confirm_password": "BlueEyes#2026!",
                "preferred_tcgs": ["duel_monsters", "magic"],
                "terms_accepted": True,
            },
        )
        assert reg_resp.status_code == 201
        body = reg_resp.json()
        token = body["access_token"]
        user_id = body["user"]["user_id"]
        assert body["user"]["nationality"] == "CO"
        assert body["user"]["email"] == "seto.kaiba@example.com"
        assert body["user"]["preferred_tcgs"] == ["duel_monsters", "magic"]

        headers = {"Authorization": f"Bearer {token}"}

        # Guardar API Key propia (BYOK) cifrada y verificar que nunca vuelve en claro
        key_resp = client.put(
            "/api/v1/auth/me/ai-keys",
            headers=headers,
            json={
                "provider_id": "openai",
                "api_key": "sk-proj-superSecretPlayerKey9876",
                "preferred_model": "gpt-4.1-mini",
                "is_default": True,
            },
        )
        assert key_resp.status_code == 200
        assert key_resp.json()["masked_hint"] == "sk-p...9876"
        resolved = store.resolve_decrypted_user_api_key(user_id)
        assert resolved == ("openai", "sk-proj-superSecretPlayerKey9876", "gpt-4.1-mini")

        # Actualizar Correo desde el perfil
        email_resp = client.patch(
            "/api/v1/auth/me/email",
            headers=headers,
            json={
                "current_password": "BlueEyes#2026!",
                "new_email": "president@kaibacorp.co",
                "confirm_new_email": "president@kaibacorp.co",
            },
        )
        assert email_resp.status_code == 200
        assert email_resp.json()["email"] == "president@kaibacorp.co"

        # Actualizar Contraseña desde el perfil (revoca refresh tokens previos)
        pw_resp = client.patch(
            "/api/v1/auth/me/password",
            headers=headers,
            json={
                "current_password": "BlueEyes#2026!",
                "new_password": "ObeliskTormentor$2026!",
                "confirm_new_password": "ObeliskTormentor$2026!",
            },
        )
        assert pw_resp.status_code == 200

        # Refresh anterior debe fallar tras cambio de contraseña
        ref_fail = client.post("/api/v1/auth/refresh", json={"refresh_token": body["refresh_token"]})
        assert ref_fail.status_code == 401

        # Login con nueva contraseña y consultar Dashboard
        login_ok = client.post(
            "/api/v1/auth/login",
            json={"identifier": "KaibaCorp_01", "password": "ObeliskTormentor$2026!"},
        )
        assert login_ok.status_code == 200

        dash_resp = client.get("/api/v1/auth/me/dashboard", headers=headers)
        assert dash_resp.status_code == 200
        dash = dash_resp.json()
        assert len(dash["rankings_by_tcg"]) == 2
        assert dash["configured_ai_providers"][0]["provider_id"] == "openai"
    finally:
        app.dependency_overrides.clear()


def test_account_lockout_after_max_failed_logins() -> None:
    client, _ = _isolated_client()
    try:
        client.post(
            "/api/v1/auth/register",
            json={
                "alias": "YugiMuto",
                "first_name": "Yugi",
                "last_name": "Muto",
                "nationality": "MX",
                "birth_date": "1999-06-04",
                "email": "yugi@kamegame.mx",
                "password": "ExodiaObliterate#99",
                "confirm_password": "ExodiaObliterate#99",
                "preferred_tcgs": ["duel_monsters"],
                "terms_accepted": True,
            },
        )
        for _ in range(3):
            r = client.post(
                "/api/v1/auth/login",
                json={"identifier": "YugiMuto", "password": "WrongPassword!1"},
            )
            assert r.status_code == 401

        locked = client.post(
            "/api/v1/auth/login",
            json={"identifier": "YugiMuto", "password": "ExodiaObliterate#99"},
        )
        assert locked.status_code == 429
    finally:
        app.dependency_overrides.clear()