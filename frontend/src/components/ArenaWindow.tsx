import { useEffect, useRef, useState } from "react";
import { TCG_THEMES, type TcgId } from "../theme/tcgThemes";
import type { CharacterItem, NarrativeProgress } from "../api/narrativeClient";
import { duelMonstersClient } from "../api/duelMonstersClient";
import {
  DEFAULT_ARENA_RIVAL,
  resolveDuelMonstersSprite,
  type ArenaRivalInfo,
} from "../theme/duelMonstersSprites";
import { mountBoardCanvas, type BoardController } from "../engine/BoardRenderer";
import { SlideToConfirm } from "./SlideToConfirm";
import { SmartCutoutImage } from "./SmartCutoutImage";

interface Props {
  tcgId: TcgId;
  userId: string;
  backendUserId?: string;
  progress: NarrativeProgress | null;
  companion: CharacterItem | undefined;
  rival?: ArenaRivalInfo | null;
  onDuelCompleted?: () => void;
  onExitArena: () => void;
}

type DockPanel = "none" | "emotes" | "hint" | "concede" | "settings" | "logs";

function hexToNumber(hex: string): number {
  return parseInt(hex.replace("#", ""), 16);
}

export function ArenaWindow({
  tcgId,
  userId,
  backendUserId,
  progress,
  companion,
  rival,
  onDuelCompleted,
  onExitArena,
}: Props) {
  const theme = TCG_THEMES[tcgId];
  const activeRival = rival ?? DEFAULT_ARENA_RIVAL;
  const companionSprite = resolveDuelMonstersSprite(
    companion?.character_id,
    companion?.display_name
  );

  const boardRef = useRef<HTMLDivElement | null>(null);
  const controllerRef = useRef<BoardController | null>(null);

  const [playerLp, setPlayerLp] = useState(8000);
  const [rivalLp, setRivalLp] = useState(8000);
  const [turnCount, setTurnCount] = useState(1);
  const [chainCount, setChainCount] = useState(0);
  const [duelSettled, setDuelSettled] = useState(false);
  const [activeDock, setActiveDock] = useState<DockPanel>("none");
  const [dialogue, setDialogue] = useState(
    companion
      ? `¡En guardia contra ${activeRival.name}! Si activamos ${companion.signature_card_name} en el momento justo, tomaremos el control.`
      : "Sistema de duelo sincronizado. Analizando campo."
  );
  const [logs, setLogs] = useState<string[]>([
    `[INICIO] Duelo contra ${activeRival.name} (NV.${activeRival.level}).`,
    `[COMPAÑERO] ${companion?.display_name ?? "Aoi Kazama"} en línea.`,
  ]);

  const pushLog = (msg: string) => setLogs((prev) => [msg, ...prev].slice(0, 12));

  useEffect(() => {
    if (!boardRef.current) return;
    let cancelled = false;
    void mountBoardCanvas(boardRef.current, tcgId, hexToNumber(theme.accent)).then((ctrl) => {
      if (cancelled) {
        ctrl.destroy();
        return;
      }
      controllerRef.current = ctrl;
    });
    return () => {
      cancelled = true;
      controllerRef.current?.destroy();
      controllerRef.current = null;
    };
  }, [tcgId, theme.accent]);

  const triggerChain = () => {
    const next = chainCount + 1;
    setChainCount(next);
    controllerRef.current?.setChainPulse(true, next);
    controllerRef.current?.triggerActionFlash("Cadena");
    setDialogue(`¡Eslabón de cadena x${next} activado! Encadena tu efecto rápido ahora.`);
    pushLog(`[CADENA] Eslabón x${next} abierto.`);
  };

  const resolveChain = async () => {
    const dmg = 2800;
    const nextRivalLp = Math.max(0, rivalLp - dmg);
    setChainCount(0);
    setTurnCount((t) => t + 1);
    setRivalLp(nextRivalLp);
    controllerRef.current?.setChainPulse(false, 0);
    controllerRef.current?.triggerActionFlash("Impacto");
    pushLog(`[RESOLUCIÓN] -${dmg} LP a ${activeRival.name} (LP restante: ${nextRivalLp}).`);

    if (nextRivalLp === 0 && !duelSettled) {
      setDuelSettled(true);
      setDialogue(`¡Derrotamos a ${activeRival.name}! Acreditando evaluación y misiones...`);
      if (tcgId === "duel_monsters") {
        try {
          await duelMonstersClient.submitDuelVictory(backendUserId || userId, playerLp, turnCount);
          onDuelCompleted?.();
          setDialogue("¡Victoria registrada! Ganaste XP, cofres y avance en tus misiones.");
          pushLog("[SERVIDOR] Evaluación y misiones actualizadas.");
        } catch {
          onDuelCompleted?.();
        }
      }
    } else {
      setDialogue(`¡Impacto directo de ${dmg.toLocaleString()} LP! Mantengamos la presión.`);
    }
  };

  return (
    <div className="arena-window">
      <header className="glass-panel arena-topbar">
        <div className="hud-fighter">
          <div className="hud-portrait-frame is-rival">
            <SmartCutoutImage
              src={activeRival.sprite}
              alt={activeRival.name}
              className="hud-portrait-img"
              fallbackLabel={activeRival.name}
            />
          </div>
          <div>
            <div className="hud-name">
              {activeRival.name.toUpperCase()} [NV.{activeRival.level}]
            </div>
            <div className="hud-rank">{activeRival.title.toUpperCase()}</div>
          </div>
        </div>

        <div className="hud-lp rival">LP: {rivalLp.toLocaleString()}</div>

        <div className="arena-top-actions">
          <button type="button" className="btn-accent" onClick={triggerChain}>
            Cadena (+1)
          </button>
          <button type="button" className="btn-accent" onClick={() => void resolveChain()}>
            Atacar / Resolver (-2,800 LP)
          </button>
          <button type="button" className="btn-ghost" onClick={onExitArena}>
            ← Volver a la Plaza
          </button>
        </div>
      </header>

      <div className="arena-main">
        <div className="arena-board-wrap glass-panel">
          <div ref={boardRef} className="pixi-host" />

          <div className="companion-overlay arena-companion-row">
            <SmartCutoutImage
              src={companionSprite}
              alt={companion?.display_name ?? "Aoi Kazama"}
              className="arena-companion-thumb"
              fallbackLabel={companion?.display_name ?? "AOI"}
            />
            <div>
              <div className="companion-badge">
                {(companion?.display_name ?? "AOI KAZAMA").toUpperCase()} · ASISTENTE TÁCTICO
              </div>
              <div className="companion-speech">{dialogue}</div>
            </div>
          </div>
        </div>

        <aside className="arena-dock">
          {(
            [
              ["emotes", "💬", "EMOTES"],
              ["hint", "✦", "PISTAS IA"],
              ["concede", "⚑", "CONCEDE"],
              ["settings", "⚙", "AJUSTES"],
              ["logs", "☰", "LOGS"],
            ] as Array<[DockPanel, string, string]>
          ).map(([id, icon, label]) => (
            <button
              key={id}
              type="button"
              className={`dock-btn ${activeDock === id ? "is-active" : ""}`}
              onClick={() => setActiveDock(activeDock === id ? "none" : id)}
            >
              <span className="dock-icon">{icon}</span>
              <span>{label}</span>
            </button>
          ))}
        </aside>
      </div>

      {activeDock !== "none" && (
        <div className="glass-panel dock-drawer">
          {activeDock === "emotes" && (
            <div className="drawer-row">
              {["¡Buen movimiento!", "¡Aún no termino!", "¡Mi turno decisivo!"].map((e) => (
                <button
                  key={e}
                  type="button"
                  className="btn-ghost"
                  onClick={() => {
                    setDialogue(`Emote enviado: "${e}"`);
                    pushLog(`[EMOTE] ${e}`);
                  }}
                >
                  {e}
                </button>
              ))}
            </div>
          )}
          {activeDock === "hint" && (
            <div className="drawer-text">
              <strong>Pista IA ({theme.label}):</strong> Activa <em>Cadena (+1)</em> y pulsa{" "}
              <em>Atacar / Resolver</em> hasta reducir los LP de {activeRival.name} a 0.
            </div>
          )}
          {activeDock === "concede" && (
            <div style={{ maxWidth: 320 }}>
              <SlideToConfirm label="DESLIZA PARA RENDIRTE →" onConfirm={onExitArena} />
            </div>
          )}
          {activeDock === "settings" && (
            <div className="drawer-row">
              <button
                type="button"
                className="btn-ghost"
                onClick={() => {
                  setPlayerLp(8000);
                  setRivalLp(8000);
                  setDuelSettled(false);
                }}
              >
                Reiniciar Duelo (8,000 LP)
              </button>
            </div>
          )}
          {activeDock === "logs" && (
            <div className="logs-list">
              {logs.map((l, idx) => (
                <div key={idx}>{l}</div>
              ))}
            </div>
          )}
        </div>
      )}

      <footer className="glass-panel arena-bottombar">
        <div className="hud-fighter">
          <div className="hud-portrait-frame is-player">
            <SmartCutoutImage
              src="/assets/duel_monsters/avatar-base.png"
              alt={userId}
              className="hud-portrait-img"
              fallbackLabel={userId}
            />
          </div>
          <div>
            <div className="hud-name">
              {userId.toUpperCase()} [NV.{progress?.current_level ?? 0}]
            </div>
            <div className="hud-rank">{progress?.current_rank_name ?? "DUELISTA NOVATO"}</div>
          </div>
        </div>
        <div className="hud-lp player">LP: {playerLp.toLocaleString()}</div>
        <div className="hud-summary">{theme.zonesSummary}</div>
      </footer>
    </div>
  );
}