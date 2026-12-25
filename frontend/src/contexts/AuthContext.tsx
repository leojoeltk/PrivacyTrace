import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import {
  clearTokens,
  ensureFreshAccessToken,
  getStoredRefreshToken,
  registerUnauthorizedHandler,
  setAccessToken,
  setStoredRefreshToken,
} from '../api/client';
import { authApi } from '../api/endpoints';
import type { UserProfile } from '../types/api';

interface AuthContextValue {
  user: UserProfile | null;
  isLoading: boolean;
  isAuthenticated: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string, fullName?: string) => Promise<void>;
  logout: () => Promise<void>;
  refreshProfile: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  const handleForceLogout = useCallback(() => {
    clearTokens();
    setUser(null);
  }, []);

  useEffect(() => {
    registerUnauthorizedHandler(handleForceLogout);
  }, [handleForceLogout]);

  const refreshProfile = useCallback(async () => {
    const profile = await authApi.me();
    setUser(profile);
  }, []);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const hasRefresh = Boolean(getStoredRefreshToken());
        if (!hasRefresh) {
          if (active) setIsLoading(false);
          return;
        }
        const token = await ensureFreshAccessToken();
        if (!token) {
          if (active) setIsLoading(false);
          return;
        }
        const profile = await authApi.me();
        if (active) setUser(profile);
      } catch {
        clearTokens();
        if (active) setUser(null);
      } finally {
        if (active) setIsLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const tokens = await authApi.login({ email, password });
    setAccessToken(tokens.access_token);
    setStoredRefreshToken(tokens.refresh_token);
    const profile = await authApi.me();
    setUser(profile);
  }, []);

  const register = useCallback(
    async (email: string, password: string, fullName?: string) => {
      await authApi.register({ email, password, full_name: fullName || undefined });
      await login(email, password);
    },
    [login]
  );

  const logout = useCallback(async () => {
    const refresh = getStoredRefreshToken();
    try {
      if (refresh) await authApi.logout(refresh);
    } catch {
      // Clear local session regardless of server response
    } finally {
      clearTokens();
      setUser(null);
    }
  }, []);

  return (
    <AuthContext.Provider
      value={{
        user,
        isLoading,
        isAuthenticated: Boolean(user),
        login,
        register,
        logout,
        refreshProfile,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
