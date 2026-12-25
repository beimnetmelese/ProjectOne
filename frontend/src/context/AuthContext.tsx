import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { apiRequest, ensureCsrfCookie } from '../api/client';
import { User } from '../types';

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  refreshUser: () => Promise<void>;
  logout: () => Promise<void>;
  hasPermission: (perm: string) => boolean;
  primaryRoleCode: string | null;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  const refreshUser = useCallback(async () => {
    try {
      await ensureCsrfCookie();
      const me = await apiRequest<User>('/api/auth/me/', {}, true);
      setUser(me);
    } catch {
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshUser();
  }, [refreshUser]);

  const logout = useCallback(async () => {
    try {
      await apiRequest('/api/auth/logout/', { method: 'POST' }, false);
    } finally {
      setUser(null);
    }
  }, []);

  const hasPermission = useCallback(
    (perm: string) => {
      if (!user) return false;
      if (user.is_platform_super_admin) return true;
      return user.memberships.some((m) => m.is_active && m.permissions.includes(perm));
    },
    [user]
  );

  const primaryRoleCode = (() => {
    if (!user) return null;
    if (user.is_platform_super_admin) return 'SUPER_ADMIN';
    const staffMembership = user.memberships.find((m) => m.is_active && m.hotel !== null);
    if (staffMembership) return staffMembership.role_code;
    return user.memberships[0]?.role_code || 'CUSTOMER';
  })();

  return (
    <AuthContext.Provider value={{ user, loading, refreshUser, logout, hasPermission, primaryRoleCode }}>
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
