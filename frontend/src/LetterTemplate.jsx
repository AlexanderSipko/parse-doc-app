import React from 'react';

export default function LetterTemplate({ options, value, disabled, onSelect, label = 'Тип письма' }) {
  const selected = value ?? options[0]?.[0];
  return <label className="letter-template">
    {label}
    <select value={selected} disabled={disabled} onChange={event => onSelect(event.target.value)}>
      {selected === '' && <option value="" disabled>Разные типы писем</option>}
      {selected && !options.some(([key]) => key === selected) &&
        <option value={selected} disabled>Шаблон недоступен. Выберите другой</option>}
      {options.map(([key, title]) => <option key={key} value={key}>{title}</option>)}
    </select>
  </label>;
}
