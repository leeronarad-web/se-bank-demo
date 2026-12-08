import { WebStorageStateStore } from "oidc-client-ts";
import type { AuthProviderProps } from "react-oidc-context";
import { config } from "./config";

export const oidcConfig: AuthProviderProps = {
  authority: config.issuer,
  client_id: config.clientId,
  redirect_uri: config.redirectUri,
  post_logout_redirect_uri: config.logoutUri,
  response_type: "code",
  scope: config.scopes,
  automaticSilentRenew: true,
  userStore: new WebStorageStateStore({ store: window.sessionStorage }),
  onSigninCallback: () => {
    const saved = sessionStorage.getItem("kestrel.returnTo");
    sessionStorage.removeItem("kestrel.returnTo");
    const back = saved && saved !== "/callback" ? saved : "/";
    window.history.replaceState({}, document.title, back);
    // replaceState doesn't fire popstate: tell the router, or it keeps rendering /callback.
    window.dispatchEvent(new PopStateEvent("popstate"));
  },
};

// Cognito has no end_session_endpoint in its discovery document; its /logout URL
// also clears the SSO cookie, which is what lets you switch persona.
export function cognitoLogoutUrl() {
  const q = new URLSearchParams({ client_id: config.clientId, logout_uri: config.logoutUri });
  return `${config.loginBaseUrl}/logout?${q}`;
}

const PENDING = "kestrel.pendingPersona";
export const setPendingPersona = (id: string) => sessionStorage.setItem(PENDING, id);
export function takePendingPersona() {
  const id = sessionStorage.getItem(PENDING);
  sessionStorage.removeItem(PENDING);
  return id;
}
