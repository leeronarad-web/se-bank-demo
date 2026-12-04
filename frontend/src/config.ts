// Runtime config from /config.js (Kubernetes ConfigMap) with Vite env fallbacks for local dev.
interface RuntimeConfig {
  oidcIssuer?: string;
  uiClientId?: string;
  hostedLoginBaseUrl?: string;
  uiScopes?: string;
  apiBaseUrl?: string;
  environmentLabel?: string;
}

declare global {
  interface Window { __KESTREL_CONFIG__?: RuntimeConfig }
}

const rt = window.__KESTREL_CONFIG__ ?? {};
const env = import.meta.env;

export const config = {
  issuer: rt.oidcIssuer || (env.VITE_OIDC_ISSUER as string) || "",
  clientId: rt.uiClientId || (env.VITE_UI_CLIENT_ID as string) || "",
  loginBaseUrl: (rt.hostedLoginBaseUrl || (env.VITE_HOSTED_LOGIN_BASE_URL as string) || "").replace(/\/$/, ""),
  scopes: rt.uiScopes || (env.VITE_UI_SCOPES as string) || "openid email profile",
  apiBaseUrl: (rt.apiBaseUrl ?? "").replace(/\/$/, ""), // same origin by default
  environmentLabel: rt.environmentLabel || "",
  redirectUri: `${window.location.origin}/callback`,
  logoutUri: `${window.location.origin}/`,
};

export const missingConfig = [
  ["oidcIssuer", config.issuer],
  ["uiClientId", config.clientId],
  ["hostedLoginBaseUrl", config.loginBaseUrl],
].filter(([, v]) => !v).map(([k]) => k);
