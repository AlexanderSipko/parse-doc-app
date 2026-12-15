import { API_BASE } from './config.js';

const root = `${API_BASE}/api/v1/registry`;

async function request(path, payload) {
  const response = await fetch(`${root}${path}`, payload === undefined ? { credentials: 'include' } : {
    method: 'POST',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  const data = await response.json().catch(() => null);
  if (!response.ok) throw new Error(typeof data?.detail === 'string'
    ? data.detail
    : `Ошибка реестра (${response.status})`);
  return data;
}

export const readPeople = (scope = 'active') => request(`/people?scope=${scope}`);
export const changeDocument = (id, action) => request(`/documents/${encodeURIComponent(id)}/${action}`, {});
export function exportUrl(kind, documentId) {
  const query = documentId ? `?document_id=${encodeURIComponent(documentId)}` : '';
  return `${root}/exports/${kind}${query}`;
}

export function saveReview(document, personId) {
  const fields = items => items.map(({ key, label, value, verified }) => ({ key, label, value, verified }));
  return request('/documents', {
    mode: document.mode,
    debtor_type: document.debtor_type,
    document_id: document.document_id,
    filename: document.filename,
    person_id: personId || null,
    fields: fields(document.fields),
    accounts: document.accounts.map(account => ({ fields: fields(account.fields) })),
  });
}

export const changeBatch = (ids, action) => request('/batch/' + action, { ids });

export async function downloadBatch(stage, ids) {
  const response = await fetch(exportUrl(stage), {
    method: 'POST', credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ids }),
  });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new Error(typeof data.detail === 'string' ? data.detail : 'Не удалось выгрузить Excel');
  }
  await saveDownload(response, stage + '-' + ids.length + '.xlsx');
}

export const selectTemplate = (id, key) =>
  request('/letters/' + encodeURIComponent(id) + '/template', { key });

export async function downloadLetters(id, template) {
  const query = new URLSearchParams();
  if (id) query.set('document_id', id);
  if (id && template) query.set('template', template);
  const url = root + '/letters' + (id ? '?' + query : '');
  const response = await fetch(url, { credentials: 'include' });
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(error.detail || 'Ошибка формирования письма');
  }
  await saveDownload(response, id ? 'Письмо-' + id.slice(0, 8) + '.docx' : 'Письма.zip');
}

async function saveDownload(response, filename) {
  const link = document.createElement('a');
  link.href = URL.createObjectURL(await response.blob());
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 30000);
}
