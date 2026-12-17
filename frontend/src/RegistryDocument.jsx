import { useEffect, useRef } from 'react';
import { ArrowRight, ChevronRight, Copy, Download, X } from 'lucide-react';
import { groupedAccount } from './accountDisplay.js';
import { modeTitle } from './verificationModes.js';
import { reviewSections } from './reviewSchema.js';
import { columns, nextActions, previousAction, statuses, registryDate, valueOf } from './registryWorkflow.js';
import { exportUrl } from './registryApi.js';
import LetterTemplate from './LetterTemplate.jsx';

const money = new Intl.NumberFormat('ru-RU', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

function registrationDate(document) {
  const date = valueOf(document, 'incoming_date');
  return date ? ' от ' + registryDate(date) : '';
}

export function DocumentCard({ document, onOpen }) {
  const number = valueOf(document, 'incoming_number');
  const date = valueOf(document, 'resolution_date');
  const amount = valueOf(document, 'enforcement_amount');
  return <button type="button" className="request-card" aria-haspopup="dialog" onClick={onOpen}>
    <span className="request-top">
      <strong>{number ? 'СЭД № ' + number + registrationDate(document) : document.filename}</strong>
      <ChevronRight size={16} aria-hidden="true" />
    </span>
    <span>№ {valueOf(document, 'resolution_number') || '—'}{date && ' от ' + registryDate(date)}</span>
    <span className="request-top">
      <small data-status={document.status}>{statuses[document.status]}</small>
      {amount && <b>{money.format(Number(amount))} ₽</b>}
    </span>
  </button>;
}

function ReadOnlyFields({ document, onCopy }) {
  const groups = reviewSections.map(section => ({
    title: section.title,
    fields: document.fields.filter(field => section.fields.some(item => item.key === field.key))
      .map(field => section.fields.some(item => item.key === field.key && item.type === 'date')
        ? { ...field, value: registryDate(field.value) } : field),
  }));
  groups.push({ title: 'Счета должника', fields: document.accounts.flatMap((account, index) =>
    account.fields.map(field => ({
      ...field,
      key: 'account-' + index + field.key,
      label: 'Счёт ' + (index + 1),
      closed: account.closed,
      closedDate: registryDate(account.closed_date),
      groups: groupedAccount(field.value).split(' '),
    }))) });
  return groups.map(({ title, fields }) => fields.length > 0 && <section key={title}>
    <h3>{title}</h3>
    <dl className="registry-values">
      {fields.map(field => <div key={field.key} className={field.closed ? 'closed-account' : undefined}>
        <dt>{field.label}{field.closed && <strong> · закрыт {field.closedDate}</strong>}</dt>
        <dd><span>{field.groups && field.value
          ? field.groups.map((digits, i) => <span className="account-digits" key={i}>{digits}</span>)
          : field.value || '—'}</span>{onCopy && field.value && <button type="button" className="subtle"
          title="Копировать" aria-label={'Копировать ' + field.label}
          onClick={() => onCopy(field.value)}><Copy size={15} /></button>}</dd>
      </div>)}
    </dl>
  </section>);
}

export function DocumentDialog({ onClose, message, notice, templates, onSelectTemplate, person, document, stage, busy, grants, onChange, onEdit, onCopy, onLetter }) {
  const next = nextActions[document.status];
  const previous = previousAction(document);
  const canExport = grants.includes(stage === 'history' ? 'print' : columns.find(column => column.id === stage).grant);
  const canAdvance = next && grants.includes(next.grant);
  const canReturn = previous && grants.includes(previous.grant);

  const dialog = useRef(null);
  useEffect(() => {
    const node = dialog.current;
    node.showModal();
    return () => node.close();
  }, []);

  return <dialog ref={dialog} className="request-dialog" aria-labelledby="request-title"
    onCancel={event => { event.preventDefault(); onClose(); }}>
    <div className="request-head">
      <div>
        <p>{modeTitle(document.mode)} · {statuses[document.status]}</p>
        <h2 id="request-title">{valueOf(document, 'client_full_name') || person.name}</h2>
        <p>СЭД № {valueOf(document, 'incoming_number') || '—'}{registrationDate(document)} · {document.filename}</p>
      </div>
      <button type="button" className="subtle" aria-label="Закрыть карточку" onClick={onClose}><X size={20} /></button>
    </div>
    <div className="request-actions">
    {stage === 'letters' && grants.includes('print') &&
      <LetterTemplate options={templates} value={document.template_key} disabled={busy}
        onSelect={key => onSelectTemplate(document.id, key)} />}
    {(stage === 'history' || (stage === 'letters' && !grants.includes('print'))) &&
      <p>Шаблон · {templates.find(([key]) => key === document.template_key)?.[1] ?? document.template_key}</p>}
    <div className="registry-actions">
      {stage === 'letters' && grants.includes('print') &&
        <button type="button" className="subtle" disabled={busy} onClick={() => onLetter(document.id, document.template_key)}>
          <Download size={14} /> Выгрузить письмо · Word
        </button>}
      {canAdvance && <button type="button" className="primary" disabled={busy}
        onClick={() => onChange(document, next.action)}>{next.label}<ArrowRight size={14} /></button>}
      {canReturn && <button type="button" className="subtle" disabled={busy}
        onClick={() => onChange(document, previous.action)}>{previous.label}</button>}
      {document.status === 'entered' && grants.includes('check') && <button type="button" className="subtle" disabled={busy}
        onClick={() => onChange(document, 'return')}>Вернуть на исправление</button>}
      {document.status === 'returned' && grants.includes(document.mode === 1 ? 'verify1' : 'verify') && <button type="button" className="subtle"
        onClick={() => { onClose(); onEdit(person, document); }}>Открыть для исправления</button>}
      {canExport && <a className="subtle" href={exportUrl(stage, document.id)}>
        <Download size={14} /> {stage === 'letters' ? 'Excel для письма' : 'Excel документа'}
      </a>}
    </div>
      {notice ? <p role="alert">{notice}</p> : <p role="status">{message ||
        (document.status === 'checked' && canAdvance ? 'Отметьте печать после того, как распечатаете письмо.' : '')}</p>}
    </div>
    <div className="request-body" tabIndex={0}>
      <ReadOnlyFields document={document} onCopy={grants.includes(columns.find(column => column.id === stage).grant) ? onCopy : null} />
    </div>
  </dialog>;
}
