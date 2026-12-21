import { TCG_THEMES, type TcgId } from "../theme/tcgThemes";

interface Props {
  currentTcg: TcgId;
  onSelectNewTcg: (nextTcg: TcgId) => void;
  onClose: () => void;
}

export function SwitchTcgModal({ currentTcg, onSelectNewTcg, onClose }: Props) {
  const others = (Object.keys(TCG_THEMES) as TcgId[]).filter((id) => id !== currentTcg);

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="glass-panel modal-card" onClick={(e) => e.stopPropagation()}>
        <div className="panel-header">
          <div>
            <div className="panel-title">Escoger otro TCG</div>
            <div className="panel-subtitle">
              Se cerrará la sesión actual de {TCG_THEMES[currentTcg].label} y se cargará el nuevo mundo.
            </div>
          </div>
          <button type="button" className="btn-ghost" onClick={onClose}>
            ✕
          </button>
        </div>

        <div className="modal-world-list">
          {others.map((id) => {
            const theme = TCG_THEMES[id];
            return (
              <button
                key={id}
                type="button"
                className="world-card"
                style={{ borderColor: theme.accent, boxShadow: `0 0 18px ${theme.glow}` }}
                onClick={() => onSelectNewTcg(id)}
              >
                <div className="world-card-title" style={{ color: theme.accent }}>
                  {theme.label}
                </div>
                <div className="world-card-desc">{theme.zonesSummary}</div>
                <div className="world-card-tomes">Cambiar e iniciar con {theme.tomesLabel} →</div>
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
}