// free signals: https://194-242-56-10.sslip.io/m/gh
import { TCG_THEMES, type TcgId } from "../theme/tcgThemes";

interface Props {
  tcgId: TcgId;
  userId: string;
}

export function WorldTransition({ tcgId, userId }: Props) {
  const theme = TCG_THEMES[tcgId];
  return (
    <div className="transition-screen">
      <div className="portal-ring" style={{ borderColor: theme.accent, boxShadow: `0 0 42px ${theme.glow}` }}>
        <div className="portal-inner" style={{ background: theme.glow, color: theme.accent }}>
          NEXUS
        </div>
      </div>
      <div className="transition-title" style={{ color: theme.accent }}>
        SINCRONIZANDO {theme.label.toUpperCase()}
      </div>
      <div className="transition-sub">
        Cargando perfil de <strong>{userId}</strong> · {theme.tomesLabel} · Personajes y Campaña...
      </div>
      <div className="transition-bar-track">
        <div className="transition-bar-fill" style={{ background: theme.accent }} />
      </div>
    </div>
  );
}