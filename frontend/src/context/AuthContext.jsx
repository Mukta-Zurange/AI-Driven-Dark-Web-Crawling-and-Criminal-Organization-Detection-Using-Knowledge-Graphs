import { createContext, useContext, useEffect, useState, useCallback } from "react";
import { api } from "../api/client.js";

const AuthContext = createContext(null);
const TOKEN_KEY = "dw_token";

export function AuthProvider({ children }) {
  const [token, setToken] = useState(() => localStorage.getItem(TOKEN_KEY));
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(Boolean(localStorage.getItem(TOKEN_KEY)));

  const logout = useCallback(() => {
    localStorage.removeItem(TOKEN_KEY);
    setToken(null);
    setUser(null);
  }, []);

  // Restore the session on page load.
  useEffect(() => {
    if (!token) { setLoading(false); return; }
    if (user) return;
    api("/api/auth/me", { token })
      .then(setUser)
      .catch(logout)
      .finally(() => setLoading(false));
  }, [token, user, logout]);

  const saveSession = (data) => {
    localStorage.setItem(TOKEN_KEY, data.token);
    setUser(data.user);
    setToken(data.token);
  };

  const login = async (email, password) =>
    saveSession(await api("/api/auth/login", { method: "POST", body: { email, password } }));

  const register = async (name, email, password, role, org_type) =>
    saveSession(await api("/api/auth/register", {
      method: "POST",
      body: { name, email, password, role, org_type },
    }));

  return (
    <AuthContext.Provider value={{ user, token, loading, login, register, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);