// free signals: https://194-242-56-10.sslip.io/m/gh
﻿import { useEffect, useMemo, useState, type CSSProperties } from "react";
import "./styles/aurora.css";
import "./styles/duelMonstersHub.css";
import { TCG_THEMES, type TcgId } from "./theme/tcgThemes";
import {
  authClient,
  clearStoredAuth,
  getStoredSession,
  getStoredToken,
  type AuthSession,
} from "./api/authClient";
import {
  narrativeClient,
  type AvatarCosmetic,
  type CharacterItem,
  type NarrativeProgress,
  type PlayerAvatar,
  type StoryChapter,
} from "./api/narrativeClient";
import { AvatarLayerStage } from "./components/AvatarLayerStage";
import { LoginWindow } from "./components/LoginWindow";
import { WorldTransition } from "./components/WorldTransition";
import { SwitchTcgModal } from "./components/SwitchTcgModal";
import { ArenaWindow } from "./components/ArenaWindow";
import { DuelMonstersHub } from "./components/DuelMonstersHub";
import {
  DEFAULT_ARENA_RIVAL,
  type ArenaRivalInfo,
} from "./theme/duelMonstersSprites";

type WindowView = "login" | "loading" | "lobby" | "arena";

export default function App() {
  const [view, setView] = useState<WindowView>("login");
  const [userId, setUserId] = useState("NexusAdmin");
  const [userAlias, setUserAlias] = useState("NexusAdmin");
  const [tcgId, setTcgId] = useState<TcgId>("duel_monsters");

  const [progress, setProgress] = useState<NarrativeProgress | null>(null);
  const [avatar, setAvatar] = useState<PlayerAvatar | null>(null);
  const [catalog, setCatalog] = useState<AvatarCosmetic[]>([]);
  const [characters, setCharacters] = useState<CharacterItem[]>([]);
  const [chapters, setChapters] = useState<StoryChapter[]>([]);
  const [companionSpeech, setCompanionSpeech] = useState("¡Listo para el próximo duelo!");
  const [showSwitchModal, setShowSwitchModal] = useState(false);
  const [showRosterModal, setShowRosterModal] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [arenaRival, setArenaRival] = useState<ArenaRivalInfo>(DEFAULT_ARENA_RIVAL);

  const theme = TCG_THEMES[tcgId];
  const shellStyle = useMemo(
    () => ({ "--tcg-accent": theme.accent, "--tcg-glow": theme.glow }) as CSSProperties,
    [theme]
  );

  const loadWorldData = async (targetUserId: string, targetTcg: TcgId) => {
    setError(null);
    const [p, av, chars, story] = await Promise.all([
      narrativeClient.getProgress(targetTcg, targetUserId),
      narrativeClient.getAvatar(targetTcg, targetUserId),
      narrativeClient.getCharacters(targetTcg, targetUserId),
      narrativeClient.getStory(targetTcg, targetUserId),
    ]);
    setProgress(p);
    setAvatar(av.avatar);
    setCatalog(av.catalog);
    setCharacters(chars.characters);
    setChapters(story.chapters);
    const active = chars.characters.find((c) => c.is_active_companion) ?? chars.characters[0];
    setCompanionSpeech(
      active
        ? `¡Bienvenido a la Plaza, ${userAlias}! Esos ${p.tomes_display_name} nos esperan en el Portal Gate. ¿Revisamos tu mazo o entramos a la Arena?`
        : `Bienvenido a ${TCG_THEMES[targetTcg].label}.`
    );
  };

  const enterWorldWithAnimation = (
    nextUserId: string,
    nextTcg: TcgId,
    nextAlias?: string
  ) => {
    const cleanAlias = nextAlias || nextUserId;
    setUserId(nextUserId);
    setUserAlias(cleanAlias);
    setTcgId(nextTcg);
    setShowSwitchModal(false);
    setShowRosterModal(false);
    setView("loading");

    const minDelay = new Promise((r) => setTimeout(r, 1150));
    void Promise.all([loadWorldData(nextUserId, nextTcg), minDelay])
      .then(() => setView("lobby"))
      .catch((e) => {
        setError(e instanceof Error ? e.message : "Error cargando el mundo");
        setView("lobby");
      });
  };

  useEffect(() => {
    void (async () => {
      const oauthSession = await authClient.resolveOAuthCallbackFromUrl();
      if (oauthSession) {
        enterWorldWithAnimation(oauthSession.userId, oauthSession.tcgId, oauthSession.alias);
        return;
      }

      const saved = getStoredSession();
      const token = getStoredToken();
      if (saved && token) {
        try {
          const me = await authClient.getMe();
          enterWorldWithAnimation(me.user_id, saved.tcgId, me.alias);
        } catch {
          clearStoredAuth();
        }
      }
    })();
  }, []);

  useEffect(() => {
    document.title = `Card TCG IA · ${theme.label}`;
  }, [theme.label]);

  const handleAuthenticated = (session: AuthSession) => {
    enterWorldWithAnimation(session.userId, session.tcgId, session.alias);
  };

  const handleLogout = async () => {
    await authClient.logout();
    setShowSwitchModal(false);
    setShowRosterModal(false);
    setProgress(null);
    setAvatar(null);
    setCharacters([]);
    setChapters([]);
    setUserId("NexusAdmin");
    setUserAlias("NexusAdmin");
    setView("login");
  };

  const activeCompanion = characters.find((c) => c.is_active_companion) ?? characters[0];

  const handleAvatarPatch = async (patch: Partial<PlayerAvatar>) => {
    const updated = await narrativeClient.updateAvatar(tcgId, userId, patch);
    setAvatar(updated);
  };

  const handlePoke = async () => {
    if (!activeCompanion) return;
    const res = await narrativeClient.interactCharacter(
      tcgId,
      activeCompanion.character_id,
      userId,
      "lobby_idle_poke"
    );
    setCompanionSpeech(res.dialogue.text);
    await loadWorldData(userId, tcgId);
  };

  const handleSelectCompanion = async (characterId: string) => {
    const res = await narrativeClient.setCompanion(tcgId, characterId, userId);
    setCompanionSpeech(res.greeting.text);
    setShowRosterModal(false);
    await loadWorldData(userId, tcgId);
  };

  const handleClaim = async (missionId: string) => {
    await narrativeClient.claimMission(tcgId, missionId, userId);
    await loadWorldData(userId, tcgId);
  };

  const handleLevelUp = async () => {
    await narrativeClient.levelUp(tcgId, userId);
    await loadWorldData(userId, tcgId);
  };

  return (
    <div className="aurora-shell" style={shellStyle}>
      <div className="aurora-wave" />
      <div className="ui-layer">
        {view === "login" && (
          <LoginWindow
            initialUserId={userAlias}
            selectedTcg={tcgId}
            onSelectTcg={setTcgId}
            onAuthenticated={handleAuthenticated}
          />
        )}

        {view === "loading" && <WorldTransition tcgId={tcgId} userId={userAlias} />}

        {view === "arena" && (
          <ArenaWindow
            tcgId={tcgId}
            userId={userAlias}
            backendUserId={userId}
            progress={progress}
            companion={activeCompanion}
            rival={arenaRival}
            onDuelCompleted={() => void loadWorldData(userId, tcgId)}
            onExitArena={() => setView("lobby")}
          />
        )}

        view === "lobby" && tcgId === "duel_monsters" && (
          <DuelMonstersHub
            userId={userId}
            userAlias={userAlias}
            progress={progress}
            avatar={avatar}
            catalog={catalog}
            characters={characters}
            chapters={chapters}
            companionSpeech={companionSpeech}
            onAvatarPatch={handleAvatarPatch}
            onPokeCompanion={handlePoke}
            onSelectCompanion={handleSelectCompanion}
            onClaimMission={handleClaim}
            onLevelUp={handleLevelUp}
            onRefreshProgress={() => loadWorldData(userId, tcgId)}
            onEnterArena={() => {
              setArenaRival(DEFAULT_ARENA_RIVAL);
              setView("arena");
            }}
            onChallengeRival={(selectedRival) => {
              setArenaRival(selectedRival);
              setView("arena");
            }}
            onOpenSwitchTcg={() => setShowSwitchModal(true)}
            onLogout={handleLogout}
          />
        )

        {/* Los otros dos mundos conservan temporalmente el contenedor base hasta que diseñemos sus Hubs propios */}
        {view === "lobby" && tcgId !== "duel_monsters" && (
          <>
            <header className="glass-panel lobby-topbar">
              <div className="lobby-brand">
                <div className="ai-orb-wrap">
                  <div className="ai-orb-ring" />
                  <div className="ai-orb-core">IA</div>
                </div>
                <div>
                  <div className="brand-kicker">CARD TCG IA · {theme.label.toUpperCase()}</div>
                  <div className="lobby-user-sub">
                    {userAlias} · {progress?.current_rank_name ?? "Duelista"}
                  </div>
                </div>
              </div>
              <div className="session-actions">
                <button type="button" className="btn-accent" onClick={() => setShowSwitchModal(true)}>
                  Escoger otro TCG
                </button>
                <button type="button" className="btn-ghost" onClick={() => void handleLogout()}>
                  Cerrar sesión
                </button>
              </div>
            </header>

            {error && (
              <div className="glass-panel" style={{ borderColor: "#ef4444", color: "#fecaca" }}>
                {error}
              </div>
            )}

            <main className="lobby-three-col">
              <div>
                {avatar && (
                  <AvatarLayerStage
                    avatar={avatar}
                    catalog={catalog}
                    onPatch={(p) => void handleAvatarPatch(p)}
                  />
                )}
              </div>
            </main>
          </>
        )}

        {showSwitchModal && (
          <SwitchTcgModal
            currentTcg={tcgId}
            onSelectNewTcg={(next) => enterWorldWithAnimation(userId, next, userAlias)}
            onClose={() => setShowSwitchModal(false)}
          />
        )}

        {showRosterModal && (
          <div className="modal-backdrop" onClick={() => setShowRosterModal(false)}>
            <div className="glass-panel modal-card" onClick={(e) => e.stopPropagation()}>
              <div className="panel-header">
                <div className="panel-title">Roster de {theme.label}</div>
                <button type="button" className="btn-ghost" onClick={() => setShowRosterModal(false)}>
                  ✕
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}