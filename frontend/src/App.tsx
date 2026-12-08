import { useCallback, useEffect, useState } from "react";
import { useAuth } from "react-oidc-context";
import { api, setTokenSupplier, type ApiError } from "./api";
import { cognitoLogoutUrl, setPendingPersona, takePendingPersona } from "./auth";
import { Shell } from "./components/Shell";
import { Denied, Loading } from "./components/ui";
import { missingConfig } from "./config";
import { AccountDetail, Accounts } from "./pages/Accounts";
import { Audit } from "./pages/Audit";
import { CustomerDetail, Customers } from "./pages/Customers";
import { Lab } from "./pages/Lab";
import { Overview } from "./pages/Overview";
import { Payments } from "./pages/Payments";
import { Reports } from "./pages/Reports";
import { SignIn } from "./pages/SignIn";
import { match, usePath } from "./router";
import { ScopeContext, type Me } from "./scope";

function Page({ path }: { path: string }) {
  let p;
  if (path === "/" || path === "/callback") return <Overview />;
  if (path === "/customers") return <Customers />;
  if ((p = match("/customers/:id", path))) return <CustomerDetail id={p.id} />;
  if (path === "/accounts") return <Accounts />;
  if ((p = match("/accounts/:id", path))) return <AccountDetail id={p.id} />;
  if (path === "/payments") return <Payments />;
  if (path === "/reports") return <Reports />;
  if (path === "/audit") return <Audit />;
  if (path === "/lab") return <Lab />;
  return <p className="empty">This page doesn't exist.</p>;
}

export default function App() {
  const auth = useAuth();
  const path = usePath();
  const [me, setMe] = useState<Me | null>(null);
  const [meError, setMeError] = useState<ApiError | null>(null);
  const [redirecting, setRedirecting] = useState(false);

  setTokenSupplier(() => auth.user?.access_token);

  // Back from Cognito's logout during a persona switch: sign in as the chosen persona.
  useEffect(() => {
    if (auth.isLoading || auth.isAuthenticated || auth.error || auth.activeNavigator) return;
    const pending = takePendingPersona();
    if (pending) {
      setRedirecting(true);
      void auth.signinRedirect({ login_hint: pending });
    }
  }, [auth]);

  const loadMe = useCallback(async () => {
    try {
      setMe(await api<Me>("/api/me"));
      setMeError(null);
    } catch (e) {
      setMeError(e as ApiError);
    }
  }, []);

  useEffect(() => {
    if (auth.isAuthenticated) void loadMe();
  }, [auth.isAuthenticated, auth.user?.access_token, loadMe]);

  const signInAs = useCallback(async (id: string) => {
    setRedirecting(true);
    if (auth.isAuthenticated) {
      setPendingPersona(id);
      await auth.removeUser();
      window.location.href = cognitoLogoutUrl();
    } else {
      if (window.location.pathname !== "/") sessionStorage.setItem("kestrel.returnTo", window.location.pathname);
      await auth.signinRedirect({ login_hint: id });
    }
  }, [auth]);

  const signOut = useCallback(async () => {
    setRedirecting(true);
    await auth.removeUser();
    window.location.href = cognitoLogoutUrl();
  }, [auth]);

  if (missingConfig.length) {
    return <div className="notice"><h1>Sign-in isn't configured</h1><p>Missing settings: <code>{missingConfig.join(", ")}</code>. Set them in the Helm values (frontend.config) or in <code>.env.local</code> for local development.</p></div>;
  }
  if (auth.isLoading || redirecting || auth.activeNavigator) return <div className="notice"><Loading label="Connecting to sign-in" /></div>;
  if (auth.error) {
    return (
      <div className="notice">
        <h1>Sign-in didn't complete</h1>
        <p>{auth.error.message}</p>
        <p className="muted">Check that {window.location.origin}/callback is one of the Cognito app client's callback URLs.</p>
        <button className="btn" onClick={() => void auth.signinRedirect()}>Try again</button>
      </div>
    );
  }
  if (!auth.isAuthenticated) return <SignIn onSignIn={signInAs} busy={redirecting} />;
  if (meError) return <div className="notice"><Denied error={meError} what="your profile" /><button className="btn" onClick={signOut}>Sign out</button></div>;
  if (!me) return <div className="notice"><Loading label="Loading your access" /></div>;

  return (
    <ScopeContext.Provider value={{ me, reload: loadMe }}>
      <Shell me={me} path={path} onSwitch={signInAs} onSignOut={signOut}>
        <Page path={path} />
      </Shell>
    </ScopeContext.Provider>
  );
}
