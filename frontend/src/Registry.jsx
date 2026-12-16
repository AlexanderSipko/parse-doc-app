import { useEffect, useState } from 'react';
import { Download, History, Search } from 'lucide-react';
import { modeTitle } from './verificationModes.js';
import LetterTemplate from './LetterTemplate.jsx';
import { selectTemplates, selectTemplate, changeBatch, downloadBatch, downloadLetters, readPeople } from './registryApi.js';
import StagePresence from './StagePresence.jsx';
import './registry.css';

import { columns, nextActions, previousAction, previousActions, registryDate, matchesIncoming, valueOf } from './registryWorkflow.js';
import { DocumentCard, DocumentDialog } from './RegistryDocument.jsx';

function groupPeople(cards) {
  const groups = new Map();
  for (const {person, document} of cards) {
    if (!groups.has(person.id)) groups.set(person.id, { person, documents: [] });
    groups.get(person.id).documents.push(document);
  }
  return [...groups.values()];
}

export default function Registry({ deletedId, setDeletedId, onTemplate, onEdit, profile, stageCounts }) {
  const [opened, setOpened] = useState(null);
  function openCard(id) {
    setMessage('');
    setNotice('');
    setOpened(id);
  }

  const [people, setPeople] = useState([]);
  const [selected, setSelected] = useState([]);
  useEffect(() => setSelected([]), [profile.grants]);
  const [incoming, setIncoming] = useState('');
  const [incomingDate, setIncomingDate] = useState('');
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
    if (!deletedId) return;
    setPeople(items => items.map(person => ({
      ...person, documents: person.documents.filter(doc => doc.id !== deletedId),
    })).filter(person => person.documents.length));
    setSelected(ids => ids.filter(id => id !== deletedId));
    setNotice('');
    setMessage('Документ удалён из реестра.');
    setDeletedId(null);
  }, [deletedId, setDeletedId]);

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
      setOpened(null);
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

  async function saveTemplate(target, key) {
    const ids = Array.isArray(target) ? target : [target];
    const title = profile.letter_templates.find(([value]) => value === key)?.[1];
    if (ids.length > 1 && !window.confirm(`Назначить «${title}» для ${ids.length} документов? Текущие шаблоны будут заменены.`)) return;
    setPending(true);
    setNotice('');
    setMessage('');
    try {
      if (ids.length === 1) await selectTemplate(ids[0], key);
      else await selectTemplates(ids, key);
      setPeople(rows => rows.map(person => ({
        ...person, documents: person.documents.map(doc => ids.includes(doc.id) ? { ...doc, template_key: key } : doc),
      })));
      ids.forEach(id => onTemplate(id, key));
      setMessage('Шаблон письма сохранён.');
    } catch (error) {
      setNotice(error.message);
    } finally {
      setPending(false);
    }
  }

  async function exportLetters(id, template, ids) {
    setPending(true);
    setNotice('');
    setMessage('');
    try {
      await downloadLetters(id, template, ids);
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

  const sed = incoming.trim().toLocaleLowerCase('ru');
  const sedDate = incomingDate.trim();
  const search = query.trim().toLocaleLowerCase('ru');
  function matchingRows(source) {
    return source.flatMap(person => person.documents.map(document => ({ person, document })))
      .filter(({ document }) => matchesIncoming(document, sed, sedDate))
      .filter(({ person, document }) => [person.name, person.inn, document.filename, document.proceeding_number,
        document.id, valueOf(document, 'incoming_number'), registryDate(valueOf(document, 'incoming_date')), valueOf(document, 'resolution_number'), valueOf(document, 'client_full_name')]
        .some(value => String(value ?? '').toLocaleLowerCase('ru').includes(search)));
  }
  const rows = matchingRows(people);
  const historyRows = showHistory ? matchingRows(history) : [];
  const active = opened && [...rows, ...historyRows].find(item => item.document.id === opened);
  const corrections = rows.filter(({document}) => document.mode === 1 && document.status === 'returned');
  const visibleColumns = showHistory ? columns : columns.filter(column => column.id !== 'history');

  return <main className="registry">
    {active && <DocumentDialog key={opened} {...active} templates={profile.letter_templates}
      stage={columns.find(col => col.statuses.includes(active.document.status)).id}
      grants={profile.grants} busy={pending} message={message} notice={notice}
      onClose={() => setOpened(null)} onSelectTemplate={saveTemplate} onLetter={exportLetters}
      onCopy={copy} onEdit={onEdit} onChange={(doc, action) => change([doc], action)} />}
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
    <div className="registry-filters">
    <label className="registry-search"><Search size={17} />
      <input aria-label="Поиск по реестру" placeholder="ФИО, организация, ИНН, № постановления, ИП, № СЭД или файл"
        value={query} onChange={event => { setSelected([]); setQuery(event.target.value); }} />
    </label>
    <label className="registry-search"><Search size={17} />
      <input type="search" aria-label="Входящий номер в СЭД" placeholder="Входящий № СЭД"
        value={incoming} onChange={event => { setSelected([]); setIncoming(event.target.value); }} />
    </label>
    <label className="registry-search"><Search size={17} />
      <input type="search" aria-label="Дата регистрации в СЭД" placeholder="Дата СЭД · дд.мм.гггг"
        value={incomingDate} onChange={event => { setSelected([]); setIncomingDate(event.target.value); }} />
    </label>
    </div>
    {message && <p role="status" className="registry-message">{message}</p>}
    {notice && <div className="registry-notice" role="alert">
      <span>{notice}</span><button type="button" className="subtle" onClick={() => setNotice('')}>Закрыть</button>
    </div>}
    {corrections.length > 0 && <details className="direct-corrections" open>
      <summary>{modeTitle(1)} · на исправлении ({corrections.length})</summary>
      {corrections.map(({person, document}) => <div key={document.id} className="registry-actions">
        <strong>{person.name}</strong>
        <DocumentCard document={document} onOpen={() => openCard(document.id)} />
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
        const commonTemplate = targets.every(doc => doc.template_key === targets[0].template_key)
          ? targets[0]?.template_key : '';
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
          {column.id === 'letters' && allowed && targets.length > 0 && <>
            <LetterTemplate options={profile.letter_templates} value={commonTemplate}
              label={`Тип письма · ${picked.length ? 'выбрано' : 'все видимые'} ${targets.length}`}
              disabled={pending || !ready || targets.length > 500}
              onSelect={key => saveTemplate(targets.map(doc => doc.id), key)} />
            {picked.length > 0 && <button type="button" className="primary" disabled={pending || !ready || picked.length > 500}
              onClick={() => picked.length === 1
                ? exportLetters(picked[0].id, picked[0].template_key)
                : exportLetters(null, null, picked.map(doc => doc.id))}>
              <Download size={15} /> {picked.length === 1 ? 'Выгрузить письмо · Word' : 'Выбранные письма · ZIP'} · {picked.length}
            </button>}
          </>}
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
                <DocumentCard document={document} onOpen={() => openCard(document.id)} />
              </div>)}
            </div>)}
          </div>
        </section>;
      })}
    </div>
  </main>;
}
