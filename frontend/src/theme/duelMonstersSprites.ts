// 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
export type AoiReactionPose = "idle" | "tactical" | "duel";

export interface ArenaRivalInfo {
  id: string;
  name: string;
  title: string;
  level: number;
  sprite: string;
}

export const ACADEMY_ROSTER_SPRITES: string[] = [
  "/assets/duel_monsters/aoi-kazama.png",
  "/assets/duel_monsters/renji-kuroda.png",
  "/assets/duel_monsters/valeria-vance.png",
  "/assets/duel_monsters/malik-vane.png",
  "/assets/duel_monsters/maestro-ryuji.png",
  "/assets/duel_monsters/soberano-astral-kaizen.png",
];

export const GATE_BOSS_SPRITES: string[] = [
  "/assets/duel_monsters/yami-yugi.png",
  "/assets/duel_monsters/seto-kaiba.png",
  "/assets/duel_monsters/joey-wheeler.png",
  "/assets/duel_monsters/mai-valentine.png",
];

export const DEFAULT_ARENA_RIVAL: ArenaRivalInfo = {
  id: "soberano_astral_kaizen",
  name: "Soberano Astral Kaizen",
  title: "Monarca Invicto de la Torre",
  level: 30,
  sprite: "/assets/duel_monsters/soberano-astral-kaizen.png",
};

function normalizeText(value: string): string {
  return value
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .trim();
}

export function isAoiCharacter(idOrKey?: string | null, displayName?: string | null): boolean {
  const combined = normalizeText(`${idOrKey ?? ""} ${displayName ?? ""}`);
  if (!combined) return true;
  return combined.includes("aoi") || combined.includes("kazama");
}

export function resolveAoiReactionSprite(pose: AoiReactionPose): string {
  if (pose === "tactical") return "/assets/duel_monsters/aoi-tactical.png";
  if (pose === "duel") return "/assets/duel_monsters/aoi-duel.png";
  return "/assets/duel_monsters/aoi-kazama.png";
}

export function resolveDuelMonstersSprite(
  idOrKey?: string | null,
  displayName?: string | null,
  rosterIndex?: number,
  group: "academy" | "gate" = "academy"
): string {
  const combined = normalizeText(`${idOrKey ?? ""} ${displayName ?? ""}`);

  if (combined.includes("aoi") || combined.includes("kazama")) {
    return "/assets/duel_monsters/aoi-kazama.png";
  }
  if (combined.includes("renji") || combined.includes("kuroda")) {
    return "/assets/duel_monsters/renji-kuroda.png";
  }
  if (combined.includes("valeria") || combined.includes("vance")) {
    return "/assets/duel_monsters/valeria-vance.png";
  }
  if (combined.includes("malik") || combined.includes("vane")) {
    return "/assets/duel_monsters/malik-vane.png";
  }
  if (combined.includes("ryuji") || combined.includes("maestro")) {
    return "/assets/duel_monsters/maestro-ryuji.png";
  }
  if (combined.includes("kaizen") || combined.includes("astral") || combined.includes("soberano")) {
    return "/assets/duel_monsters/soberano-astral-kaizen.png";
  }
  if (combined.includes("yugi")) {
    return "/assets/duel_monsters/yami-yugi.png";
  }
  if (combined.includes("kaiba")) {
    return "/assets/duel_monsters/seto-kaiba.png";
  }
  if (combined.includes("joey") || combined.includes("wheeler")) {
    return "/assets/duel_monsters/joey-wheeler.png";
  }
  if (combined.includes("mai") || combined.includes("valentine")) {
    return "/assets/duel_monsters/mai-valentine.png";
  }
  if (combined.includes("avatar") || combined.includes("hero")) {
    return "/assets/duel_monsters/avatar-base.png";
  }

  if (typeof rosterIndex === "number" && rosterIndex >= 0) {
    const pool = group === "gate" ? GATE_BOSS_SPRITES : ACADEMY_ROSTER_SPRITES;
    return pool[rosterIndex % pool.length];
  }

  return "/assets/duel_monsters/aoi-kazama.png";
}

export type AoiMoodKey =
  | "Analista Táctica"
  | "Entusiasmada"
  | "Sincronizada"
  | "Modo Duelo"
  | "arena"
  | "console";

export function resolveAoiMoodSprite(mood: AoiMoodKey): string {
  if (mood === "Modo Duelo" || mood === "arena") {
    return "/assets/duel_monsters/aoi-duel.png";
  }
  if (mood === "Analista Táctica" || mood === "console") {
    return "/assets/duel_monsters/aoi-tactical.png";
  }
  return "/assets/duel_monsters/aoi-kazama.png";
}

