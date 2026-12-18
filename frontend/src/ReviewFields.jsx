import AccountInput from './AccountInput.jsx';
import SubjectPicker from './SubjectPicker.jsx';
import React, { useState } from 'react';
import { Check, ClipboardCheck, Eye, EyeOff, Trash2 } from 'lucide-react';
import { editField, getFieldMask, todayMoscow } from './reviewSchema.js';

export function canConfirmField(field) {
  const value = String(field?.value ?? '').trim();
  if (field.optional && !value) return true;
  return value !== '' && (getFieldMask(field)?.matches(value) ?? true);
}

export function BlockSummary({ title, fields, onConfirm }) {
  const ready = fields.length > 0 && fields.every(canConfirmField);
  const verified = ready && fields.every(field => field.verified || (field.optional && !field.value));
  const hint = !ready ? 'Заполните обязательные поля блока и исправьте формат'
    : verified ? 'Блок проверен' : 'Подтвердить весь блок';
  return <summary>
    {title}
    <button type="button" className="block-confirm" disabled={!ready || verified}
      aria-label={`${title}. ${hint}`} title={hint}
      onClick={event => {
        event.preventDefault();
        event.stopPropagation();
        onConfirm(fields);
      }}>{verified ? <Check size={14} aria-hidden="true" /> : <ClipboardCheck size={14} aria-hidden="true" />}</button>
  </summary>;
}

export function groupFieldRows(fields) {
  const rows = [];
  for (const field of fields) {
    const previous = rows.at(-1);
    if (field.row && previous?.[0].row === field.row) previous.push(field);
    else rows.push([field]);
  }
  return rows;
}

export function Field({ field, options = [], active, onFocus, onChange, onConfirm, onShowSource }) {
  const conflicts = field.regions?.flatMap(region => region.digit_conflicts ?? []) ?? [];
  const sourceChanged = String(field.value ?? '').trim() !== String(field.extracted_value ?? '').trim();
  const SourceIcon = sourceChanged ? EyeOff : Eye;
  const sourceHint = sourceChanged ? 'Значение изменено. Показать исходный фрагмент' : 'Показать исходный фрагмент';
  const hasValue = String(field.value ?? '').trim() !== '';
  const canEdit = field.type !== 'select' || options.length > 0;
  const valueOrigin = hasValue ? (field.status === 'corrected' ? 'manual' : 'extracted') : canEdit ? 'empty' : 'unavailable';

  const mask = getFieldMask(field);
  const validOption = field.type !== 'select' || options.some(option => option.value === field.value);
  const invalid = hasValue && (!validOption || Boolean(mask && !mask.matches(String(field.value).trim())));
  const verified = hasValue && !invalid && field.verified;

  const color = field.optional && !hasValue ? 'optional' : invalid || (!hasValue && field.status === 'corrected') ? 'incomplete'
    : verified ? 'verified' : valueOrigin;
  const confidence = field.status === 'directory' ? ' · Справочник'
    : valueOrigin === 'extracted' && Number.isFinite(field.confidence)
      ? ` · OCR ${Math.round(field.confidence * 100)}%` : '';
  const feedback = field.type === 'select' && !hasValue && field.extracted_value
    ? 'В тексте: ' + field.extracted_value + '. Выберите значение из списка'
    : !hasValue ? (field.optional ? 'Необязательно' : 'Не заполнено')
    : invalid ? `Неверный формат${mask ? `: ${mask.hint}` : ''}`
    : verified ? `Проверено${confidence}` : `Требует проверки${confidence}`;

  return <div className={`field ${active ? 'active' : ''}`} data-origin={color}>
      {verified && <span className="field-confirmed" aria-label="ОК"><Check size={14} aria-hidden="true" /></span>}
      {hasValue && !verified && !invalid && valueOrigin === 'extracted' && <button type="button" className="field-confirm"
        aria-label={`Подтвердить: ${field.label}`} title="Подтвердить значение" onClick={onConfirm}><ClipboardCheck size={14} aria-hidden="true" /></button>}
    {field.type === 'decimal' ? <AmountInput field={field} onFocus={onFocus} onChange={onChange} />
      : field.type === 'select' ? <SubjectPicker field={field} options={options} onFocus={onFocus} onChange={onChange} />
      : <label onClick={onFocus}>
        <span>{field.label}</span>
        {['ssp_name', 'osp_name', 'osp_address'].includes(field.key) ? <textarea className="osp-name" rows={field.key === 'ssp_name' ? 2 : 4}
          maxLength={1024}
          value={field.value ?? ''} onFocus={onFocus} onChange={event => onChange(event.target.value)} />
          : field.key === 'account_number' ? <AccountInput value={field.value} onFocus={onFocus}
            onChange={onChange} aria-invalid={invalid} placeholder={mask?.format} />
          : <input type={field.type === 'date' ? 'date' : 'text'}
          max={field.key === 'incoming_date' ? todayMoscow() : undefined}
          placeholder={mask?.format}
          inputMode={mask?.inputMode ?? (field.type === 'decimal' ? 'decimal' : undefined)}
          aria-invalid={invalid}
          value={field.value ?? ''} onFocus={onFocus} onChange={event => onChange(event.target.value)} />}
    </label>}
    {!verified && conflicts.length > 0 && <button type="button" className="digit-conflict" onClick={onShowSource}>
      Сверьте 6 и 8 со сканом
      {conflicts.map(({ text, alternative, positions }, index) => <span key={index}>
        {[text, alternative].map(value => <code key={value}>{Array.from(value, (char, i) =>
          positions.includes(i) ? <mark key={i}>{char}</mark> : char)}</code>)}
      </span>)}
    </button>}
    <div className="field-feedback">
      {field.regions?.length > 0 && <button type="button" className="field-source"
        aria-label={`${sourceHint}: ${field.label}`} title={sourceHint}
        onClick={onShowSource}><SourceIcon size={14} aria-hidden="true" /></button>}
      <small className={!hasValue || invalid || !verified ? 'warn' : ''}>{feedback}</small>
    </div>
  </div>;
}

function normalizeAmount(value) {
  const compact = value.replace(/\s/g, '').replace(',', '.');
  if (!compact) return '';
  const match = compact.match(/^([0-9]+)(?:\.([0-9]{0,2}))?$/);
  return match ? `${match[1]}.${(match[2] ?? '').padEnd(2, '0')}` : null;
}

function formatAmount(value) {
  const text = String(value ?? '');
  if (!/^[0-9]+\.[0-9]{2}$/.test(text)) return text;
  const [whole, cents] = text.split('.');
  return `${whole.replace(/\B(?=(\d{3})+(?!\d))/g, ' ')},${cents}`;
}

function AmountInput({ field, onFocus, onChange }) {
  const [draft, setDraft] = useState(null);

  // Keep exactly what was typed until blur. Store valid values as decimal strings.
  function change(event) {
    const text = event.target.value;
    setDraft(text);
    onChange(normalizeAmount(text) ?? text);
  }

  function focus() {
    const value = String(field.value ?? '');
    setDraft(/^[0-9]+\.[0-9]{2}$/.test(value)
      ? value.replace(/\.00$/, '').replace('.', ',')
      : value);
    onFocus();
  }

  return <label className="amount-field">
    <span>{field.label}</span>
    <input inputMode="decimal" value={draft ?? formatAmount(field.value)} placeholder="0,00"
      onFocus={focus} onBlur={() => setDraft(null)} onChange={change} />
  </label>;
}

export function AccountCard({ account, index, active, onActivate, onChange, onDelete, onShowSource }) {
  function editNumber(index, change) {
    onChange(current => ({
      ...current, fields: current.fields.map((field, i) => i === index ? change(field) : field),
    }));
  }

  return <div className="account">
    <div className="account-state">
      <b>Счёт {index + 1}</b>
      <label><input type="checkbox" checked={Boolean(account.closed)} onChange={event => {
        const closed = event.target.checked;
        onChange(current => ({ ...current, closed, closed_date: null }));
      }} /> Счёт закрыт</label>
    </div>
    {account.closed && <label className="closure-date">Дата закрытия (необязательно)
      <input type="date" value={account.closed_date ?? ''} onChange={event => {
        const date = event.target.value || null;
        onChange(current => ({ ...current, closed_date: date }));
      }} />
    </label>}
    {account.fields.map((field, i) => <Field key={`${field.key}-${i}`} field={field} active={active === `${field.key}-${index}`} onFocus={() => onActivate(`${field.key}-${index}`)} onShowSource={() => onShowSource(`${field.key}-${index}`)} onChange={value => editNumber(i, item => editField(item, value))}
      onConfirm={() => editNumber(i, item => ({ ...item, verified: true }))} />)}
    <button className="delete" onClick={onDelete}><Trash2 size={14} /> Удалить счёт</button>
  </div>;
}
