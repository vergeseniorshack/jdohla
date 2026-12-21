import type { TcgId } from "../theme/tcgThemes";

const BASE_URL =
  (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/+$/, "") ||
  "http://localhost:8000";

export const AUTH_TOKEN_KEY = "card_tcg_auth_token";
export const AUTH_REFRESH_KEY = "card_tcg_refresh_token";
export const AUTH_SESSION_KEY = "card_tcg_auth_session";
const PENDING_OAUTH_KEY = "card_tcg_pending_oauth";

export type SocialProvider = "google" | "microsoft" | "facebook" | "apple";

export interface UserPublicProfile {
  user_id: string;
  alias: string;
  first_name: string;
  last_name: string;
  nationality: string;
  birth_date: string;
  email: string;
  preferred_tcgs: TcgId[];
  preferred_language: string;
  timezone: string;
  email_verified: boolean;
  created_at: string;
}

export interface AuthSession {
  userId: string;
  alias: string;
  email?: string;
  tcgId: TcgId;
  accessToken: string | null;
  refreshToken?: string | null;
  profile?: UserPublicProfile | null;
  provider?: SocialProvider | "local" | string;
}

export interface LoginPayload {
  identifier: string;
  password: string;
  rememberMe: boolean;
  tcgId: TcgId;
}

interface BackendAuthResponse {
  access_token?: string;
  refresh_token?: string;
  token?: string;
  expires_in_seconds?: number;
  user?: UserPublicProfile;
  user_id?: string;
  username?: string;
  alias?: string;
  email?: string;
  id?: string;
  authorization_url?: string;
  auth_url?: string;
  redirect_url?: string;
  url?: string;
  detail?: unknown;
  message?: unknown;
}

interface PendingOAuthState {
  provider: SocialProvider;
  tcgId: TcgId;
  rememberMe: boolean;
}

function saveSession(session: AuthSession, rememberMe: boolean): void {
  const target = rememberMe ? window.localStorage : window.sessionStorage;
  const other = rememberMe ? window.sessionStorage : window.localStorage;

  other.removeItem(AUTH_TOKEN_KEY);
  other.removeItem(AUTH_REFRESH_KEY);
  other.removeItem(AUTH_SESSION_KEY);

  if (session.accessToken) {
    target.setItem(AUTH_TOKEN_KEY, session.accessToken);
  }
  if (session.refreshToken) {
    target.setItem(AUTH_REFRESH_KEY, session.refreshToken);
  }
  target.setItem(AUTH_SESSION_KEY, JSON.stringify(session));
}

export function getStoredToken(): string | null {
  return (
    window.localStorage.getItem(AUTH_TOKEN_KEY) ||
    window.sessionStorage.getItem(AUTH_TOKEN_KEY)
  );
}

export function getStoredRefreshToken(): string | null {
  return (
    window.localStorage.getItem(AUTH_REFRESH_KEY) ||
    window.sessionStorage.getItem(AUTH_REFRESH_KEY)
  );
}

export function getStoredSession(): AuthSession | null {
  const raw =
    window.localStorage.getItem(AUTH_SESSION_KEY) ||
    window.sessionStorage.getItem(AUTH_SESSION_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as AuthSession;
  } catch {
    return null;
  }
}

export function clearStoredAuth(): void {
  window.localStorage.removeItem(AUTH_TOKEN_KEY);
  window.localStorage.removeItem(AUTH_REFRESH_KEY);
  window.localStorage.removeItem(AUTH_SESSION_KEY);
  window.sessionStorage.removeItem(AUTH_TOKEN_KEY);
  window.sessionStorage.removeItem(AUTH_REFRESH_KEY);
  window.sessionStorage.removeItem(AUTH_SESSION_KEY);
  window.sessionStorage.removeItem(PENDING_OAUTH_KEY);
}

function formatDetail(detail: unknown, fallback: string): string {
  if (Array.isArray(detail)) {
    const parts = detail.map((item) => {
      if (typeof item === "string") return item;
      if (item && typeof item === "object" && "msg" in item) {
        const loc = Array.isArray((item as { loc?: unknown[] }).loc)
          ? (item as { loc: unknown[] }).loc.join(".")
          : "";
        const msg = String((item as { msg: unknown }).msg);
        return loc ? `${loc}: ${msg}` : msg;
      }
      return JSON.stringify(item);
    });
    return parts.join(" | ") || fallback;
  }
  if (detail && typeof detail === "object") {
    return JSON.stringify(detail);
  }
  if (typeof detail === "string" && detail.trim()) {
    return detail;
  }
  return fallback;
}

async function parseError(res: Response, fallback: string): Promise<string> {
  try {
    const errJson = (await res.json()) as BackendAuthResponse;
    if (errJson.detail !== undefined) {
      return formatDetail(errJson.detail, fallback);
    }
    if (errJson.message !== undefined) {
      return formatDetail(errJson.message, fallback);
    }
  } catch {
    const txt = await res.text().catch(() => "");
    if (txt.trim()) return txt;
  }
  return fallback;
}

function buildSessionFromResponse(
  data: BackendAuthResponse,
  tcgId: TcgId,
  provider: SocialProvider | "local",
  fallbackIdentifier: string
): AuthSession {
  const profile = data.user ?? null;
  const userId =
    profile?.user_id || data.user_id || data.id || data.username || fallbackIdentifier;
  const alias =
    profile?.alias || data.alias || data.username || fallbackIdentifier;

  return {
    userId,
    alias,
    email: profile?.email || data.email,
    tcgId,
    accessToken: data.access_token || data.token || null,
    refreshToken: data.refresh_token || null,
    profile,
    provider,
  };
}

export const authClient = {
  async login({ identifier, password, rememberMe, tcgId }: LoginPayload): Promise<AuthSession> {
    const cleanId = identifier.trim();
    const res = await fetch(`${BASE_URL}/api/v1/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({
        identifier: cleanId,
        password,
      }),
    });

    if (!res.ok) {
      throw new Error(await parseError(res, `Error ${res.status} al iniciar sesión.`));
    }

    const data = (await res.json()) as BackendAuthResponse;
    const session = buildSessionFromResponse(data, tcgId, "local", cleanId);
    saveSession(session, rememberMe);
    return session;
  },

  async getMe(): Promise<UserPublicProfile> {
    const token = getStoredToken();
    if (!token) {
      throw new Error("No hay token activo.");
    }
    const res = await fetch(`${BASE_URL}/api/v1/auth/me`, {
      method: "GET",
      headers: {
        Accept: "application/json",
        Authorization: `Bearer ${token}`,
      },
    });
    if (!res.ok) {
      throw new Error(await parseError(res, `Sesión expirada (${res.status}).`));
    }
    return (await res.json()) as UserPublicProfile;
  },

  async requestPasswordReset(_identifier: string): Promise<string> {
    throw new Error(
      "La recuperación pública de contraseña aún no está habilitada en el backend (solo cambio autenticado en /api/v1/auth/me/password)."
    );
  },

  async startSocialLogin(
    provider: SocialProvider,
    tcgId: TcgId,
    rememberMe = true
  ): Promise<AuthSession | null> {
    const pending: PendingOAuthState = { provider, tcgId, rememberMe };
    window.sessionStorage.setItem(PENDING_OAUTH_KEY, JSON.stringify(pending));

    const callbackUrl = `${window.location.origin}${window.location.pathname}`;
    const startPostUrl = `${BASE_URL}/api/v1/auth/social/${provider}/start`;

    const res = await fetch(startPostUrl, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({
        initial_tcg_id: tcgId,
        redirect_uri: callbackUrl,
      }),
    });

    if (!res.ok) {
      throw new Error(
        await parseError(
          res,
          `Error ${res.status} iniciando sesión con ${provider.toUpperCase()}.`
        )
      );
    }

    const data = (await res.json()) as BackendAuthResponse;
    const targetUrl =
      data.authorization_url || data.auth_url || data.redirect_url || data.url;
    if (targetUrl) {
      window.location.href = targetUrl;
      return null;
    }

    if (data.access_token || data.user) {
      const session = buildSessionFromResponse(
        data,
        tcgId,
        provider,
        `${provider}_duelist`
      );
      saveSession(session, rememberMe);
      window.sessionStorage.removeItem(PENDING_OAUTH_KEY);
      return session;
    }

    return null;
  },

  async resolveOAuthCallbackFromUrl(): Promise<AuthSession | null> {
    const params = new URLSearchParams(window.location.search);
    const token = params.get("access_token") || params.get("token");
    const userId = params.get("user_id") || params.get("username") || params.get("email");

    const rawPending = window.sessionStorage.getItem(PENDING_OAUTH_KEY);
    let pending: PendingOAuthState | null = null;
    if (rawPending) {
      try {
        pending = JSON.parse(rawPending) as PendingOAuthState;
      } catch {
        pending = null;
      }
    }

    const rawTcg = (params.get("tcg_id") as TcgId | null) || pending?.tcgId || null;
    const tcgId: TcgId =
      rawTcg && ["duel_monsters", "magic", "pokemon"].includes(rawTcg)
        ? rawTcg
        : "duel_monsters";

    const provider =
      (params.get("provider") as SocialProvider | null) || pending?.provider || "google";
    const rememberMe = pending?.rememberMe ?? true;

    if (token || userId) {
      const session: AuthSession = {
        userId: userId || `${provider}_duelist`,
        alias: params.get("alias") || userId || `${provider}_duelist`,
        tcgId,
        accessToken: token,
        provider,
      };
      saveSession(session, rememberMe);
      window.sessionStorage.removeItem(PENDING_OAUTH_KEY);
      window.history.replaceState({}, document.title, window.location.pathname);
      return session;
    }

    return null;
  },

  async logout(): Promise<void> {
    const token = getStoredToken();
    const refreshToken = getStoredRefreshToken();

    try {
      if (token || refreshToken) {
        const headers: Record<string, string> = {
          "Content-Type": "application/json",
          Accept: "application/json",
        };
        if (token) {
          headers.Authorization = `Bearer ${token}`;
        }

        const res = await fetch(`${BASE_URL}/api/v1/auth/logout`, {
          method: "POST",
          headers,
          body: refreshToken ? JSON.stringify({ refresh_token: refreshToken }) : undefined,
        });

        // Si el endpoint no espera body JSON y responde 422, reintenta solo con el header Bearer
        if (res.status === 422 && token) {
          await fetch(`${BASE_URL}/api/v1/auth/logout`, {
            method: "POST",
            headers: { Authorization: `Bearer ${token}` },
          });
        }
      }
    } catch {
      // Garantiza limpieza local aunque el contenedor API esté reiniciando
    } finally {
      clearStoredAuth();
    }
  },
};