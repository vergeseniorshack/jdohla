import { Application, Container, Graphics, Text } from "pixi.js";
import type { TcgId } from "../theme/tcgThemes";

export interface BoardController {
  setChainPulse: (active: boolean, chainCount: number) => void;
  triggerActionFlash: (zoneLabel: string) => void;
  destroy: () => void;
}

export async function mountBoardCanvas(
  container: HTMLElement,
  tcgId: TcgId,
  accentHex: number
): Promise<BoardController> {
  const app = new Application();
  const width = Math.max(520, container.clientWidth || 960);
  const height = 310;

  await app.init({
    width,
    height,
    backgroundColor: 0x070d19,
    antialias: true,
  });

  container.innerHTML = "";
  container.appendChild(app.canvas);

  const root = new Container();
  app.stage.addChild(root);

  const outer = new Graphics();
  outer.roundRect(10, 10, width - 20, height - 20, 16);
  outer.stroke({ width: 2, color: accentHex, alpha: 0.85 });
  root.addChild(outer);

  const rows =
    tcgId === "duel_monsters"
      ? [
          ["M. Rival 1", "M. Rival 2", "M. Rival 3", "Campo", "Deck Rival"],
          ["S/T Rival 1", "S/T Rival 2", "S/T Rival 3", "Cementerio", "Extra"],
          ["M. Jugador 1", "M. Jugador 2", "M. Jugador 3", "S/T Jugador", "Deck / GY"],
        ]
      : tcgId === "magic"
      ? [
          ["Criaturas Rival", "Planeswalker", "Exilio", "Pila", "Biblioteca"],
          ["Tierras Rival", "Artefactos", "Cementerio", "Maná", "Reserva"],
          ["Criaturas", "Conjuros", "Tierras", "Maná", "Cementerio"],
        ]
      : [
          ["Banca Rival 1", "Activo Rival", "Banca Rival 2", "Premios Rival", "Mazo"],
          ["Estadio", "Área de Relevo", "Energía", "Descarte", "Contador"],
          ["Banca 1", "Activo", "Banca 2", "Energías", "Premios"],
        ];

  const cols = 5;
  const padX = 24;
  const gap = 10;
  const cellW = (width - padX * 2 - gap * (cols - 1)) / cols;
  const cellH = 74;

  rows.forEach((row, rIdx) => {
    row.forEach((label, cIdx) => {
      const x = padX + cIdx * (cellW + gap);
      const y = 26 + rIdx * (cellH + 12);
      const slot = new Graphics();
      slot.roundRect(x, y, cellW, cellH, 10);
      slot.fill({ color: 0x0f172a, alpha: 0.92 });
      slot.stroke({ width: 1.5, color: accentHex, alpha: rIdx === 1 ? 0.55 : 0.9 });
      root.addChild(slot);

      const txt = new Text({
        text: label,
        style: { fill: 0xe2e8f0, fontSize: 12, fontWeight: "600" },
      });
      txt.x = x + 10;
      txt.y = y + 10;
      root.addChild(txt);
    });
  });

  const chainBadge = new Graphics();
  chainBadge.roundRect(width - 180, height - 46, 156, 28, 999);
  chainBadge.fill({ color: accentHex, alpha: 0.18 });
  chainBadge.stroke({ width: 1.5, color: accentHex });
  root.addChild(chainBadge);

  const chainText = new Text({
    text: "CADENA: x0 · LISTA",
    style: { fill: 0xf8fafc, fontSize: 11, fontWeight: "700" },
  });
  chainText.x = width - 166;
  chainText.y = height - 39;
  root.addChild(chainText);

  const flash = new Graphics();
  root.addChild(flash);

  let pulseActive = false;
  let phase = 0;

  app.ticker.add((ticker) => {
    phase += ticker.deltaTime * 0.08;
    const alpha = pulseActive ? 0.35 + Math.sin(phase) * 0.35 : 0.12;
    chainBadge.alpha = 0.65 + alpha * 0.35;
  });

  return {
    setChainPulse(active, chainCount) {
      pulseActive = active;
      chainText.text = active
        ? `CADENA: x${chainCount} · RESPONDER`
        : `CADENA: x${chainCount} · LISTA`;
    },
    triggerActionFlash(zoneLabel) {
      flash.clear();
      flash.roundRect(14, 14, width - 28, height - 28, 14);
      flash.stroke({ width: 4, color: accentHex, alpha: 0.9 });
      chainText.text = `EVENTO: ${zoneLabel.toUpperCase()}`;
      setTimeout(() => flash.clear(), 420);
    },
    destroy() {
      app.destroy(true, { children: true });
    },
  };
}