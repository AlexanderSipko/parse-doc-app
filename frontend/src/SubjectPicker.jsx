import { useRef, useState } from 'react';
import { Check, ChevronDown } from 'lucide-react';

export default function SubjectPicker({ field, options, onFocus, onChange }) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const trigger = useRef(null);
  const words = query.trim().toLowerCase().split(/\s+/);
  const matches = options.filter(item => words.every(word => item.label.toLowerCase().includes(word)));

  function close() {
    setOpen(false);
    setQuery('');
  }

  function choose(value) {
    onChange(value);
    close();
    trigger.current.focus({ preventScroll: true });
  }

  return <div className="subject-picker" onBlur={event => {
    if (!event.currentTarget.contains(event.relatedTarget)) close();
  }} onKeyDown={event => {
    if (event.key === 'Escape') {
      close();
      trigger.current.focus({ preventScroll: true });
    }
  }}>
    <span>{field.label}</span>
    <button type="button" className="subject-trigger" ref={trigger} aria-expanded={open}
      aria-label={field.label + ' — ' + (field.value || 'выберите значение')}
      onFocus={onFocus} onClick={() => open ? close() : setOpen(true)}>
      {field.value || 'Выберите предмет исполнения'}<ChevronDown size={16} />
    </button>
    {open && <div className="subject-menu">
      <input type="search" autoFocus aria-label="Поиск предмета исполнения" placeholder="Поиск по словам"
        value={query} onChange={event => setQuery(event.target.value)} />
      <div className="subject-list" onMouseDown={event => { if (event.target.closest('button')) event.preventDefault(); }}>
        {field.value && <button type="button" onClick={() => choose('')}>Очистить выбор</button>}
        {matches.map(item => <button type="button" key={item.value}
          aria-pressed={item.value === field.value} onClick={() => choose(item.value)}>
          {item.value === field.value && <Check size={15} />}{item.label}
        </button>)}
        {!matches.length && <p>Совпадений нет</p>}
      </div>
    </div>}
  </div>;
}
