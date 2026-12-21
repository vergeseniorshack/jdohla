from __future__ import annotations

import json
import uuid
from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient

from card_tcg_ia.api.app import app
from card_tcg_ia.api.infra.security_guard import create_hs256_access_token
from card_tcg_ia.economy.crypto_ledger import build_stripe_style_signature

client = TestClient(app)


def _auth(user_id: str) -> dict[str, str]:
    tok = create_hs256_access_token(user_id=user_id, roles=["player"])
    return {"Authorization": f"Bearer {tok}", "X-Enforce-Auth": "true"}


def _fund_player_with_stripe_gems(user_id: str, package_sku: str = "gems_relic_3200") -> int:
    chk = client.post(
        "/api/v1/economy/gems/checkout",
        headers=_auth(user_id),
        json={"user_id": user_id, "package_sku": package_sku, "country_code": "CO"},
    ).json()
    evt = {
        "id": f"evt_{uuid.uuid4().hex[:12]}",
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "id": chk["provider_session_id"],
                "client_reference_id": chk["order_id"],
                "amount_total": chk["localized_pricing"]["amount_minor"],
                "currency": "cop",
            }
        },
    }
    raw = json.dumps(evt).encode("utf-8")
    wh = client.post(
        "/api/v1/economy/webhooks/stripe",
        content=raw,
        headers={"Stripe-Signature": build_stripe_style_signature(raw)},
    )
    assert wh.status_code == 200
    return int(wh.json()["new_gem_balance"])


def test_store_catalogs_expose_tcg_specific_accessories_and_currencies() -> None:
    ygo_cat = client.get("/api/v1/economy/store/duel_monsters/catalog").json()
    assert ygo_cat["native_soft_currency"] == "KAIBA_CREDITS"
    assert "duel_disk" in ygo_cat["categories"]
    assert "playmat" in ygo_cat["categories"]
    assert "card_sleeve" in ygo_cat["categories"]

    pkm_cat = client.get("/api/v1/economy/store/pokemon/catalog").json()
    assert pkm_cat["native_soft_currency"] == "POKE_TOKENS"
    assert "flip_coin" in pkm_cat["categories"]
    assert "damage_counters_set" in pkm_cat["categories"]
    assert "deck_box" in pkm_cat["categories"]

    mtg_cat = client.get("/api/v1/economy/store/magic/catalog").json()
    assert mtg_cat["native_soft_currency"] == "AETHER_GOLD"
    assert "battlefield_arena" in mtg_cat["categories"]
    assert "table_companion" in mtg_cat["categories"]
    assert "basic_land_art" in mtg_cat["categories"]


def test_cross_currency_isolation_booster_card_delivery_and_loadout_equip() -> None:
    player = f"duelist_{uuid.uuid4().hex[:6]}"

    # Ganar 2,000 KAIBA_CREDITS + 150 Gemas Bono subiendo hito de nivel 10 en YGO
    reward = client.post(
        "/api/v1/economy/rewards/claim",
        headers=_auth(player),
        json={
            "user_id": player,
            "tcg_id": "duel_monsters",
            "milestone_type": "level_up_milestone_10",
            "unique_milestone_id": "stage10",
        },
    )
    assert reward.status_code == 200

    # 1) Intentar pagar unas fundas YGO con moneda de Pokémon (POKE_TOKENS) -> 400
    wrong_curr = client.post(
        "/api/v1/economy/store/duel_monsters/purchase",
        headers=_auth(player),
        json={
            "user_id": player,
            "item_sku": "ygo_sleeve_millennium_gold",
            "pay_with_currency": "POKE_TOKENS",
        },
    )
    assert wrong_curr.status_code == 400

    # 2) Comprar fundas YGO legítimamente con KAIBA_CREDITS (1,500 KC) -> quedan 500 KC
    buy_sleeve = client.post(
        "/api/v1/economy/store/duel_monsters/purchase",
        headers={**_auth(player), "Idempotency-Key": f"buy-slv-{player}"},
        json={
            "user_id": player,
            "item_sku": "ygo_sleeve_millennium_gold",
            "pay_with_currency": "KAIBA_CREDITS",
        },
    )
    assert buy_sleeve.status_code == 200
    assert buy_sleeve.json()["remaining_balance"] == 500

    # 3) Intentar comprar las mismas fundas únicas (max_per_user=1) por segunda vez -> 400
    dup_cosmetic = client.post(
        "/api/v1/economy/store/duel_monsters/purchase",
        headers=_auth(player),
        json={
            "user_id": player,
            "item_sku": "ygo_sleeve_millennium_gold",
            "pay_with_currency": "NEXUS_GEMS",
        },
    )
    assert dup_cosmetic.status_code == 400

    # 4) Comprar Sobre YGO con los 500 KC restantes -> entrega 5 cartas al inventario del jugador
    buy_pack = client.post(
        "/api/v1/economy/store/duel_monsters/purchase",
        headers=_auth(player),
        json={
            "user_id": player,
            "item_sku": "ygo_pack_legend_blue_eyes",
            "pay_with_currency": "KAIBA_CREDITS",
            "quantity": 1,
        },
    )
    assert buy_pack.status_code == 200
    granted = buy_pack.json()["granted_cards"]
    assert sum(c["quantity"] for c in granted) == 5

    p2p_inv = client.get(
        f"/api/v1/social/exchange/inventory/{player}",
        params={"tcg_id": "duel_monsters"},
    ).json()
    assert sum(c["owned_qty"] for c in p2p_inv["inventory"]) == 5

    # 5) Equipar las fundas compradas en la mesa de YGO y verificar que no se puedan equipar en Magic
    bad_equip = client.post(
        "/api/v1/economy/cosmetics/magic/equip",
        headers=_auth(player),
        json={"user_id": player, "item_sku": "ygo_sleeve_millennium_gold"},
    )
    assert bad_equip.status_code == 400

    ok_equip = client.post(
        "/api/v1/economy/cosmetics/duel_monsters/equip",
        headers=_auth(player),
        json={"user_id": player, "item_sku": "ygo_sleeve_millennium_gold"},
    )
    assert ok_equip.status_code == 200
    loadout = ok_equip.json()["equipped_loadout"]
    assert loadout["duel_monsters:card_sleeve"]["item_sku"] == "ygo_sleeve_millennium_gold"


def test_gem_only_companion_unidirectional_exchange_and_concurrent_purchase_safety() -> None:
    mage = f"planeswalker_{uuid.uuid4().hex[:6]}"
    initial_gems = _fund_player_with_stripe_gems(mage, "gems_chest_1200")
    assert initial_gems == 1200

    # 1) Mascota de Magic exclusiva de Gemas rechaza AETHER_GOLD -> 400
    soft_attempt = client.post(
        "/api/v1/economy/store/magic/purchase",
        headers=_auth(mage),
        json={
            "user_id": mage,
            "item_sku": "mtg_pet_clockwork_owl",
            "pay_with_currency": "AETHER_GOLD",
        },
    )
    assert soft_attempt.status_code == 400

    # 2) Conversión unidireccional: 300 NEXUS_GEMS -> 3,000 AETHER_GOLD (quedan 900 Gemas)
    fx = client.post(
        "/api/v1/economy/gems/exchange",
        headers=_auth(mage),
        json={"user_id": mage, "tcg_id": "magic", "gems_to_spend": 300},
    )
    assert fx.status_code == 200
    assert fx.json()["credited_amount"] == 3000
    assert fx.json()["remaining_gems"] == 900

    # 3) Carrera concurrente: 6 hilos intentan comprar simultáneamente la mascota única (450 Gemas)
    def _race_buy(_idx: int) -> int:
        with TestClient(app) as local_client:
            r = local_client.post(
                "/api/v1/economy/store/magic/purchase",
                headers=_auth(mage),
                json={
                    "user_id": mage,
                    "item_sku": "mtg_pet_clockwork_owl",
                    "pay_with_currency": "NEXUS_GEMS",
                },
            )
            return r.status_code

    with ThreadPoolExecutor(max_workers=6) as pool:
        statuses = list(pool.map(_race_buy, range(6)))

    assert statuses.count(200) == 1
    assert statuses.count(400) == 5

    # Verificar saldo exacto (900 - 450 = 450 Gemas) e integridad HMAC intacta
    summary = client.get(f"/api/v1/economy/wallets/{mage}", headers=_auth(mage)).json()
    gem_wallet = next(
        w for w in summary["wallets"] if w["currency_code"] == "NEXUS_GEMS"
    )
    assert gem_wallet["balance"] == 450
    assert summary["ledger_integrity"]["valid"] is True