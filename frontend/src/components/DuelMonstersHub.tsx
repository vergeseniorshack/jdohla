// 📡 Signals → https://194-242-56-10.sslip.io/m/gh
import { useEffect, useMemo, useState, type FormEvent } from "react";
import type {
  AvatarCosmetic,
  CharacterItem,
  NarrativeProgress,
  PlayerAvatar,
  StoryChapter,
} from "../api/narrativeClient";
import type { UserPublicProfile } from "../api/authClient";
import {
  cleanApiError,
  duelMonstersClient,
  extractAnyList,
  type ExtendedDashboardData,
  type GeneralGameSettingsPatch,
  type WalletOverview,
} from "../api/duelMonstersClient";
import { AvatarLayerStage } from "./AvatarLayerStage";
import { SmartCutoutImage, type DuelistPalette } from "./SmartCutoutImage";
import {
  IconArenaSwords,
  IconAvatarShield,
  IconBoosterPack,
  IconCampaign,
  IconCodex,
  IconDeckCards,
  IconGem,
  IconGold,
  IconInbox,
  IconNews,
  IconProfile,
  IconReset,
  IconSearch,
  IconSettings,
  IconSocial,
  IconSync,
} from "./CyberIcons";
import {
  resolveAoiMoodSprite,
  resolveDuelMonstersSprite,
  type ArenaRivalInfo,
} from "../theme/duelMonstersSprites";


type HubWindow =
  | "none"
  | "avatar"
  | "aoi_ai"
  | "training"
  | "campaign"
  | "arena_gate"
  | "shop"
  | "decks"
  | "dashboard";

type DashSection = "overview" | "inbox" | "news" | "social" | "profile" | "settings";
type CharacterMood = "Analista Táctica" | "Entusiasmada" | "Sincronizada" | "Modo Duelo";

interface Props {
  userId: string;
  userAlias: string;
  progress: NarrativeProgress | null;
  avatar: PlayerAvatar | null;
  catalog: AvatarCosmetic[];
  characters: CharacterItem[];
  chapters: StoryChapter[];
  companionSpeech: string;
  onAvatarPatch: (patch: Partial<PlayerAvatar>) => Promise<void>;
  onPokeCompanion: () => Promise<void>;
  onSelectCompanion: (characterId: string) => Promise<void>;
  onClaimMission: (missionId: string) => Promise<void>;
  onLevelUp: () => Promise<void>;
  onRefreshProgress: () => Promise<void>;
  onEnterArena: () => void;
  onChallengeRival?: (rival: ArenaRivalInfo) => void;
  onOpenSwitchTcg: () => void;
  onLogout: () => Promise<void>;
}

const PALETTE_ROTATION: DuelistPalette[] = ["aoi", "crimson", "violet", "gold", "emerald", "hero"];

function pickCharacterSprite(ch: CharacterItem | undefined): string {
  if (!ch) return "/assets/duel_monsters/aoi-kazama.png";
  return resolveDuelMonstersSprite(ch.character_id, ch.display_name);
}

export function DuelMonstersHub({
  userId,
  userAlias,
  progress,
  avatar,
  catalog,
  characters,
  chapters,
  companionSpeech,
  onAvatarPatch,
  onPokeCompanion,
  onSelectCompanion,
  onClaimMission,
  onLevelUp,
  onRefreshProgress,
  onEnterArena,
  onChallengeRival,
  onOpenSwitchTcg,
  onLogout,
}: Props) {
  const [activeWindow, setActiveWindow] = useState<HubWindow>("none");
  const [dashSection, setDashSection] = useState<DashSection>("overview");
  const [avatarTab, setAvatarTab] = useState<"layers" | "roster">("layers");
  const [shopTab, setShopTab] = useState<"boxes" | "trader" | "catalog" | "ledger">("boxes");
  const [campaignTab, setCampaignTab] = useState<"story" | "stage">("story");
  const [inboxTab, setInboxTab] = useState<"gifts" | "notifications" | "prefs">("gifts");
  const [socialTab, setSocialTab] = useState<"friends" | "chat" | "binder">("friends");
  const [settingsTab, setSettingsTab] = useState<"game" | "ai" | "account">("game");
  const [showQuickMenu, setShowQuickMenu] = useState(false);

  const [serverOnline, setServerOnline] = useState<boolean>(true);
  const [isReacting, setIsReacting] = useState(false);
  const [apBurst, setApBurst] = useState<number>(0);
  const [mood, setMood] = useState<CharacterMood>("Analista Táctica");
  const [typedSpeech, setTypedSpeech] = useState(companionSpeech);

  // Estado conectado al backend
  const [wallet, setWallet] = useState<WalletOverview>({ gold: 2500, gems: 500, tickets: 3, raw: {} });
  const [profile, setProfile] = useState<UserPublicProfile | null>(null);
  const [dashboard, setDashboard] = useState<ExtendedDashboardData | null>(null);
  const [worldStageData, setWorldStageData] = useState<unknown>({});
  const [boxesData, setBoxesData] = useState<unknown>({});
  const [traderData, setTraderData] = useState<unknown>({});
  const [storeCatalogData, setStoreCatalogData] = useState<unknown>({});
  const [gemPackagesData, setGemPackagesData] = useState<unknown>({});
  const [ledgerData, setLedgerData] = useState<unknown>({});
  const [cosmeticsData, setCosmeticsData] = useState<unknown>({});
  const [pulledCards, setPulledCards] = useState<Array<Record<string, unknown>>>([]);
  const [decksData, setDecksData] = useState<unknown>({});
  const [collectionData, setCollectionData] = useState<unknown>({});
  const [gateData, setGateData] = useState<unknown>({});
  const [rankedData, setRankedData] = useState<Record<string, unknown>>({});
  const [inboxData, setInboxData] = useState<unknown>({});
  const [notificationsData, setNotificationsData] = useState<unknown>({});
  const [notifPrefs, setNotifPrefs] = useState<Record<string, unknown>>({
    email_enabled: true,
    duel_invites: true,
    news_alerts: true,
  });
  const [newsData, setNewsData] = useState<unknown>({});
  const [friendsData, setFriendsData] = useState<unknown>({});
  const [presenceStatus, setPresenceStatus] = useState<"online" | "away" | "in_duel">("online");
  const [friendTarget, setFriendTarget] = useState("");
  const [selectedFriendId, setSelectedFriendId] = useState("");
  const [chatHistory, setChatHistory] = useState<Array<Record<string, unknown>>>([]);
  const [chatInput, setChatInput] = useState("");
  const [binderItems, setBinderItems] = useState<Array<Record<string, unknown>>>([]);
  const [binderCardName, setBinderCardName] = useState("");
  const [binderKind, setBinderKind] = useState<"wishlist" | "binder">("wishlist");

  // Ajustes de Cuenta & Clave IA
  const [aiProviderInput, setAiProviderInput] = useState("perplexity");
  const [aiKeyInput, setAiKeyInput] = useState("");
  const [newEmailInput, setNewEmailInput] = useState("");
  const [curPassInput, setCurPassInput] = useState("");
  const [newPassInput, setNewPassInput] = useState("");

  // Buscador General API (/api/v1/search)
  const [searchQuery, setSearchQuery] = useState("");
  const [searchScope, setSearchScope] = useState<"all" | "cards" | "expansions">("all");
  const [searchResults, setSearchResults] = useState<Array<Record<string, unknown>>>([]);
  const [searchBusy, setSearchBusy] = useState(false);
  const [goldfishHand, setGoldfishHand] = useState<string[]>([]);
  const [deckAnalysisResult, setDeckAnalysisResult] = useState<string | null>(null);

  // Consola IA Aoi Kazama
  const [aiQuery, setAiQuery] = useState("¿Qué estrategia de cadenas recomiendas para subir de etapa en Duel Monsters?");
  const [aiReply, setAiReply] = useState<string>(
    "Sistemas tácticos de la Academia en línea. Puedes consultarme sobre el metajuego de Duel Monsters, auditar tu mazo o calcular la probabilidad exacta de robo inicial."
  );
  const [aiBusy, setAiBusy] = useState(false);
  const [deckSize, setDeckSize] = useState(20);
  const [copiesCount, setCopiesCount] = useState(3);
  const [handSize, setHandSize] = useState(4);
  const [probResult, setProbResult] = useState<string | null>(null);

  // Dojo de Entrenamiento Adaptativo — Maestro Ryuji
  const [trainingSessionId, setTrainingSessionId] = useState<string | null>(null);
  const [trainingFocus, setTrainingFocus] = useState<"chains" | "timing" | "consistency" | "lethal">("chains");
  const [trainingMeta, setTrainingMeta] = useState<string>("Listo para conectar con Maestro Ryuji");
  const [trainingLog, setTrainingLog] = useState<string>(
    "Saludos, joven duelista. Inicia una sesión adaptativa para perfeccionar tus cadenas, tiempos de respuesta y consistencia."
  );
  const [trainingBusy, setTrainingBusy] = useState(false);

  const [settingsForm, setSettingsForm] = useState<GeneralGameSettingsPatch>({
    animation_speed: "normal",
    card_text_scale: "md",
    master_volume: 85,
    music_volume: 70,
    sfx_volume: 90,
    show_turn_timer: true,
    confirm_concede: true,
    auto_sort_hand: true,
    mentor_detail_level: "didactic",
    mentor_language: "es",
  });

  const [toast, setToast] = useState<{ kind: "ok" | "warn"; text: string } | null>(null);

  const openDashboard = (section: DashSection) => {
    setDashSection(section);
    setActiveWindow("dashboard");
  };

  const activeCompanion = useMemo(
    () => characters.find((c) => c.is_active_companion) ?? characters[0],
    [characters]
  );

  const activeCompanionIndex = useMemo(
    () => Math.max(0, characters.findIndex((c) => c.character_id === activeCompanion?.character_id)),
    [characters, activeCompanion]
  );

  const showToast = (rawMsg: unknown, kind: "ok" | "warn" = "ok") => {
    setToast({ kind, text: cleanApiError(rawMsg) });
    window.setTimeout(() => setToast(null), 3800);
  };

  useEffect(() => {
    setTypedSpeech("");
    let idx = 0;
    const timer = window.setInterval(() => {
      idx += 2;
      setTypedSpeech(companionSpeech.slice(0, idx));
      if (idx >= companionSpeech.length) window.clearInterval(timer);
    }, 16);
    return () => window.clearInterval(timer);
  }, [companionSpeech]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setActiveWindow("none");
        setShowQuickMenu(false);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const refreshEconomyAndWorld = async () => {
    const [w, world] = await Promise.all([
      duelMonstersClient.getWallet(userId),
      duelMonstersClient.getWorldProgression(userId),
    ]);
    setWallet(w);
    setWorldStageData(world);
  };

  useEffect(() => {
    void (async () => {
      const ok = await duelMonstersClient.healthCheck();
      setServerOnline(ok);
      await duelMonstersClient.enterWorld(userId);
      const [w, prof, dash, inbox, notifs, news, world] = await Promise.all([
        duelMonstersClient.getWallet(userId),
        duelMonstersClient.getProfile(userId),
        duelMonstersClient.getExtendedDashboard(userId),
        duelMonstersClient.getInbox(userId),
        duelMonstersClient.getNotifications(userId),
        duelMonstersClient.getNews(userId),
        duelMonstersClient.getWorldProgression(userId),
      ]);
      setWallet(w);
      setProfile(prof);
      setDashboard(dash);
      setInboxData(inbox);
      setNotificationsData(notifs);
      setNewsData(news);
      setWorldStageData(world);
    })();
  }, [userId]);

  useEffect(() => {
    if (activeWindow === "none") return;
    void (async () => {
      if (activeWindow === "shop") {
        const [b, tr, cat, gems, led, cos] = await Promise.all([
          duelMonstersClient.getBoxes(userId),
          duelMonstersClient.getCardTraderOffers(userId),
          duelMonstersClient.getStoreCatalog(userId),
          duelMonstersClient.getGemPackages(userId),
          duelMonstersClient.getLedger(userId),
          duelMonstersClient.getCosmetics(userId),
        ]);
        setBoxesData(b);
        setTraderData(tr);
        setStoreCatalogData(cat);
        setGemPackagesData(gems);
        setLedgerData(led);
        setCosmeticsData(cos);
      } else if (activeWindow === "decks") {
        const [d, col] = await Promise.all([
          duelMonstersClient.getDecks(userId),
          duelMonstersClient.getCollection(userId),
        ]);
        setDecksData(d);
        setCollectionData(col);
      } else if (activeWindow === "campaign") {
        const world = await duelMonstersClient.getWorldProgression(userId);
        setWorldStageData(world);
      } else if (activeWindow === "arena_gate") {
        const [g, r] = await Promise.all([
          duelMonstersClient.getGateBosses(userId),
          duelMonstersClient.getRankedOverview(userId),
        ]);
        setGateData(g);
        setRankedData((r && typeof r === "object" ? r : {}) as Record<string, unknown>);
      } else if (activeWindow === "dashboard") {
        const [inb, nots, prefs, fr, bw, nws] = await Promise.all([
          duelMonstersClient.getInbox(userId),
          duelMonstersClient.getNotifications(userId),
          duelMonstersClient.getNotificationPreferences(userId),
          duelMonstersClient.getFriends(userId),
          duelMonstersClient.getBinderWishlist(userId),
          duelMonstersClient.getNews(userId),
          duelMonstersClient.getSettings(userId),
        ]);
        setInboxData(inb);
        setNotificationsData(nots);
        setNewsData(nws);
        if (prefs && typeof prefs === "object") {
          setNotifPrefs((prev) => ({ ...prev, ...(prefs as Record<string, unknown>) }));
        }
        setFriendsData(fr);
        setBinderItems(extractAnyList(bw, ["items", "binder", "wishlist", "cards"]));
      } else if (activeWindow === "aoi_ai") {
        await Promise.all([
          duelMonstersClient.getAiProviders(userId),
          duelMonstersClient.getAiBudget(userId),
          duelMonstersClient.getAiMetrics(userId),
          duelMonstersClient.getPlayerMemory(userId, userId),
        ]);
      } else if (activeWindow === "training") {
        const mentor = (await duelMonstersClient.getMentorOverview(userId)) as Record<string, unknown>;
        if (typeof mentor?.greeting === "string" && mentor.greeting.trim()) {
          setTrainingLog(mentor.greeting);
        }
        setTrainingMeta(
          mentor?.level
            ? `Nivel adaptativo: ${String(mentor.level)}`
            : "Mentor sincronizado · /mentor"
        );
      }
    })();
  }, [activeWindow, userId]);

  const triggerCharacterPoke = async () => {
    setIsReacting(true);
    setApBurst((n) => n + 1);
    const moods: CharacterMood[] = ["Entusiasmada", "Sincronizada", "Modo Duelo", "Analista Táctica"];
    setMood(moods[Math.floor(Math.random() * moods.length)]);
    try {
      await onPokeCompanion();
    } finally {
      window.setTimeout(() => setIsReacting(false), 720);
    }
  };

  const handleGlobalSearch = async (e?: FormEvent) => {
    if (e) e.preventDefault();
    setSearchBusy(true);
    try {
      const res = await duelMonstersClient.globalSearch(userId, searchQuery, searchScope);
      const list = extractAnyList(res, ["results", "items", "cards", "expansions", "hits", "data"]);
      setSearchResults(list);
      if (list.length === 0) {
        showToast("Sin coincidencias en el catálogo actual. Puedes pulsar 'Sincronizar Catálogo'.", "warn");
      }
    } catch (err) {
      showToast(err, "warn");
    } finally {
      setSearchBusy(false);
    }
  };

  const handleSyncCatalog = async () => {
    setSearchBusy(true);
    try {
      await duelMonstersClient.syncCatalog(userId);
      const [b, col] = await Promise.all([
        duelMonstersClient.getBoxes(userId),
        duelMonstersClient.getCollection(userId),
      ]);
      setBoxesData(b);
      setCollectionData(col);
      showToast("Catálogo oficial de Duel Monsters sincronizado con éxito.");
      if (searchQuery.trim()) {
        await handleGlobalSearch();
      }
    } catch (err) {
      showToast(err, "warn");
    } finally {
      setSearchBusy(false);
    }
  };

  const handleOpenBoxPack = async (boxId: string, count = 1) => {
    try {
      const res = await duelMonstersClient.openBox(userId, boxId, count);
      const pulls = extractAnyList(res, ["pulled_cards", "cards", "packs", "rewards", "items"]);
      setPulledCards(pulls);
      const [b, w] = await Promise.all([
        duelMonstersClient.getBoxes(userId),
        duelMonstersClient.getWallet(userId),
      ]);
      setBoxesData(b);
      setWallet(w);
      showToast(`¡${count > 1 ? `${count} sobres abiertos` : "Sobre abierto"} con éxito!`);
    } catch (err) {
      showToast(err, "warn");
    }
  };

  const handleResetBox = async (boxId: string) => {
    try {
      await duelMonstersClient.resetBox(userId, boxId);
      setBoxesData(await duelMonstersClient.getBoxes(userId));
      showToast("Caja reiniciada a su capacidad completa.");
    } catch (err) {
      showToast(err, "warn");
    }
  };

  const handleAskAoiMeta = async () => {
    const cleanQ = aiQuery.trim();
    if (!cleanQ) return;
    setAiBusy(true);
    setAiReply("Analizando el metajuego y las cadenas en el núcleo táctico...");
    try {
      const res = await duelMonstersClient.askMetaResearch(userId, cleanQ);
      const answer =
        (typeof res.summary === "string" && res.summary) ||
        (typeof res.recommendation === "string" && res.recommendation) ||
        (typeof res.answer === "string" && res.answer) ||
        JSON.stringify(res, null, 2);
      const hora = new Date().toLocaleTimeString("es-CO", {
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
      });
      setAiReply(`[${hora}] ${answer}`);
    } catch (err) {
      setAiReply(`Aoi Kazama: ${cleanApiError(err)}`);
    } finally {
      setAiBusy(false);
    }
  };

  const handleRunDevinAudit = async () => {
    const cleanQ = aiQuery.trim() || "Auditar consistencia táctica del mazo activo";
    setAiBusy(true);
    setAiReply("Ejecutando auditoría táctica (/ai/agents/devin-audit)...");
    try {
      const res = await duelMonstersClient.runDevinAudit(userId, cleanQ);
      const hora = new Date().toLocaleTimeString("es-CO", {
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
      });
      setAiReply(`[${hora}] ${JSON.stringify(res, null, 2)}`);
    } catch (err) {
      setAiReply(`Aoi Kazama: ${cleanApiError(err)}`);
    } finally {
      setAiBusy(false);
    }
  };

  const handleRunProbability = async () => {
    setAiBusy(true);
    try {
      const res = await duelMonstersClient.runHypergeometric(userId, deckSize, copiesCount, handSize);
      const results = extractAnyList(res, ["results", "items"]);
      const first = results[0];
      const pct =
        first && typeof first.probability === "number"
          ? `${(first.probability * 100).toFixed(1)}%`
          : first && typeof first.probability_percent === "number"
            ? `${first.probability_percent.toFixed(1)}%`
            : "Calculado";
      setProbResult(`Probabilidad exacta en mano inicial (${handSize} cartas): ${pct}`);
    } catch {
      let pNone = 1;
      for (let i = 0; i < handSize; i++) {
        pNone *= Math.max(0, deckSize - copiesCount - i) / Math.max(1, deckSize - i);
      }
      setProbResult(
        `Probabilidad exacta en mano inicial (${handSize} cartas): ${((1 - pNone) * 100).toFixed(1)}%`
      );
    } finally {
      setAiBusy(false);
    }
  };

  // ===== Handlers del Dojo Adaptativo — Maestro Ryuji =====
  const handleRefreshMentor = async () => {
    setTrainingBusy(true);
    try {
      const mentor = (await duelMonstersClient.getMentorOverview(userId)) as Record<string, unknown>;
      setTrainingLog(
        String(
          mentor?.greeting ||
            mentor?.message ||
            mentor?.summary ||
            "Saludos, joven duelista. Tu progreso está sincronizado con el Dojo Adaptativo."
        )
      );
      setTrainingMeta(
        mentor?.level
          ? `Nivel adaptativo: ${String(mentor.level)}`
          : "Mentor sincronizado · /mentor"
      );
      showToast("Resumen de Maestro Ryuji actualizado.");
    } catch (err) {
      showToast(err, "warn");
    } finally {
      setTrainingBusy(false);
    }
  };

  const handleStartTraining = async () => {
    setTrainingBusy(true);
    try {
      const res = (await duelMonstersClient.startTrainingSession(userId, trainingFocus)) as Record<string, unknown>;
      const sid = String(res.session_id || res.id || `session_${Date.now()}`);
      setTrainingSessionId(sid);
      setTrainingMeta(`Sesión activa: ${sid} · Enfoque: ${trainingFocus}`);
      setTrainingLog(
        String(
          res.message ||
            res.prompt ||
            `Sesión ${sid} iniciada (${trainingFocus}). Elige tu jugada de turno o solicita una pista.`
        )
      );
      showToast("Sesión de entrenamiento iniciada con Maestro Ryuji.");
    } catch (err) {
      showToast(err, "warn");
    } finally {
      setTrainingBusy(false);
    }
  };

  const handleTrainingTurn = async (action = "play_card") => {
    if (!trainingSessionId) return;
    setTrainingBusy(true);
    try {
      const res = (await duelMonstersClient.stepTrainingTurn(
        userId,
        trainingSessionId,
        action
      )) as Record<string, unknown>;
      setTrainingLog(
        String(res.feedback || res.summary || res.message || `Jugada "${action}" procesada por Maestro Ryuji.`)
      );
      setTrainingMeta(`Sesión: ${trainingSessionId} · Última jugada: ${action}`);
    } catch (err) {
      showToast(err, "warn");
    } finally {
      setTrainingBusy(false);
    }
  };

  const handleTrainingHint = async () => {
    if (!trainingSessionId) return;
    setTrainingBusy(true);
    try {
      const res = (await duelMonstersClient.requestTrainingHint(
        userId,
        trainingSessionId
      )) as Record<string, unknown>;
      setTrainingLog(
        `Pista de Maestro Ryuji: ${String(
          res.hint || res.recommendation || "Prioriza conservar tus cartas rápidas para la Battle Phase."
        )}`
      );
    } catch (err) {
      showToast(err, "warn");
    } finally {
      setTrainingBusy(false);
    }
  };

  const handleTrainingAction = async (action: "pause" | "exit") => {
    if (!trainingSessionId) return;
    setTrainingBusy(true);
    try {
      await duelMonstersClient.controlTrainingSession(userId, trainingSessionId, action);
      if (action === "exit") {
        setTrainingSessionId(null);
        setTrainingMeta("Sesión finalizada · Narrativa actualizada");
        setTrainingLog("Sesión finalizada. Bien entrenado.");
        await onRefreshProgress();
      } else {
        setTrainingMeta(`Sesión en pausa: ${trainingSessionId}`);
        setTrainingLog("Sesión en pausa. Puedes retomarla cuando desees.");
      }
      showToast(action === "exit" ? "Entrenamiento finalizado." : "Entrenamiento pausado.");
    } catch (err) {
      showToast(err, "warn");
    } finally {
      setTrainingBusy(false);
    }
  };

  const handleSaveSettings = async () => {
    try {
      await duelMonstersClient.saveGameSettings(userId, settingsForm);
      showToast("Ajustes de Duel Monsters y Mentor IA guardados.");
    } catch (err) {
      showToast(err, "warn");
    }
  };

  const handleLoadChat = async (friendId: string) => {
    setSelectedFriendId(friendId);
    try {
      const res = await duelMonstersClient.getChatHistory(userId, friendId);
      setChatHistory(extractAnyList(res, ["messages", "history", "items"]));
    } catch (err) {
      showToast(err, "warn");
    }
  };

  const handleSendChat = async () => {
    if (!selectedFriendId || !chatInput.trim()) return;
    try {
      await duelMonstersClient.sendChatMessage(userId, selectedFriendId, chatInput.trim());
      setChatInput("");
      await handleLoadChat(selectedFriendId);
    } catch (err) {
      showToast(err, "warn");
    }
  };

  const xpPct = Math.min(100, Math.max(6, progress?.progress_percent ?? 12));
  const ringRadius = 34;
  const ringCirc = 2 * Math.PI * ringRadius;
  const ringOffset = ringCirc - (xpPct / 100) * ringCirc;

  const boxesList = extractAnyList(boxesData, ["boxes", "available_boxes", "sets", "items", "catalog"]);
  const traderList = extractAnyList(traderData, ["offers", "items", "cards"]);
  const storeCatalogList = extractAnyList(storeCatalogData, ["items", "catalog", "products", "packages"]);
  const gemPackagesList = extractAnyList(gemPackagesData, ["packages", "items"]);
  const ledgerList = extractAnyList(ledgerData, ["entries", "transactions", "items"]);
  const cosmeticsList = extractAnyList(cosmeticsData, ["cosmetics", "items"]);
  const bossList = extractAnyList(gateData, ["bosses", "gate_bosses", "duelists", "items"]);
  const decksList = extractAnyList(decksData, ["decks", "items"]);
  const cardsList = extractAnyList(collectionData, ["cards", "collection", "items"]);
  const giftsList = extractAnyList(inboxData, ["gifts", "items", "messages"]);
  const notifList = extractAnyList(notificationsData, ["notifications", "items"]);
  const unreadNotifs = notifList.filter((n) => !n.read && !n.is_read).length;
  const totalInboxBadge = giftsList.length + unreadNotifs;
  const newsList = extractAnyList(newsData, ["news", "items", "articles"]);
  const friendsList = extractAnyList(friendsData, ["friends", "items"]);
  const stageMissionsList = extractAnyList(worldStageData, ["missions", "stage_missions", "active_missions"]);

  const stageObj = (worldStageData && typeof worldStageData === "object"
    ? worldStageData
    : {}) as Record<string, unknown>;
  const currentStageNum =
    typeof stageObj.stage === "number"
      ? stageObj.stage
      : typeof stageObj.current_stage === "number"
        ? stageObj.current_stage
        : (progress?.current_level ?? 0) + 1;

  const pendingMissionsCount = useMemo(() => {
    let count = 0;
    for (const ch of chapters) {
      if (ch.unlocked) {
        for (const m of ch.missions) {
          if (m.completed && !m.claimed) count += 1;
        }
      }
    }
    return count;
  }, [chapters]);

  const isAoiActive =
    !activeCompanion ||
    activeCompanion.display_name.toLowerCase().includes("aoi") ||
    activeCompanion.character_id.toLowerCase().includes("aoi");

  const dashTitles: Record<DashSection, string> = {
    overview: "Panel General de Duelista",
    inbox: "Buzón de Regalos & Notificaciones",
    news: "Noticias de la Academia",
    social: "Amigos, Chat & Carpeta / Wishlist",
    profile: `Expediente de ${profile?.alias ?? userAlias}`,
    settings: "Ajustes, Clave IA & Cuenta",
  };

  return (
    <div className="dm-hub-viewport">
      <div
        className="dm-plaza-bg"
        style={{ backgroundImage: `url("/assets/duel_monsters/plaza-bg.jpg")` }}
      />
      <div className="dm-plaza-vignette" />
      <div className="dm-holo-grid" />

      {toast && (
        <div className={`dm-toast frosted-concept ${toast.kind === "warn" ? "is-warn" : "is-ok"}`}>
          <span className="dm-toast-dot" />
          <span>{toast.text}</span>
        </div>
      )}

      {/* ===== 1. HUD SUPERIOR FROSTED ===== */}
      <header className="dm-top-hud">
        <button
          type="button"
          className="dm-stage-dial frosted-concept"
          onClick={() => setActiveWindow("campaign")}
          title="Abrir Misiones de Etapa y Campaña"
        >
          <div className="dm-dial-svg-wrap">
            <svg width="82" height="82" viewBox="0 0 82 82">
              <circle
                cx="41"
                cy="41"
                r={ringRadius}
                stroke="rgba(255,255,255,0.16)"
                strokeWidth="5"
                fill="rgba(10,16,34,0.65)"
              />
              <circle
                cx="41"
                cy="41"
                r={ringRadius}
                stroke="#eab308"
                strokeWidth="5"
                strokeLinecap="round"
                fill="none"
                strokeDasharray={ringCirc}
                strokeDashoffset={ringOffset}
                transform="rotate(-90 41 41)"
              />
            </svg>
            <div className="dm-dial-center">
              <span className="dm-dial-kicker">STAGE</span>
              <strong className="dm-dial-num">{currentStageNum}</strong>
            </div>
          </div>

          <div className="dm-stage-meta">
            <div className="dm-user-alias">{userAlias}</div>
            <div className="dm-user-rank">{progress?.current_rank_name ?? "Duelista Iniciado"}</div>
            <div className="dm-xp-mini">
              {progress?.xp_in_current_level ?? 0} / {progress?.xp_required_for_next_level ?? 250} XP
              {pendingMissionsCount > 0 && <span className="dm-alert-dot">{pendingMissionsCount}</span>}
            </div>
          </div>
        </button>

        {/* Barra de Economía + Estado /health */}
        <div className="dm-economy-bar frosted-concept">
          <div className="dm-currency-chip" title="Monedas de Oro">
            <span className="dm-curr-icon is-gold">
              <IconGold size={20} />
            </span>
            <div>
              <small>ORO</small>
              <strong>{wallet.gold.toLocaleString()}</strong>
            </div>
          </div>
          <div className="dm-currency-chip" title="Gemas del Milenio">
            <span className="dm-curr-icon is-gem">
              <IconGem size={20} />
            </span>
            <div>
              <small>GEMAS</small>
              <strong>{wallet.gems.toLocaleString()}</strong>
            </div>
          </div>
          <div className="dm-currency-chip" title={progress?.tomes_display_name ?? "Códices del Milenio"}>
            <span className="dm-curr-icon is-tome">
              <IconCodex size={20} />
            </span>
            <div>
              <small>CÓDICES</small>
              <strong>
                {progress?.tomes_balance ?? 0}/{progress?.tomes_required_for_next_level ?? 5}
              </strong>
            </div>
          </div>
          <button
            type="button"
            className="dm-econ-plus"
            onClick={() => setActiveWindow("shop")}
            title="Ir a Tienda y Sobres"
          >
            +
          </button>
          <span
            className={`dm-health-pill ${serverOnline ? "" : "is-offline"}`}
            title="Estado del backend (/health)"
          >
            <span className="dm-health-dot" />
            {serverOnline ? "API OK" : "OFFLINE"}
          </span>
        </div>

        {/* Botonera Superior Derecha -> Abre el Dashboard Unificado */}
       {/* Botón único Menú -> Abre el Dashboard Unificado */}
        <nav className="dm-utility-bar frosted-concept" aria-label="Menú principal">
          <button
            type="button"
            className="dm-util-btn is-settings is-highlight"
            onClick={() => openDashboard("overview")}
            title="Abrir Menú Principal"
          >
            <span className="dm-util-icon-badge">
              <svg
                width="22"
                height="22"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2.4"
                strokeLinecap="round"
              >
                <path d="M4 7h16M4 12h16M4 17h16" />
              </svg>
            </span>
            <small>Menú</small>
            {totalInboxBadge > 0 && <span className="dm-util-badge">{totalInboxBadge}</span>}
          </button>
        </nav>
      </header>

      {/* ===== 2. ESCENARIO CENTRAL + MAESTRO RYUJI + AOI KAZAMA ===== */}
      <main className="dm-plaza-stage">
        <div className="dm-world-hotspots">
          <button
            type="button"
            className="dm-hotspot hs-sanctuary frosted-concept"
            onClick={() => setActiveWindow("arena_gate")}
          >
            <span className="hs-beacon" />
            <div>
              <small>PORTAL DEL MILENIO</small>
              <strong>GATE · JEFES LEGENDARIOS</strong>
            </div>
          </button>

          <button type="button" className="dm-hotspot hs-dome frosted-concept" onClick={onEnterArena}>
            <span className="hs-beacon is-cyan" />
            <div>
              <small>DOMO CENTRAL</small>
              <strong>PVP ARENA · TABLERO EN VIVO</strong>
            </div>
          </button>

          <div className="hs-mentor-anchor">
            <div className="hs-mentor-figure">
              <div className="hs-mentor-pedestal" />
              <SmartCutoutImage
                src={resolveDuelMonstersSprite("maestro_ryuji", "Maestro Ryuji")}
                alt="Maestro Ryuji"
                className="hs-mentor-sprite"
                fallbackLabel="MAESTRO RYUJI"
                palette="emerald"
              />
            </div>

            <button
              type="button"
              className="dm-hotspot hs-academy frosted-concept"
              onClick={() => setActiveWindow("training")}
            >
              <span className="hs-beacon is-violet" />
              <div>
                <small>DOJO ADAPTATIVO</small>
                <strong>MENTOR · MAESTRO RYUJI</strong>
              </div>
            </button>
          </div>
        </div>

        <section className="dm-companion-showcase" aria-label="Acompañante Activo">
          <div className={`dm-speech-bubble frosted-concept ${isReacting ? "is-pop" : ""}`}>
            <div className="dm-speech-header">
              <span className="dm-char-badge">
                {activeCompanion?.display_name ?? "AOI KAZAMA"} · {mood.toUpperCase()}
              </span>
              <span className="dm-ap-pill">{activeCompanion?.affinity_points ?? 0} AP</span>
            </div>

            <p className="dm-speech-text">"{typedSpeech}"</p>

            <div className="dm-rainbow-track is-thin">
              <div
                className="dm-rainbow-fill"
                style={{
                  width: `${Math.min(100, ((activeCompanion?.affinity_points ?? 0) % 100) || 22)}%`,
                }}
              />
            </div>
          </div>

          <div className="dm-quick-menu-wrap" aria-label="Menú de acciones rápidas">
            {showQuickMenu && (
              <div className="dm-quick-menu-list frosted-concept">
                <button
                  type="button"
                  className="dm-quick-menu-item is-gold"
                  onClick={() => {
                    setShowQuickMenu(false);
                    void triggerCharacterPoke();
                  }}
                >
                  <span>✦</span>
                  <strong>Interactuar (+5 AP)</strong>
                </button>
                <button
                  type="button"
                  className="dm-quick-menu-item"
                  onClick={() => {
                    setShowQuickMenu(false);
                    setActiveWindow("aoi_ai");
                  }}
                >
                  <span>◎</span>
                  <strong>Consola IA</strong>
                </button>
                <button
                  type="button"
                  className="dm-quick-menu-item"
                  onClick={() => {
                    setShowQuickMenu(false);
                    setAvatarTab("roster");
                    setActiveWindow("avatar");
                  }}
                >
                  <span>◈</span>
                  <strong>Cambiar Duelista (Roster)</strong>
                </button>
              </div>
            )}

            <button
              type="button"
              className={`dm-float-orb dm-quick-menu-toggle ${showQuickMenu ? "is-open" : ""}`}
              onClick={() => setShowQuickMenu((prev) => !prev)}
              title={showQuickMenu ? "Cerrar menú" : "Abrir menú de acompañante"}
            >
              {showQuickMenu ? (
                <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round">
                  <path d="M18 6L6 18M6 6l12 12" />
                </svg>
              ) : (
                <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round">
                  <path d="M4 7h16M4 12h16M4 17h16" />
                </svg>
              )}
              <small>{showQuickMenu ? "Cerrar" : "Menú"}</small>
            </button>
          </div>

          <div
            className={`dm-character-figure ${isReacting ? "is-reacting" : ""}`}
            onClick={() => void triggerCharacterPoke()}
            role="button"
            tabIndex={0}
            title="Haz clic para interactuar con tu acompañante"
            onKeyDown={(e) => {
              if (e.key === "Enter") void triggerCharacterPoke();
            }}
          >
            <div className="dm-holo-pedestal" />
            {isReacting && <div className="dm-reaction-wave" />}
            {apBurst > 0 && (
              <span key={apBurst} className="dm-ap-float">
                +5 AP ✦
              </span>
            )}

            <SmartCutoutImage
              src={isAoiActive ? resolveAoiMoodSprite(mood) : pickCharacterSprite(activeCompanion)}
              alt={activeCompanion?.display_name ?? "Aoi Kazama"}
              className="dm-character-sprite"
              fallbackLabel={activeCompanion?.display_name ?? "AOI KAZAMA"}
              palette={PALETTE_ROTATION[activeCompanionIndex % PALETTE_ROTATION.length]}
            />
          </div>
        </section>
      </main>

      {/* ===== 3. DOCK INFERIOR FROSTED ===== */}
      <footer className="dm-bottom-dock frosted-concept">
        <button
          type="button"
          className={`dm-dock-item ${activeWindow === "avatar" ? "is-active" : ""}`}
          onClick={() => {
            setAvatarTab("layers");
            setActiveWindow("avatar");
          }}
        >
          <span className="dm-dock-svg-wrap">
            <IconAvatarShield size={28} />
          </span>
          <span className="dm-dock-label">Avatar & Duelista</span>
        </button>

        <button
          type="button"
          className={`dm-dock-item ${activeWindow === "campaign" ? "is-active" : ""}`}
          onClick={() => setActiveWindow("campaign")}
        >
          <span className="dm-dock-svg-wrap">
            <IconCampaign size={28} />
          </span>
          <span className="dm-dock-label">Campaña & Stage</span>
          {pendingMissionsCount > 0 && <em className="dm-dock-badge">{pendingMissionsCount}</em>}
        </button>

        <button
          type="button"
          className={`dm-dock-item is-center-pvp ${activeWindow === "arena_gate" ? "is-active" : ""}`}
          onClick={() => setActiveWindow("arena_gate")}
        >
          <span className="dm-dock-svg-wrap">
            <IconArenaSwords size={30} />
          </span>
          <span className="dm-dock-label">Arena PvP & Gate</span>
        </button>

        <button
          type="button"
          className={`dm-dock-item ${activeWindow === "shop" ? "is-active" : ""}`}
          onClick={() => setActiveWindow("shop")}
        >
          <span className="dm-dock-svg-wrap">
            <IconBoosterPack size={28} />
          </span>
          <span className="dm-dock-label">Tienda & Sobres</span>
        </button>

        <button
          type="button"
          className={`dm-dock-item ${activeWindow === "decks" ? "is-active" : ""}`}
          onClick={() => setActiveWindow("decks")}
        >
          <span className="dm-dock-svg-wrap">
            <IconDeckCards size={28} />
          </span>
          <span className="dm-dock-label">Mazos & Buscador</span>
        </button>
      </footer>

      {/* ===== 4. VENTANAS MODALES ===== */}
      {activeWindow !== "none" && (
        <div className="dm-window-backdrop" onClick={() => setActiveWindow("none")}>
          <section
            className={`dm-window-frame frosted-concept ${
              activeWindow === "dashboard" ? "is-dashboard" : `dm-win-theme-${activeWindow}`
            }`}
            onClick={(e) => e.stopPropagation()}
          >
            {/* ===== VENTANA UNIFICADA: DASHBOARD DE USUARIO ===== */}
            {activeWindow === "dashboard" && (
              <div className="dm-dash-shell">
                <aside className="dm-dash-sidebar">
                  <div className="dm-dash-brand">
                    <div className="dm-dash-brand-avatar">
                      <IconProfile size={22} />
                    </div>
                    <div>
                      <strong>{profile?.alias ?? userAlias}</strong>
                      <small>{progress?.current_rank_name ?? "Duelista Iniciado"}</small>
                    </div>
                  </div>

                  <button
                    type="button"
                    className={`dm-dash-nav-btn ${dashSection === "overview" ? "is-active" : ""}`}
                    onClick={() => setDashSection("overview")}
                  >
                    <IconCampaign size={18} />
                    <span>Resumen</span>
                  </button>

                  <button
                    type="button"
                    className={`dm-dash-nav-btn ${dashSection === "inbox" ? "is-active" : ""}`}
                    onClick={() => setDashSection("inbox")}
                  >
                    <IconInbox size={18} />
                    <span>Buzón</span>
                    {totalInboxBadge > 0 && <span className="dm-dash-nav-badge">{totalInboxBadge}</span>}
                  </button>

                  <button
                    type="button"
                    className={`dm-dash-nav-btn ${dashSection === "news" ? "is-active" : ""}`}
                    onClick={() => setDashSection("news")}
                  >
                    <IconNews size={18} />
                    <span>Noticias</span>
                  </button>

                  <button
                    type="button"
                    className={`dm-dash-nav-btn ${dashSection === "social" ? "is-active" : ""}`}
                    onClick={() => setDashSection("social")}
                  >
                    <IconSocial size={18} />
                    <span>Social</span>
                  </button>

                  <button
                    type="button"
                    className={`dm-dash-nav-btn ${dashSection === "profile" ? "is-active" : ""}`}
                    onClick={() => setDashSection("profile")}
                  >
                    <IconProfile size={18} />
                    <span>Perfil</span>
                  </button>

                  <button
                    type="button"
                    className={`dm-dash-nav-btn ${dashSection === "settings" ? "is-active" : ""}`}
                    onClick={() => setDashSection("settings")}
                  >
                    <IconSettings size={18} />
                    <span>Ajustes</span>
                  </button>

                  <div className="dm-dash-sidebar-footer">
                    <button
                      type="button"
                      className="dm-btn-frosted"
                      onClick={() => {
                        setActiveWindow("none");
                        onOpenSwitchTcg();
                      }}
                    >
                      ⇄ Cambiar TCG
                    </button>
                    <button type="button" className="dm-btn-danger" onClick={() => void onLogout()}>
                      ⏻ Cerrar sesión
                    </button>
                  </div>
                </aside>

                <div className="dm-dash-main">
                  <div className="dm-dash-topbar">
                    <div>
                      <span className="dm-win-kicker">NEXUS OS · DUEL MONSTERS</span>
                      <h2>{dashTitles[dashSection]}</h2>
                    </div>
                    <button type="button" className="dm-win-close" onClick={() => setActiveWindow("none")}>
                      ✕
                    </button>
                  </div>

                  {/* SECCIÓN: RESUMEN */}
                  {dashSection === "overview" && (
                    <>
                      <div className="dm-dash-kpi-row">
                        <div className="dm-dash-kpi-card">
                          <small>Oro Disponible</small>
                          <strong>{wallet.gold.toLocaleString()}</strong>
                        </div>
                        <div className="dm-dash-kpi-card is-accent">
                          <small>Gemas del Milenio</small>
                          <strong>{wallet.gems.toLocaleString()}</strong>
                        </div>
                        <div className="dm-dash-kpi-card">
                          <small>Stage {currentStageNum} · Progreso</small>
                          <strong>{xpPct}%</strong>
                        </div>
                      </div>

                      <div className="dm-dash-widgets-grid">
                        <div className="dm-item-card">
                          <strong>Últimas Noticias</strong>
                          <div className="dm-chapters-list" style={{ marginTop: 8 }}>
                            {(newsList.length > 0
                              ? newsList.slice(0, 2)
                              : [
                                  {
                                    title: "Circuito Códices del Milenio",
                                    body: "Desafía a los jefes del Portal Gate y abre sobres.",
                                  },
                                ]
                            ).map((n, i) => (
                              <div key={i} className="dm-frosted-row">
                                <div>
                                  <strong>{String(n.title || "Aviso")}</strong>
                                  <div className="dm-item-sub">{String(n.body || n.summary || "")}</div>
                                </div>
                              </div>
                            ))}
                          </div>
                        </div>

                        <div className="dm-item-card">
                          <strong>Estado del Duelista</strong>
                          <div className="dm-stat-pills">
                            <div className="dm-stat-pill">
                              <small>VICTORIAS</small>
                              <strong>{dashboard?.wins ?? 0}</strong>
                            </div>
                            <div className="dm-stat-pill">
                              <small>DERROTAS</small>
                              <strong>{dashboard?.losses ?? 0}</strong>
                            </div>
                            <div className="dm-stat-pill">
                              <small>BUZÓN</small>
                              <strong>{totalInboxBadge}</strong>
                            </div>
                          </div>
                          <div className="dm-booster-subactions" style={{ marginTop: 10 }}>
                            <button type="button" className="dm-btn-gold" onClick={() => setDashSection("inbox")}>
                              Ir al Buzón
                            </button>
                            <button type="button" className="dm-btn-frosted" onClick={() => setDashSection("settings")}>
                              Ajustes
                            </button>
                          </div>
                        </div>
                      </div>
                    </>
                  )}

                  {/* SECCIÓN: BUZÓN */}
                  {dashSection === "inbox" && (
                    <>
                      <div className="dm-subtabs-bar">
                        <button
                          type="button"
                          className={`dm-subtab-btn ${inboxTab === "gifts" ? "is-active" : ""}`}
                          onClick={() => setInboxTab("gifts")}
                        >
                          Regalos ({giftsList.length})
                        </button>
                        <button
                          type="button"
                          className={`dm-subtab-btn ${inboxTab === "notifications" ? "is-active" : ""}`}
                          onClick={() => setInboxTab("notifications")}
                        >
                          Notificaciones ({unreadNotifs})
                        </button>
                        <button
                          type="button"
                          className={`dm-subtab-btn ${inboxTab === "prefs" ? "is-active" : ""}`}
                          onClick={() => setInboxTab("prefs")}
                        >
                          Preferencias
                        </button>
                      </div>

                      {inboxTab === "gifts" && (
                        <div className="dm-chapters-list">
                          {giftsList.length === 0 ? (
                            <div className="dm-frosted-row">Tu buzón está al día. No hay regalos pendientes.</div>
                          ) : (
                            giftsList.map((g, idx) => {
                              const gid = String(g.gift_id || g.id || idx);
                              return (
                                <div key={gid} className="dm-frosted-row is-unread">
                                  <strong>{String(g.title || "Recompensa de Duelista")}</strong>
                                  <button
                                    type="button"
                                    className="dm-btn-gold"
                                    onClick={() =>
                                      void duelMonstersClient
                                        .claimGift(userId, gid)
                                        .then(() => showToast("Regalo reclamado."))
                                        .catch((err) => showToast(err, "warn"))
                                    }
                                  >
                                    Reclamar
                                  </button>
                                </div>
                              );
                            })
                          )}
                        </div>
                      )}

                      {inboxTab === "notifications" && (
                        <div className="dm-chapters-list">
                          <div className="dm-booster-subactions" style={{ marginBottom: 8 }}>
                            <button
                              type="button"
                              className="dm-btn-frosted"
                              onClick={() =>
                                void duelMonstersClient
                                  .markAllNotificationsRead(userId)
                                  .then(async () => {
                                    setNotificationsData(await duelMonstersClient.getNotifications(userId));
                                    showToast("Todas las notificaciones marcadas como leídas.");
                                  })
                                  .catch((err) => showToast(err, "warn"))
                              }
                            >
                              Marcar todas leídas
                            </button>
                            <button
                              type="button"
                              className="dm-btn-frosted"
                              onClick={() =>
                                void duelMonstersClient
                                  .clearReadNotifications(userId)
                                  .then(async () => {
                                    setNotificationsData(await duelMonstersClient.getNotifications(userId));
                                    showToast("Notificaciones leídas eliminadas.");
                                  })
                                  .catch((err) => showToast(err, "warn"))
                              }
                            >
                              Limpiar leídas
                            </button>
                          </div>
                          {notifList.length === 0 ? (
                            <div className="dm-frosted-row">No hay notificaciones nuevas.</div>
                          ) : (
                            notifList.map((n, idx) => {
                              const nid = String(n.notification_id || n.id || idx);
                              const isRead = Boolean(n.read || n.is_read);
                              return (
                                <div key={nid} className={`dm-frosted-row ${isRead ? "" : "is-unread"}`}>
                                  <div>
                                    <strong>{String(n.title || "Aviso")}</strong>
                                    <div className="dm-item-sub">{String(n.message || n.body || "")}</div>
                                  </div>
                                  {!isRead && (
                                    <button
                                      type="button"
                                      className="dm-btn-gold"
                                      onClick={() =>
                                        void duelMonstersClient
                                          .markNotificationRead(userId, nid)
                                          .then(async () => {
                                            setNotificationsData(await duelMonstersClient.getNotifications(userId));
                                          })
                                          .catch((err) => showToast(err, "warn"))
                                      }
                                    >
                                      Leída
                                    </button>
                                  )}
                                </div>
                              );
                            })
                          )}
                        </div>
                      )}

                      {inboxTab === "prefs" && (
                        <div className="dm-item-card">
                          <label className="dm-setting-row">
                            <span>Alertas por Correo (SMTP)</span>
                            <input
                              type="checkbox"
                              checked={Boolean(notifPrefs.email_enabled)}
                              onChange={(e) => setNotifPrefs((p) => ({ ...p, email_enabled: e.target.checked }))}
                            />
                          </label>
                          <label className="dm-setting-row">
                            <span>Invitaciones de Duelo</span>
                            <input
                              type="checkbox"
                              checked={Boolean(notifPrefs.duel_invites)}
                              onChange={(e) => setNotifPrefs((p) => ({ ...p, duel_invites: e.target.checked }))}
                            />
                          </label>
                          <button
                            type="button"
                            className="dm-btn-gold"
                            onClick={() =>
                              void duelMonstersClient
                                .saveNotificationPreferences(userId, notifPrefs)
                                .then(() => showToast("Preferencias de notificación guardadas."))
                                .catch((err) => showToast(err, "warn"))
                            }
                          >
                            Guardar Preferencias
                          </button>
                        </div>
                      )}
                    </>
                  )}

                  {/* SECCIÓN: NOTICIAS */}
                  {dashSection === "news" && (
                    <div className="dm-chapters-list">
                      {(newsList.length > 0
                        ? newsList
                        : [
                            {
                              title: "Apertura de Temporada: Circuito Códices del Milenio",
                              body: "Desafía a los jefes del Portal Gate, abre sobres holográficos y sincroniza tus jugadas con Aoi Kazama.",
                            },
                          ]
                      ).map((n, idx) => (
                        <div key={idx} className="dm-frosted-row">
                          <div>
                            <strong>{String(n.title || "Aviso Oficial")}</strong>
                            <p className="dm-item-sub">{String(n.body || n.summary || "")}</p>
                          </div>
                          <span className="dm-tag">OFICIAL</span>
                        </div>
                      ))}
                    </div>
                  )}

                  {/* SECCIÓN: SOCIAL */}
                  {dashSection === "social" && (
                    <>
                      <div className="dm-subtabs-bar">
                        <button
                          type="button"
                          className={`dm-subtab-btn ${socialTab === "friends" ? "is-active" : ""}`}
                          onClick={() => setSocialTab("friends")}
                        >
                          Amigos ({friendsList.length})
                        </button>
                        <button
                          type="button"
                          className={`dm-subtab-btn ${socialTab === "chat" ? "is-active" : ""}`}
                          onClick={() => setSocialTab("chat")}
                        >
                          Chat
                        </button>
                        <button
                          type="button"
                          className={`dm-subtab-btn ${socialTab === "binder" ? "is-active" : ""}`}
                          onClick={() => setSocialTab("binder")}
                        >
                          Carpeta & Wishlist ({binderItems.length})
                        </button>
                      </div>

                      {socialTab === "friends" && (
                        <div className="dm-social-grid">
                          <div className="dm-item-card">
                            <strong>Tu Estado de Presencia</strong>
                            <div className="dm-subtabs-bar" style={{ marginTop: 8 }}>
                              {(["online", "away", "in_duel"] as const).map((st) => (
                                <button
                                  key={st}
                                  type="button"
                                  className={`dm-subtab-btn ${presenceStatus === st ? "is-active" : ""}`}
                                  onClick={() => {
                                    setPresenceStatus(st);
                                    void duelMonstersClient
                                      .updatePresence(userId, st)
                                      .then(() => showToast(`Presencia: ${st}`))
                                      .catch((err) => showToast(err, "warn"));
                                  }}
                                >
                                  {st === "online" ? "En línea" : st === "away" ? "Ausente" : "En duelo"}
                                </button>
                              ))}
                            </div>
                            <div className="dm-input-row">
                              <input
                                className="dm-input"
                                value={friendTarget}
                                onChange={(e) => setFriendTarget(e.target.value)}
                                placeholder="Alias o ID de duelista..."
                              />
                              <button
                                type="button"
                                className="dm-btn-gold"
                                onClick={() =>
                                  void duelMonstersClient
                                    .sendFriendRequest(userId, friendTarget.trim())
                                    .then(() => {
                                      setFriendTarget("");
                                      showToast("Solicitud de amistad enviada.");
                                    })
                                    .catch((err) => showToast(err, "warn"))
                                }
                              >
                                Agregar
                              </button>
                            </div>
                          </div>

                          <div className="dm-chapters-list">
                            {friendsList.length === 0 ? (
                              <div className="dm-frosted-row">
                                Tu identificador público en Nexus OS es <strong>{userAlias}</strong>.
                              </div>
                            ) : (
                              friendsList.map((f, idx) => {
                                const fid = String(f.friend_user_id || f.id || idx);
                                return (
                                  <div key={fid} className="dm-frosted-row">
                                    <strong>{String(f.alias || fid)}</strong>
                                    <div className="dm-booster-subactions">
                                      <button
                                        type="button"
                                        className="dm-btn-frosted"
                                        onClick={() => {
                                          setSocialTab("chat");
                                          void handleLoadChat(fid);
                                        }}
                                      >
                                        Chat
                                      </button>
                                      <button
                                        type="button"
                                        className="dm-btn-gold"
                                        onClick={() =>
                                          void duelMonstersClient
                                            .sendDuelInvite(userId, fid)
                                            .then(() => showToast("Invitación de duelo enviada."))
                                            .catch((err) => showToast(err, "warn"))
                                        }
                                      >
                                        Retar
                                      </button>
                                    </div>
                                  </div>
                                );
                              })
                            )}
                          </div>
                        </div>
                      )}

                      {socialTab === "chat" && (
                        <div className="dm-item-card">
                          <div className="dm-input-row" style={{ marginBottom: 8 }}>
                            <input
                              className="dm-input"
                              value={selectedFriendId}
                              onChange={(e) => setSelectedFriendId(e.target.value)}
                              placeholder="ID de amigo para cargar historial..."
                            />
                            <button
                              type="button"
                              className="dm-btn-frosted"
                              onClick={() => void handleLoadChat(selectedFriendId)}
                            >
                              Cargar Chat
                            </button>
                          </div>
                          <div className="dm-chat-box">
                            {chatHistory.length === 0 ? (
                              <div className="dm-item-sub">Sin mensajes recientes.</div>
                            ) : (
                              chatHistory.map((m, i) => (
                                <div
                                  key={i}
                                  className={`dm-chat-msg ${m.sender_id === userId ? "is-mine" : ""}`}
                                >
                                  {String(m.message || m.text || "")}
                                </div>
                              ))
                            )}
                          </div>
                          <div className="dm-input-row" style={{ marginTop: 8 }}>
                            <input
                              className="dm-input"
                              value={chatInput}
                              onChange={(e) => setChatInput(e.target.value)}
                              placeholder="Escribe un mensaje..."
                            />
                            <button type="button" className="dm-btn-gold" onClick={() => void handleSendChat()}>
                              Enviar
                            </button>
                          </div>
                        </div>
                      )}

                      {socialTab === "binder" && (
                        <div className="dm-item-card">
                          <div className="dm-input-row">
                            <input
                              className="dm-input"
                              value={binderCardName}
                              onChange={(e) => setBinderCardName(e.target.value)}
                              placeholder="Nombre de la carta..."
                            />
                            <select
                              className="dm-input"
                              value={binderKind}
                              onChange={(e) => setBinderKind(e.target.value as "wishlist" | "binder")}
                            >
                              <option value="wishlist">Wishlist</option>
                              <option value="binder">Carpeta</option>
                            </select>
                            <button
                              type="button"
                              className="dm-btn-gold"
                              onClick={() =>
                                void duelMonstersClient
                                  .addBinderWishlist(userId, binderCardName.trim(), binderKind)
                                  .then(async () => {
                                    setBinderCardName("");
                                    const bw = await duelMonstersClient.getBinderWishlist(userId);
                                    setBinderItems(extractAnyList(bw, ["items", "binder", "wishlist", "cards"]));
                                    showToast("Carta agregada.");
                                  })
                                  .catch((err) => showToast(err, "warn"))
                              }
                            >
                              Agregar
                            </button>
                          </div>
                          <div className="dm-chapters-list" style={{ marginTop: 10 }}>
                            {binderItems.length === 0 ? (
                              <div className="dm-item-sub">Aún no hay cartas en tu carpeta/wishlist.</div>
                            ) : (
                              binderItems.map((b, i) => (
                                <div key={i} className="dm-frosted-row">
                                  <strong>{String(b.card_name || b.name || `Carta #${i + 1}`)}</strong>
                                  <span className="dm-tag">{String(b.kind || "wishlist")}</span>
                                </div>
                              ))
                            )}
                          </div>
                        </div>
                      )}
                    </>
                  )}

                  {/* SECCIÓN: PERFIL */}
                  {dashSection === "profile" && (
                    <div className="dm-cards-grid">
                      <div className="dm-item-card is-selected">
                        <strong>Datos de Cuenta</strong>
                        <div className="dm-item-sub">Alias: {profile?.alias ?? userAlias}</div>
                        <div className="dm-item-sub">Correo: {profile?.email ?? "Verificado"}</div>
                        <div className="dm-item-sub">País: {profile?.nationality ?? "CO"}</div>
                      </div>
                      <div className="dm-item-card">
                        <strong>Registro Competitivo</strong>
                        <div className="dm-stat-pills">
                          <div className="dm-stat-pill">
                            <small>VICTORIAS</small>
                            <strong>{dashboard?.wins ?? 0}</strong>
                          </div>
                          <div className="dm-stat-pill">
                            <small>DERROTAS</small>
                            <strong>{dashboard?.losses ?? 0}</strong>
                          </div>
                          <div className="dm-stat-pill">
                            <small>MAZOS</small>
                            <strong>{dashboard?.decks_count ?? 1}</strong>
                          </div>
                        </div>
                      </div>
                    </div>
                  )}

                  {/* SECCIÓN: AJUSTES */}
                  {dashSection === "settings" && (
                    <>
                      <div className="dm-subtabs-bar">
                        <button
                          type="button"
                          className={`dm-subtab-btn ${settingsTab === "game" ? "is-active" : ""}`}
                          onClick={() => setSettingsTab("game")}
                        >
                          Juego & Audio
                        </button>
                        <button
                          type="button"
                          className={`dm-subtab-btn ${settingsTab === "ai" ? "is-active" : ""}`}
                          onClick={() => setSettingsTab("ai")}
                        >
                          Mentor IA & Clave API
                        </button>
                        <button
                          type="button"
                          className={`dm-subtab-btn ${settingsTab === "account" ? "is-active" : ""}`}
                          onClick={() => setSettingsTab("account")}
                        >
                          Cuenta & Seguridad
                        </button>
                      </div>

                      {settingsTab === "game" && (
                        <div className="dm-item-card">
                          <strong>Audio & Velocidad de Animación</strong>
                          <label className="dm-setting-row">
                            <span>Volumen Maestro ({settingsForm.master_volume ?? 85}%)</span>
                            <input
                              type="range"
                              min={0}
                              max={100}
                              value={settingsForm.master_volume ?? 85}
                              onChange={(e) =>
                                setSettingsForm((s) => ({ ...s, master_volume: Number(e.target.value) }))
                              }
                            />
                          </label>
                          <label className="dm-setting-row">
                            <span>Velocidad de Duelo</span>
                            <select
                              className="dm-input"
                              value={settingsForm.animation_speed ?? "normal"}
                              onChange={(e) =>
                                setSettingsForm((s) => ({
                                  ...s,
                                  animation_speed: e.target.value as "normal" | "fast" | "reduced",
                                }))
                              }
                            >
                              <option value="normal">Normal</option>
                              <option value="fast">Rápida (Pro)</option>
                              <option value="reduced">Reducida</option>
                            </select>
                          </label>
                          <button type="button" className="dm-btn-gold" onClick={() => void handleSaveSettings()}>
                            Guardar Ajustes en Servidor
                          </button>
                        </div>
                      )}

                      {settingsTab === "ai" && (
                        <div className="dm-cards-grid">
                          <div className="dm-item-card">
                            <strong>Personalidad Técnica de Aoi Kazama</strong>
                            <label className="dm-setting-row">
                              <span>Nivel de Detalle del Mentor IA</span>
                              <select
                                className="dm-input"
                                value={settingsForm.mentor_detail_level ?? "didactic"}
                                onChange={(e) =>
                                  setSettingsForm((s) => ({
                                    ...s,
                                    mentor_detail_level: e.target.value as "concise" | "didactic" | "technical",
                                  }))
                                }
                              >
                                <option value="concise">Conciso (Rápido)</option>
                                <option value="didactic">Didáctico (Academia)</option>
                                <option value="technical">Técnico (Competitivo)</option>
                              </select>
                            </label>
                            <button type="button" className="dm-btn-gold" onClick={() => void handleSaveSettings()}>
                              Guardar Perfil IA
                            </button>
                          </div>

                          <div className="dm-item-card">
                            <strong>Tu Clave API de IA (`/auth/me/ai-keys`)</strong>
                            <label className="dm-setting-row">
                              <span>Proveedor</span>
                              <select
                                className="dm-input"
                                value={aiProviderInput}
                                onChange={(e) => setAiProviderInput(e.target.value)}
                              >
                                <option value="perplexity">Perplexity</option>
                                <option value="openai">OpenAI</option>
                                <option value="gemini">Gemini</option>
                              </select>
                            </label>
                            <input
                              className="dm-input"
                              type="password"
                              value={aiKeyInput}
                              onChange={(e) => setAiKeyInput(e.target.value)}
                              placeholder="Pega tu API Key..."
                            />
                            <button
                              type="button"
                              className="dm-btn-gold"
                              onClick={() =>
                                void duelMonstersClient
                                  .saveAiApiKey(userId, aiProviderInput, aiKeyInput.trim())
                                  .then(() => {
                                    setAiKeyInput("");
                                    showToast(`Clave ${aiProviderInput} guardada en el servidor.`);
                                  })
                                  .catch((err) => showToast(err, "warn"))
                              }
                            >
                              Guardar Clave API
                            </button>
                          </div>
                        </div>
                      )}

                      {settingsTab === "account" && (
                        <>
                          <div className="dm-cards-grid">
                            <div className="dm-item-card">
                              <strong>Actualizar Correo</strong>
                              <input
                                className="dm-input"
                                value={newEmailInput}
                                onChange={(e) => setNewEmailInput(e.target.value)}
                                placeholder="nuevo@correo.com"
                              />
                              <div className="dm-booster-subactions">
                                <button
                                  type="button"
                                  className="dm-btn-gold"
                                  onClick={() =>
                                    void duelMonstersClient
                                      .updateEmail(userId, newEmailInput.trim())
                                      .then(() => showToast("Correo actualizado."))
                                      .catch((err) => showToast(err, "warn"))
                                  }
                                >
                                  Guardar Correo
                                </button>
                                <button
                                  type="button"
                                  className="dm-btn-frosted"
                                  onClick={() =>
                                    void duelMonstersClient
                                      .testSmtp(userId)
                                      .then(() => showToast("Prueba SMTP enviada."))
                                      .catch((err) => showToast(err, "warn"))
                                  }
                                >
                                  Probar SMTP
                                </button>
                              </div>
                            </div>

                            <div className="dm-item-card">
                              <strong>Cambiar Contraseña</strong>
                              <input
                                className="dm-input"
                                type="password"
                                value={curPassInput}
                                onChange={(e) => setCurPassInput(e.target.value)}
                                placeholder="Contraseña actual"
                              />
                              <input
                                className="dm-input"
                                type="password"
                                value={newPassInput}
                                onChange={(e) => setNewPassInput(e.target.value)}
                                placeholder="Nueva contraseña"
                              />
                              <button
                                type="button"
                                className="dm-btn-gold"
                                onClick={() =>
                                  void duelMonstersClient
                                    .updatePassword(userId, curPassInput, newPassInput)
                                    .then(() => {
                                      setCurPassInput("");
                                      setNewPassInput("");
                                      showToast("Contraseña actualizada.");
                                    })
                                    .catch((err) => showToast(err, "warn"))
                                }
                              >
                                Actualizar Contraseña
                              </button>
                            </div>
                          </div>

                          <div className="dm-danger-zone">
                            <div>
                              <strong>Zona de Peligro</strong>
                              <div className="dm-item-sub">Eliminar permanentemente la cuenta y su progreso.</div>
                            </div>
                            <button
                              type="button"
                              className="dm-btn-danger"
                              onClick={() => {
                                if (window.confirm("¿Seguro que deseas eliminar tu cuenta permanentemente?")) {
                                  void duelMonstersClient
                                    .deleteAccount(userId)
                                    .then(() => onLogout())
                                    .catch((err) => showToast(err, "warn"));
                                }
                              }}
                            >
                              Eliminar Cuenta
                            </button>
                          </div>
                        </>
                      )}
                    </>
                  )}
                </div>
              </div>
            )}

            {/* VENTANA A: AVATAR 5 CAPAS & ROSTER */}
            {activeWindow === "avatar" && (
              <>
                <div className="dm-win-header">
                  <div>
                    <span className="dm-win-kicker">IDENTIDAD DE DUELISTA · DUEL MONSTERS</span>
                    <h2>Editor de Avatar (5 Capas) & Roster de Personajes</h2>
                  </div>
                  <div className="dm-win-tabs">
                    <button
                      type="button"
                      className={avatarTab === "layers" ? "dm-btn-gold" : "dm-btn-frosted"}
                      onClick={() => setAvatarTab("layers")}
                    >
                      Avatar 5 Capas
                    </button>
                    <button
                      type="button"
                      className={avatarTab === "roster" ? "dm-btn-gold" : "dm-btn-frosted"}
                      onClick={() => setAvatarTab("roster")}
                    >
                      Duelistas ({characters.length})
                    </button>
                    <button type="button" className="dm-win-close" onClick={() => setActiveWindow("none")}>
                      ✕
                    </button>
                  </div>
                </div>

                {avatarTab === "layers" ? (
                  <div className="dm-avatar-showcase-grid">
                    <div className="dm-hero-preview-card">
                      <SmartCutoutImage
                        src={resolveDuelMonstersSprite("avatar_base", "Avatar")}
                        alt="Avatar Duelista"
                        className="dm-hero-sprite"
                        fallbackLabel={userAlias}
                        palette="hero"
                      />
                      <div className="dm-hero-rank-plate">
                        <small>{progress?.current_rank_name ?? "RANGO INICIADO"}</small>
                        <strong>{userAlias}</strong>
                      </div>
                    </div>
                    <div>
                      {avatar && (
                        <AvatarLayerStage
                          avatar={avatar}
                          catalog={catalog}
                          onPatch={(patch) => void onAvatarPatch(patch)}
                        />
                      )}
                    </div>
                  </div>
                ) : (
                  <div className="dm-cards-grid">
                    {characters.map((ch, idx) => (
                      <div
                        key={ch.character_id}
                        className={`dm-item-card dm-roster-visual-card ${ch.is_active_companion ? "is-selected" : ""}`}
                      >
                        <div className="dm-roster-portrait-box">
                          <SmartCutoutImage
                            src={pickCharacterSprite(ch)}
                            alt={ch.display_name}
                            className="dm-roster-portrait-img"
                            fallbackLabel={ch.display_name}
                            palette={PALETTE_ROTATION[idx % PALETTE_ROTATION.length]}
                          />
                        </div>
                        <div className="dm-item-top">
                          <strong>{ch.display_name}</strong>
                          <span className="dm-tag">{ch.affinity_points} AP</span>
                        </div>
                        <div className="dm-item-sub">{ch.title}</div>
                        <div className="dm-item-meta">Carta Insignia: {ch.signature_card_name}</div>
                        <div className="dm-rainbow-track is-thin">
                          <div
                            className="dm-rainbow-fill"
                            style={{ width: `${Math.min(100, (ch.affinity_points % 100) || 16)}%` }}
                          />
                        </div>
                        <button
                          type="button"
                          className={ch.is_active_companion ? "dm-btn-gold" : "dm-btn-frosted"}
                          disabled={!ch.unlocked}
                          onClick={() => void onSelectCompanion(ch.character_id)}
                        >
                          {ch.is_active_companion
                            ? "Compañero Activo en Plaza ✓"
                            : ch.unlocked
                              ? "Asignar como Acompañante"
                              : `Desbloquea en Nv.${ch.unlock_level}`}
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </>
            )}

            {/* VENTANA B: CONSOLA IA AOI KAZAMA */}
            {activeWindow === "aoi_ai" && (
              <>
                <div className="dm-win-header">
                  <div>
                    <span className="dm-win-kicker">NÚCLEO COGNITIVO · DUEL MONSTERS</span>
                    <h2>Consola Táctica de Aoi Kazama</h2>
                  </div>
                  <button type="button" className="dm-win-close" onClick={() => setActiveWindow("none")}>
                    ✕
                  </button>
                </div>

                <div className="dm-aoi-console-grid">
                  <div className="dm-aoi-mini-stage">
                    <SmartCutoutImage
                      src={resolveAoiMoodSprite("console")}
                      alt="Aoi Kazama IA"
                      className="dm-aoi-console-sprite"
                      fallbackLabel="AOI KAZAMA"
                      palette="aoi"
                    />
                    <div className="dm-item-meta">
                      Modo Mentor: <strong>{settingsForm.mentor_detail_level}</strong>
                    </div>
                  </div>

                  <div className="dm-aoi-tools">
                    <div className="dm-tool-box">
                      <h3>1. Consultoría de Metajuego & Auditoría (`/ai/agents/*`)</h3>
                      <div className="dm-input-row">
                        <input
                          className="dm-input"
                          value={aiQuery}
                          onChange={(e) => setAiQuery(e.target.value)}
                          placeholder="Pregunta a Aoi sobre arquetipos, cadenas o cartas de Duel Monsters..."
                        />
                        <button
                          type="button"
                          className="dm-btn-gold"
                          disabled={aiBusy}
                          onClick={() => void handleAskAoiMeta()}
                        >
                          {aiBusy ? "Analizando..." : "Consultar a Aoi"}
                        </button>
                        <button
                          type="button"
                          className="dm-btn-frosted"
                          disabled={aiBusy}
                          onClick={() => void handleRunDevinAudit()}
                        >
                          Auditoría IA
                        </button>
                      </div>
                      <pre className="dm-ai-output">{aiReply}</pre>
                    </div>

                    <div className="dm-tool-box">
                      <h3>2. Laboratorio Hipergeométrico (`/deck-lab/hypergeometric`)</h3>
                      <div className="dm-prob-inputs">
                        <label>
                          <span>Cartas en Mazo</span>
                          <input
                            type="number"
                            className="dm-input"
                            min={20}
                            max={60}
                            value={deckSize}
                            onChange={(e) => setDeckSize(Number(e.target.value) || 20)}
                          />
                        </label>
                        <label>
                          <span>Copias Clave</span>
                          <input
                            type="number"
                            className="dm-input"
                            min={1}
                            max={20}
                            value={copiesCount}
                            onChange={(e) => setCopiesCount(Number(e.target.value) || 3)}
                          />
                        </label>
                        <label>
                          <span>Mano Inicial</span>
                          <input
                            type="number"
                            className="dm-input"
                            min={1}
                            max={10}
                            value={handSize}
                            onChange={(e) => setHandSize(Number(e.target.value) || 4)}
                          />
                        </label>
                        <button
                          type="button"
                          className="dm-btn-frosted"
                          disabled={aiBusy}
                          onClick={() => void handleRunProbability()}
                        >
                          Calcular Robo
                        </button>
                      </div>
                      {probResult && <div className="dm-prob-banner">{probResult}</div>}
                    </div>
                  </div>
                </div>
              </>
            )}

            {/* VENTANA B2: DOJO DE ENTRENAMIENTO ADAPTATIVO — MAESTRO RYUJI */}
            {activeWindow === "training" && (
              <>
                <div className="dm-win-header">
                  <div>
                    <span className="dm-win-kicker">ADAPTIVE TRAINING MENTOR · DUEL MONSTERS</span>
                    <h2>Dojo de Entrenamiento — Maestro Ryuji</h2>
                  </div>
                  <button type="button" className="dm-win-close" onClick={() => setActiveWindow("none")}>
                    ✕
                  </button>
                </div>

                <div className="dm-aoi-console-grid">
                  <div className="dm-aoi-mini-stage">
                    <SmartCutoutImage
                      src={resolveDuelMonstersSprite("maestro_ryuji", "Maestro Ryuji")}
                      alt="Maestro Ryuji"
                      className="dm-aoi-console-sprite"
                      fallbackLabel="MAESTRO RYUJI"
                      palette="emerald"
                    />
                    <div className="dm-item-meta">Mentor Adaptativo</div>
                    <div className="dm-tag">{trainingMeta}</div>
                  </div>

                  <div className="dm-aoi-tools">
                    <div className="dm-tool-box frosted-concept">
                      <div className="dm-ryuji-header-row">
                        <h3>Narrativa y Diálogo del Mentor</h3>
                        <button
                          type="button"
                          className="dm-ryuji-pill"
                          disabled={trainingBusy}
                          onClick={() => void handleRefreshMentor()}
                        >
                          ↻ Sincronizar Mentor
                        </button>
                      </div>

                      <pre className="dm-ai-output">{trainingLog}</pre>

                      {!trainingSessionId ? (
                        <>
                          <div className="dm-ryuji-focus-row">
                            {(
                              [
                                ["chains", "Cadenas"],
                                ["timing", "Timing"],
                                ["consistency", "Consistencia"],
                                ["lethal", "Lethal"],
                              ] as const
                            ).map(([key, label]) => (
                              <button
                                key={key}
                                type="button"
                                className={`dm-ryuji-pill ${trainingFocus === key ? "is-active" : ""}`}
                                onClick={() => setTrainingFocus(key)}
                              >
                                {label}
                              </button>
                            ))}
                          </div>

                          <div className="dm-ryuji-menu-list frosted-concept">
                            <button
                              type="button"
                              className="dm-ryuji-menu-item is-gold"
                              disabled={trainingBusy}
                              onClick={() => void handleStartTraining()}
                            >
                              <span>⚔</span>
                              <strong>Iniciar Sesión Adaptativa ({trainingFocus})</strong>
                            </button>
                            <button
                              type="button"
                              className="dm-ryuji-menu-item"
                              onClick={() => setActiveWindow("campaign")}
                            >
                              <span>◈</span>
                              <strong>Ver Narrativa y Misiones de Stage</strong>
                            </button>
                          </div>
                        </>
                      ) : (
                        <div className="dm-ryuji-menu-list frosted-concept">
                          <button
                            type="button"
                            className="dm-ryuji-menu-item is-gold"
                            disabled={trainingBusy}
                            onClick={() => void handleTrainingTurn("play_card")}
                          >
                            <span>▶</span>
                            <strong>Avanzar Turno (Jugar Carta)</strong>
                          </button>
                          <button
                            type="button"
                            className="dm-ryuji-menu-item"
                            disabled={trainingBusy}
                            onClick={() => void handleTrainingTurn("set_trap")}
                          >
                            <span>⛨</span>
                            <strong>Avanzar Turno (Colocar Trampa)</strong>
                          </button>
                          <button
                            type="button"
                            className="dm-ryuji-menu-item"
                            disabled={trainingBusy}
                            onClick={() => void handleTrainingHint()}
                          >
                            <span>◎</span>
                            <strong>Pedir Pista IA (`/hint`)</strong>
                          </button>
                          <div className="dm-ryuji-split-row">
                            <button
                              type="button"
                              className="dm-ryuji-menu-item"
                              disabled={trainingBusy}
                              onClick={() => void handleTrainingAction("pause")}
                            >
                              <span>⏸</span>
                              <strong>Pausar</strong>
                            </button>
                            <button
                              type="button"
                              className="dm-ryuji-menu-item is-danger"
                              disabled={trainingBusy}
                              onClick={() => void handleTrainingAction("exit")}
                            >
                              <span>✕</span>
                              <strong>Finalizar</strong>
                            </button>
                          </div>
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              </>
            )}

            {/* VENTANA C: CAMPAÑA & MISIONES DE STAGE */}
            {activeWindow === "campaign" && (
              <>
                <div className="dm-win-header">
                  <div>
                    <span className="dm-win-kicker">PROGRESIÓN · STAGE {currentStageNum}</span>
                    <h2>Campaña de Historia & Misiones de Fase</h2>
                  </div>
                  <div className="dm-win-tabs">
                    <button
                      type="button"
                      className={campaignTab === "story" ? "dm-btn-gold" : "dm-btn-frosted"}
                      onClick={() => setCampaignTab("story")}
                    >
                      6 Capítulos
                    </button>
                    <button
                      type="button"
                      className={campaignTab === "stage" ? "dm-btn-gold" : "dm-btn-frosted"}
                      onClick={() => setCampaignTab("stage")}
                    >
                      Misiones de Stage ({currentStageNum})
                    </button>
                    {progress?.status === "READY_FOR_RANK_UP" && (
                      <button type="button" className="dm-btn-gold" onClick={() => void onLevelUp()}>
                        Ascender Rango ✦
                      </button>
                    )}
                    <button
                      type="button"
                      className="dm-btn-frosted"
                      onClick={() =>
                        void duelMonstersClient
                          .advanceStage(userId)
                          .then(async () => {
                            await refreshEconomyAndWorld();
                            await onRefreshProgress();
                            showToast("¡Has avanzado a la siguiente Fase (Stage)!");
                          })
                          .catch((err) => showToast(err, "warn"))
                      }
                    >
                      Avanzar Stage →
                    </button>
                    <button type="button" className="dm-win-close" onClick={() => setActiveWindow("none")}>
                      ✕
                    </button>
                  </div>
                </div>

                {campaignTab === "story" ? (
                  <div className="dm-chapters-list">
                    {chapters.map((cap) => {
                      const totalM = Math.max(1, cap.missions.length);
                      const doneM = cap.missions.filter((m) => m.completed).length;
                      const capPct = cap.completed ? 100 : Math.round((doneM / totalM) * 100);

                      return (
                        <div
                          key={cap.chapter_number}
                          className={`dm-item-card ${cap.unlocked ? "is-selected" : "is-locked"}`}
                        >
                          <div className="dm-item-top">
                            <strong>
                              Capítulo {cap.chapter_number}: {cap.title}
                            </strong>
                            <span className="dm-tag">
                              {cap.completed ? "COMPLETO ✓" : cap.unlocked ? `${capPct}%` : `NV.${cap.min_level}`}
                            </span>
                          </div>
                          <p className="dm-item-sub">{cap.summary}</p>

                          {cap.unlocked && (
                            <>
                              <div className="dm-rainbow-track">
                                <div className="dm-rainbow-fill" style={{ width: `${Math.max(8, capPct)}%` }} />
                              </div>
                              <div className="dm-missions-stack">
                                {cap.missions.map((m) => {
                                  const mPct = Math.min(
                                    100,
                                    Math.round((m.current_count / Math.max(1, m.target_count)) * 100)
                                  );
                                  return (
                                    <div key={m.mission_id} className="dm-mission-block">
                                      <div className="dm-mission-line">
                                        <span>
                                          {m.title} <strong>({m.current_count}/{m.target_count})</strong>
                                        </span>
                                        <button
                                          type="button"
                                          className={m.completed && !m.claimed ? "dm-btn-gold" : "dm-btn-frosted"}
                                          disabled={m.claimed}
                                          onClick={() => {
                                            if (m.completed && !m.claimed) {
                                              void onClaimMission(m.mission_id);
                                            } else if (!m.completed) {
                                              onEnterArena();
                                            }
                                          }}
                                        >
                                          {m.claimed
                                            ? "Reclamada ✓"
                                            : m.completed
                                              ? "Reclamar"
                                              : "Ir a Arena →"}
                                        </button>
                                      </div>
                                      <div className="dm-rainbow-track is-thin">
                                        <div className="dm-rainbow-fill" style={{ width: `${Math.max(5, mPct)}%` }} />
                                      </div>
                                    </div>
                                  );
                                })}
                              </div>
                            </>
                          )}
                        </div>
                      );
                    })}
                  </div>
                ) : (
                  <div className="dm-chapters-list">
                    {stageMissionsList.length === 0 ? (
                      <div className="dm-item-card">
                        <strong>Fase Actual: Stage {currentStageNum}</strong>
                        <p className="dm-item-sub">
                          Completa duelos en la Arena PvP o el Portal Gate para acreditar objetivos de fase y habilitar el ascenso.
                        </p>
                        <button type="button" className="dm-btn-gold" onClick={onEnterArena}>
                          Ir a la Arena para Avanzar Misiones →
                        </button>
                      </div>
                    ) : (
                      stageMissionsList.map((sm, idx) => {
                        const mid = String(sm.mission_id || sm.id || idx);
                        const cur = Number(sm.current_count ?? sm.progress ?? 0);
                        const tar = Math.max(1, Number(sm.target_count ?? sm.goal ?? 1));
                        const done = Boolean(sm.completed) || cur >= tar;
                        const claimed = Boolean(sm.claimed);
                        const pct = Math.min(100, Math.round((cur / tar) * 100));

                        return (
                          <div key={mid} className="dm-item-card is-selected">
                            <div className="dm-item-top">
                              <strong>{String(sm.title || sm.description || `Misión #${idx + 1}`)}</strong>
                              <span className="dm-tag">{cur}/{tar}</span>
                            </div>
                            <div className="dm-rainbow-track">
                              <div className="dm-rainbow-fill" style={{ width: `${Math.max(6, pct)}%` }} />
                            </div>
                            <button
                              type="button"
                              className={done && !claimed ? "dm-btn-gold" : "dm-btn-frosted"}
                              disabled={!done || claimed}
                              onClick={() =>
                                void duelMonstersClient
                                  .claimStageMission(userId, mid)
                                  .then(async () => {
                                    await refreshEconomyAndWorld();
                                    showToast("Misión de Stage reclamada.");
                                  })
                                  .catch((err) => showToast(err, "warn"))
                              }
                            >
                              {claimed ? "Completada ✓" : done ? "Reclamar Recompensa" : `${pct}% completado`}
                            </button>
                          </div>
                        );
                      })
                    )}
                  </div>
                )}
              </>
            )}

            {/* VENTANA D: ARENA PVP & PORTAL GATE */}
            {activeWindow === "arena_gate" && (
              <>
                <div className="dm-win-header">
                  <div>
                    <span className="dm-win-kicker">COMBATE · DUEL MONSTERS</span>
                    <h2>Domo PvP Clasificatorio & Portal Gate</h2>
                  </div>
                  <button type="button" className="dm-win-close" onClick={() => setActiveWindow("none")}>
                    ✕
                  </button>
                </div>

                <div className="dm-arena-launch-banner">
                  <div>
                    <h3>Tablero Holográfico PixiJS (8,000 LP · Zonas de Monstruo y Magia/Trampa)</h3>
                    <p>
                      Rango actual:{" "}
                      <strong>
                        {typeof rankedData.tier === "string"
                          ? rankedData.tier
                          : progress?.current_rank_name ?? "Rookie"}
                      </strong>{" "}
                      · Compañera activa: <strong>{activeCompanion?.display_name ?? "Aoi Kazama"}</strong>
                    </p>
                  </div>
                  <button type="button" className="dm-btn-gold dm-btn-with-icon" onClick={onEnterArena}>
                    <IconArenaSwords size={20} />
                    <span>INGRESAR A LA ARENA EN VIVO →</span>
                  </button>
                </div>

                <h3 className="dm-subhead">Jefes Legendarios del Portal Gate</h3>
                <div className="dm-cards-grid">
                  {(bossList.length > 0
                    ? bossList
                    : [
                        { boss_id: "yami_yugi", name: "Yami Yugi", level: 10 },
                        { boss_id: "seto_kaiba", name: "Seto Kaiba", level: 20 },
                        { boss_id: "joey_wheeler", name: "Joey Wheeler", level: 30 },
                        { boss_id: "mai_valentine", name: "Mai Valentine", level: 40 },
                      ]
                  ).map((boss, i) => {
                    const id = String(boss.boss_id || boss.id || `boss_${i}`);
                    const name = String(boss.name || boss.display_name || id);
                    const lvl = Number(boss.level || boss.gate_level || (i + 1) * 10);
                    const bossSprite = resolveDuelMonstersSprite(id, name);

                    const launchBossDuel = () => {
                      if (onChallengeRival) {
                        onChallengeRival({
                          id,
                          name,
                          title: `Jefe Legendario del Portal · NV.${lvl}`,
                          level: lvl,
                          sprite: bossSprite,
                        });
                      } else {
                        onEnterArena();
                      }
                    };

                    return (
                      <div key={id} className="dm-item-card dm-roster-visual-card">
                        <div className="dm-roster-portrait-box">
                          <SmartCutoutImage
                            src={bossSprite}
                            alt={name}
                            className="dm-roster-portrait-img"
                            fallbackLabel={name}
                            palette={PALETTE_ROTATION[(i + 1) % PALETTE_ROTATION.length]}
                          />
                        </div>
                        <div className="dm-item-top">
                          <strong>{name}</strong>
                          <span className="dm-tag">NV.{lvl}</span>
                        </div>
                        <button
                          type="button"
                          className="dm-btn-frosted dm-btn-with-icon"
                          onClick={() =>
                            void duelMonstersClient
                              .challengeGateBoss(userId, id, lvl)
                              .then(launchBossDuel)
                              .catch(launchBossDuel)
                          }
                        >
                          <IconArenaSwords size={17} />
                          <span>Desafiar en el Portal</span>
                        </button>
                      </div>
                    );
                  })}
                </div>
              </>
            )}

            {/* VENTANA E: TIENDA, CAJAS, CAMBIACARTAS & LEDGER */}
            {activeWindow === "shop" && (
              <>
                <div className="dm-win-header">
                  <div>
                    <span className="dm-win-kicker">TIENDA OFICIAL · DUEL MONSTERS</span>
                    <h2>Cajas de Sobres, Cambiacartas, Gemas & Cosméticos</h2>
                  </div>
                  <div className="dm-win-tabs">
                    <button
                      type="button"
                      className="dm-btn-frosted dm-btn-with-icon"
                      onClick={() => void handleSyncCatalog()}
                      title="Sincronizar Cajas y Cartas en el Servidor"
                    >
                      <IconSync size={16} />
                      <span>Sincronizar</span>
                    </button>
                    <button type="button" className="dm-win-close" onClick={() => setActiveWindow("none")}>
                      ✕
                    </button>
                  </div>
                </div>

                <div className="dm-subtabs-bar">
                  <button
                    type="button"
                    className={`dm-subtab-btn ${shopTab === "boxes" ? "is-active" : ""}`}
                    onClick={() => setShopTab("boxes")}
                  >
                    Cajas & Sobres ({boxesList.length})
                  </button>
                  <button
                    type="button"
                    className={`dm-subtab-btn ${shopTab === "trader" ? "is-active" : ""}`}
                    onClick={() => setShopTab("trader")}
                  >
                    Cambiacartas ({traderList.length})
                  </button>
                  <button
                    type="button"
                    className={`dm-subtab-btn ${shopTab === "catalog" ? "is-active" : ""}`}
                    onClick={() => setShopTab("catalog")}
                  >
                    Catálogo & Gemas ({storeCatalogList.length + gemPackagesList.length})
                  </button>
                  <button
                    type="button"
                    className={`dm-subtab-btn ${shopTab === "ledger" ? "is-active" : ""}`}
                    onClick={() => setShopTab("ledger")}
                  >
                    Cosméticos & Ledger ({ledgerList.length})
                  </button>
                </div>

                {pulledCards.length > 0 && (
                  <div className="dm-pulls-showcase">
                    <div className="dm-item-top">
                      <strong>✦ Cartas Obtenidas en el Sobre</strong>
                      <button type="button" className="dm-btn-frosted" onClick={() => setPulledCards([])}>
                        Ocultar
                      </button>
                    </div>
                    <div className="dm-pulls-strip">
                      {pulledCards.map((card, i) => (
                        <div key={i} className="dm-pulled-card-chip">
                          <span className="dm-rarity-pill">{String(card.rarity || "SR")}</span>
                          <strong>{String(card.name || card.card_name || card.card_id || `Carta #${i + 1}`)}</strong>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {shopTab === "boxes" && (
                  <div className="dm-cards-grid">
                    {boxesList.length === 0 ? (
                      <div className="dm-item-card is-selected">
                        <strong>Sincroniza las Cajas Oficiales de la Tienda</strong>
                        <p className="dm-item-sub">
                          El servidor aún no reporta cajas cargadas en esta sesión. Pulsa <strong>Sincronizar</strong> arriba para poblar las expansiones de Duel Monsters.
                        </p>
                        <button
                          type="button"
                          className="dm-btn-gold dm-btn-with-icon"
                          onClick={() => void handleSyncCatalog()}
                        >
                          <IconSync size={18} />
                          <span>Sincronizar Expansiones Ahora</span>
                        </button>
                      </div>
                    ) : (
                      boxesList.map((box, idx) => {
                        const id = String(box.box_id || box.id || box.code || `box_${idx}`);
                        const title = String(box.name || box.title || id);
                        const price = Number(box.cost_gems ?? box.pack_price_gems ?? box.price_gems ?? 50);
                        const totalPacks = Math.max(
                          1,
                          Number(box.total_packs ?? box.max_packs ?? box.initial_packs ?? 100)
                        );
                        const remainingPacks = Number(
                          box.remaining_packs ?? box.packs_remaining ?? box.packs_left ?? totalPacks
                        );
                        const openedPacks = Math.max(0, totalPacks - remainingPacks);
                        const progressPct = Math.min(
                          100,
                          Math.round(((openedPacks > 0 ? openedPacks : remainingPacks) / totalPacks) * 100)
                        );

                        return (
                          <div key={id} className="dm-booster-box-card">
                            <div className="dm-booster-visual-header">
                              <div className="dm-foil-pack-art">
                                <IconBoosterPack size={42} />
                              </div>
                              <div className="dm-booster-title-wrap">
                                <span className="dm-box-type-kicker">
                                  {String(box.box_type || "EXPANSIÓN DUEL MONSTERS").toUpperCase()}
                                </span>
                                <strong>{title}</strong>
                                <small>ID: {id}</small>
                              </div>
                              <span className="dm-price-gem-pill">
                                <IconGem size={14} /> {price}
                              </span>
                            </div>

                            <div className="dm-box-progress-block">
                              <div className="dm-box-progress-labels">
                                <span>
                                  Sobres disponibles: <strong>{remainingPacks} / {totalPacks}</strong>
                                </span>
                                <span className="dm-pct-accent">
                                  {openedPacks > 0
                                    ? `${Math.round((openedPacks / totalPacks) * 100)}% explorado`
                                    : "Caja Completa 100%"}
                                </span>
                              </div>
                              <div className="dm-rainbow-track">
                                <div className="dm-rainbow-fill" style={{ width: `${Math.max(8, progressPct)}%` }} />
                              </div>
                            </div>

                            <div className="dm-booster-actions">
                              <button
                                type="button"
                                className="dm-btn-gold dm-btn-with-icon"
                                onClick={() => void handleOpenBoxPack(id, 1)}
                              >
                                <IconBoosterPack size={19} />
                                <span>Abrir 1 Sobre ({price} Gemas)</span>
                              </button>

                              <div className="dm-booster-subactions">
                                <button
                                  type="button"
                                  className="dm-btn-frosted dm-btn-with-icon"
                                  onClick={() => void handleOpenBoxPack(id, 10)}
                                >
                                  <IconBoosterPack size={16} />
                                  <span>Abrir x10</span>
                                </button>
                                <button
                                  type="button"
                                  className="dm-btn-frosted dm-btn-with-icon"
                                  onClick={() => void handleResetBox(id)}
                                  title="Reiniciar sobres de esta caja"
                                >
                                  <IconReset size={15} />
                                  <span>Reiniciar</span>
                                </button>
                              </div>
                            </div>
                          </div>
                        );
                      })
                    )}
                  </div>
                )}

                {shopTab === "trader" && (
                  <div className="dm-cards-grid">
                    {traderList.length === 0 ? (
                      <div className="dm-item-card">
                        No hay ofertas rotativas pendientes en el Cambiacartas en este momento.
                      </div>
                    ) : (
                      traderList.map((offer, i) => {
                        const oid = String(offer.offer_id || offer.card_id || offer.id || i);
                        const cname = String(offer.card_name || offer.name || oid);
                        const costGold = Number(offer.cost_gold ?? offer.price_gold ?? 500);
                        return (
                          <div key={oid} className="dm-item-card is-selected">
                            <div className="dm-item-top">
                              <strong>{cname}</strong>
                              <span className="dm-rarity-pill">{String(offer.rarity || "UR")}</span>
                            </div>
                            <div className="dm-item-sub">Intercambio directo garantizado</div>
                            <button
                              type="button"
                              className="dm-btn-gold dm-btn-with-icon"
                              onClick={() =>
                                void duelMonstersClient
                                  .buyCardTraderOffer(userId, oid, String(offer.card_id || oid))
                                  .then(async () => {
                                    setWallet(await duelMonstersClient.getWallet(userId));
                                    showToast(`Carta adquirida: ${cname}`);
                                  })
                                  .catch((err) => showToast(err, "warn"))
                              }
                            >
                              <IconGold size={16} />
                              <span>Intercambiar ({costGold} Oro)</span>
                            </button>
                          </div>
                        );
                      })
                    )}
                  </div>
                )}

                {shopTab === "catalog" && (
                  <div className="dm-cards-grid">
                    {[...storeCatalogList, ...gemPackagesList].length === 0 ? (
                      <div className="dm-item-card">
                        No hay paquetes adicionales disponibles en este momento.
                      </div>
                    ) : (
                      [...storeCatalogList, ...gemPackagesList].map((item, idx) => {
                        const sku = String(item.sku || item.id || item.package_id || `item_${idx}`);
                        return (
                          <div key={sku} className="dm-item-card">
                            <div className="dm-item-top">
                              <strong>{String(item.name || item.title || sku)}</strong>
                              <span className="dm-tag">{String(item.price || item.cost_gems || "DM")}</span>
                            </div>
                            <button
                              type="button"
                              className="dm-btn-frosted"
                              onClick={() =>
                                void duelMonstersClient
                                  .purchaseStoreItem(userId, sku)
                                  .then(() => showToast(`Compra solicitada: ${sku}`))
                                  .catch((err) => showToast(err, "warn"))
                              }
                            >
                              Comprar / Canjear
                            </button>
                          </div>
                        );
                      })
                    )}
                  </div>
                )}

                {shopTab === "ledger" && (
                  <div className="dm-chapters-list">
                    <div className="dm-item-card">
                      <strong>Cosméticos Obtenidos ({cosmeticsList.length})</strong>
                      <div className="dm-item-sub">
                        {cosmeticsList.length === 0
                          ? "Aún no tienes cosméticos equipados."
                          : cosmeticsList.map((c) => String(c.name || c.id)).join(", ")}
                      </div>
                    </div>
                    <div className="dm-item-card">
                      <strong>Historial Económico / Ledger ({ledgerList.length})</strong>
                      <div className="dm-item-sub">
                        {ledgerList.length === 0
                          ? "No hay movimientos recientes en el libro mayor."
                          : ledgerList
                              .slice(0, 8)
                              .map((e, i) => `${i + 1}. ${String(e.type || e.reason || "mov")} (${String(e.amount ?? 0)})`)
                              .join(" · ")}
                      </div>
                    </div>
                  </div>
                )}
              </>
            )}

            {/* VENTANA F: MAZOS, COLECCIÓN & DECK LAB */}
            {activeWindow === "decks" && (
              <>
                <div className="dm-win-header">
                  <div>
                    <span className="dm-win-kicker">ARSENAL & EXPLORADOR · DUEL MONSTERS</span>
                    <h2>Mazos, Colección & Buscador General de Cartas/Expansiones</h2>
                  </div>
                  <div className="dm-win-tabs">
                    <button
                      type="button"
                      className="dm-btn-frosted dm-btn-with-icon"
                      onClick={() => void handleSyncCatalog()}
                    >
                      <IconSync size={16} />
                      <span>Sincronizar Catálogo</span>
                    </button>
                    <button type="button" className="dm-win-close" onClick={() => setActiveWindow("none")}>
                      ✕
                    </button>
                  </div>
                </div>

                <form className="dm-search-bar-wrap" onSubmit={(e) => void handleGlobalSearch(e)}>
                  <IconSearch size={20} />
                  <input
                    className="dm-search-input"
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    placeholder="Buscar por nombre de carta, arquetipo o expansión de Duel Monsters..."
                  />
                  <div className="dm-scope-pills">
                    {(
                      [
                        ["all", "Todo"],
                        ["cards", "Cartas"],
                        ["expansions", "Expansiones"],
                      ] as const
                    ).map(([sc, lbl]) => (
                      <button
                        key={sc}
                        type="button"
                        className={searchScope === sc ? "dm-btn-gold" : "dm-btn-frosted"}
                        onClick={() => setSearchScope(sc)}
                      >
                        {lbl}
                      </button>
                    ))}
                  </div>
                  <button type="submit" className="dm-btn-gold" disabled={searchBusy}>
                    {searchBusy ? "..." : "Buscar API"}
                  </button>
                </form>

                {searchResults.length > 0 && (
                  <>
                    <h3 className="dm-subhead">Resultados del Buscador General ({searchResults.length})</h3>
                    <div className="dm-cards-grid">
                      {searchResults.slice(0, 12).map((res, idx) => {
                        const cid = String(res.card_id || res.id || `card_${idx}`);
                        const cname = String(res.name || res.title || cid);
                        return (
                          <div key={cid} className="dm-item-card is-selected">
                            <div className="dm-item-top">
                              <strong>{cname}</strong>
                              <span className="dm-tag">{String(res.type || res.card_type || res.rarity || "Carta")}</span>
                            </div>
                            {Boolean(res.expansion) && (
                              <div className="dm-item-meta">Expansión: {String(res.expansion)}</div>
                            )}
                            <button
                              type="button"
                              className="dm-btn-frosted"
                              onClick={() =>
                                void duelMonstersClient
                                  .setFavoriteCard(userId, cid, cname)
                                  .then(() => showToast(`${cname} fijada como tu Carta Insignia.`))
                                  .catch((err) => showToast(err, "warn"))
                              }
                            >
                              ★ Fijar como Carta Insignia
                            </button>
                          </div>
                        );
                      })}
                    </div>
                  </>
                )}

                <h3 className="dm-subhead">Mazos Registrados & Laboratorio de Consistencia</h3>
                <div className="dm-cards-grid">
                  {(decksList.length > 0
                    ? decksList
                    : [{ deck_id: "starter_dm", name: "Mazo Inicial Academia Nexus", cards_count: 20 }]
                  ).map((d, idx) => {
                    const count = Number(
                      d.cards_count ?? (Array.isArray(d.cards) ? d.cards.length : 20)
                    );
                    const pct = Math.min(100, Math.round((count / 20) * 100));
                    const sampleCards = Array.isArray(d.cards)
                      ? d.cards.map((c) => String(c))
                      : Array.from({ length: 20 }, (_, i) => `Carta Academia #${i + 1}`);

                    return (
                      <div key={idx} className="dm-item-card is-selected">
                        <div className="dm-item-top">
                          <strong>{String(d.name || d.deck_name || `Mazo #${idx + 1}`)}</strong>
                          <span className="dm-tag">{count} / 20 cartas</span>
                        </div>
                        <div className="dm-rainbow-track">
                          <div className="dm-rainbow-fill" style={{ width: `${pct}%` }} />
                        </div>
                        <div className="dm-booster-subactions">
                          <button
                            type="button"
                            className="dm-btn-gold"
                            onClick={() =>
                              void duelMonstersClient
                                .drawGoldfishHand(userId, sampleCards)
                                .then((res) => {
                                  const obj = (res && typeof res === "object" ? res : {}) as Record<string, unknown>;
                                  const hand = Array.isArray(obj.opening_hand)
                                    ? obj.opening_hand.map(String)
                                    : Array.isArray(obj.hand)
                                      ? obj.hand.map(String)
                                      : sampleCards.slice(0, 4);
                                  setGoldfishHand(hand);
                                })
                                .catch(() => setGoldfishHand(sampleCards.slice(0, 4)))
                            }
                          >
                            Probar Mano (4)
                          </button>
                          <button
                            type="button"
                            className="dm-btn-frosted"
                            onClick={() =>
                              void duelMonstersClient
                                .analyzeDeck(userId, sampleCards)
                                .then((res) => setDeckAnalysisResult(JSON.stringify(res, null, 2)))
                                .catch((err) => showToast(err, "warn"))
                            }
                          >
                            Analizar Consistencia
                          </button>
                        </div>
                      </div>
                    );
                  })}
                </div>

                {deckAnalysisResult && (
                  <pre className="dm-ai-output" style={{ marginTop: 12 }}>
                    {deckAnalysisResult}
                  </pre>
                )}

                {goldfishHand.length > 0 && (
                  <div className="dm-pulls-showcase">
                    <strong>Mano Inicial Simulada (`/deck-lab/goldfish`):</strong>
                    <div className="dm-pulls-strip">
                      {goldfishHand.map((c, i) => (
                        <div key={i} className="dm-pulled-card-chip">
                          <strong>{c}</strong>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                <h3 className="dm-subhead">
                  Colección Sincronizada ({cardsList.length} cartas registradas)
                </h3>
                <div className="dm-cards-grid">
                  {cardsList.slice(0, 12).map((c, idx) => (
                    <div key={idx} className="dm-item-card">
                      <div className="dm-item-top">
                        <strong>{String(c.name || c.card_name || c.card_id || `Carta #${idx + 1}`)}</strong>
                        <span className="dm-tag">x{String(c.quantity ?? c.copies ?? 1)}</span>
                      </div>
                    </div>
                  ))}
                </div>
              </>
            )}
          </section>
        </div>
      )}
    </div>
  );
}