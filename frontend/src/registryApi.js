import { recognitionSnapshot } from './reviewSchema.js';
import { API_BASE } from './config.js';

const root = `${API_BASE}/api/v1/registry`;

async function request(path, payload, method = payload === undefined ? 'GET' : 'POST') {
  const response = await fetch(`${root}${path}`, payload === undefined ? { method, credentials: 'include' } : {
    method,
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  const data = await response.json().catch(() => null);
  if (response.status === 409 && data?.detail?.code === 'duplicate_incoming_number') {
    throw Object.assign(new Error(data.detail.message), { suggestion: data.detail.suggestion });
  }
  if (!response.ok) throw new Error(typeof data?.detail === 'string'
    ? data.detail
    : `Ошибка реестра (${response.status})`);
  return data;
}

export const deleteReturned = (id, mode) =>
  request('/documents/' + encodeURIComponent(id) + '?mode=' + mode, undefined, 'DELETE');

export const readPeople = (scope = 'active') => request(`/people?scope=${scope}`);
export const changeDocument = (id, action) => request(`/documents/${encodeURIComponent(id)}/${action}`, {});
export function exportUrl(kind, documentId) {
  const query = documentId ? `?document_id=${encodeURIComponent(documentId)}` : '';
  return `${root}/exports/${kind}${query}`;
}

export function notifyActivity(event) {
  return fetch(API_BASE + '/api/v1/registry/activity', {
    method: 'POST', credentials: 'include', keepalive: true,
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(event),
  }).then(response => {
    if (!response.ok) throw new Error(String(response.status));
  }).catch(error => console.warn('Не удалось записать событие проверки', error));
}

export function saveReview(document, personId, confirmedRevision) {
  const fields = items => items.map(({ key, label, value, verified }) => ({ key, label, value, verified }));
  return request('/documents', {
    timing: document.clock?.snapshot(),
    correction: Boolean(document.person_id),
    recognition: recognitionSnapshot(document),
    source_sha256: document.source_sha256,
    layouts: document.layouts,
    osp_revision: confirmedRevision,
    mode: document.mode,
    debtor_type: document.debtor_type,
    document_id: document.document_id,
    filename: document.filename,
    person_id: personId || null,
    fields: fields(document.fields),
    accounts: document.accounts.map(account => ({
      fields: fields(account.fields), closed: Boolean(account.closed),
      closed_date: account.closed ? account.closed_date || null : null,
    })),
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

export const selectTemplates = (ids, key) => request('/letters/templates', { ids, key });

export async function downloadLetters(id, template, ids) {
  const query = new URLSearchParams();
  if (id) query.set('document_id', id);
  if (id && template) query.set('template', template);
  const url = root + '/letters' + (id ? '?' + query : '');
  const response = ids ? await fetch(root + '/letters/selection', {
    method: 'POST', credentials: 'include', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ids }),
  }) : await fetch(url, { credentials: 'include' });
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(error.detail || 'Ошибка формирования письма');
  }
  const disposition = response.headers.get('Content-Disposition') || '';
  const encoded = disposition.match(/filename\*=UTF-8''([^;]+)/i)?.[1];
  const filename = encoded ? decodeURIComponent(encoded) : 'Письмо-' + id?.slice(0, 8) + '.docx';
  await saveDownload(response, id ? filename : 'Письма.zip');
}

async function saveDownload(response, filename) {
  const link = document.createElement('a');
  link.href = URL.createObjectURL(await response.blob());
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 30000);
}

export async function downloadRegistry() {
  const response = await fetch(API_BASE + '/api/v1/access/registry.xlsx', { credentials: 'include' });
  if (!response.ok) throw new Error('Не удалось выгрузить реестр. Проверьте права администратора.');
  await saveDownload(response, 'Реестр.xlsx');
}
