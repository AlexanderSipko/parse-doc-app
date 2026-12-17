import { API_BASE } from './config.js';
import { prepareReview } from './reviewSchema.js';

export async function recognizeDocuments(files, profile, layouts = {}, expectedHash) {
  const body = new FormData();
  if (profile.operation_id) body.append('operation_id', profile.operation_id);
  if (profile.document_id) body.append('original_id', profile.document_id);
  if (expectedHash) body.append('expected_sha256', expectedHash);
  body.append('mode', String(profile.mode));
  body.append('layout', JSON.stringify(layouts));
  for (const file of files) body.append('files', file);

  const response = await fetch(`${API_BASE}/api/v1/documents/parse`, { method: 'POST', credentials: 'include', body });
  if (!response.ok) {
    const error = await response.json().catch(() => null);
    const detail = typeof error?.detail === 'string' ? error.detail : null;
    throw new Error(detail || `API вернул ${response.status}`);
  }
  const { results } = await response.json();
  return results.map(result => prepareReview({ ...result, mode: profile.mode, direct_fields: profile.direct_fields }));
}

export function downloadReview(document) {
  const blob = new Blob([JSON.stringify({ ...document, clock: undefined, timing: document.clock?.snapshot() }, null, 2)], { type: 'application/json' });
  const url = URL.createObjectURL(blob);
  const link = window.document.createElement('a');
  link.href = url;
  link.download = `${document.filename}.json`;
  link.click();
  URL.revokeObjectURL(url);
}
