// free signals: https://194-242-56-10.sslip.io/m/gh
import type { TcgId } from "../theme/tcgThemes";
import { getStoredToken } from "./authClient";

const BASE_URL =
  (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/+$/, "") ||
  "http://localhost:8000";

export interface NarrativeProgress {
  user_id: string;
  tcg_id: TcgId;
  current_level: number;
  max_level: number;
  current_rank_name: string;
  next_rank_name: string | null;
  xp_in_current_level: number;
  xp_required_for_next_level: number;
  progress_percent: number;
  tomes_balance: number;
  tomes_display_name: string;
  tomes_required_for_next_level: number;
  pending_gate_missions: string[];
  status: string;
  active_companion_character_id: string | null;
}

export interface PlayerAvatar {
  user_id: string;
  tcg_id: TcgId;
  base_silhouette: string;
  expression: string;
  outfit_id: string;
  frame_id: string;
  companion_or_relic_id: string;
  title_badge_id: string;
  unlocked_cosmetics: string[];
}

export interface AvatarCosmetic {
  cosmetic_id: string;
  layer: "base_silhouette" | "expression" | "outfit_id" | "frame_id" | "companion_or_relic_id" | "title_badge_id";
  label: string;
  unlock_level: number;
}

export interface CharacterItem {
  character_id: string;
  display_name: string;
  title: string;
  narrative_role: string;
  unlock_level: number;
  unlocked: boolean;
  affinity_points: number;
  interactions_count: number;
  is_active_companion: boolean;
  signature_card_name: string;
}

export interface MissionItem {
  mission_id: string;
  title: string;
  description: string;
  required_level: number;
  is_gate_mission: boolean;
  xp_reward: number;
  tomes_reward: number;
  cosmetic_reward_id: string | null;
  unlocked: boolean;
  current_count: number;
  target_count: number;
  completed: boolean;
  claimed: boolean;
}

export interface StoryChapter {
  chapter_number: number;
  title: string;
  summary: string;
  min_level: number;
  unlocked: boolean;
  completed: boolean;
  missions: MissionItem[];
}

async function req<T>(path: string, userId: string, init?: RequestInit): Promise<T> {
  const token = getStoredToken();
  const res = await fetch(`${BASE_URL}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      "X-User-Id": userId,
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(init?.headers || {}),
    },
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`API ${res.status}: ${text}`);
  }
  return res.json() as Promise<T>;
}

export const narrativeClient = {
  getProgress: (tcgId: TcgId, userId: string) =>
    req<NarrativeProgress>(`/api/v1/narrative/${tcgId}/progress`, userId),
  getAvatar: (tcgId: TcgId, userId: string) =>
    req<{ avatar: PlayerAvatar; catalog: AvatarCosmetic[] }>(`/api/v1/narrative/${tcgId}/avatar`, userId),
  updateAvatar: (tcgId: TcgId, userId: string, patch: Partial<PlayerAvatar>) =>
    req<PlayerAvatar>(`/api/v1/narrative/${tcgId}/avatar`, userId, {
      method: "PATCH",
      body: JSON.stringify(patch),
    }),
  getCharacters: (tcgId: TcgId, userId: string) =>
    req<{ characters: CharacterItem[] }>(`/api/v1/narrative/${tcgId}/characters`, userId),
  setCompanion: (tcgId: TcgId, characterId: string, userId: string) =>
    req<{ active_companion_character_id: string; greeting: { text: string } }>(
      `/api/v1/narrative/${tcgId}/characters/${characterId}/companion`,
      userId,
      { method: "POST" }
    ),
  interactCharacter: (
    tcgId: TcgId,
    characterId: string,
    userId: string,
    triggerType = "lobby_idle_poke"
  ) =>
    req<{ affinity_points: number; dialogue: { text: string; emotion: string } }>(
      `/api/v1/narrative/${tcgId}/characters/${characterId}/interact`,
      userId,
      { method: "POST", body: JSON.stringify({ trigger_type: triggerType }) }
    ),
  getStory: (tcgId: TcgId, userId: string) =>
    req<{ chapters: StoryChapter[] }>(`/api/v1/narrative/${tcgId}/story`, userId),
  claimMission: (tcgId: TcgId, missionId: string, userId: string) =>
    req(`/api/v1/narrative/${tcgId}/missions/${missionId}/claim`, userId, { method: "POST" }),
  levelUp: (tcgId: TcgId, userId: string) =>
    req(`/api/v1/narrative/${tcgId}/level-up`, userId, { method: "POST" }),
};