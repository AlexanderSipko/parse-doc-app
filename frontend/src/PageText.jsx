import { useEffect, useId, useMemo, useRef, useState } from 'react';
import { ChevronDown, ChevronUp, Search, TextSelect } from 'lucide-react';

function pageText(words) {
  const lines = [];
  let previous;
  for (const { text, bbox } of words) {
    if (!text) continue;
    // Keep the reading order from OCR and use word boxes to recover line breaks.
    const sameLine = previous && bbox &&
      Math.abs(bbox.y + bbox.height / 2 - previous.y - previous.height / 2)
        <= Math.max(bbox.height, previous.height) * 0.55 &&
      bbox.x >= previous.x;
    if (!lines.length || (previous && bbox && !sameLine)) lines.push([]);
    lines.at(-1).push(text);
    previous = bbox;
  }
  return lines.map(line => line.join(' ')).join('\n');
}

export default function PageText({ page }) {
  const id = useId();
  const activeMatch = useRef(null);
  const textBox = useRef(null);
  const [query, setQuery] = useState('');
  const [selected, setSelected] = useState(0);
  const text = useMemo(() => pageText(page.words ?? []), [page.words]);
  const matches = useMemo(() => {
    const term = query.trim();
    if (!term) return [];
    const literal = term.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    return [...text.matchAll(new RegExp(literal, 'giu'))];
  }, [query, text]);

  useEffect(() => {
    const box = textBox.current;
    const mark = activeMatch.current;
    if (!box || !mark) return;
    const viewport = box.getBoundingClientRect();
    const result = mark.getBoundingClientRect();
    if (result.top < viewport.top || result.bottom > viewport.bottom) {
      box.scrollTop += result.top - viewport.top - box.clientHeight / 3;
    }
  }, [matches, selected]);

  if (!text) return null;

  function go(direction) {
    if (matches.length) setSelected(index => (index + direction + matches.length) % matches.length);
  }

  let cursor = 0;
  const highlighted = matches.map((match, index) => {
    const start = match.index;
    const before = text.slice(cursor, start);
    cursor = start + match[0].length;
    return <span key={start}>{before}<mark
      ref={index === selected ? activeMatch : null}
      className={index === selected ? 'current-match' : undefined}>{match[0]}</mark></span>;
  });

  return <details className="page-text">
    <summary><TextSelect size={14} aria-hidden="true" /> Текст страницы</summary>
    <div className="page-text-search">
      <label className="page-text-search-input">
        <Search size={15} aria-hidden="true" />
        <input type="search" value={query} placeholder="Найти в тексте страницы"
          aria-label="Поиск в тексте страницы" aria-controls={id}
          onChange={event => { setQuery(event.target.value); setSelected(0); }}
          onKeyDown={event => {
            if (event.key !== 'Enter') return;
            event.preventDefault();
            go(event.shiftKey ? -1 : 1);
          }} />
      </label>
      {query.trim() && <span role="status" className="page-text-match-count">
        {matches.length ? `${selected + 1} из ${matches.length}` : 'Нет совпадений'}
      </span>}
      <button type="button" className="subtle" aria-label="Предыдущее совпадение"
        disabled={!matches.length} onClick={() => go(-1)}><ChevronUp size={15} /></button>
      <button type="button" className="subtle" aria-label="Следующее совпадение"
        disabled={!matches.length} onClick={() => go(1)}><ChevronDown size={15} /></button>
    </div>
    <p>Выделите фрагмент и скопируйте. Проверьте его по оригиналу.</p>
    <div id={id} ref={textBox} className="page-text-corpus" tabIndex={0} aria-label="Распознанный текст страницы">
      {highlighted}{text.slice(cursor)}
    </div>
  </details>;
}
