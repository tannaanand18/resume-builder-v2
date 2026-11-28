const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:5000';
const DEFAULT_TIMEOUT = 30000;
const SLOW_TIMEOUT = 120000;
const WARMUP_TIMEOUT = 65000;
const RETRY_DELAY_MS = 2000;
const MAX_BOOT_RETRIES = 3;

const SLOW_ENDPOINTS = [
  '/auth/login',
  '/auth/register',
  '/auth/me',
  '/auth/logout',
  '/auth/forgot-password',
  '/share/email',
];

let backendAwake = false;
let warmupPromise = null;

const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

const isSlowEndpoint = (endpoint) =>
  SLOW_ENDPOINTS.some((slowEndpoint) => endpoint.includes(slowEndpoint));

const getTimeout = (endpoint) =>
  isSlowEndpoint(endpoint) ? SLOW_TIMEOUT : DEFAULT_TIMEOUT;

const fetchWithTimeout = (url, options = {}, timeout = DEFAULT_TIMEOUT) => {
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), timeout);
  return fetch(url, { ...options, signal: controller.signal })
    .catch((error) => {
      if (error.name === 'AbortError') {
        throw new Error(`Request timeout after ${timeout / 1000}s`);
      }
      throw error;
    })
    .finally(() => clearTimeout(timeoutId));
};

// Single deduplicated warmup call; Render holds the connection until Flask boots
export const warmUpBackend = () => {
  if (backendAwake) return Promise.resolve(true);
  if (warmupPromise) return warmupPromise;

  warmupPromise = (async () => {
    try {
      const res = await fetchWithTimeout(`${API_URL}/api/health`, { method: 'GET' }, WARMUP_TIMEOUT);
      if (res.ok) {
        backendAwake = true;
        return true;
      }
      return false;
    } catch {
      return false;
    } finally {
      warmupPromise = null;
    }
  })();

  return warmupPromise;
};

// Get token from localStorage (works on iOS where third-party cookies are blocked)
const getAuthHeaders = () => {
  const token = localStorage.getItem('access_token');
  return token ? { Authorization: `Bearer ${token}` } : {};
};

const request = async (method, endpoint, body) => {
  const url = `${API_URL}/api${endpoint}`;
  const timeout = getTimeout(endpoint);
  const maxAttempts = isSlowEndpoint(endpoint) ? MAX_BOOT_RETRIES : 1;

  for (let attempt = 1; attempt <= maxAttempts; attempt += 1) {
    const headers = { ...getAuthHeaders() };
    const options = {
      method,
      credentials: 'include',
      headers,
    };

    if (body !== undefined) {
      headers['Content-Type'] = 'application/json';
      options.body = JSON.stringify(body);
    }

    try {
      const res = await fetchWithTimeout(url, options, timeout);

      // Retry briefly only on transient proxy/boot 502/503/504 responses
      if ([502, 503, 504].includes(res.status) && attempt < maxAttempts) {
        await wait(RETRY_DELAY_MS);
        continue;
      }

      backendAwake = true;
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw { response: { status: res.status, data } };
      }
      return { data };
    } catch (error) {
      if (error?.response || attempt >= maxAttempts) {
        throw error;
      }
      // Retry on transient network error while backend wakes up (not on timeout)
      if (String(error?.message || '').startsWith('Request timeout')) {
        throw error;
      }
      await wait(RETRY_DELAY_MS);
    }
  }
};

const api = {
  get: (endpoint) => request('GET', endpoint),
  post: (endpoint, body) => request('POST', endpoint, body),
  put: (endpoint, body) => request('PUT', endpoint, body),
  delete: (endpoint) => request('DELETE', endpoint),
};

export default api;
export { API_URL };
