import { STORAGE_KEYS } from '../constants';

export const API_BASE = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '');

function currentSession() {
  try {
    const raw = localStorage.getItem(STORAGE_KEYS.SESSION) || sessionStorage.getItem(STORAGE_KEYS.SESSION);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

/**
 * One authenticated API client for all frontend features.
 * Throws an Error with a useful server message; never silently falls back to mock data.
 */
export async function apiRequest(path, options = {}) {
  const session = currentSession();
  const headers = new Headers(options.headers || {});
  if (session?.accessToken) headers.set('Authorization', `Bearer ${session.accessToken}`);
  if (options.body instanceof FormData) {
    headers.delete('Content-Type'); // let the browser add multipart boundary
  } else if (options.body !== undefined && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }

  let response;
  try {
    response = await fetch(`${API_BASE}${path}`, { ...options, headers });
  } catch {
    throw new Error(`PlaceMatrix backend is unreachable at ${API_BASE}. Start the backend and retry.`);
  }
  const contentType = response.headers.get('content-type') || '';
  const payload = contentType.includes('application/json')
    ? await response.json().catch(() => null)
    : await response.text().catch(() => '');
  if (response.status === 401) {
    throw new Error('Your login session is missing or expired. Sign out and sign in with Google again.');
  }
  if (response.status === 403) {
    throw new Error(payload?.detail || 'Your account does not have permission for this action.');
  }
  if (!response.ok) {
    const message = typeof payload === 'string' ? payload : payload?.detail;
    throw new Error(typeof message === 'string' ? message : JSON.stringify(message || payload || `HTTP ${response.status}`));
  }
  return payload;
}

export const api = {
  get: (path) => apiRequest(path),
  post: (path, body) => apiRequest(path, { method: 'POST', body: body instanceof FormData ? body : JSON.stringify(body ?? {}) }),
  patch: (path, body) => apiRequest(path, { method: 'PATCH', body: JSON.stringify(body ?? {}) }),
  delete: (path) => apiRequest(path, { method: 'DELETE' }),
};

export async function uploadStudentDocument(docType, file) {
  const body = new FormData();
  body.append('doc_type', docType);
  body.append('file', file);
  return api.post('/api/student/documents', body);
}
