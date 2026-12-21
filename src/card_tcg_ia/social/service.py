from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal
from uuid import uuid4

from card_tcg_ia.social.models import (
    ChatMessageItem,
    DeckOverviewItem,
    ExpansionSummaryItem,
    ExtendedDashboardMetrics,
    FriendEntry,
    GlobalFavoriteOrMostUsedCard,
    InviteStatus,
    MatchOutcome,
    MatchRecordItem,
    NotificationItem,
    NotificationKind,
    PresenceStatus,
    SearchScope,
    TradeWishlistEntry,
    UniversalSearchResponse,
    UniversalSearchResultItem,
)

DEFAULT_AVATAR_URL = "/static/avatars/default-duelist.svg"
SUPPORTED_WORLDS: tuple[str, ...] = ("duel_monsters", "pokemon", "magic")
DEFAULT_WORLD_ID = "duel_monsters"

_DEFAULT_CATALOG_CARDS: list[dict[str, str]] = [
    {"id": "dm-dark-magician", "title": "Dark Magician", "subtitle": "Spellcaster · ATK 2500 / DEF 2100", "tcg": "duel_monsters"},
    {"id": "dm-blue-eyes", "title": "Blue-Eyes White Dragon", "subtitle": "Dragon · ATK 3000 / DEF 2500", "tcg": "duel_monsters"},
    {"id": "pk-charizard-ex", "title": "Charizard ex", "subtitle": "Fire · Stage 2 · HP 330", "tcg": "pokemon"},
    {"id": "pk-pikachu-ex", "title": "Pikachu ex", "subtitle": "Lightning · Basic · HP 200", "tcg": "pokemon"},
    {"id": "mtg-lightning-bolt", "title": "Lightning Bolt", "subtitle": "Instant · 3 Damage", "tcg": "magic"},
    {"id": "mtg-counterspell", "title": "Counterspell", "subtitle": "Instant · Counter target spell", "tcg": "magic"},
]

_DEFAULT_EXPANSIONS: list[ExpansionSummaryItem] = [
    ExpansionSummaryItem(expansion_code="LOB", name="Legend of Blue Eyes White Dragon", tcg_id="duel_monsters", release_year=2002, owned_or_seen_cards=12),
    ExpansionSummaryItem(expansion_code="SV04", name="Paradox Rift", tcg_id="pokemon", release_year=2023, owned_or_seen_cards=9),
    ExpansionSummaryItem(expansion_code="MH3", name="Modern Horizons 3", tcg_id="magic", release_year=2024, owned_or_seen_cards=15),
]


class SocialPlatformService:
    """Gestiona perfil social ampliado, buscador universal, amigos/bloqueos, presencia, duelos, vitrina y campana."""

    def __init__(self, state_file_path: str | Path | None = None) -> None:
        self._state_path = Path(state_file_path) if state_file_path else None
        self._avatars: dict[str, str] = {}
        self._active_worlds: dict[str, str] = {}
        self._explicit_favorites: dict[str, GlobalFavoriteOrMostUsedCard] = {}
        self._decks: dict[str, list[DeckOverviewItem]] = {}
        self._expansions: dict[str, list[ExpansionSummaryItem]] = {}
        self._friends: dict[str, set[str]] = {}
        self._blocked: dict[str, set[str]] = {}
        self._presence: dict[str, tuple[PresenceStatus, str | None]] = {}
        self._friend_invites: dict[str, dict] = {}
        self._duel_invites: dict[str, dict] = {}
        self._chat_messages: list[ChatMessageItem] = []
        self._notifications: dict[str, list[NotificationItem]] = {}
        self._notif_prefs: dict[str, dict] = {}
        self._matches: dict[str, list[MatchRecordItem]] = {}
        self._trade_wishlist: dict[str, list[TradeWishlistEntry]] = {}
        if self._state_path and self._state_path.exists():
            self._load_state()

    def _save_state(self) -> None:
        if not self._state_path:
            return
        self._state_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "avatars": self._avatars,
            "active_worlds": self._active_worlds,
            "explicit_favorites": {k: v.model_dump(mode="json") for k, v in self._explicit_favorites.items()},
            "decks": {k: [d.model_dump(mode="json") for d in v] for k, v in self._decks.items()},
            "expansions": {k: [e.model_dump(mode="json") for e in v] for k, v in self._expansions.items()},
            "friends": {k: sorted(v) for k, v in self._friends.items()},
            "blocked": {k: sorted(v) for k, v in self._blocked.items()},
            "presence": {k: [v[0], v[1]] for k, v in self._presence.items()},
            "friend_invites": self._friend_invites,
            "duel_invites": self._duel_invites,
            "chat_messages": [m.model_dump(mode="json") for m in self._chat_messages],
            "notifications": {
                k: [n.model_dump(mode="json") for n in v] for k, v in self._notifications.items()
            },
            "notif_prefs": self._notif_prefs,
            "matches": {k: [m.model_dump(mode="json") for m in v] for k, v in self._matches.items()},
            "trade_wishlist": {
                k: [w.model_dump(mode="json") for w in v] for k, v in self._trade_wishlist.items()
            },
        }
        self._state_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    def _load_state(self) -> None:
        if not self._state_path or not self._state_path.exists():
            return
        raw = json.loads(self._state_path.read_text(encoding="utf-8"))
        self._avatars = dict(raw.get("avatars", {}))
        self._active_worlds = {
            k: (v if v in SUPPORTED_WORLDS else DEFAULT_WORLD_ID)
            for k, v in raw.get("active_worlds", {}).items()
        }
        self._explicit_favorites = {
            k: GlobalFavoriteOrMostUsedCard.model_validate(v)
            for k, v in raw.get("explicit_favorites", {}).items()
        }
        self._decks = {
            k: [DeckOverviewItem.model_validate(item) for item in v]
            for k, v in raw.get("decks", {}).items()
        }
        self._expansions = {
            k: [ExpansionSummaryItem.model_validate(item) for item in v]
            for k, v in raw.get("expansions", {}).items()
        }
        self._friends = {k: set(v) for k, v in raw.get("friends", {}).items()}
        self._blocked = {k: set(v) for k, v in raw.get("blocked", {}).items()}
        self._presence = {
            k: (v[0], v[1] if len(v) > 1 else None)
            for k, v in raw.get("presence", {}).items()
            if isinstance(v, list) and len(v) >= 1
        }
        self._friend_invites = dict(raw.get("friend_invites", {}))
        self._duel_invites = dict(raw.get("duel_invites", {}))
        self._chat_messages = [ChatMessageItem.model_validate(m) for m in raw.get("chat_messages", [])]
        self._notifications = {
            k: [NotificationItem.model_validate(n) for n in v]
            for k, v in raw.get("notifications", {}).items()
        }
        self._notif_prefs = dict(raw.get("notif_prefs", {}))
        self._matches = {
            k: [MatchRecordItem.model_validate(m) for m in v]
            for k, v in raw.get("matches", {}).items()
        }
        self._trade_wishlist = {
            k: [TradeWishlistEntry.model_validate(w) for w in v]
            for k, v in raw.get("trade_wishlist", {}).items()
        }

    # --- Mundo activo multi-TCG ---

    def get_or_create_profile(self, user_id: str) -> dict:
        active_tcg = self._active_worlds.get(user_id)
        if active_tcg not in SUPPORTED_WORLDS:
            active_tcg = DEFAULT_WORLD_ID
            self._active_worlds[user_id] = active_tcg
            self._save_state()
        return {"user_id": user_id, "active_tcg": active_tcg}

    def set_active_world(self, user_id: str, tcg_id: str) -> dict:
        normalized = tcg_id.strip().lower()
        if normalized not in SUPPORTED_WORLDS:
            raise ValueError(f"Mundo TCG no soportado: {tcg_id}")
        self._active_worlds[user_id] = normalized
        self._save_state()
        return {"user_id": user_id, "active_tcg": normalized}

    def get_active_world(self, user_id: str) -> str:
        return self.get_or_create_profile(user_id)["active_tcg"]

    # --- Dashboard y carta favorita global ---

    def get_avatar(self, user_id: str) -> str:
        return self._avatars.get(user_id, DEFAULT_AVATAR_URL)

    def set_avatar(self, user_id: str, avatar_url: str) -> str:
        cleaned = avatar_url.strip()
        self._avatars[user_id] = cleaned
        self._save_state()
        return cleaned

    def set_explicit_favorite_card(
        self, user_id: str, card_id: str, card_name: str, tcg_id: str
    ) -> GlobalFavoriteOrMostUsedCard:
        fav = GlobalFavoriteOrMostUsedCard(
            card_id=card_id,
            card_name=card_name,
            tcg_id=tcg_id.lower(),
            is_explicit_favorite=True,
        )
        self._explicit_favorites[user_id] = fav
        self._save_state()
        return fav

    def ensure_starter_collections(self, user_id: str, preferred_tcgs: list[str]) -> None:
        changed = False
        if user_id not in self._decks:
            tcgs = preferred_tcgs or [DEFAULT_WORLD_ID]
            self._decks[user_id] = [
                DeckOverviewItem(
                    deck_id=f"deck-{idx+1}",
                    name=f"Mazo Inicial {tcg.replace('_', ' ').title()}",
                    tcg_id=tcg,
                    card_count=40 if tcg == "duel_monsters" else 60,
                    expansion_codes=[e.expansion_code for e in _DEFAULT_EXPANSIONS if e.tcg_id == tcg],
                )
                for idx, tcg in enumerate(tcgs)
            ]
            changed = True
        if user_id not in self._expansions:
            self._expansions[user_id] = list(_DEFAULT_EXPANSIONS)
            changed = True
        if changed:
            self._save_state()

    def resolve_global_favorite_or_most_used(
        self,
        user_id: str,
        store_card_stats: dict[tuple[str, str, str], dict],
    ) -> GlobalFavoriteOrMostUsedCard | None:
        user_entries = [
            val for (uid, _tcg, _cid), val in store_card_stats.items() if uid == user_id
        ]
        explicit = self._explicit_favorites.get(user_id)
        if explicit is not None:
            matched = next(
                (e for e in user_entries if e.get("card_id") == explicit.card_id),
                None,
            )
            if matched:
                explicit.times_in_deck = int(matched.get("times_in_deck", 0))
                explicit.times_played = int(matched.get("times_played", 0))
            return explicit

        if not user_entries:
            return None

        best = max(
            user_entries,
            key=lambda item: (
                int(item.get("times_played", 0)),
                int(item.get("times_in_deck", 0)),
            ),
        )
        return GlobalFavoriteOrMostUsedCard(
            card_id=str(best.get("card_id", "")),
            card_name=str(best.get("card_name", "")),
            tcg_id=str(best.get("tcg_id", "generic")),
            times_in_deck=int(best.get("times_in_deck", 0)),
            times_played=int(best.get("times_played", 0)),
            is_explicit_favorite=False,
        )

    def build_extended_dashboard(
        self,
        *,
        user_id: str,
        preferred_tcgs: list[str],
        wins: int,
        losses: int,
        draws: int,
        store_card_stats: dict[tuple[str, str, str], dict],
    ) -> ExtendedDashboardMetrics:
        self.ensure_starter_collections(user_id, preferred_tcgs)
        decks = self._decks.get(user_id, [])
        expansions = self._expansions.get(user_id, [])
        fav_card = self.resolve_global_favorite_or_most_used(user_id, store_card_stats)
        return ExtendedDashboardMetrics(
            avatar_url=self.get_avatar(user_id),
            wins=wins,
            losses=losses,
            draws=draws,
            decks_count=len(decks),
            expansions_count=len(expansions),
            decks=decks,
            expansions=expansions,
            favorite_or_most_used_card=fav_card,
        )

    # --- Buscador universal con filtros avanzados y ordenamiento ---

    def universal_search(
        self,
        *,
        requester_id: str,
        query: str,
        scope: SearchScope,
        users_by_id: dict[str, dict],
        tcg_id: str | None = None,
        only_friends: bool = False,
        sort_by: Literal["relevance", "title"] = "relevance",
    ) -> UniversalSearchResponse:
        q = query.strip().lower()
        tcg_filter = tcg_id.strip().lower() if tcg_id else None
        friend_ids = self._friends.get(requester_id, set())
        blocked_by_me = self._blocked.get(requester_id, set())
        items: list[UniversalSearchResultItem] = []

        def _matches(text: str) -> bool:
            return not q or q in text.lower()

        def _matches_tcg(item_tcg: str | None) -> bool:
            if not tcg_filter:
                return True
            return (item_tcg or "").lower() == tcg_filter

        if scope in ("all", "players"):
            seen_player_ids: set[str] = set()
            for key, u in users_by_id.items():
                if isinstance(u, dict):
                    uid = str(u.get("user_id") or u.get("id") or key)
                    alias = str(u.get("alias") or u.get("username") or "")
                    first_name = str(u.get("first_name") or "")
                    last_name = str(u.get("last_name") or "")
                    nat = str(u.get("nationality") or "")
                else:
                    uid = str(getattr(u, "user_id", None) or getattr(u, "id", None) or key)
                    alias = str(getattr(u, "alias", None) or getattr(u, "username", None) or "")
                    first_name = str(getattr(u, "first_name", None) or "")
                    last_name = str(getattr(u, "last_name", None) or "")
                    nat = str(getattr(u, "nationality", None) or "")

                if uid == str(requester_id) or uid in seen_player_ids or uid in blocked_by_me:
                    continue
                is_fr = uid in friend_ids
                if only_friends and not is_fr:
                    continue
                seen_player_ids.add(uid)

                full_name = f"{first_name} {last_name}".strip()
                display_title = alias or full_name or uid
                if _matches(uid) or _matches(alias) or _matches(full_name) or _matches(nat):
                    items.append(
                        UniversalSearchResultItem(
                            category="player",
                            item_id=uid,
                            title=display_title,
                            subtitle=f"{full_name} · {nat}".strip(" ·"),
                            is_friend=is_fr,
                        )
                    )

        if not only_friends and scope in ("all", "cards"):
            for c in _DEFAULT_CATALOG_CARDS:
                if _matches_tcg(c["tcg"]) and (
                    _matches(c["title"]) or _matches(c["subtitle"]) or _matches(c["tcg"])
                ):
                    items.append(
                        UniversalSearchResultItem(
                            category="card",
                            item_id=c["id"],
                            title=c["title"],
                            subtitle=c["subtitle"],
                            tcg_id=c["tcg"],
                        )
                    )

        if not only_friends and scope in ("all", "expansions"):
            for exp in _DEFAULT_EXPANSIONS:
                if _matches_tcg(exp.tcg_id) and (
                    _matches(exp.name) or _matches(exp.expansion_code) or _matches(exp.tcg_id)
                ):
                    items.append(
                        UniversalSearchResultItem(
                            category="expansion",
                            item_id=exp.expansion_code,
                            title=exp.name,
                            subtitle=f"{exp.expansion_code} · {exp.release_year}",
                            tcg_id=exp.tcg_id,
                        )
                    )

        if not only_friends and scope in ("all", "decks"):
            user_decks = self._decks.get(requester_id)
            if user_decks is None:
                user_decks = [
                    DeckOverviewItem(
                        deck_id="deck-1",
                        name="Mazo Inicial Duel Monsters",
                        tcg_id=DEFAULT_WORLD_ID,
                        card_count=40,
                        expansion_codes=["LOB"],
                    )
                ]
            for d in user_decks:
                if _matches_tcg(d.tcg_id) and (_matches(d.name) or _matches(d.tcg_id)):
                    items.append(
                        UniversalSearchResultItem(
                            category="deck",
                            item_id=d.deck_id,
                            title=d.name,
                            subtitle=f"{d.card_count} cartas",
                            tcg_id=d.tcg_id,
                        )
                    )

        if sort_by == "title":
            items.sort(key=lambda r: r.title.lower())

        return UniversalSearchResponse(query=query, scope=scope, total=len(items), results=items)

    # --- Notificaciones, preferencias y limpieza ---

    def get_notification_preferences(self, user_id: str) -> dict:
        prefs = self._notif_prefs.get(user_id)
        if prefs is None:
            prefs = {"muted_kinds": [], "notify_on_friend_online": False}
        return prefs

    def set_notification_preferences(
        self, user_id: str, muted_kinds: list[NotificationKind], notify_on_friend_online: bool
    ) -> dict:
        prefs = {
            "muted_kinds": list(dict.fromkeys(muted_kinds)),
            "notify_on_friend_online": bool(notify_on_friend_online),
        }
        self._notif_prefs[user_id] = prefs
        self._save_state()
        return prefs

    def push_notification(
        self,
        *,
        recipient_user_id: str,
        kind: NotificationKind,
        title: str,
        message: str,
        reference_id: str | None = None,
    ) -> NotificationItem | None:
        prefs = self.get_notification_preferences(recipient_user_id)
        if kind in prefs.get("muted_kinds", []):
            return None
        notif = NotificationItem(
            notification_id=str(uuid4()),
            recipient_user_id=recipient_user_id,
            kind=kind,
            title=title,
            message=message,
            read=False,
            created_at=datetime.now(UTC),
            reference_id=reference_id,
        )
        self._notifications.setdefault(recipient_user_id, []).insert(0, notif)
        self._save_state()
        return notif

    def list_notifications(self, user_id: str) -> tuple[int, list[NotificationItem]]:
        items = self._notifications.get(user_id, [])
        unread = sum(1 for n in items if not n.read)
        return unread, items

    def mark_notification_read(self, user_id: str, notification_id: str) -> bool:
        for n in self._notifications.get(user_id, []):
            if n.notification_id == notification_id:
                n.read = True
                self._save_state()
                return True
        return False

    def mark_all_notifications_read(self, user_id: str) -> int:
        updated = 0
        for n in self._notifications.get(user_id, []):
            if not n.read:
                n.read = True
                updated += 1
        if updated:
            self._save_state()
        return updated

    def clear_read_notifications(self, user_id: str) -> int:
        items = self._notifications.get(user_id, [])
        remaining = [n for n in items if not n.read]
        removed = len(items) - len(remaining)
        if removed:
            self._notifications[user_id] = remaining
            self._save_state()
        return removed

    # --- Amigos, presencia, bloqueos e invitaciones ---

    def is_blocked(self, user_a: str, user_b: str) -> bool:
        return user_b in self._blocked.get(user_a, set()) or user_a in self._blocked.get(user_b, set())

    def set_presence(self, user_id: str, presence: PresenceStatus, activity_note: str | None = None) -> dict:
        self._presence[user_id] = (presence, activity_note)
        if presence == "online":
            for fid in sorted(self._friends.get(user_id, set())):
                f_prefs = self.get_notification_preferences(fid)
                if f_prefs.get("notify_on_friend_online"):
                    self.push_notification(
                        recipient_user_id=fid,
                        kind="friend_online",
                        title="Amigo en línea",
                        message=f"Tu amigo {user_id} está en línea.",
                        reference_id=user_id,
                    )
        self._save_state()
        return {
            "user_id": user_id,
            "presence": presence,
            "activity_note": activity_note,
            "active_tcg": self.get_active_world(user_id),
        }

    def get_presence(self, user_id: str) -> tuple[PresenceStatus, str | None]:
        return self._presence.get(user_id, ("online", None))

    def list_friends(self, user_id: str) -> list[FriendEntry]:
        entries: list[FriendEntry] = []
        for fid in sorted(self._friends.get(user_id, set())):
            pres, note = self.get_presence(fid)
            w, l, d = self.head_to_head_with(user_id, fid)
            entries.append(
                FriendEntry(
                    user_id=fid,
                    presence=pres,
                    activity_note=note,
                    head_to_head_wins=w,
                    head_to_head_losses=l,
                    head_to_head_draws=d,
                )
            )
        return entries

    def remove_friend(self, user_id: str, friend_user_id: str) -> bool:
        existed = friend_user_id in self._friends.get(user_id, set())
        self._friends.setdefault(user_id, set()).discard(friend_user_id)
        self._friends.setdefault(friend_user_id, set()).discard(user_id)
        if existed:
            self._save_state()
        return existed

    def block_user(self, blocker_id: str, target_user_id: str) -> dict:
        if blocker_id == target_user_id:
            raise ValueError("No puedes bloquearte a ti mismo.")
        self._blocked.setdefault(blocker_id, set()).add(target_user_id)
        self._friends.setdefault(blocker_id, set()).discard(target_user_id)
        self._friends.setdefault(target_user_id, set()).discard(blocker_id)
        self._save_state()
        return {"blocked_user_id": target_user_id, "blocked": True}

    def unblock_user(self, blocker_id: str, target_user_id: str) -> dict:
        self._blocked.setdefault(blocker_id, set()).discard(target_user_id)
        self._save_state()
        return {"blocked_user_id": target_user_id, "blocked": False}

    def list_blocked_users(self, user_id: str) -> list[str]:
        return sorted(self._blocked.get(user_id, set()))

    def send_friend_request(
        self,
        sender_id: str,
        target_user_id: str,
        sender_alias: str,
        users_by_id: dict[str, dict] | None = None,
    ) -> dict:
        if sender_id == target_user_id:
            raise ValueError("No puedes enviarte una solicitud de amistad a ti mismo.")
        if self.is_blocked(sender_id, target_user_id):
            raise PermissionError("No es posible enviar solicitudes entre usuarios bloqueados.")
        if self.are_friends(sender_id, target_user_id):
            raise ValueError("Ya son amigos.")
        for existing in self._friend_invites.values():
            if (
                existing["from_user_id"] == sender_id
                and existing["to_user_id"] == target_user_id
                and existing["status"] == "pending"
            ):
                return existing

        invite_id = str(uuid4())
        inv = {
            "invite_id": invite_id,
            "from_user_id": sender_id,
            "to_user_id": target_user_id,
            "status": "pending",
        }
        self._friend_invites[invite_id] = inv
        self.push_notification(
            recipient_user_id=target_user_id,
            kind="friend_request",
            title="Nueva solicitud de amistad",
            message=f"{sender_alias} quiere agregarte como amigo.",
            reference_id=invite_id,
        )
        self._save_state()
        return inv

    def respond_friend_invite(self, invite_id: str, actor_user_id: str, accept: bool, actor_alias: str) -> dict:
        inv = self._friend_invites.get(invite_id)
        if not inv or inv["to_user_id"] != actor_user_id:
            raise ValueError("Invitación de amistad no encontrada.")
        status_val: InviteStatus = "accepted" if accept else "declined"
        inv["status"] = status_val
        if accept:
            self._friends.setdefault(inv["from_user_id"], set()).add(actor_user_id)
            self._friends.setdefault(actor_user_id, set()).add(inv["from_user_id"])
        else:
            self.push_notification(
                recipient_user_id=inv["from_user_id"],
                kind="invite_declined",
                title="Solicitud de amistad rechazada",
                message=f"{actor_alias} rechazó tu solicitud de amistad.",
                reference_id=invite_id,
            )
        self._save_state()
        return inv

    def send_duel_invite(
        self,
        sender_id: str,
        target_user_id: str,
        tcg_id: str,
        sender_alias: str,
        users_by_id: dict[str, dict] | None = None,
    ) -> dict:
        if sender_id == target_user_id:
            raise ValueError("No puedes enviarte una invitación a duelo a ti mismo.")
        if self.is_blocked(sender_id, target_user_id):
            raise PermissionError("No es posible invitar a duelo a un usuario bloqueado.")

        invite_id = str(uuid4())
        inv = {
            "invite_id": invite_id,
            "from_user_id": sender_id,
            "to_user_id": target_user_id,
            "tcg_id": tcg_id,
            "status": "pending",
        }
        self._duel_invites[invite_id] = inv
        self.push_notification(
            recipient_user_id=target_user_id,
            kind="duel_invite",
            title="Invitación a duelo",
            message=f"{sender_alias} te invitó a un duelo de {tcg_id}.",
            reference_id=invite_id,
        )
        self._save_state()
        return inv

    def respond_duel_invite(self, invite_id: str, actor_user_id: str, accept: bool, actor_alias: str) -> dict:
        inv = self._duel_invites.get(invite_id)
        if not inv or inv["to_user_id"] != actor_user_id:
            raise ValueError("Invitación a duelo no encontrada.")
        status_val: InviteStatus = "accepted" if accept else "declined"
        inv["status"] = status_val
        if not accept:
            self.push_notification(
                recipient_user_id=inv["from_user_id"],
                kind="invite_declined",
                title="Invitación a duelo rechazada",
                message=f"{actor_alias} rechazó tu invitación a duelo.",
                reference_id=invite_id,
            )
        self._save_state()
        return inv

    # --- Historial de duelos y enfrentamientos directos ---

    def record_match(
        self,
        *,
        user_id: str,
        opponent_user_id: str,
        tcg_id: str,
        outcome: MatchOutcome,
        deck_id: str | None = None,
        duration_seconds: int = 0,
    ) -> MatchRecordItem:
        rec = MatchRecordItem(
            match_id=str(uuid4()),
            user_id=user_id,
            opponent_user_id=opponent_user_id,
            tcg_id=tcg_id.lower(),
            outcome=outcome,
            deck_id=deck_id,
            duration_seconds=duration_seconds,
            played_at=datetime.now(UTC),
        )
        self._matches.setdefault(user_id, []).insert(0, rec)
        self._save_state()
        return rec

    def list_match_history(self, user_id: str, opponent_user_id: str | None = None) -> list[MatchRecordItem]:
        items = self._matches.get(user_id, [])
        if opponent_user_id:
            items = [m for m in items if m.opponent_user_id == opponent_user_id]
        return items

    def head_to_head_with(self, user_id: str, opponent_user_id: str) -> tuple[int, int, int]:
        items = self.list_match_history(user_id, opponent_user_id=opponent_user_id)
        w = sum(1 for m in items if m.outcome == "win")
        l = sum(1 for m in items if m.outcome == "loss")
        d = sum(1 for m in items if m.outcome == "draw")
        return w, l, d

    # --- Vitrina de intercambio y wishlist entre amigos ---

    def add_trade_wishlist_entry(
        self,
        *,
        user_id: str,
        kind: Literal["trade_binder", "wishlist"],
        card_id: str,
        card_name: str,
        tcg_id: str,
        notes: str | None = None,
    ) -> TradeWishlistEntry:
        entry = TradeWishlistEntry(
            entry_id=str(uuid4()),
            user_id=user_id,
            kind=kind,
            card_id=card_id,
            card_name=card_name,
            tcg_id=tcg_id.lower(),
            notes=notes,
        )
        self._trade_wishlist.setdefault(user_id, []).append(entry)
        self._save_state()
        return entry

    def get_friend_trade_wishlist(
        self, requester_id: str, target_user_id: str
    ) -> list[TradeWishlistEntry]:
        if requester_id != target_user_id and not self.are_friends(requester_id, target_user_id):
            raise PermissionError("Solo puedes ver la vitrina y lista de deseos de tus amigos.")
        return self._trade_wishlist.get(target_user_id, [])

    # --- Chat en tiempo real restringido a amigos ---

    def are_friends(self, user_a: str, user_b: str) -> bool:
        return user_b in self._friends.get(user_a, set())

    def send_friend_chat_message(
        self, sender_id: str, sender_alias: str, recipient_id: str, content: str
    ) -> ChatMessageItem:
        if not self.are_friends(sender_id, recipient_id) or self.is_blocked(sender_id, recipient_id):
            raise PermissionError("Solo puedes chatear en tiempo real con usuarios que sean tus amigos.")
        msg = ChatMessageItem(
            message_id=str(uuid4()),
            sender_user_id=sender_id,
            recipient_user_id=recipient_id,
            content=content.strip(),
            created_at=datetime.now(UTC),
        )
        self._chat_messages.append(msg)
        self.push_notification(
            recipient_user_id=recipient_id,
            kind="chat_message",
            title=f"Mensaje de {sender_alias}",
            message=msg.content[:120],
            reference_id=msg.message_id,
        )
        self._save_state()
        return msg

    def list_chat_with_friend(self, user_a: str, user_b: str) -> list[ChatMessageItem]:
        return [
            m
            for m in self._chat_messages
            if (m.sender_user_id == user_a and m.recipient_user_id == user_b)
            or (m.sender_user_id == user_b and m.recipient_user_id == user_a)
        ]