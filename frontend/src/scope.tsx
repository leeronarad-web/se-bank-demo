import { createContext, useContext } from "react";

export interface Scope {
  username: string;
  role: string | null;
  department: string;
  homeRegion: string;
  actions: string[];
  regions: string[] | null;
  classifications: string[] | null;
  unmaskedFields: string[];
  maskedFields: string[];
  approvalLimit: number;
  source: string;
}

export interface Me {
  username: string;
  tokenClaims: { roles: string[]; department: string; region: string };
  scope: Scope;
}

export const ScopeContext = createContext<{ me: Me | null; reload: () => void }>({ me: null, reload: () => {} });
export const useScope = () => useContext(ScopeContext);
export const can = (me: Me | null, action: string) => Boolean(me?.scope.actions.includes(action));
