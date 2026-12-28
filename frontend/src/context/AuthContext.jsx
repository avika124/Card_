import { createContext, useContext, useEffect, useState, useCallback } from "react";
import { api, setToken, getToken, setUnauthorizedHandler } from "../api/client";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  const logout = useCallback(() => {
    setToken("");
    setUser(null);
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(logout);
    if (getToken()) {
      api
        .get("/auth/me")
        .then(setUser)
        .catch(() => setToken(""))
        .finally(() => setLoading(false));
    } else {
      setLoading(false);
    }
  }, [logout]);

  function setSession(token, nextUser) {
    setToken(token);
    setUser(nextUser);
  }

  async function login(email, password) {
    const data = await api.post("/auth/login", { email, password });
    setSession(data.token, data.user);
    return data.user;
  }

  function isRole(...roles) {
    return !!user && roles.includes(user.role);
  }

  return (
    <AuthContext.Provider value={{ user, loading, login, logout, isRole, setSession }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  return useContext(AuthContext);
}
