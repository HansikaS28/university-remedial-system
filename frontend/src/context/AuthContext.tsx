import React, { createContext, useContext, useState, useEffect } from 'react';
import { api } from '../api/client';

export interface UserInfo {
  id?: number;
  username: string;
  name: string;
  role: 'TEACHER' | 'STUDENT' | 'ADMIN';
  is_admin?: boolean;
  department?: string;
  semester?: number;
  usn?: string;
  must_change_password?: boolean;
}

interface AuthContextType {
  user: UserInfo | null;
  token: string | null;
  isAuthenticated: boolean;
  login: (
    token: string,
    role: 'TEACHER' | 'STUDENT' | 'ADMIN',
    username: string,
    name: string,
    mustChangePassword?: boolean,
    isAdmin?: boolean
  ) => void;
  setPasswordChanged: () => void;
  logout: () => void;
  loading: boolean;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [token, setToken] = useState<string | null>(localStorage.getItem('token'));
  const [user, setUser] = useState<UserInfo | null>(() => {
    const saved = localStorage.getItem('user');
    return saved ? JSON.parse(saved) : null;
  });
  const [loading, setLoading] = useState<boolean>(true);

  useEffect(() => {
    const fetchUser = async () => {
      if (token) {
        try {
          const res = await api.get('/auth/me');
          setUser(res.data);
          localStorage.setItem('user', JSON.stringify(res.data));
        } catch {
          logout();
        }
      }
      setLoading(false);
    };
    fetchUser();
  }, [token]);

  const login = (
    newToken: string,
    role: 'TEACHER' | 'STUDENT' | 'ADMIN',
    username: string,
    name: string,
    mustChangePassword = false,
    isAdmin = false
  ) => {
    localStorage.setItem('token', newToken);
    setToken(newToken);
    const u: UserInfo = {
      username,
      role,
      name,
      is_admin: isAdmin || role === 'ADMIN',
      must_change_password: mustChangePassword,
    };
    setUser(u);
    localStorage.setItem('user', JSON.stringify(u));
  };

  const setPasswordChanged = () => {
    setUser((prev) => {
      if (!prev) return prev;
      const updated = { ...prev, must_change_password: false };
      localStorage.setItem('user', JSON.stringify(updated));
      return updated;
    });
  };

  const logout = () => {
    localStorage.removeItem('token');
    localStorage.removeItem('user');
    setToken(null);
    setUser(null);
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        token,
        isAuthenticated: !!token,
        login,
        setPasswordChanged,
        logout,
        loading,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
};
