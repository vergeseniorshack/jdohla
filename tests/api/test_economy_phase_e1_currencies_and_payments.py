# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
from __future__ import annotations

import json
import time
import uuid

import pytest
from fastapi.testclient import TestClient

from card_tcg_ia.api.app import CURRENCY_SERVICE, app
from card_tcg_ia.api.infra.security_guard import create_hs256_access_token
from card_tcg_ia.economy.crypto_ledger import build_stripe_style_signature

client = TestClient(app)


def _auth(user_id: str) -> dict[str, str]:
    tok = create_hs256_access_token(user_id=user_id, roles=["player"])
    return {"Authorization": f"Bearer {tok}", "X-Enforce-Auth": "true"}


def test_localized_fiat_gem_pricing_for_colombia_mexico_and_europe() -> None:
    co = client.get("/api/v1/economy/gems/packages", params={"country_code": "CO"}).json()
    assert co["fiat_currency"] == "COP"
    pouch_co = co["packages"][0]
    assert pouch_co["pricing"]["zero_decimal"] is True
    assert pouch_co["pricing"]["display_price"].startswith("COP $")
    assert pouch_co["pricing"]["amount_minor"] >= 20000

    mx = client.get("/api/v1/economy/gems/packages", params={"country_code": "MX"}).json()
    assert mx["fiat_currency"] == "MXN"
    assert mx["packages"][0]["pricing"]["display_price"].startswith("MX$")

    es = client.get("/api/v1/economy/gems/packages", params={"country_code": "ES"}).json()
    assert es["fiat_currency"] == "EUR"
    assert es["packages"][0]["pricing"]["display_price"].startswith("€")


@pytest.mark.parametrize(
    ("tcg_id", "expected_currency"),
    [
        ("duel_monsters", "KAIBA_CREDITS"),
        ("pokemon", "POKE_TOKENS"),
        ("magic", "AETHER_GOLD"),
    ],
)
def test_quest_and_level_rewards_credit_tcg_currency_and_block_double_claim(
    tcg_id: str, expected_currency: str
) -> None:
    user = f"earner_{tcg_id}_{uuid.uuid4().hex[:6]}"
    milestone_id = f"lvl5-{uuid.uuid4().hex[:6]}"

    claim = client.post(
        "/api/v1/economy/rewards/claim",
        headers=_auth(user),
        json={
            "user_id": user,
            "tcg_id": tcg_id,
            "milestone_type": "level_up_standard",
            "unique_milestone_id": milestone_id,
        },
    )
    assert claim.status_code == 200
    body = claim.json()
    assert body["soft_currency_granted"]["currency_code"] == expected_currency
    assert body["soft_currency_granted"]["amount"] == 500
    assert body["bonus_gems_granted"]["amount"] == 25

    # Intentar reclamar el mismo hito otra vez debe rechazarse con 400
    dup = client.post(
        "/api/v1/economy/rewards/claim",
        headers=_auth(user),
        json={
            "user_id": user,
            "tcg_id": tcg_id,
            "milestone_type": "level_up_standard",
            "unique_milestone_id": milestone_id,
        },
    )
    assert dup.status_code == 400


def test_stripe_checkout_signed_webhook_encrypted_receipt_and_dispute_guard() -> None:
    buyer = f"gem_buyer_{uuid.uuid4().hex[:6]}"

    # 1) Crear orden localizada en COP con Idempotency-Key
    checkout = client.post(
        "/api/v1/economy/gems/checkout",
        headers={**_auth(buyer), "Idempotency-Key": f"chk-{buyer}"},
        json={
            "user_id": buyer,
            "package_sku": "gems_chest_1200",
            "country_code": "CO",
        },
    )
    assert checkout.status_code == 200
    order = checkout.json()
    order_id = order["order_id"]
    expected_cop = order["localized_pricing"]["amount_minor"]
    assert order["localized_pricing"]["fiat_currency"] == "COP"
    assert order["pci_mode"] == "hosted_redirect_zero_card_storage"

    event_payload = {
        "id": f"evt_{uuid.uuid4().hex[:12]}",
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "id": order["provider_session_id"],
                "client_reference_id": order_id,
                "amount_total": expected_cop,
                "currency": "cop",
                "payment_intent": f"pi_{uuid.uuid4().hex[:10]}",
                "card_last4": "4242",
                "card_brand": "visa",
                "three_d_secure_authenticated": True,
            }
        },
    }
    raw_bytes = json.dumps(event_payload).encode("utf-8")

    # 2) Webhook sin firma o con timestamp expirado (> 5 min) -> 401
    no_sig = client.post("/api/v1/economy/webhooks/stripe", content=raw_bytes)
    assert no_sig.status_code == 401

    old_sig = build_stripe_style_signature(raw_bytes, timestamp=int(time.time()) - 900)
    replay_attack = client.post(
        "/api/v1/economy/webhooks/stripe",
        content=raw_bytes,
        headers={"Stripe-Signature": old_sig},
    )
    assert replay_attack.status_code == 401

    # 3) Webhook con firma válida acredita 1,000 pagadas + 200 bono = 1,200 Gemas Nexus
    valid_sig = build_stripe_style_signature(raw_bytes)
    ok_wh = client.post(
        "/api/v1/economy/webhooks/stripe",
        content=raw_bytes,
        headers={"Stripe-Signature": valid_sig},
    )
    assert ok_wh.status_code == 200
    assert ok_wh.json()["credited_gems"] == 1200

    wallets = client.get(f"/api/v1/economy/wallets/{buyer}", headers=_auth(buyer)).json()
    gem_w = next(w for w in wallets["wallets"] if w["currency_code"] == "NEXUS_GEMS")
    assert gem_w["balance"] == 1200
    assert gem_w["paid_balance"] == 1000
    assert gem_w["bonus_balance"] == 200
    assert wallets["ledger_integrity"]["valid"] is True

    # 4) El dueño puede descifrar su recibo; un tercero recibe 403
    receipt_resp = client.get(
        f"/api/v1/economy/orders/{order_id}/receipt",
        params={"user_id": buyer},
        headers=_auth(buyer),
    )
    assert receipt_resp.status_code == 200
    assert receipt_resp.json()["receipt"]["card_last4"] == "4242"

    intruder_resp = client.get(
        f"/api/v1/economy/orders/{order_id}/receipt",
        params={"user_id": buyer},
        headers=_auth("other_player"),
    )
    assert intruder_resp.status_code == 403

    # 5) Webhook de reembolso revierte las 1,200 Gemas atómicamente
    refund_payload = {
        "id": f"evt_ref_{uuid.uuid4().hex[:10]}",
        "type": "charge.refunded",
        "data": {"object": {"client_reference_id": order_id}},
    }
    ref_bytes = json.dumps(refund_payload).encode("utf-8")
    ref_sig = build_stripe_style_signature(ref_bytes)
    ref_resp = client.post(
        "/api/v1/economy/webhooks/stripe",
        content=ref_bytes,
        headers={"Stripe-Signature": ref_sig},
    )
    assert ref_resp.status_code == 200
    assert ref_resp.json()["status"] == "refunded"

    after_refund = client.get(
        f"/api/v1/economy/wallets/{buyer}", headers=_auth(buyer)
    ).json()
    gem_after = next(
        w for w in after_refund["wallets"] if w["currency_code"] == "NEXUS_GEMS"
    )
    assert gem_after["balance"] == 0


def test_tamper_evident_hmac_chain_freezes_wallet_on_unauthorized_balance_edit() -> None:
    victim = f"audit_user_{uuid.uuid4().hex[:6]}"
    client.post(
        "/api/v1/economy/rewards/claim",
        headers=_auth(victim),
        json={
            "user_id": victim,
            "tcg_id": "magic",
            "milestone_type": "daily_quest_easy",
            "unique_milestone_id": "q1",
        },
    )

    # Simular que alguien altera directamente el saldo en memoria/BD sin firma HMAC válida
    wallet = CURRENCY_SERVICE._wallets[(victim, "AETHER_GOLD")]
    wallet.balance = 999999

    audit = client.get(f"/api/v1/economy/ledger/{victim}", headers=_auth(victim)).json()
    assert audit["integrity"]["valid"] is False
    assert audit["integrity"]["wallet_auto_frozen"] is True
    assert CURRENCY_SERVICE._wallets[(victim, "AETHER_GOLD")].is_frozen is True