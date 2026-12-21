import { useState, type FormEvent } from "react";
import { TCG_THEMES, type TcgId } from "../theme/tcgThemes";
import { authClient, type AuthSession, type SocialProvider } from "../api/authClient";

interface Props {
  initialUserId: string;
  selectedTcg: TcgId;
  onSelectTcg: (tcgId: TcgId) => void;
  onAuthenticated: (session: AuthSession) => void;
}

const WORLD_PILLS: Array<{ id: TcgId; short: string; emblem: string }> = [
  { id: "duel_monsters", short: "Duel Monsters", emblem: "⚡" },
  { id: "magic", short: "Magic: Nexus", emblem: "✦" },
  { id: "pokemon", short: "Pokémon Arena", emblem: "◉" },
];

const SOCIAL_PROVIDERS: Array<{ id: SocialProvider; label: string; svg: JSX.Element }> = [
  {
    id: "google",
    label: "Google",
    svg: (
      <svg viewBox="0 0 24 24" width="19" height="19" aria-hidden="true">
        <path
          fill="#EA4335"
          d="M12 10.2v3.9h5.4c-.24 1.26-.96 2.33-2.04 3.05l3.3 2.56c1.92-1.77 3.03-4.38 3.03-7.48 0-.72-.06-1.41-.19-2.03H12z"
        />
        <path
          fill="#34A853"
          d="M12 22c2.7 0 4.97-.9 6.63-2.43l-3.3-2.56c-.91.61-2.08.98-3.33.98-2.56 0-4.73-1.73-5.51-4.05H3.08v2.64A9.99 9.99 0 0 0 12 22z"
        />
        <path
          fill="#4A90E2"
          d="M6.49 13.94A6.02 6.02 0 0 1 6.17 12c0-.67.12-1.33.32-1.94V7.42H3.08A9.99 9.99 0 0 0 2 12c0 1.61.39 3.14 1.08 4.58l3.41-2.64z"
        />
        <path
          fill="#FBBC05"
          d="M12 6.01c1.47 0 2.79.51 3.83 1.5l2.87-2.87C16.96 3.01 14.7 2 12 2A9.99 9.99 0 0 0 3.08 7.42l3.41 2.64C7.27 7.74 9.44 6.01 12 6.01z"
        />
      </svg>
    ),
  },
  {
    id: "microsoft",
    label: "Microsoft",
    svg: (
      <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
        <rect x="3" y="3" width="8.4" height="8.4" rx="1" fill="#F25022" />
        <rect x="12.6" y="3" width="8.4" height="8.4" rx="1" fill="#7FBA00" />
        <rect x="3" y="12.6" width="8.4" height="8.4" rx="1" fill="#00A4EF" />
        <rect x="12.6" y="12.6" width="8.4" height="8.4" rx="1" fill="#FFB900" />
      </svg>
    ),
  },
  {
    id: "facebook",
    label: "Facebook",
    svg: (
      <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">
        <path
          fill="#1877F2"
          d="M22 12a10 10 0 1 0-11.56 9.88v-6.99H7.9V12h2.54V9.8c0-2.5 1.49-3.89 3.78-3.89 1.09 0 2.23.2 2.23.2v2.46h-1.26c-1.24 0-1.63.77-1.63 1.56V12h2.78l-.44 2.89h-2.34v6.99A10 10 0 0 0 22 12z"
        />
        <path
          fill="#FFFFFF"
          d="M15.88 14.89l.44-2.89h-2.78v-1.87c0-.79.39-1.56 1.63-1.56h1.26V6.11s-1.14-.2-2.23-.2c-2.29 0-3.78 1.39-3.78 3.89V12H7.9v2.89h2.54v6.99a10.1 10.1 0 0 0 3.1 0v-6.99h2.34z"
        />
      </svg>
    ),
  },
  {
    id: "apple",
    label: "Apple",
    svg: (
      <svg viewBox="0 0 24 24" width="19" height="19" fill="currentColor" aria-hidden="true">
        <path d="M16.71 12.66c.02 2.24 1.97 2.99 1.99 3-.02.05-.31 1.07-1.03 2.12-.62.91-1.27 1.82-2.28 1.84-.99.02-1.31-.59-2.45-.59-1.14 0-1.5.57-2.43.61-.98.04-1.72-.98-2.35-1.88-1.28-1.85-2.26-5.23-.94-7.52.65-1.14 1.82-1.86 3.09-1.88.96-.02 1.87.65 2.45.65.58 0 1.68-.8 2.84-.68.48.02 1.84.19 2.71 1.47-.07.04-1.62.95-1.6 2.86zM14.86 7.1c.52-.63.87-1.51.77-2.38-.75.03-1.66.5-2.2 1.13-.48.55-.9 1.45-.79 2.3.84.06 1.7-.42 2.22-1.05z" />
      </svg>
    ),
  },
];

export function LoginWindow({
  initialUserId,
  selectedTcg,
  onSelectTcg,
  onAuthenticated,
}: Props) {
  const [mode, setMode] = useState<"login" | "forgot">("login");
  const [identifier, setIdentifier] = useState(initialUserId);
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [rememberMe, setRememberMe] = useState(true);

  const [loading, setLoading] = useState(false);
  const [socialLoading, setSocialLoading] = useState<SocialProvider | null>(null);
  const [feedback, setFeedback] = useState<{ type: "error" | "ok"; text: string } | null>(null);

  const theme = TCG_THEMES[selectedTcg];

  const handleLoginSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setFeedback(null);
    setLoading(true);
    try {
      const session = await authClient.login({
        identifier,
        password,
        rememberMe,
        tcgId: selectedTcg,
      });
      onAuthenticated(session);
    } catch (err) {
      setFeedback({
        type: "error",
        text: err instanceof Error ? err.message : "No fue posible iniciar sesión.",
      });
    } finally {
      setLoading(false);
    }
  };

  const handleForgotSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setFeedback(null);
    setLoading(true);
    try {
      const msg = await authClient.requestPasswordReset(identifier);
      setFeedback({ type: "ok", text: msg });
    } catch (err) {
      setFeedback({
        type: "error",
        text: err instanceof Error ? err.message : "Error enviando recuperación.",
      });
    } finally {
      setLoading(false);
    }
  };

  const handleSocialClick = async (provider: SocialProvider) => {
    setFeedback(null);
    setSocialLoading(provider);
    try {
      const directSession = await authClient.startSocialLogin(
        provider,
        selectedTcg,
        rememberMe
      );
      if (directSession) {
        onAuthenticated(directSession);
      }
    } catch (err) {
      setFeedback({
        type: "error",
        text: err instanceof Error ? err.message : `Error conectando con ${provider}.`,
      });
    } finally {
      setSocialLoading(null);
    }
  };

  return (
    <div className="login-stage">
      <div className="concept-orb orb-warm" />
      <div className="concept-orb orb-cool" />
      <div className="concept-orb orb-accent" style={{ background: theme.accent }} />

      <section className="frosted-concept login-card">
        <div className="login-user-emblem" aria-hidden="true">
          <svg viewBox="0 0 64 64" width="56" height="56" fill="none">
            <circle cx="32" cy="21" r="11" stroke="currentColor" strokeWidth="2.1" />
            <path
              d="M12 53c2.8-10.5 10.6-16 20-16s17.2 5.5 20 16"
              stroke="currentColor"
              strokeWidth="2.1"
              strokeLinecap="round"
            />
          </svg>
        </div>

        <header className="login-title-block">
          <h1 className="login-brand-center">CARD TCG IA · NEXUS OS</h1>
          <p className="login-subtitle-center">
            {mode === "login"
              ? "Autenticación de Duelista · Selecciona tu Mundo"
              : "Recuperación de Acceso · Ingresa tu ID o Correo"}
          </p>
        </header>

        {feedback && (
          <div className={`concept-alert ${feedback.type === "ok" ? "is-ok" : "is-error"}`}>
            {feedback.text}
          </div>
        )}

        {mode === "login" ? (
          <form className="login-form" onSubmit={(e) => void handleLoginSubmit(e)}>
            <div className="underline-field">
              <span className="field-icon" aria-hidden="true">
                <svg viewBox="0 0 24 24" width="18" height="18" fill="none">
                  <rect
                    x="3"
                    y="5"
                    width="18"
                    height="14"
                    rx="2.5"
                    stroke="currentColor"
                    strokeWidth="1.8"
                  />
                  <path
                    d="M4.5 7l7.5 5.5L19.5 7"
                    stroke="currentColor"
                    strokeWidth="1.8"
                    strokeLinecap="round"
                  />
                </svg>
              </span>
              <input
                type="text"
                value={identifier}
                onChange={(e) => setIdentifier(e.target.value)}
                placeholder="ID de Usuario o Correo"
                autoComplete="username"
                required
              />
            </div>

            <div className="underline-field">
              <span className="field-icon" aria-hidden="true">
                <svg viewBox="0 0 24 24" width="18" height="18" fill="none">
                  <rect
                    x="5"
                    y="10"
                    width="14"
                    height="10"
                    rx="2.5"
                    stroke="currentColor"
                    strokeWidth="1.8"
                  />
                  <path
                    d="M8 10V7.5a4 4 0 0 1 8 0V10"
                    stroke="currentColor"
                    strokeWidth="1.8"
                    strokeLinecap="round"
                  />
                  <circle cx="12" cy="15" r="1.3" fill="currentColor" />
                </svg>
              </span>
              <input
                type={showPassword ? "text" : "password"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Contraseña"
                autoComplete="current-password"
                required
              />
              <button
                type="button"
                className="eye-toggle"
                onClick={() => setShowPassword((v) => !v)}
                aria-label={showPassword ? "Ocultar contraseña" : "Mostrar contraseña"}
              >
                {showPassword ? "Ocultar" : "Ver"}
              </button>
            </div>

            <div className="login-aux-row">
              <label className="remember-check">
                <input
                  type="checkbox"
                  checked={rememberMe}
                  onChange={(e) => setRememberMe(e.target.checked)}
                />
                <span>Recordarme</span>
              </label>

              <button
                type="button"
                className="forgot-link"
                onClick={() => {
                  setFeedback(null);
                  setMode("forgot");
                }}
              >
                ¿Olvidó su contraseña?
              </button>
            </div>

            <div className="tcg-picker-block">
              <span className="tcg-picker-label">Mundo a iniciar:</span>
              <div className="tcg-pill-group">
                {WORLD_PILLS.map((w) => {
                  const wTheme = TCG_THEMES[w.id];
                  const isSelected = selectedTcg === w.id;
                  return (
                    <button
                      key={w.id}
                      type="button"
                      className={`tcg-pill ${isSelected ? "is-selected" : ""}`}
                      style={
                        isSelected
                          ? {
                              borderColor: wTheme.accent,
                              boxShadow: `0 0 20px ${wTheme.glow}`,
                            }
                          : undefined
                      }
                      onClick={() => onSelectTcg(w.id)}
                    >
                      <span style={{ color: wTheme.accent }}>{w.emblem}</span>
                      <span>{w.short}</span>
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Botón general limpio sin concatenar el nombre del TCG */}
            <button
              type="submit"
              className="concept-login-btn"
              disabled={loading || socialLoading !== null}
              style={{
                borderColor: theme.accent,
                boxShadow: `0 10px 30px ${theme.glow}`,
              }}
            >
              {loading ? "AUTENTICANDO..." : "INICIAR SESIÓN"}
            </button>

            <div className="social-divider">
              <span>o continúa con</span>
            </div>

            <div className="social-row">
              {SOCIAL_PROVIDERS.map((p) => (
                <button
                  key={p.id}
                  type="button"
                  className="social-concept-btn"
                  title={`Continuar con ${p.label}`}
                  aria-label={`Continuar con ${p.label}`}
                  disabled={loading || socialLoading !== null}
                  onClick={() => void handleSocialClick(p.id)}
                >
                  {socialLoading === p.id ? "…" : p.svg}
                </button>
              ))}
            </div>
          </form>
        ) : (
          <form className="login-form" onSubmit={(e) => void handleForgotSubmit(e)}>
            <div className="underline-field">
              <span className="field-icon" aria-hidden="true">
                <svg viewBox="0 0 24 24" width="18" height="18" fill="none">
                  <rect
                    x="3"
                    y="5"
                    width="18"
                    height="14"
                    rx="2.5"
                    stroke="currentColor"
                    strokeWidth="1.8"
                  />
                  <path
                    d="M4.5 7l7.5 5.5L19.5 7"
                    stroke="currentColor"
                    strokeWidth="1.8"
                    strokeLinecap="round"
                  />
                </svg>
              </span>
              <input
                type="text"
                value={identifier}
                onChange={(e) => setIdentifier(e.target.value)}
                placeholder="ID de Usuario o Correo registrado"
                required
              />
            </div>

            <button
              type="submit"
              className="concept-login-btn"
              disabled={loading}
              style={{ borderColor: theme.accent }}
            >
              {loading ? "ENVIANDO..." : "ENVIAR ENLACE DE RECUPERACIÓN"}
            </button>

            <button
              type="button"
              className="back-to-login-btn"
              onClick={() => {
                setFeedback(null);
                setMode("login");
              }}
            >
              ← Volver al inicio de sesión
            </button>
          </form>
        )}
      </section>
    </div>
  );
}