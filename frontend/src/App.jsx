import { modeTitle, verificationModes } from './verificationModes.js';
import logo from './logo.svg';
import React, { useEffect, useState } from 'react';
import { AlertCircle, Download, Plus, ScanLine, Upload } from 'lucide-react';
import DocumentViewer from './DocumentViewer.jsx';
import Reference from './Reference.jsx';
import Registry from './Registry.jsx';
import { DirectPrint } from './DirectPrint.jsx';
import { OspLookup } from './OspDirectory.jsx';
import RestoreOriginal from './RestoreOriginal.jsx';
import { notifyActivity } from './registryApi.js';
import { reviewClock, trackVisibility } from './reviewTiming.js';
import { restoreReview } from './restoreReview.js';
import SaveReview from './SaveReview.jsx';
import StagePresence, { useStagePresence } from './StagePresence.jsx';
import { Administration } from './ProfileControls.jsx';
import { readSession, signOut } from './accessApi.js';
import Login from './Login.jsx';
import { AccountCard, BlockSummary, Field, canConfirmField, groupFieldRows } from './ReviewFields.jsx';
import { ACCEPTED_DOCUMENTS, APP_NAME, APP_SUBTITLE, FORM_WIDTH } from './config.js';
import { downloadReview, recognizeDocuments } from './documentApi.js';
import { parseIncomingPair, updateReviewField, switchDebtorType, formField, editField, prepareAccount, sectionsFor } from './reviewSchema.js';

export default function App() {
  const [session, setSession] = useState(undefined);
  const [startupError, setStartupError] = useState('');

  useEffect(() => {
    let live = true;
    readSession().then(data => { if (live) setSession(data); }).catch(error => {
      if (!live) return;
      setStartupError(error.message);
      setSession(null);
    });
    return () => { live = false; };
  }, []);

  if (session === undefined) return <main><p>Загрузка приложения…</p></main>;
  if (!session) return <Login startupError={startupError} onLogin={data => {
    setStartupError('');
    setSession(data);
  }} />;

  return <Workspace profile={session.profile} definitions={session.grants}
    onSessionEnded={() => setSession(null)}
    onProfileChanged={profile => setSession(current => ({ ...current, profile }))} />;
}

function Workspace({ profile, definitions, onProfileChanged, onSessionEnded }) {
  const [view, setView] = useState('review');
  const [chosenMode, setChosenMode] = useState(2);
  const modes = verificationModes.filter(item => profile.grants.includes(item.grant)).map(item => item.id);
  const mode = modes.includes(chosenMode) ? chosenMode : modes[0];
  const canVerify = Boolean(mode);
  const stageCounts = useStagePresence(profile, onProfileChanged, onSessionEnded);
  const [split, setSplit] = useState(FORM_WIDTH.initial);
  const [files, setFiles] = useState([]);
  const [results, setResults] = useState([]);
  const [selected, setSelected] = useState(0);
  const [busy, setBusy] = useState(false);
  const [active, setActive] = useState(null);
  const [selection, setSelection] = useState(0);
  const [showMarkup, setShowMarkup] = useState(true);
  const [error, setError] = useState('');
  const current = results[selected];
  const [deletedId, setDeletedId] = useState(null);
  const [restore, setRestore] = useState(null);
  const [sources, setSources] = useState([]);
  const source = sources[selected];
  const canReview = current ? modes.includes(current.mode) : canVerify;

  const clock = view === 'review' && canReview && !busy && !current?.stored && current?.status === 'processed'
    ? current.clock : null;
  useEffect(() => {
    if (clock) return trackVisibility(clock, document);
  }, [clock]);

  async function correctSheet(sheet, layout) {
    if (!source || busy || !canReview) return;
    const changed = [...current.fields, ...current.accounts.flatMap(a => a.fields)]
      .some(field => field.verified || field.status === 'corrected');
    if ((changed || current.accounts.some(account => account.closed)) && !window.confirm('Повторное распознавание сбросит правки и отметки этого документа. Продолжить?')) return;
    const layouts = { ...current.layouts, [sheet]: layout };
    if (!layout.rotation && layout.split === 'none') delete layouts[sheet];
    setBusy(true);
    setError('');
    try {
      const [result] = await recognizeDocuments([source], current, layouts);
      if (result.status !== 'processed') throw new Error(result.error);
      setResults(rows => rows.map((item, index) => index === selected ? { ...result, clock: current.clock, layouts } : item));
      setActive(null);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  function activateField(key) {
    setActive(key);
    setSelection(count => count + 1);
  }


  function showSource(key) {
    setShowMarkup(true);
    activateField(key);
  }

  async function run() {
    if (!files.length || !canVerify) return;
    setBusy(true); setError('');
    try {
      const batch = await recognizeDocuments(files, { ...profile, mode });
      setResults(batch.map(row => ({ ...row, clock: reviewClock(row, notifyActivity) })));
      setSources(files);
      setSelected(0);
      setActive(null);
    } catch (err) {
      setError(`Не удалось отправить документы. ${err.message}`);
    } finally { setBusy(false); }
  }

  function editValue(key, value) {
    const pair = key === 'incoming_number' && parseIncomingPair(value);
    if (pair) {
      const previous = current.fields.find(field => field.key === 'incoming_date')?.value;
      if (previous && previous !== pair.date && !window.confirm('Заменить дату регистрации в СЭД датой из вставленного текста?')) return;
      updateField('incoming_date', item => editField(item, pair.date));
    }
    updateField(key, item => editField(item, pair ? pair.number : value));
  }

  function updateField(key, change) {
    setResults(rows => rows.map((row, i) => i === selected ? updateReviewField(row, key, change) : row));
  }

  function changeDebtorType(type) {
    setActive(null);
    setResults(rows => rows.map((row, i) => i === selected ? switchDebtorType(row, type) : row));
  }

  function updateAccount(accountIndex, change) {
    setResults(rows => rows.map((row, i) => i === selected ? {
      ...row, accounts: row.accounts.map((account, j) => j === accountIndex ? change(account) : account),
    } : row));
  }

  function confirmBlock(fields, accounts = false) {
    if (!fields.every(canConfirmField) || fields.length === 0) return;
    const keys = new Set(fields.map(field => field.key));
    const confirm = field => keys.has(field.key) && field.value ? { ...field, verified: true } : field;
    setResults(rows => rows.map((row, i) => {
      if (i !== selected) return row;
      return accounts
        ? { ...row, accounts: row.accounts.map(account => ({ ...account, fields: account.fields.map(confirm) })) }
        : { ...row, fields: row.fields.map(confirm) };
    }));
  }

  function addAccount() {
    setResults(rows => rows.map((row, i) => i === selected ? { ...row, accounts: [...row.accounts, {
      index: row.accounts.length,
      fields: prepareAccount(),
    }] } : row));
  }

  function deleteAccount(index) {
    setResults(rows => rows.map((row, i) => i === selected ? { ...row, accounts: row.accounts.filter((_, j) => j !== index) } : row));
  }

  function openReturned(person, document, upload, file) {
    if (busy) {
      window.alert('Дождитесь завершения распознавания пакета.');
      return;
    }
    const existing = results.findIndex(row => row.document_id === document.id);
    const cached = results[existing];
    const reusable = sources[existing] && cached?.pages?.length &&
      (!document.source_sha256 || cached.source_sha256 === document.source_sha256);
    if (!upload && !reusable) {
      setRestore({ person, document });
      return;
    }
    const draft = restoreReview(document, person.id, profile.direct_fields, upload ?? cached);
    draft.clock = reviewClock(draft, notifyActivity, upload?.operation_id ?? null);
    const original = file ?? sources[existing];
    if (existing >= 0) {
      setResults(rows => rows.map((row, i) => i === existing ? draft : row));
      setSources(files => files.map((item, i) => i === existing ? original : item));
      setSelected(existing);
    } else {
      setResults(rows => [...rows, draft]);
      setSources(files => [...files, original]);
      setSelected(results.length);
    }
    setRestore(null);
    setError('');
    setActive(null);
    setView('review');
  }

  function removeReturned(id) {
    setRestore(null);
    setDeletedId(id);
    const index = results.findIndex(row => row.document_id === id);
    if (index >= 0) {
      setResults(rows => rows.filter(row => row.document_id !== id));
      setSources(items => items.filter((_, i) => i !== index));
      setSelected(selected > index ? selected - 1 : Math.max(0, Math.min(selected, results.length - 2)));
      setActive(null);
    }
    setView('registry');
  }

  function removeClearedRecords() {
    // Keep unsaved uploads and their corresponding source files.
    const retain = row => !row.stored && !row.person_id;
    setSources(sources.filter((_, index) => results[index] && retain(results[index])));
    setResults(results.filter(retain));
    setSelected(0);
    setActive(null);
  }

  function rememberTemplate(id, key) {
    setResults(rows => rows.map(row => row.document_id === id ? { ...row, template_key: key } : row));
  }

  function markSaved(saved, reviewed) {
    reviewed.clock.finish();
    const nextClock = reviewClock(reviewed, notifyActivity, null);
    setResults(rows => rows.map(row => row.document_id === saved.id
      ? { ...reviewed, clock: nextClock, person_id: saved.person_id, stored: true, legacySource: false, returned: false } : row));
  }

  return <>
    <header className="workspace-header">
      <div className="workspace-header-left">
        <nav className="workspace-nav" aria-label="Верификация">
          <div className="brand"><img src={logo} width="32" height="32" alt="" /><span>{APP_NAME}<small>{APP_SUBTITLE}</small></span></div>
          {!(view === 'review' && modes.length === 2) && <button type="button" aria-pressed={view === 'review'} onClick={() => setView('review')}>{modes.length === 1 ? modeTitle(mode) : 'Верификация'}</button>}
          {view === 'review' && modes.length === 2 && <select value={mode} disabled={busy}
            aria-label="Маршрут нового пакета" title="Маршрут нового пакета"
            onChange={event => setChosenMode(Number(event.target.value))}>
            {verificationModes.map(item => <option key={item.id} value={item.id}>{item.title}</option>)}
          </select>}
        </nav>
        <div className="workspace-actions" hidden={view !== 'review' || !canVerify}>
          <label className="upload-action" title="Добавить документы">
            <Upload size={16} /> Загрузить
            <input type="file" aria-label="Добавить документы" multiple accept={ACCEPTED_DOCUMENTS} disabled={busy}
              onChange={event => setFiles(Array.from(event.target.files || []))} />
          </label>
          <button className="primary recognize-action" onClick={run} disabled={!files.length || busy}>
            <ScanLine size={16} />{busy ? 'Обрабатываем…' : 'Распознать'}
          </button>
          <div className="workspace-file-status">
            {results.length > 0 ? <select aria-label="Документ из результатов" disabled={busy} value={selected}
              title={results[selected]?.filename}
              onChange={event => { setSelected(Number(event.target.value)); setActive(null); }}>
              {results.map((result, i) => <option key={result.document_id} value={i}>
                {result.filename}{result.status === 'processed' ? '' : ' · ошибка обработки'}
              </option>)}
            </select> : files.length > 0 && <span className="upload-summary" title={files.map(file => file.name).join(', ')}>
              {files.length === 1 ? files[0].name : `Выбрано: ${files.length}`}
            </span>}
          </div>
        </div>
      </div>
      <nav className="workspace-nav workspace-header-center" aria-label="Реестр">
        <button type="button" aria-pressed={view === 'registry'} onClick={() => setView('registry')}>Реестр</button>
      </nav>
      <div className="workspace-header-right">
        <nav className="workspace-nav" aria-label="Настройки и информация">
          {profile.is_admin && <button type="button" aria-pressed={view === 'admin'}
            onClick={() => setView('admin')}>Настройки</button>}
          <button type="button" aria-pressed={view === 'reference'} onClick={() => setView('reference')}>Информация</button>
        </nav>
        <div className="account-indicator">
          <span><strong>{profile.name}</strong><small>{profile.is_admin ? 'Администратор' : 'Сотрудник'}</small></span>
          <button type="button" className="subtle" onClick={async () => {
            try {
              await signOut();
              onSessionEnded();
            } catch (error) {
              window.alert(error.message);
            }
          }}>Выйти</button>
        </div>
      </div>
    </header>
    <main hidden={view !== 'review'}>
      {error && <div className="error"><AlertCircle size={16} />{error}</div>}
      <div className="layout" style={{ '--form-width': `${split}%` }}>
        <aside className="side" id="review-form">
          <div className="verification-presence"><StagePresence counts={stageCounts?.[(current?.mode ?? mode) === 1 ? 'verify1' : 'verify']} /></div>
          {current?.status === 'error' && <div className="error">{current.error}</div>}
          {current?.status === 'processed' && current.stored && <section className="fields">
            {current.mode === 1 ? <DirectPrint key={current.document_id} document={current}
              templates={profile.letter_templates} onTemplate={rememberTemplate}
              allowed={profile.grants.includes('print')}
              onCorrect={canReview ? () => setResults(rows => rows.map(row => row.document_id === current.document_id
                ? { ...row, stored: false } : row)) : undefined}
              onArchived={() => setResults(rows => rows.map(row => row.document_id === current.document_id
                ? { ...row, archived: true } : row))} />
              : <h2>Документ сохранён в реестре</h2>}
            <button type="button" className="subtle" onClick={() => setView('registry')}>Открыть реестр</button>
          </section>}
          {!canReview && <section className="fields"><p>Для изменения и сохранения документов нужно право верификации.</p></section>}
          {canReview && current?.status === 'processed' && !current.stored && !busy && <section key={current.document_id} className="fields">
              <div className="section-title"><div><h2>{modeTitle(current.mode)}</h2><p>Проверьте и дополните данные</p></div><button className="subtle" onClick={() => downloadReview(current)}><Download size={15} /> JSON</button></div>
              {current.legacySource && <div className="profile-card">
                <p role="alert">Отпечатка нет. Сверьте номер, дату и должника с файлом «{source?.name}».</p>
                <button className="subtle" type="button" onClick={() => setRestore({
                  document: { ...current, source_sha256: null }, person: { id: current.person_id },
                })}>Выбрать другой файл</button>
              </div>}
              {sectionsFor(current).map(section => {
                const blockFields = section.fields.map(definition =>
                  formField(current.fields, definition));
                return <details className="review-block" key={section.title} open>
                <BlockSummary title={section.title} fields={blockFields} onConfirm={() => confirmBlock(blockFields)} />
                {section.fields.some(field => field.key === 'client_full_name') &&
                  <div className="debtor-type" role="group" aria-label="Тип должника">
                    {[['person', 'Физлицо'], ['company', 'Юрлицо']].map(([type, label]) =>
                      <button type="button" key={type} aria-pressed={current.debtor_type === type}
                        onClick={() => changeDebtorType(type)}>{label}</button>)}
                  </div>}
                {groupFieldRows(section.fields).map(row => (
                  <React.Fragment key={row[0].key}>
                  <div className="review-row">
                    {row.map(definition => {
                      const field = formField(current.fields, definition);
                      return <Field key={definition.key} field={field}
                        options={definition.options} active={active === field.key}
                        onFocus={() => activateField(field.key)} onShowSource={() => showSource(field.key)} onChange={value => editValue(field.key, value)}
                        onConfirm={() => updateField(field.key, item => ({ ...item, verified: true }))} />;
                    })}
                  </div>
                  {row.some(f => f.key === 'osp_code') && <OspLookup row={current} setResults={setResults} />}
                  </React.Fragment>
                ))}
              </details>;
              })}
              <details className="review-block" open>
                <BlockSummary title={`Счета должника (${current.accounts.length})`}
                  fields={current.accounts.flatMap(account => account.fields)}
                  onConfirm={fields => confirmBlock(fields, true)} />
                <button className="subtle" onClick={addAccount}><Plus size={15} /> Счёт</button>
              {current.accounts.map((account, i) => <AccountCard key={current.document_id + "-" + i} account={account} index={i} active={active} onActivate={activateField} onShowSource={showSource} onChange={change => updateAccount(i, change)} onDelete={() => deleteAccount(i)} />)}
              </details>
              <SaveReview key={current.document_id} document={current} onSaved={markSaved} />
            </section>}
        </aside>
        <div className="pane-divider" role="separator" tabIndex={0}
          aria-label="Ширина формы" aria-orientation="vertical" aria-controls="review-form"
          aria-valuemin={FORM_WIDTH.min} aria-valuemax={FORM_WIDTH.max} aria-valuenow={split}
          onPointerDown={event => {
            if (event.button === 0) event.currentTarget.setPointerCapture(event.pointerId);
          }}
          onPointerMove={event => {
            if (!event.currentTarget.hasPointerCapture(event.pointerId)) return;
            const area = event.currentTarget.parentElement.getBoundingClientRect();
            setSplit(Math.max(FORM_WIDTH.min, Math.min(FORM_WIDTH.max, Math.round((event.clientX - area.left) / area.width * 100))));
          }}
          onKeyDown={event => {
            const direction = event.key === 'ArrowLeft' ? -1 : event.key === 'ArrowRight' ? 1 : 0;
            if (!direction) return;
            event.preventDefault();
            setSplit(value => Math.max(FORM_WIDTH.min, Math.min(FORM_WIDTH.max, value + direction * FORM_WIDTH.keyboardStep)));
          }}
        />
        <DocumentViewer busy={busy} onCorrect={canReview && source && !current?.stored && !current?.person_id ? correctSheet : null} current={current} source={source} active={active} selection={selection}
          showMarkup={showMarkup} setShowMarkup={setShowMarkup} visible={view === 'review'} />
      </div>
    </main>
    {restore && <RestoreOriginal document={restore.document} profile={profile}
      onDeleted={removeReturned} onClose={() => setRestore(null)}
      onOpen={(scan, file) => openReturned(restore.person, restore.document, scan, file)} />}
    {view === 'reference' && <Reference directFields={profile.direct_fields} />}
    {view === 'registry' && <Registry deletedId={deletedId} setDeletedId={setDeletedId} onTemplate={rememberTemplate} profile={profile} stageCounts={stageCounts} onEdit={openReturned} />}
    {view === 'admin' && profile.is_admin && <Administration active={profile} onRegistryCleared={removeClearedRecords}
      definitions={definitions} onProfileChanged={onProfileChanged} onSessionEnded={onSessionEnded} />}
  </>;
}
