// free signals: https://194-242-56-10.sslip.io/m/gh
﻿export type TcgId = "duel_monsters" | "magic" | "pokemon";

export interface TcgTheme {
id: TcgId;
label: string;
accent: string;
glow: string;
tomesLabel: string;
zonesSummary: string;
}

export const TCG_THEMES: Record<TcgId, TcgTheme> = {
duel_monsters: {
id: "duel_monsters",
label: "Duel Monsters",
accent: "#eab308",
glow: "rgba(234, 179, 8, 0.28)",
tomesLabel: "Codices del Milenio",
zonesSummary: "Monstruos · Magicas/Trampas · Cadena · LP",
},
magic: {
id: "magic",
label: "Magic: The Nexus",
accent: "#a855f7",
glow: "rgba(168, 85, 247, 0.28)",
tomesLabel: "Grimorios Planares",
zonesSummary: "Tierras · Pila · Criaturas/Conjuros · Vida",
},
pokemon: {
id: "pokemon",
label: "Pokemon Arena",
accent: "#22d3ee",
glow: "rgba(34, 211, 238, 0.28)",
tomesLabel: "Manuales de Liga",
zonesSummary: "Activo · Banca · Energias · Premios",
},
};
