import React, { createContext, useContext, useState, useEffect } from 'react';

const AuthContext = createContext();

export const AuthProvider = ({ children }) => {
  const [user, setUser] = useState(() => {
    if (!import.meta.env.DEV) return null;
    const saved = localStorage.getItem('jansahay_user');
    return saved ? JSON.parse(saved) : null;
  });
  const [token, setToken] = useState(() => {
    return import.meta.env.DEV ? localStorage.getItem('jansahay_token') || null : null;
  });
  const [isLoading, setIsLoading] = useState(false);
  const [isReady, setIsReady] = useState(false);

  const saveAuth = (userData, tokenStr) => {
    setUser(userData);
    if (import.meta.env.DEV && tokenStr) {
      setToken(tokenStr);
      localStorage.setItem('jansahay_user', JSON.stringify(userData));
      localStorage.setItem('jansahay_token', tokenStr);
    } else {
      setToken(null);
      localStorage.removeItem('jansahay_user');
      localStorage.removeItem('jansahay_token');
    }
  };

  const logout = async () => {
    try {
      await fetch('/api/auth/logout', { method: 'POST', credentials: 'include' });
    } catch (e) {
      console.warn('Could not confirm server logout; clearing local session state.', e);
    } finally {
      setUser(null);
      setToken(null);
      localStorage.removeItem('jansahay_user');
      localStorage.removeItem('jansahay_token');
    }
  };

  const login = async (email, password) => {
    setIsLoading(true);
    try {
      const res = await fetch('/api/auth/login', {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email, password }),
      });
      const data = await res.json().catch(() => null);
      if (!res.ok || !data) {
        throw new Error(data?.detail || `Login failed (HTTP ${res.status}). Ensure backend is running on port 8000.`);
      }
      saveAuth(data.user, data.access_token);
      return data;
    } finally {
      setIsLoading(false);
    }
  };

  const register = async (email, password, fullName, phoneNumber = null) => {
    setIsLoading(true);
    try {
      const body = { email, password, full_name: fullName };
      if (phoneNumber) body.phone_number = phoneNumber;
      const res = await fetch('/api/auth/register', {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      const data = await res.json().catch(() => null);
      if (!res.ok || !data) {
        throw new Error(data?.detail || `Registration failed (HTTP ${res.status}). Ensure backend is running on port 8000.`);
      }
      saveAuth(data.user, data.access_token);
      return data;
    } finally {
      setIsLoading(false);
    }
  };

  const sendOtp = async (phoneNumber, purpose = 'login') => {
    const res = await fetch('/api/auth/otp/send', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ phone_number: phoneNumber, purpose }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || 'Failed to send OTP');
    return data;
  };

  const verifyOtp = async (phoneNumber, otpCode, purpose = 'verify_phone') => {
    const res = await fetch('/api/auth/otp/verify', {
      method: 'POST',
      credentials: 'include',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify({ phone_number: phoneNumber, otp_code: otpCode, purpose }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || 'OTP verification failed');
    await refreshUser();
    return data;
  };

  const loginWithOtp = async (phoneNumber, otpCode) => {
    setIsLoading(true);
    try {
      const res = await fetch('/api/auth/login-otp', {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ phone_number: phoneNumber, otp_code: otpCode }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || 'OTP login failed');
      saveAuth(data.user, data.access_token);
      return data;
    } finally {
      setIsLoading(false);
    }
  };

  const registerWithMobile = async (fullName, phoneNumber, otpCode, email = null, password = null) => {
    setIsLoading(true);
    try {
      const body = { full_name: fullName, phone_number: phoneNumber, otp_code: otpCode };
      if (email) body.email = email;
      if (password) body.password = password;
      const res = await fetch('/api/auth/register-mobile', {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || 'Mobile registration failed');
      saveAuth(data.user, data.access_token);
      return data;
    } finally {
      setIsLoading(false);
    }
  };

  const requestPasswordReset = async (phoneNumber) => {
    const res = await fetch('/api/auth/password-reset/request', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ phone_number: phoneNumber }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || 'Password reset request failed');
    return data;
  };

  const confirmPasswordReset = async (phoneNumber, otpCode, newPassword) => {
    const res = await fetch('/api/auth/password-reset/confirm', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ phone_number: phoneNumber, otp_code: otpCode, new_password: newPassword }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || 'Password reset failed');
    return data;
  };

  const quickDemoLogin = async (type = 'citizen') => {
    if (import.meta.env.DEV) {
      if (type === 'admin') {
        return await login('admin@jansahay.gov.in', 'Admin@JanSahay2026');
      }
      return await login('demo@citizen.in', 'Citizen@2026');
    }
    throw new Error('Demo accounts are disabled in production.');
  };

  const refreshUser = async () => {
    try {
      const res = await fetch('/api/auth/me', {
        credentials: 'include',
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (res.ok) {
        const updated = await res.json();
        setUser(updated);
        if (import.meta.env.DEV) localStorage.setItem('jansahay_user', JSON.stringify(updated));
      } else {
        setUser(null);
        localStorage.removeItem('jansahay_user');
        localStorage.removeItem('jansahay_token');
        setToken(null);
      }
    } catch (e) {
      console.error("Failed to refresh user", e);
    } finally {
      setIsReady(true);
    }
  };

  useEffect(() => {
    refreshUser();
  }, []);

  const isStaff = !!(user?.is_admin || user?.role === 'admin' || user?.role === 'scheme_manager');

  return (
    <AuthContext.Provider
      value={{
        user,
        token,
        isAuthenticated: !!user,
        isStaff,
        isLoading,
        isReady,
        login,
        register,
        sendOtp,
        verifyOtp,
        loginWithOtp,
        registerWithMobile,
        requestPasswordReset,
        confirmPasswordReset,
        logout,
        quickDemoLogin,
        refreshUser,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => useContext(AuthContext);
