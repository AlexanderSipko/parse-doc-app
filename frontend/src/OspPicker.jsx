import { useEffect, useRef, useState } from 'react';
import { Search, X } from 'lucide-react';
import { searchOsp } from './accessApi.js';

export default function OspPicker({ onChoose }) {
  const dialog = useRef(null);
  const [query, setQuery] = useState('');
  const [offset, setOffset] = useState(0);
  const [result, setResult] = useState(null);

  useEffect(() => {
    const node = dialog.current;
    node.showModal();
    return () => node.close();
  }, []);

  useEffect(() => {
    let cancelled = false;
    const timer = setTimeout(async () => {
      try {
        const data = await searchOsp(query, offset);
        if (!cancelled) setResult(data);
      } catch (error) {
        if (!cancelled) setResult({ error: error.message });
      }
    }, 180);
    return () => { cancelled = true; clearTimeout(timer); };
  }, [query, offset]);

  function changePage(next, text = query) {
    setResult(null);
    setOffset(next);
    setQuery(text);
  }

  return <dialog ref={dialog} className="osp-picker" aria-label="Выбор ОСП"
    onCancel={event => { event.preventDefault(); onChoose(null); }}>
    <div className="osp-picker-heading">
      <strong>Выбрать ОСП</strong>
      <button type="button" className="subtle" aria-label="Закрыть" onClick={() => onChoose(null)}><X size={16} /></button>
    </div>
    <label className="registry-search"><Search size={16} />
      <input autoFocus type="search" maxLength={100} aria-label="Код, название ОСП или ССП"
        placeholder="Код, название ОСП или ССП" value={query} onChange={event => changePage(0, event.target.value)} />
    </label>
    {!result && <p role="status">Поиск…</p>}
    {result?.error && <p role="alert">{result.error}</p>}
    {result?.items?.length === 0 && <p role="status">{query.trim() ? 'Совпадений нет. Попробуйте часть названия.' : 'Справочник пока пуст.'}</p>}
    <div className="osp-options" key={offset}>
      {result?.items?.map(entry => <button key={entry.code} type="button" onClick={() => onChoose(entry)}>
        <b>{entry.code}</b><span>{entry.ssp_name && <small>{entry.ssp_name}</small>}{entry.name}<small>{entry.address}</small></span>
      </button>)}
    </div>
    {result?.items && (offset > 0 || result.more) && <div className="osp-picker-heading">
      <button type="button" className="subtle" disabled={!offset} onClick={() => changePage(offset - 20)}>Назад</button>
      <small>{offset + 1}–{offset + result.items.length}</small>
      <button type="button" className="subtle" disabled={!result.more} onClick={() => changePage(offset + result.items.length)}>Далее</button>
    </div>}
  </dialog>;
}
