import React, { useId, useLayoutEffect, useRef, useState } from 'react';
import { Check, ChevronDown, Search } from 'lucide-react';
import { matchingTemplates } from './templateSearch.js';

export default function LetterTemplate({ options, value, disabled, onSelect, label = 'Тип письма' }) {
  const selected = value ?? options[0]?.[0];
  const title = selected === '' ? 'Разные типы писем'
    : options.find(([key]) => key === selected)?.[1] ?? 'Шаблон недоступен. Выберите другой';
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const [index, setIndex] = useState(0);
  const trigger = useRef(null);
  const menu = useRef(null);
  const listId = useId();
  const matches = open ? matchingTemplates(options, query) : [];
  const active = matches[index];

  function close() {
    setOpen(false);
    setQuery('');
    setIndex(0);
  }

  function choose(key) {
    close();
    trigger.current.focus({ preventScroll: true });
    if (key !== selected) onSelect(key);
  }

  useLayoutEffect(() => {
    if (!open) return;
    if (disabled) { close(); return; }
    // Keep the list inside the viewport, including inside the registry dialog.
    function position() {
      const rect = trigger.current.getBoundingClientRect();
      const width = Math.min(Math.max(320, rect.width), window.innerWidth - 20);
      const below = window.innerHeight - rect.bottom;
      const above = below < 300 && rect.top > below;
      Object.assign(menu.current.style, {
        left: Math.max(10, Math.min(rect.left, window.innerWidth - width - 10)) + 'px',
        width: width + 'px',
        top: above ? 'auto' : rect.bottom + 5 + 'px',
        bottom: above ? window.innerHeight - rect.top + 5 + 'px' : 'auto',
        maxHeight: Math.min(370, (above ? rect.top : below) - 16) + 'px',
      });
    }
    if (menu.current.showPopover) {
      menu.current.setAttribute('popover', 'manual');
      menu.current.showPopover();
    }
    position();
    menu.current.querySelector('input').focus({ preventScroll: true });
    window.addEventListener('resize', position);
    window.addEventListener('scroll', position, true);
    return () => {
      window.removeEventListener('resize', position);
      window.removeEventListener('scroll', position, true);
    };
  }, [open, disabled]);

  useLayoutEffect(() => {
    if (open) menu.current.querySelectorAll('[role=option]')[index]?.scrollIntoView({ block: 'nearest' });
  }, [open, index, query]);

  function navigate(event) {
    if (event.key === 'Escape') {
      event.preventDefault();
      event.stopPropagation();
      close();
      trigger.current.focus({ preventScroll: true });
    } else if (event.key === 'Enter' && active) {
      event.preventDefault();
      choose(active[0]);
    } else if (['ArrowDown', 'ArrowUp'].includes(event.key)) {
      event.preventDefault();
      setIndex(Math.max(0, Math.min(matches.length - 1, index + (event.key === 'ArrowDown' ? 1 : -1))));
    }
  }

  return <div className="letter-template" onBlur={event => {
    if (!event.currentTarget.contains(event.relatedTarget)) close();
  }}>
    <span>{label}</span>
    <button type="button" ref={trigger} className="template-trigger" disabled={disabled}
      aria-label={label + ' — ' + title} aria-expanded={open} aria-haspopup="listbox"
      onClick={() => open ? close() : setOpen(true)}>
      <span>{title}</span><ChevronDown size={16} />
    </button>
    {open && <div ref={menu} className="template-menu">
      <label><Search size={16} />
        <input type="search" role="combobox" aria-label="Поиск по названию шаблона"
          placeholder="Поиск по названию" aria-expanded="true" aria-controls={listId}
          aria-activedescendant={active ? listId + '-' + index : undefined}
          value={query} onChange={event => { setQuery(event.target.value); setIndex(0); }}
          onKeyDown={navigate} />
      </label>
      <div id={listId} role="listbox" aria-label={label} onMouseDown={event => event.preventDefault()}>
        {matches.map(([key, name], i) => <div key={key} id={listId + '-' + i}
          role="option" aria-selected={key === selected} data-active={index === i}
          onClick={() => choose(key)}>
          <span>{name}</span>{key === selected && <Check size={16} />}
        </div>)}
      </div>
      {!matches.length && <span role="status">Ничего не найдено</span>}
    </div>}
  </div>;
}
