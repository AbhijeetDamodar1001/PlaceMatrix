import { createContext, useCallback, useContext, useMemo, useState } from 'react';
import { STORAGE_KEYS } from '../constants';

const AuthContext = createContext(null);
const API_BASE = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000';

function readSession() {
  try {
    const raw = localStorage.getItem(STORAGE_KEYS.SESSION) || sessionStorage.getItem(STORAGE_KEYS.SESSION);
    const parsed = raw ? JSON.parse(raw) : null;
    // Old frontend-only sessions must not survive the Google-auth upgrade.
    if (parsed && !parsed.accessToken) {
      localStorage.removeItem(STORAGE_KEYS.SESSION);
      sessionStorage.removeItem(STORAGE_KEYS.SESSION);
      return null;
    }
    return parsed;
  } catch { return null; }
}
function writeSession(session, remember = true) {
  localStorage.removeItem(STORAGE_KEYS.SESSION);
  sessionStorage.removeItem(STORAGE_KEYS.SESSION);
  if (session) (remember ? localStorage : sessionStorage).setItem(STORAGE_KEYS.SESSION, JSON.stringify(session));
}

export function AuthProvider({ children }) {
  const [session, setSession] = useState(readSession);

  const loginWithGoogle = useCallback(async (credential, remember = true) => {
    try {
      const response = await fetch(`${API_BASE}/api/auth/google`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ credential }),
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) return { ok: false, error: payload.detail || 'Google sign-in failed. Please try again.' };
      const next = {
        userId: String(payload.user.id), email: payload.user.email, name: payload.user.name,
        picture: payload.user.picture, role: payload.user.role, accessToken: payload.access_token,
        remember, startedAt: new Date().toISOString(),
      };
      writeSession(next, remember); setSession(next);
      return { ok: true, session: next };
    } catch {
      return { ok: false, error: `Cannot reach the PlaceMatrix backend at ${API_BASE}. Start the backend and try again.` };
    }
  }, []);

  const logout = useCallback(() => { writeSession(null); setSession(null); }, []);
  const updateSession = useCallback((patch) => setSession((prev) => {
    if (!prev) return prev;
    const next = { ...prev, ...patch }; writeSession(next, next.remember ?? true); return next;
  }), []);

  // Role switching/demo password login are intentionally not available in the Google-auth build.
  const login = useCallback(() => ({ ok: false, error: 'Use Sign in with Google with your @iitrpr.ac.in account.' }), []);
  const loginAs = useCallback(() => ({ ok: false, error: 'Account switching is disabled. Sign out and use the correct IIT Ropar account.' }), []);

  const value = useMemo(() => ({ session, login, loginWithGoogle, loginAs, logout, updateSession }), [session, login, loginWithGoogle, loginAs, logout, updateSession]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
