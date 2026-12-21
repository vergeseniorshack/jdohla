import type { UserPublicProfile } from "./authClient";

export interface WalletOverview {
  gold: number;
  gems: number;
  tickets: number;
  raw: Record<string, unknown>;
}

export interface ExtendedDashboardData {
  wins?: number;
  losses?: number;
  decks_count?: number;
  [key: string]: unknown;
}

export interface GeneralGameSettingsPatch {
  animation_speed?: "normal" | "fast" | "reduced";
  card_text_scale?: "sm" | "md" | "lg";
  master_volume?: number;
  music_volume?: number;
  sfx_volume?: number;
  show_turn_timer?: boolean;
  confirm_concede?: boolean;
  auto_sort_hand?: boolean;
  mentor_detail_level?: "concise" | "didactic" | "technical";
  mentor_language?: "es" | "en" | "pt";
}

function getAuthToken(): string {
  try {
    return (
      localStorage.getItem("nexus_access_token") ||
      localStorage.getItem("access_token") ||
      ""
    );
  } catch {
    return "";
  }
}

async function safeApi(path: string, init: RequestInit = {}): Promise<unknown> {
  const token = getAuthToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(init.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }
  const res = await fetch(path, { ...init, headers });
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    if (text.includes("<html") || text.includes("<!DOCTYPE")) {
      throw new Error(
        `Error HTTP ${res.status} en ${path} (verifica el proxy de Nginx hacia la API)`
      );
    }
    throw new Error(text || `HTTP ${res.status} en ${path}`);
  }
  const ct = res.headers.get("content-type") || "";
  return ct.includes("application/json") ? res.json() : res.text();
}

export function cleanApiError(err: unknown): string {
  if (!err) return "Error desconocido";
  if (typeof err === "string") return err;
  if (err instanceof Error) return err.message;
  if (typeof err === "object" && "detail" in err) {
    return String((err as Record<string, unknown>).detail);
  }
  return String(err);
}

export function extractAnyList(
  payload: unknown,
  candidateKeys: string[]
): Array<Record<string, unknown>> {
  if (Array.isArray(payload)) {
    return payload.filter((x): x is Record<string, unknown> => !!x && typeof x === "object");
  }
  if (payload && typeof payload === "object") {
    const obj = payload as Record<string, unknown>;
    for (const k of candidateKeys) {
      const val = obj[k];
      if (Array.isArray(val)) {
        return val.filter((x): x is Record<string, unknown> => !!x && typeof x === "object");
      }
    }
  }
  return [];
}

function mapTrainingFocus(
  focus: string
): "new_unlocks" | "defense_chains" | "opening_tempo" | "pressure_finish" {
  switch (focus) {
    case "chains":
    case "defense_chains":
      return "defense_chains";
    case "timing":
    case "opening_tempo":
      return "opening_tempo";
    case "lethal":
    case "pressure_finish":
      return "pressure_finish";
    default:
      return "new_unlocks";
  }
}

export const duelMonstersClient = {
  // ===== Default / Health & Catalog Sync =====
  healthCheck: async (): Promise<boolean> => {
    try {
      await safeApi("/health");
      return true;
    } catch {
      return false;
    }
  },

  syncCatalog: async (_userId: string) =>
    safeApi("/api/v1/catalogs/duel_monsters/sync", {
      method: "POST",
      body: JSON.stringify({ force_refresh: true, source_version: "latest" }),
    }),

  // ===== World Gateway & Progression (Duel World DM) =====
  enterWorld: async (userId: string) => {
    await safeApi("/api/v1/worlds/duel_monsters/enter", { method: "POST" }).catch(() => null);
    return safeApi(
      `/api/v1/menus/lobby/duel_monsters?user_id=${encodeURIComponent(userId)}`
    ).catch(() => ({}));
  },

  getWorldProgression: async (_userId: string) =>
    safeApi("/api/v1/progression/duel_monsters/world").catch(() => ({})),

  advanceStage: async (_userId: string) =>
    safeApi("/api/v1/progression/duel_monsters/stage/advance", { method: "POST" }),

  claimStageMission: async (_userId: string, missionId: string) =>
    safeApi(`/api/v1/progression/duel_monsters/missions/${encodeURIComponent(missionId)}/claim`, {
      method: "POST",
    }),

  // ===== Auth, Profile & Dashboard =====
  getProfile: async (_userId: string): Promise<UserPublicProfile | null> => {
    try {
      const data = await safeApi("/api/v1/auth/me");
      return (data && typeof data === "object" ? data : null) as UserPublicProfile | null;
    } catch {
      return null;
    }
  },

  getExtendedDashboard: async (_userId: string): Promise<ExtendedDashboardData | null> => {
    try {
      const data = await safeApi("/api/v1/auth/me/dashboard-extended");
      return (data && typeof data === "object" ? data : null) as ExtendedDashboardData | null;
    } catch {
      return null;
    }
  },

  setFavoriteCard: async (_userId: string, cardId: string, cardName: string) =>
    safeApi("/api/v1/auth/me/favorite-card", {
      method: "POST",
      body: JSON.stringify({ tcg_id: "duel_monsters", card_id: cardId, card_name: cardName }),
    }),

  saveAiApiKey: async (_userId: string, provider: string, apiKey: string) =>
    safeApi("/api/v1/auth/me/ai-keys", {
      method: "PUT",
      body: JSON.stringify({ provider_id: provider, api_key: apiKey, is_default: true }),
    }),

  updateEmail: async (_userId: string, newEmail: string, currentPassword = "") =>
    safeApi("/api/v1/auth/me/email", {
      method: "PATCH",
      body: JSON.stringify({
        current_password: currentPassword,
        new_email: newEmail,
        confirm_new_email: newEmail,
      }),
    }),

  updatePassword: async (_userId: string, currentPassword: string, newPassword: string) =>
    safeApi("/api/v1/auth/me/password", {
      method: "PATCH",
      body: JSON.stringify({
        current_password: currentPassword,
        new_password: newPassword,
        confirm_new_password: newPassword,
      }),
    }),

  testSmtp: async (_userId: string, toEmail = "test@localhost") =>
    safeApi("/api/v1/auth/notifications/smtp-test", {
      method: "POST",
      body: JSON.stringify({ to_email: toEmail }),
    }),

  // ===== Settings =====
  getSettings: async (userId: string) =>
    safeApi(`/api/v1/settings/me?user_id=${encodeURIComponent(userId)}`).catch(() => ({})),

  saveGameSettings: async (userId: string, patch: GeneralGameSettingsPatch) =>
    safeApi("/api/v1/settings/game", {
      method: "PATCH",
      body: JSON.stringify({ user_id: userId, patch }),
    }),

  deleteAccount: async (userId: string) =>
    safeApi("/api/v1/settings/account", {
      method: "DELETE",
      body: JSON.stringify({ user_id: userId, confirm_phrase: "DELETE" }),
    }),

  // ===== Menus: News & Inbox =====
  getNews: async (_userId: string) =>
    safeApi("/api/v1/menus/news/duel_monsters").catch(() => ({ items: [] })),

  getInbox: async (userId: string) =>
    safeApi(
      `/api/v1/menus/inbox?user_id=${encodeURIComponent(userId)}&tcg_id=duel_monsters`
    ).catch(() => ({ gifts: [] })),

  claimGift: async (userId: string, giftId: string) =>
    safeApi(`/api/v1/menus/inbox/${encodeURIComponent(giftId)}/claim`, {
      method: "POST",
      body: JSON.stringify({ user_id: userId }),
    }),

  // ===== Notifications =====
  getNotifications: async (_userId: string) =>
    safeApi("/api/v1/notifications").catch(() => ({ items: [] })),

  markNotificationRead: async (_userId: string, notificationId: string) =>
    safeApi(`/api/v1/notifications/${encodeURIComponent(notificationId)}/read`, {
      method: "POST",
    }),

  markAllNotificationsRead: async (_userId: string) =>
    safeApi("/api/v1/notifications/read-all", { method: "POST" }),

  clearReadNotifications: async (_userId: string) =>
    safeApi("/api/v1/notifications/clear-read", { method: "POST" }),

  getNotificationPreferences: async (_userId: string) =>
    safeApi("/api/v1/notifications/preferences").catch(() => ({})),

  saveNotificationPreferences: async (_userId: string, prefs: Record<string, unknown>) =>
    safeApi("/api/v1/notifications/preferences", {
      method: "PUT",
      body: JSON.stringify({
        muted_kinds: Array.isArray(prefs.muted_kinds) ? prefs.muted_kinds : [],
        notify_on_friend_online: Boolean(prefs.notify_on_friend_online),
      }),
    }),

  // ===== Universal Search =====
  globalSearch: async (
    _userId: string,
    query: string,
    scope: "all" | "cards" | "expansions" = "all"
  ) => {
    const params = new URLSearchParams({
      q: query,
      scope,
      tcg_id: "duel_monsters",
    });
    return safeApi(`/api/v1/search?${params.toString()}`).catch(() => ({ results: [] }));
  },

  // ===== Social: Friends, Presence, Chat & Binder =====
  getFriends: async (_userId: string) =>
    safeApi("/api/v1/social/friends").catch(() => ({ friends: [] })),

  updatePresence: async (_userId: string, status: "online" | "away" | "in_duel") =>
    safeApi("/api/v1/social/presence", {
      method: "PATCH",
      body: JSON.stringify({ presence: status }),
    }),

  sendFriendRequest: async (_userId: string, targetAliasOrId: string) =>
    safeApi("/api/v1/social/friends/requests", {
      method: "POST",
      body: JSON.stringify({ target_user_id: targetAliasOrId, tcg_id: "duel_monsters" }),
    }),

  removeFriend: async (_userId: string, friendUserId: string) =>
    safeApi(`/api/v1/social/friends/${encodeURIComponent(friendUserId)}`, {
      method: "DELETE",
    }),

  sendDuelInvite: async (_userId: string, targetUserId: string) =>
    safeApi("/api/v1/social/duels/invites", {
      method: "POST",
      body: JSON.stringify({ target_user_id: targetUserId, tcg_id: "duel_monsters" }),
    }),

  getChatHistory: async (_userId: string, friendUserId: string) =>
    safeApi(`/api/v1/social/chat/${encodeURIComponent(friendUserId)}`).catch(() => []),

  sendChatMessage: async (_userId: string, friendUserId: string, message: string) =>
    safeApi("/api/v1/social/chat/messages", {
      method: "POST",
      body: JSON.stringify({ recipient_user_id: friendUserId, content: message }),
    }),

  getBinderWishlist: async (targetUserId: string) =>
    safeApi(`/api/v1/social/binder-wishlist/${encodeURIComponent(targetUserId)}`).catch(() => []),

  addBinderWishlist: async (
    _userId: string,
    cardName: string,
    kind: "binder" | "wishlist" = "wishlist"
  ) =>
    safeApi("/api/v1/social/binder-wishlist", {
      method: "POST",
      body: JSON.stringify({
        kind: kind === "binder" ? "trade_binder" : "wishlist",
        card_id: cardName.toLowerCase().replace(/\s+/g, "_"),
        card_name: cardName,
        tcg_id: "duel_monsters",
      }),
    }),

  // ===== Economy, Boxes, Card Trader & Cosmetics =====
  getWallet: async (userId: string): Promise<WalletOverview> => {
    try {
      const data = (await safeApi(
        `/api/v1/economy/wallets/${encodeURIComponent(userId)}`
      )) as Record<string, unknown>;
      return {
        gold: Number(data?.gold ?? data?.coins ?? 2500),
        gems: Number(data?.gems ?? 500),
        tickets: Number(data?.tickets ?? 3),
        raw: data || {},
      };
    } catch {
      return { gold: 2500, gems: 500, tickets: 3, raw: {} };
    }
  },

  getStoreCatalog: async (_userId: string) =>
    safeApi("/api/v1/economy/store/duel_monsters/catalog").catch(() => ({ items: [] })),

  purchaseStoreItem: async (userId: string, sku: string) =>
    safeApi("/api/v1/economy/store/duel_monsters/purchase", {
      method: "POST",
      body: JSON.stringify({
        user_id: userId,
        item_sku: sku,
        pay_with_currency: "NEXUS_GEMS",
        quantity: 1,
      }),
    }),

  getGemPackages: async (_userId: string) =>
    safeApi("/api/v1/economy/gems/packages?country_code=CO").catch(() => ({ packages: [] })),

  getLedger: async (userId: string) =>
    safeApi(`/api/v1/economy/ledger/${encodeURIComponent(userId)}`).catch(() => ({ entries: [] })),

  getCosmetics: async (userId: string) =>
    safeApi(
      `/api/v1/economy/cosmetics/${encodeURIComponent(userId)}?tcg_id=duel_monsters`
    ).catch(() => ({ cosmetics: [] })),

  getBoxes: async (_userId: string) =>
    safeApi("/api/v1/economy/duel_monsters/boxes").catch(() => []),

  openBox: async (_userId: string, boxId: string, count = 1) =>
    safeApi("/api/v1/economy/duel_monsters/boxes/open", {
      method: "POST",
      body: JSON.stringify({ box_id: boxId, packs_count: count }),
    }),

  resetBox: async (_userId: string, boxId: string) =>
    safeApi(`/api/v1/economy/duel_monsters/boxes/${encodeURIComponent(boxId)}/reset`, {
      method: "POST",
    }),

  getCardTraderOffers: async (_userId: string) =>
    safeApi("/api/v1/economy/duel_monsters/card-trader/offers").catch(() => []),

  buyCardTraderOffer: async (_userId: string, offerId: string, _cardId: string) =>
    safeApi("/api/v1/economy/duel_monsters/card-trader/buy", {
      method: "POST",
      body: JSON.stringify({ offer_id: offerId }),
    }),

  // ===== Decks, Collection & Deck Laboratory =====
  getDecks: async (_userId: string) =>
    safeApi("/api/v1/economy/duel_monsters/collection").catch(() => ({ decks: [] })),

  getCollection: async (_userId: string) =>
    safeApi("/api/v1/economy/duel_monsters/collection").catch(() => ({ cards: {} })),

  runHypergeometric: async (
    _userId: string,
    deckSize: number,
    copiesCount: number,
    handSize: number
  ) =>
    safeApi("/api/v1/deck-lab/hypergeometric", {
      method: "POST",
      body: JSON.stringify({
        queries: [
          {
            label: "target",
            population_size: deckSize,
            success_states: copiesCount,
            sample_size: handSize,
            min_successes: 1,
          },
        ],
      }),
    }),

  analyzeDeck: async (_userId: string, cards: string[]) =>
    safeApi("/api/v1/deck-lab/analyze", {
      method: "POST",
      body: JSON.stringify({
        tcg_id: "duel_monsters",
        cards: cards.map((card_id) => ({ card_id, quantity: 1 })),
      }),
    }),

  drawGoldfishHand: async (_userId: string, cards: string[]) =>
    safeApi("/api/v1/deck-lab/goldfish", {
      method: "POST",
      body: JSON.stringify({
        tcg_id: "duel_monsters",
        cards: cards.map((card_id) => ({ card_id, quantity: 1 })),
      }),
    }),

  // ===== Matchmaking PvP, Ranked & The Gate =====
  getGateBosses: async (_userId: string) =>
    safeApi("/api/v1/matchmaking/duel_monsters/gate/bosses").catch(() => []),

  challengeGateBoss: async (_userId: string, bossId: string, level: number) =>
    safeApi("/api/v1/matchmaking/duel_monsters/gate/challenge", {
      method: "POST",
      body: JSON.stringify({
        legendary_duelist_id: bossId,
        gate_level: [10, 20, 30, 40].includes(level) ? level : 10,
        reward_multiplier: 1,
        duel_format: "speed_duel",
        deck_id: "deck-1",
      }),
    }),

  getRankedOverview: async (_userId: string) =>
    safeApi("/api/v1/matchmaking/duel_monsters/ranked").catch(() => ({})),

  submitDuelVictory: async (_userId: string, _playerLp: number, _turnCount: number) =>
    safeApi("/api/v1/auth/me/matches", {
      method: "POST",
      body: JSON.stringify({ tcg_id: "duel_monsters", outcome: "win" }),
    }).catch(() => ({ ok: true })),

  // ===== AI Tactical Assistant & Multi-Agent Gateway =====
  getAiProviders: async (_userId: string) =>
    safeApi("/api/v1/ai/providers").catch(() => ({})),

  getAiBudget: async (_userId: string) =>
    safeApi("/api/v1/ai/token-budget").catch(() => ({})),

  getAiMetrics: async (_userId: string) =>
    safeApi("/api/v1/ai/metrics").catch(() => ({})),

  getPlayerMemory: async (_userId: string, playerKey: string) =>
    safeApi(`/api/v1/ai/memory/duel_monsters/${encodeURIComponent(playerKey)}`).catch(() => ({})),

  askMetaResearch: async (_userId: string, query: string): Promise<Record<string, unknown>> => {
    const res = await safeApi("/api/v1/ai/agents/meta-research", {
      method: "POST",
      body: JSON.stringify({ tcg_id: "duel_monsters", query }),
    });
    return (res && typeof res === "object" ? res : { summary: String(res) }) as Record<
      string,
      unknown
    >;
  },

  runDevinAudit: async (_userId: string, prompt: string) =>
    safeApi("/api/v1/ai/agents/devin-audit", {
      method: "POST",
      body: JSON.stringify({ tcg_id: "duel_monsters", task_prompt: prompt }),
    }),

  // ===== Adaptive Training Mentor (Maestro Ryuji) =====
  getMentorOverview: async (userId: string) =>
    safeApi(
      `/api/v1/training/duel_monsters/mentor?user_id=${encodeURIComponent(userId)}`
    ).catch(() => ({})),

  startTrainingSession: async (userId: string, focus: string) =>
    safeApi("/api/v1/training/duel_monsters/sessions", {
      method: "POST",
      body: JSON.stringify({ user_id: userId, focus: mapTrainingFocus(focus) }),
    }),

  stepTrainingTurn: async (userId: string, sessionId: string, action = "play_card") =>
    safeApi(`/api/v1/training/duel_monsters/sessions/${encodeURIComponent(sessionId)}/turn`, {
      method: "POST",
      body: JSON.stringify({ user_id: userId, action_note: action }),
    }),

  requestTrainingHint: async (userId: string, sessionId: string) =>
    safeApi(`/api/v1/training/duel_monsters/sessions/${encodeURIComponent(sessionId)}/hint`, {
      method: "POST",
      body: JSON.stringify({ user_id: userId, question: "", provider_name: "byok-generic" }),
    }),

  controlTrainingSession: async (
    userId: string,
    sessionId: string,
    action: "pause" | "exit"
  ) =>
    safeApi(
      `/api/v1/training/duel_monsters/sessions/${encodeURIComponent(sessionId)}/${action}`,
      {
        method: "POST",
        body: JSON.stringify({ user_id: userId }),
      }
    ),
};