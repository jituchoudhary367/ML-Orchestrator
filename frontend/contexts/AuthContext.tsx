"use client";

import { createContext, useContext, useState, useEffect, ReactNode } from "react";

interface User {
  id: string;
  email: string;
  name: string;
  role: string;
  team_id?: string;
  avatar_url?: string;
}

interface AuthContextValue {
  user: User | null;
  token: string | null;
  isLoading: boolean;
  login: (token: string, user: User, rememberMe?: boolean) => void;
  logout: () => void;
  updateUser: (updates: Partial<User>) => void;
  isAdmin: boolean;
  isTeamLead: boolean;
  isViewer: boolean;
}

const AuthContext = createContext<AuthContextValue>({
  user: null,
  token: null,
  isLoading: true,
  login: () => {},
  logout: () => {},
  updateUser: () => {},
  isAdmin: false,
  isTeamLead: false,
  isViewer: false,
});

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    const savedToken = localStorage.getItem("ml_token") || sessionStorage.getItem("ml_token");
    const savedUser = localStorage.getItem("ml_user") || sessionStorage.getItem("ml_user");
    if (savedToken && savedUser) {
      try {
        setToken(savedToken);
        setUser(JSON.parse(savedUser));
      } catch {}
    }
    setIsLoading(false);
  }, []);

  const login = (newToken: string, newUser: User, rememberMe: boolean = true) => {
    setToken(newToken);
    setUser(newUser);
    
    const storage = rememberMe ? localStorage : sessionStorage;
    storage.setItem("ml_token", newToken);
    storage.setItem("ml_user", JSON.stringify(newUser));
  };

  const logout = () => {
    setToken(null);
    setUser(null);
    localStorage.removeItem("ml_token");
    localStorage.removeItem("ml_user");
    sessionStorage.removeItem("ml_token");
    sessionStorage.removeItem("ml_user");
    window.location.href = "/login";
  };

  const updateUser = (updates: Partial<User>) => {
    if (!user) return;
    const updatedUser = { ...user, ...updates };
    setUser(updatedUser);
    
    // Update storage if it exists
    if (localStorage.getItem("ml_user")) {
      localStorage.setItem("ml_user", JSON.stringify(updatedUser));
    } else if (sessionStorage.getItem("ml_user")) {
      sessionStorage.setItem("ml_user", JSON.stringify(updatedUser));
    }
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        token,
        isLoading,
        login,
        logout,
        updateUser,
        isAdmin: user?.role === "admin",
        isTeamLead: ["admin", "team_lead"].includes(user?.role ?? ""),
        isViewer: user?.role === "viewer",
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);
