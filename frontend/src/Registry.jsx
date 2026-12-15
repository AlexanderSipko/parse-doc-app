import { useEffect, useState } from 'react';
import { ArrowRight, Copy, Download, History, Search } from 'lucide-react';
import LetterTemplate from './LetterTemplate.jsx';
import { selectTemplate, changeBatch, downloadBatch, downloadLetters, exportUrl, readPeople } from './registryApi.js';
import StagePresence from './StagePresence.jsx';
import './registry.css';

const columns = [
  {
    id: 'transfer', grant: 'enter', title: 'Внесение в приложение', statuses: ['verified'],
    hint: 'Перенесите реквизиты в приложение и отметьте внесение.',
  },
  {
    id: 'control', grant: 'check', title: 'Второй контроль', statuses: ['entered', 'returned'],
    hint: 'Сверьте реквизиты с приложением. Если они совпадают, передайте документ в печать.',
  },
  {
    id: 'letters', grant: 'print', title: 'Печать', statuses: ['checked'],
    hint: 'В карточке — письмо Word. ZIP включает всю колонку, независимо от поиска и отметок.',
  },
  {
    id: 'history', grant: 'history', title: 'История', statuses: ['printed'],
    hint: 'Здесь остаются документы с отметкой о печати.',
  },
];

const statuses = {
  verified: 'Ожидает внесения',
  entered: 'Внесён в приложение',
  checked: 'Готов к печати',
  returned: 'На исправлении',
  printed: 'Напечатано',
};

const nextActions = {
  verified: { action: 'enter', grant: 'enter', label: 'Внесено в приложение' },
  entered: { action: 'check', grant: 'check', label: 'Сверено · передать в печать' },
  checked: { action: 'print', grant: 'print', label: 'Письмо напечатано' },
};

const previousActions = {
  verified: { action: 'back_to_verification', grant: 'enter', label: 'Вернуть на верификацию' },
  entered: { action: 'back_to_transfer', grant: 'check', label: 'Вернуть во внесение' },
  checked: { action: 'back_to_control', grant: 'print', label: 'Вернуть на второй контроль' },
  printed: { action: 'back_to_print', grant: 'print', label: 'Вернуть в печать' },
};

function ReadOnlyFields({ document, onCopy }) {
  const fields = [
    ...document.fields,
    ...document.accounts.flatMap((account, index) => account.fields
      .map(field => ({ ...field, key: `account-${index}-${field.key}`, label: `Счёт ${index + 1} · ${field.label}` }))),
  ].filter(field => field.value);

  return <dl className="registry-values">
    {fields.map(field => <div key={field.key}>
      <dt>{field.label}</dt>
      <dd><span>{field.value}</span>{onCopy && <button type="button" className="subtle"
        title="Копировать" aria-label={`Копировать: ${field.label}`}
        onClick={() => onCopy(field.value)}><Copy size={14} /></button>}</dd>
    </div>)}
  </dl>;
}

function valueOf(document, key) {
  return document.fields.find(field => field.key === key)?.value || '';
}

function groupPeople(cards) {
  const groups = new Map();
  for (const {person, document} of cards) {
    if (!groups.has(person.id)) groups.set(person.id, { person, documents: [] });
    groups.get(person.id).documents.push(document);
  }
  return [...groups.values()];
}

function previousAction(document) {
  if (document.mode === 1 && document.status === 'checked') {
    return { ...previousActions.checked, label: 'Вернуть на исправление' };
  }
  return previousActions[document.status];
}

function DocumentCard({ templates, onSelectTemplate, person, document, stage, busy, grants, onChange, onEdit, onCopy, onLetter }) {
  const next = nextActions[document.status];
  const previous = previousAction(document);
  const canExport = grants.includes(stage === 'history' ? 'print' : columns.find(column => column.id === stage).grant);
  const canAdvance = next && grants.includes(next.grant);
  const canReturn = previous && grants.includes(previous.grant);

  return <details className="registry-document">
    <summary>
      <strong>№ {valueOf(document, 'resolution_number') || '—'} · {valueOf(document, 'resolution_date')}</strong>
      <small>В{document.mode} · {valueOf(document, 'incoming_number') ? 'СЭД № ' + valueOf(document, 'incoming_number') : 'ID ' + document.id.slice(0, 8)} · {valueOf(document, 'enforcement_amount')} ₽</small>
      {valueOf(document, 'client_full_name') !== person.name && <small>В документе: {valueOf(document, 'client_full_name')}</small>}
      <span>{document.filename}</span>
      {document.proceeding_number && <small>ИП {document.proceeding_number}</small>}
      <small className={document.status === 'checked' ? 'registry-ready' : undefined}>{statuses[document.status]}</small>
    </summary>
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
        onClick={() => onEdit(person, document)}>Открыть для исправления</button>}
      {canExport && <a className="subtle" href={exportUrl(stage, document.id)}>
        <Download size={14} /> {stage === 'letters' ? 'Excel для письма' : 'Excel документа'}
      </a>}
    </div>
    <p>{statuses[document.status]}{person.inn ? ` · ИНН ${person.inn}` : ''}</p>
    {document.status === 'checked' && canAdvance && <p>После фактической печати нажмите «Письмо напечатано».</p>}
    <ReadOnlyFields document={document} onCopy={grants.includes(columns.find(column => column.id === stage).grant) ? onCopy : null} />
  </details>;
}

export default function Registry({ onTemplate, onEdit, profile, stageCounts }) {
  const [people, setPeople] = useState([]);
  const [selected, setSelected] = useState([]);
  useEffect(() => setSelected([]), [profile.grants]);
  const [query, setQuery] = useState('');
  const [pending, setPending] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [message, setMessage] = useState('');
  const [notice, setNotice] = useState('');
  const [showHistory, setShowHistory] = useState(false);
  const [history, setHistory] = useState([]);
  const [historyLoaded, setHistoryLoaded] = useState(false);
  const [historyError, setHistoryError] = useState('');
  const [historyRevision, setHistoryRevision] = useState(0);

  useEffect(() => {
    if (!showHistory) return;
    let live = true;
    readPeople('history').then(data => {
      if (live) setHistory(data);
    }).catch(error => {
      if (live) setHistoryError(error.message);
    }).finally(() => {
      if (live) setHistoryLoaded(true);
    });
    return () => { live = false; };
  }, [showHistory, historyRevision]);

  function reloadHistory() {
    if (!showHistory) return;
    setHistoryLoaded(false);
    setHistoryError('');
    setHistoryRevision(value => value + 1);
  }

  function toggleHistory() {
    setSelected([]);
    setHistory([]);
    setHistoryLoaded(false);
    setHistoryError('');
    setShowHistory(value => !value);
  }

  useEffect(() => {
    let live = true;
    readPeople().then(data => { if (live) setPeople(data); })
      .catch(error => { if (live) setMessage(error.message); })
      .finally(() => { if (live) setLoaded(true); });
    return () => { live = false; };
  }, []);

  async function refresh() {
    if (pending) return;
    setPending(true);
    try {
      setSelected([]);
      setPeople(await readPeople());
      reloadHistory();
      setMessage('');
      setNotice('');
    } catch (error) {
      setNotice(error.message);
    } finally {
      setPending(false);
    }
  }

  async function change(documents, action, label) {
    if (pending) return;
    const ids = documents.map(document => document.id);
    if (label && !window.confirm(label + '? Документов к изменению — ' + ids.length)) return;
    setPending(true);
    setNotice('');
    setMessage('');
    try {
      await changeBatch(ids, action);
      setMessage('Статус изменён. Документов — ' + ids.length);
    } catch (error) {
      setNotice(error.message);
    }
    setSelected([]);
    reloadHistory();
    try {
      setPeople(await readPeople());
    } catch {
      setNotice('Не удалось обновить реестр. Обновите список перед дальнейшей работой.');
    } finally {
      setPending(false);
    }
  }

  async function saveTemplate(id, key) {
    setPending(true);
    setNotice('');
    setMessage('');
    try {
      await selectTemplate(id, key);
      setPeople(rows => rows.map(person => ({
        ...person, documents: person.documents.map(doc => doc.id === id ? { ...doc, template_key: key } : doc),
      })));
      onTemplate(id, key);
      setMessage('Шаблон письма сохранён.');
    } catch (error) {
      setNotice(error.message);
    } finally {
      setPending(false);
    }
  }

  async function exportLetters(id, template) {
    setPending(true);
    setNotice('');
    setMessage('');
    try {
      await downloadLetters(id, template);
      setMessage((id ? 'Письмо Word сформировано.' : 'Архив писем сформирован.') + ' Статус не изменён.');
    } catch (error) {
      setNotice(error.message);
    } finally {
      setPending(false);
    }
  }

  async function exportCards(stage, docs) {
    setPending(true);
    setNotice('');
    try {
      await downloadBatch(stage, docs.map(doc => doc.id));
      setMessage('Excel сформирован. Статус документов не изменился.');
    } catch (error) {
      setNotice(error.message);
    } finally {
      setPending(false);
    }
  }

  function toggle(docs, checked) {
    const ids = docs.map(doc => doc.id);
    const stage = columns.find(column => column.statuses.includes(docs[0].status));
    const visible = stage.id === 'history' ? historyRows : rows;
    const allowed = new Set(visible.filter(row => stage.statuses.includes(row.document.status)).map(row => row.document.id));
    setSelected(previous => checked
      ? [...new Set([...previous.filter(id => allowed.has(id)), ...ids])]
      : previous.filter(id => !ids.includes(id)));
  }

  async function copy(value) {
    try {
      await navigator.clipboard.writeText(value);
      setMessage('Скопировано');
    } catch {
      setMessage('Автокопирование недоступно. Выделите и скопируйте значение вручную.');
    }
  }

  const search = query.trim().toLocaleLowerCase('ru');
  function matchingRows(source) {
    return source.flatMap(person => person.documents.map(document => ({ person, document })))
      .filter(({ person, document }) => [person.name, person.inn, document.filename, document.proceeding_number,
        document.id, valueOf(document, 'incoming_number'), valueOf(document, 'resolution_number'), valueOf(document, 'client_full_name')]
        .some(value => String(value ?? '').toLocaleLowerCase('ru').includes(search)));
  }
  const rows = matchingRows(people);
  const historyRows = showHistory ? matchingRows(history) : [];
  const corrections = rows.filter(({document}) => document.mode === 1 && document.status === 'returned');
  const visibleColumns = showHistory ? columns : columns.filter(column => column.id !== 'history');

  return <main className="registry">
    <div className="registry-heading">
      <h1>Реестр документов</h1>
      <div className="registry-actions">
        <button type="button" className="subtle" disabled={pending || !loaded} onClick={refresh}>Обновить страницу</button>
        <button type="button" className="subtle" disabled={pending} aria-expanded={showHistory}
          aria-controls={showHistory ? 'registry-history' : undefined} onClick={toggleHistory}>
          <History size={15} />{showHistory ? 'Скрыть историю' : 'Показать историю'}
        </button>
      </div>
    </div>
    <label className="registry-search"><Search size={17} />
      <input aria-label="Поиск по реестру" placeholder="ФИО, организация, ИНН, № постановления, ИП, № СЭД или файл"
        value={query} onChange={event => { setSelected([]); setQuery(event.target.value); }} />
    </label>
    {message && <p role="status" className="registry-message">{message}</p>}
    {notice && <div className="registry-notice" role="alert">
      <span>{notice}</span><button type="button" className="subtle" onClick={() => setNotice('')}>Закрыть</button>
    </div>}
    {corrections.length > 0 && <details className="direct-corrections" open>
      <summary>Верификация 1 · на исправлении ({corrections.length})</summary>
      {corrections.map(({person, document}) => <div key={document.id} className="registry-actions">
        <strong>{person.name}</strong><span>{document.filename} · № {valueOf(document, 'resolution_number')}</span>
        {profile.grants.includes('verify1') && <button className="subtle" disabled={pending}
          onClick={() => onEdit(person, document)}>Открыть для исправления</button>}
      </div>)}
    </details>}
    <div className={`registry-board${showHistory ? ' with-history' : ''}`}>
      {visibleColumns.map(column => {
        const isHistory = column.id === 'history';
        const ready = isHistory ? historyLoaded : loaded;
        const cards = (isHistory ? historyRows : rows).filter(({ document }) => column.statuses.includes(document.status) && !(document.mode === 1 && document.status === 'returned'));
        const allowed = profile.grants.includes(isHistory ? 'print' : column.grant);
        const groups = groupPeople(cards);
        const documents = cards.map(card => card.document);
        const picked = documents.filter(doc => selected.includes(doc.id));
        const targets = picked.length ? picked : documents;
        const status = picked[0]?.status;
        const sameStatus = picked.every(doc => doc.status === status);
        const back = picked.length && picked.every(doc => doc.mode === picked[0].mode)
          ? previousAction(picked[0]) : status === 'checked' ? null : previousActions[status];
        const actions = sameStatus ? [nextActions[status], back,
          status === 'entered' && { action: 'return', grant: 'check', label: 'На исправление' }]
          .filter(item => item && profile.grants.includes(item.grant)) : [];
        return <section className="registry-column" id={`registry-${column.id}`} key={column.id} aria-label={column.title}>
          <div className="registry-column-heading">
            <h2>{column.title} <small>{cards.length}</small></h2>
            {allowed && <button className="subtle" disabled={pending || !ready || !targets.length || targets.length > 500}
              onClick={() => exportCards(column.id, targets)}>
              <Download size={14} /> {column.id === 'letters' ? 'Excel для писем' : 'Excel'} · {targets.length}
            </button>}
          </div>
          {column.id === 'letters' && profile.grants.includes('print') &&
            <button type="button" className="subtle all-letters" disabled={pending || !ready ||
              !people.some(person => person.documents.some(doc => doc.status === 'checked'))}
              onClick={() => exportLetters()}>
              <Download size={15} /> Выгрузить все письма · ZIP
            </button>}
          <StagePresence counts={stageCounts?.[column.grant]} viewing={column.id === 'history'} />
          <p className="registry-column-hint">{allowed ? column.hint : 'Только просмотр'}</p>
          {allowed && cards.length > 0 && <div className="batch-toolbar">
            <label><input type="checkbox" disabled={!allowed || pending || !ready}
              checked={picked.length === documents.length}
              onChange={event => toggle(documents, event.target.checked)} />
              {picked.length ? 'Выбрано ' + picked.length + ' из ' + cards.length : 'Выбрать все видимые'}</label>
            {picked.length > 0 && <button className="subtle" disabled={pending} onClick={() => toggle(documents, false)}>Снять</button>}
            {targets.length > 500 && <small>Выберите до 500 документов или уточните поиск.</small>}
            {!sameStatus && <small>Для смены статуса выберите документы одного статуса.</small>}
            {actions.map(item => <button key={item.action} className="subtle"
              disabled={pending || !ready || picked.length > 500}
              onClick={() => change(picked, item.action, item.label)}>{item.label} · {picked.length}</button>)}
          </div>}
          <div className="registry-column-cards">
            {isHistory && historyError && <p role="alert">{historyError}</p>}
            {!cards.length && !(isHistory && historyError) && <p>{ready ? 'Нет документов' : 'Загружаем…'}</p>}
            {groups.map(({ person, documents }) => <div className="person-group" key={person.id}>
              <label className="person-heading">
                <input type="checkbox" disabled={!allowed || pending || !ready}
                  checked={allowed && documents.every(doc => selected.includes(doc.id))}
                  onChange={event => toggle(documents, event.target.checked)} />
                <strong>{person.name}</strong><span>· {documents.length}</span>
                {person.inn && <small>ИНН {person.inn}</small>}
              </label>
              {documents.map(document => <div className="group-document" key={document.id}>
                <input type="checkbox" disabled={!allowed || pending || !ready} aria-label={'Выбрать ' + document.filename}
                  checked={allowed && selected.includes(document.id)} onChange={event => toggle([document], event.target.checked)} />
                <DocumentCard templates={profile.letter_templates} onSelectTemplate={saveTemplate} person={person} document={document} stage={column.id} busy={pending || !ready}
                  grants={profile.grants} onChange={(doc, action) => change([doc], action)}
                  onEdit={onEdit} onCopy={copy} onLetter={exportLetters} />
              </div>)}
            </div>)}
          </div>
        </section>;
      })}
    </div>
  </main>;
}
