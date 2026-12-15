import { configureSubjects } from './reviewSchema.js';
import { API_BASE } from './config.js';

async function request(path, method = 'GET', data) {
  const response = await fetch(`${API_BASE}/api/v1/access${path}`, {
    method,
    credentials: 'include',
    headers: data === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: data === undefined ? undefined : JSON.stringify(data),
  });
  const result = await response.json().catch(() => null);
  if (path === '/me' && response.status === 401) return null;
  if (!response.ok) throw new Error(typeof result?.detail === 'string'
    ? result.detail : `Ошибка доступа (${response.status})`);
  if (path === '/me' || path === '/login') configureSubjects(result.subjects ?? []);
  return result;
}

export const readSession = () => request('/me');
export const signIn = (login, password) => request('/login', 'POST', { login, password });
export const signOut = () => request('/logout', 'POST');
export const readProfiles = () => request('/profiles');
export const createProfile = data => request('/profiles', 'POST', data);
export const updateGrants = (targetId, grants) => request(`/profiles/${targetId}/grants`, 'PUT', { grants });
export const updateDisplayName = (targetId, name) =>
  request(`/profiles/${targetId}/name`, 'PUT', { name });
export const updateCredentials = (targetId, login, password) =>
  request(`/profiles/${targetId}/credentials`, 'PUT', { login, password });
export const readAnalytics = () => request('/analytics');
export const updatePresence = () => request('/presence', 'POST');
export const readOcr = () => request('/ocr');
export const saveOcr = settings => request('/ocr', 'PUT', settings);
export const resetOcr = () => request('/ocr/reset', 'POST');
export const clearRegistry = () => request('/registry/clear', 'POST', { confirm: 'CLEAR_REGISTRY' });

export const readOsp = code => request('/osp/' + encodeURIComponent(code));
export const ospCsvUrl = API_BASE + '/api/v1/access/osp';

export async function uploadOsp(file) {
  const body = new FormData();
  body.append('file', file);
  const response = await fetch(ospCsvUrl, { method: 'POST', credentials: 'include', body });
  const result = await response.json();
  if (!response.ok) throw new Error(result.detail || 'Ошибка импорта справочника');
  return result;
}

export const searchOsp = (q, offset) => request('/osp/search?' + new URLSearchParams({ q, offset }));
