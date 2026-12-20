import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { api, setUnauthorizedHandler, tokenStore } from "./api.js";
import { clearAgentConsole } from "./useAgentConsole.js";

const AuthContext = createContext(null);

function tokenExpiry(token) {
  try {
    const payload = JSON.parse(atob(token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/")));
    return payload.exp ? payload.exp * 1000 : null;
  } catch {
    return null;
  }
}

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [customer, setCustomer] = useState(null);
  const [loading, setLoading] = useState(Boolean(tokenStore.get()));
  const [notice, setNotice] = useState(null);

  const logout = useCallback((message) => {
    clearAgentConsole();
    tokenStore.clear();
    setUser(null);
    setCustomer(null);
    setNotice(typeof message === "string" ? message : null);
  }, []);

  const loadSession = useCallback(async () => {
    const me = await api.me();
    setUser(me);
    if (me.customer_id) {
      setCustomer(await api.customer(me.customer_id).catch(() => null));
    } else {
      setCustomer(null);
    }
    return me;
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(() => logout("Your session ended. Sign in again."));
    if (!tokenStore.get()) return;
    loadSession()
      .catch(() => logout())
      .finally(() => setLoading(false));
  }, [loadSession, logout]);

  // Sign out when the JWT expires instead of failing on the next click.
  useEffect(() => {
    const token = tokenStore.get();
    if (!user || !token) return;
    const expiry = tokenExpiry(token);
    if (!expiry) return;
    const timer = setTimeout(
      () => logout("Your session ended. Sign in again."),
      Math.max(expiry - Date.now(), 0)
    );
    return () => clearTimeout(timer);
  }, [user, logout]);

  const signIn = useCallback(
    async ({ email, password, staff }) => {
      const result = staff ? await api.adminLogin(email, password) : await api.login(email, password);
      clearAgentConsole();
      tokenStore.set(result.access_token);
      setNotice(null);
      return loadSession();
    },
    [loadSession]
  );

  const register = useCallback(
    async (payload) => {
      const result = await api.register(payload);
      clearAgentConsole();
      tokenStore.set(result.access_token);
      return loadSession();
    },
    [loadSession]
  );

  const value = useMemo(
    () => ({
      user,
      customer,
      loading,
      notice,
      isAdmin: user?.role === "admin",
      signIn,
      register,
      logout,
    }),
    [user, customer, loading, notice, signIn, register, logout]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  return useContext(AuthContext);
}
