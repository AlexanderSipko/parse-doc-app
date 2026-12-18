import { useEffect, useRef, useState } from 'react';
import { BookOpen, Download, Upload } from 'lucide-react';
import { readOsp, ospCsvUrl, uploadOsp } from './accessApi.js';
import OspPicker from './OspPicker.jsx';
import { applyOsp, chooseOsp, ospCode, ospChange } from './osp.js';

export function OspLookup({ row, setResults }) {
  const [picker, setPicker] = useState(false);
  const code = ospCode(row);
  const [error, setError] = useState('');
  const [feedback, setFeedback] = useState('');
  const [retry, setRetry] = useState(0);
  const ready = row.ospLookup?.code === code;
  const valid = /^\d{5}$/.test(code);
  const id = row.document_id;
  useEffect(() => {
    setError('');
    if (!valid || ready) return;
    setFeedback('');
    let cancelled = false;
    readOsp(code).then(({ entry }) => {
      if (cancelled) return;
      setResults(rows => rows.map(item =>
        item.document_id === id ? applyOsp(item, code, entry) : item));
    }).catch(reason => { if (!cancelled) setError(reason.message); });
    return () => { cancelled = true; };
  }, [code, id, valid, ready, retry, setResults]);

  function choose(entry) {
    setPicker(false);
    if (!entry) return;
    setError('');
    setFeedback('ОСП выбрано. Сверьте реквизиты с документом.');
    setResults(rows => rows.map(item => item.document_id === id ? chooseOsp(item, entry) : item));
  }

  return <div className="osp-tools">
    <button className="subtle" type="button" aria-haspopup="dialog" onClick={() => setPicker(true)}>
      <BookOpen size={15} /> Из справочника
    </button>
    {picker && <OspPicker onChoose={choose} />}
    {valid && <small role="status">{error || (ready && ospChange(row) && 'При сохранении потребуется подтвердить изменение общего справочника.') || feedback || (!ready ? 'Поиск ОСП…' : row.ospLookup.entry
      ? 'Код найден. Сверьте названия ССП, ОСП и адрес. Заполните недостающие данные.'
      : 'Новый код. При сохранении реквизиты попадут в справочник.')}</small>}
    {valid && error && <button className="subtle" type="button" onClick={() => setRetry(value => value + 1)}>
      Повторить поиск
    </button>}
  </div>;
}

export default function OspDirectory() {
  const input = useRef(null);
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);

  async function upload(event) {
    const file = event.target.files[0];
    event.target.value = '';
    if (!file || !window.confirm('Загрузить ' + file.name + '? Совпадающие коды будут обновлены для всех сотрудников.')) return;
    setBusy(true);
    setMessage('');
    try {
      const result = await uploadOsp(file);
      setMessage('Добавлено ' + result.added + ' · Обновлено ' + result.updated + ' · Без изменений ' + result.unchanged);
    } catch (error) {
      setMessage(error.message);
    } finally {
      setBusy(false);
    }
  }

  return <details className="admin-create">
    <summary>Справочник ОСП</summary>
    <div className="profile-card">
      <p>CSV в UTF-8 до 5 МБ · <code>osp_code;osp_name;osp_address;ssp_name</code></p>
      <p>Храните код как текст из пяти цифр. Коды, которых нет в файле, сохранятся. Пустое поле ССП или старый CSV из трёх столбцов сохранят прежнее название ССП.</p>
      <div className="osp-tools">
        <a className="subtle" href={ospCsvUrl} download><Download size={15} /> Выгрузить CSV</a>
        <input ref={input} hidden type="file" accept=".csv" onChange={upload} />
        <button type="button" className="subtle" disabled={busy} onClick={() => input.current.click()}>
          <Upload size={15} />{busy ? 'Загрузка…' : 'Обновить из CSV'}
        </button>
        <small role="status">{message}</small>
      </div>
    </div>
  </details>;
}
