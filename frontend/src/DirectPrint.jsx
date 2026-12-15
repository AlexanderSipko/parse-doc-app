import React, { useState } from 'react';
import { Archive, Pencil, Printer } from 'lucide-react';
import LetterTemplate from './LetterTemplate.jsx';
import { changeDocument, downloadLetters, selectTemplate } from './registryApi.js';

export function DirectPrint({ document, templates, onTemplate, allowed, onCorrect, onArchived }) {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');

  async function perform(action, key) {
    if (pending || !allowed) return;
    if (action === 'archive' && !window.confirm('Письмо напечатано? Перенести документ в историю?')) return;
    setPending(true);
    setError('');
    try {
      if (action === 'template') {
        await selectTemplate(document.document_id, key);
        onTemplate(document.document_id, key);
      } else if (action === 'correct') {
        // Wait for the registry to accept the return before unlocking the form.
        await changeDocument(document.document_id, 'back_to_control');
        onCorrect();
      } else if (action === 'archive') {
        await changeDocument(document.document_id, 'print');
        onArchived();
      } else {
        await downloadLetters(document.document_id, document.template_key ?? templates[0][0]);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setPending(false);
    }
  }

  if (document.archived) return <h2>Документ в истории</h2>;
  return <>
    <h2>Документ сохранён в реестре</h2>
    {allowed ? <>
      <p>Скачайте письмо Word и распечатайте его. Затем отправьте документ в историю.</p>
      <LetterTemplate options={templates} value={document.template_key} disabled={pending}
        onSelect={key => perform('template', key)} />
      <div className="direct-print">
        <button type="button" className="primary" disabled={pending} onClick={() => perform('download')}>
          <Printer size={16} /> Распечатать
        </button>
        {onCorrect && <button type="button" className="subtle" disabled={pending} onClick={() => perform('correct')}>
          <Pencil size={16} /> Исправить
        </button>}
        <button type="button" className="subtle" disabled={pending} onClick={() => perform('archive')}>
          <Archive size={16} /> В историю
        </button>
      </div>
      {error && <p role="alert">{error}</p>}
    </> : <p>Документ передан сотруднику с правом печати.</p>}
  </>;
}
