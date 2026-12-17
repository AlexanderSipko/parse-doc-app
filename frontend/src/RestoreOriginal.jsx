import { useEffect, useRef, useState } from 'react';
import { deleteReturned } from './registryApi.js';
import { Trash2, Upload } from 'lucide-react';
import { ACCEPTED_DOCUMENTS } from './config.js';
import { recognizeDocuments } from './documentApi.js';

export default function RestoreOriginal({ document, profile, onOpen, onClose, onDeleted }) {
  const dialog = useRef(null);
  const input = useRef(null);
  const [pending, setPending] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState('');
  useEffect(() => {
    const node = dialog.current;
    node.showModal();
    return () => node.close();
  }, []);

  async function remove() {
    const number = document.fields.find(field => field.key === 'incoming_number')?.value;
    const label = number ? 'СЭД № ' + number : 'ID ' + document.id.slice(0, 8);
    if (!window.confirm([
      'Удалить документ из реестра?', label, document.filename, '',
      'Поля, счета и история операций по этому документу будут удалены. Номер СЭД освободится. Отменить удаление нельзя.',
    ].join('\n'))) return;
    setError('');
    setDeleting(true);
    setPending(true);
    try {
      await deleteReturned(document.id, document.mode);
      onDeleted(document.id);
    } catch (reason) {
      setError(reason.message);
      setDeleting(false);
      setPending(false);
    }
  }

  async function load(event) {
    const file = event.target.files[0];
    event.target.value = '';
    if (!file) return;
    setError('');
    setPending(true);
    try {
      const [scan] = await recognizeDocuments([file], { ...profile, mode: document.mode, document_id: document.id },
        document.layouts, document.source_sha256);
      if (scan.status !== 'processed' || !scan.pages.length) throw new Error(scan.error || 'Нет страниц для просмотра.');
      onOpen(scan, file);
    } catch (reason) {
      setError(reason.message);
      setPending(false);
    }
  }

  return <dialog className="osp-picker" ref={dialog} aria-label="Загрузка оригинала"
    onCancel={event => { event.preventDefault(); if (!pending) onClose(); }}>
    <strong>Загрузите оригинал для исправления</strong>
    <p style={{overflowWrap: 'anywhere'}}>{document.filename}</p>
    <p>Реестр хранит проверенные поля. Для сверки снова выберите исходный файл.</p>
    <p>{document.source_sha256 ? 'Совпадение файла проверим автоматически по SHA-256.'
      : 'У этой записи нет отпечатка файла. Перед сохранением потребуется сверить документ вручную.'}</p>
    {error && <p role="alert">{error}</p>}
    <input hidden ref={input} type="file" accept={ACCEPTED_DOCUMENTS} onChange={load} />
    <div className="registry-actions">
      <button type="button" className="primary" disabled={pending} onClick={() => input.current.click()}>
        <Upload size={15} />{pending && !deleting ? 'Обработка…' : 'Выбрать оригинал'}
      </button>
      <button type="button" className="subtle" disabled={pending} onClick={onClose}>Отмена</button>
    </div>
    <div className="restore-delete">
      <button type="button" className="subtle" disabled={pending} onClick={remove}>
        <Trash2 size={15} />{deleting ? 'Удаление…' : 'Удалить из реестра'}
      </button>
    </div>
  </dialog>;
}
