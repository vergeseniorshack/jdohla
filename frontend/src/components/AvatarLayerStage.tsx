import type { AvatarCosmetic, PlayerAvatar } from "../api/narrativeClient";

interface Props {
  avatar: PlayerAvatar;
  catalog: AvatarCosmetic[];
  onPatch: (patch: Partial<PlayerAvatar>) => void;
}

const LAYERS: Array<{
  key: keyof Pick<
    PlayerAvatar,
    "base_silhouette" | "expression" | "outfit_id" | "frame_id" | "companion_or_relic_id"
  >;
  label: string;
}> = [
  { key: "base_silhouette", label: "Capa 1 · Silueta" },
  { key: "expression", label: "Capa 2 · Expresión" },
  { key: "outfit_id", label: "Capa 3 · Atuendo" },
  { key: "frame_id", label: "Capa 4 · Marco" },
  { key: "companion_or_relic_id", label: "Capa 5 · Reliquia / Compañero" },
];

function formatId(value: string): string {
  return value.replaceAll("_", " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

export function AvatarLayerStage({ avatar, catalog, onPatch }: Props) {
  const findLabel = (layerKey: string, id: string) =>
    catalog.find((c) => c.layer === layerKey && c.cosmetic_id === id)?.label ?? formatId(id);

  return (
    <section className="glass-panel avatar-panel">
      <div className="panel-header">
        <div>
          <div className="panel-title">Avatar Modular (5 Capas)</div>
          <div className="panel-subtitle">Sincronizado con tu perfil narrativo</div>
        </div>
        <span className="badge-pill">{formatId(avatar.title_badge_id || "Iniciado")}</span>
      </div>

      <div className="avatar-grid">
        <div className="avatar-stage">
          <div className="avatar-frame-tag">{findLabel("frame_id", avatar.frame_id)}</div>
          <div className="avatar-core-box">
            <div className="avatar-glyph">5L</div>
            <div className="avatar-main-name">{findLabel("base_silhouette", avatar.base_silhouette)}</div>
            <div className="avatar-sub">{findLabel("expression", avatar.expression)}</div>
          </div>
          <div className="avatar-meta-list">
            <span>Atuendo: {findLabel("outfit_id", avatar.outfit_id)}</span>
            <span>Reliquia: {findLabel("companion_or_relic_id", avatar.companion_or_relic_id)}</span>
          </div>
        </div>

        <div className="avatar-controls">
          {LAYERS.map((layer) => {
            const options = catalog.filter((c) => c.layer === layer.key);
            const currentValue = avatar[layer.key];
            return (
              <label key={layer.key} className="layer-field">
                <span>{layer.label}</span>
                <select
                  className="dark-select"
                  value={currentValue}
                  onChange={(e) => onPatch({ [layer.key]: e.target.value })}
                >
                  {options.length > 0 ? (
                    options.map((opt) => {
                      const unlocked = avatar.unlocked_cosmetics.includes(opt.cosmetic_id);
                      return (
                        <option key={opt.cosmetic_id} value={opt.cosmetic_id} disabled={!unlocked}>
                          {opt.label} {!unlocked ? `(Nv.${opt.unlock_level})` : ""}
                        </option>
                      );
                    })
                  ) : (
                    <option value={currentValue}>{formatId(currentValue)}</option>
                  )}
                </select>
              </label>
            );
          })}
        </div>
      </div>
    </section>
  );
}