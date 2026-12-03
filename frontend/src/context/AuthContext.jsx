import { createContext, useContext, useEffect, useState, useCallback } from "react";
import api from "@/lib/api";
import { clearLocalCart } from "@/lib/cart";

const AuthCtx = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async () => {
    try {
      const { data } = await api.get("/auth/me");
      setUser(data);
    } catch {
      setUser(null);
    } finally { setLoading(false); }
  }, []);

  useEffect(() => {
    if (localStorage.getItem("cm_token")) refresh();
    else setLoading(false);
  }, [refresh]);

  const login = async (email, password) => {
    const { data } = await api.post("/auth/login", { email, password });
    if (data.two_factor_required) return { twoFactor: data.challenge_token };
    localStorage.setItem("cm_token", data.access_token);
    setUser(data.user);
    return data.user;
  };
  const verify2fa = async (challenge_token, code) => {
    const { data } = await api.post("/auth/2fa/verify", { challenge_token, code });
    localStorage.setItem("cm_token", data.access_token);
    setUser(data.user);
    return data;
  };
  const loginWithToken = async (access_token, u = null) => {
    localStorage.setItem("cm_token", access_token);
    if (u) setUser(u);
    else await refresh();
    return u;
  };
  const register = async (payload) => {
    const { data } = await api.post("/auth/register", payload);
    localStorage.setItem("cm_token", data.access_token);
    setUser(data.user);
    return data.user;
  };
  const logout = async () => {
    try { await api.post("/auth/logout"); } catch { }
    localStorage.removeItem("cm_token");
    clearLocalCart();
    setUser(null);
  };

  return (
    <AuthCtx.Provider value={{ user, loading, login, verify2fa, loginWithToken, register, logout, refresh }}>
      {children}
    </AuthCtx.Provider>
  );
}

export const useAuth = () => useContext(AuthCtx);
