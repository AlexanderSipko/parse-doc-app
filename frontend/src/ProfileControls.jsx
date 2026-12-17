import { Database, Download, BookOpen, ClipboardCheck, SlidersHorizontal, Users, ChartColumn } from 'lucide-react';
import { downloadRegistry } from './registryApi.js';
import { verificationModes } from './verificationModes.js';
import OspDirectory from './OspDirectory.jsx';
import OcrSettings from './OcrSettings.jsx';
import React, { useEffect, useState } from 'react';
import { clearRegistry, createProfile, readAnalytics, readProfiles, updateCredentials, updateDisplayName, updateGrants } from './accessApi.js';
import './profiles.css';

function GrantCheckboxes({ definitions, selected, disabled, onChange }) {
  return <div className="grant-list">
    {Object.entries(definitions).map(([key, label]) => (
      <label key={key}><input type="checkbox" checked={selected.includes(key)} disabled={disabled}
        onChange={event => onChange(event.target.checked ? [...selected, key] : selected.filter(item => item !== key))} />
        {label}
      </label>
    ))}
  </div>;
}

function DisplayNameForm({ profile, pending, onSave }) {
  const [name, setName] = useState(profile.name);

  return <details>
    <summary>Изменить имя</summary>
    <form className="credentials-form" onSubmit={event => {
      event.preventDefault();
      onSave(name.trim());
    }}>
      <label>Имя <input value={name} required maxLength={100} onChange={event => setName(event.target.value)} /></label>
      <button className="subtle" disabled={pending || !name.trim() || name.trim() === profile.name}>Сохранить имя</button>
    </form>
  </details>;
}

function CredentialsForm({ profile, pending, onSave }) {
  const [login, setLogin] = useState(profile.login ?? '');
  const [password, setPassword] = useState('');

  return <details>
    <summary>{profile.login ? 'Изменить логин или пароль' : 'Назначить логин и пароль'}</summary>
    <form className="credentials-form" onSubmit={event => {
      event.preventDefault();
      onSave(login, password);
      setPassword('');
    }}>
      <label>Логин или почта <input value={login} required maxLength={254} inputMode="email" autoCapitalize="none" onChange={event => setLogin(event.target.value)} /></label>
      <label>Новый пароль <input type="password" value={password} required minLength={8} maxLength={128}
        autoComplete="new-password" onChange={event => setPassword(event.target.value)} /></label>
      <button className="subtle" disabled={pending}>Сохранить</button>
    </form>
  </details>;
}

export function Administration({ onRegistryCleared, active, definitions, onProfileChanged, onSessionEnded }) {
  const [name, setName] = useState('');
  const [login, setLogin] = useState('');
  const [password, setPassword] = useState('');
  const [grants, setGrants] = useState([]);
  const [search, setSearch] = useState('');
  const [profiles, setProfiles] = useState([]);
  const [rows, setRows] = useState([]);
  const [clearMessage, setClearMessage] = useState('');

  function confirmClear() {
    const confirmed = window.confirm(
      'Точно очистить все записи в реестре?\n\nБудут удалены документы обоих маршрутов, карточки должников, история и статистика всех сотрудников. Отменить удаление нельзя.\n\nПользователи, их права и настройки OCR сохранятся.'
    );
    if (!confirmed) return;
    setClearMessage('');
    apply(async () => {
      const { deleted } = await clearRegistry();
      onRegistryCleared();
      setClearMessage('Реестр очищен. Удалено документов — ' + deleted + '.');
      setRows(await readAnalytics());
    });
  }
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    let live = true;
    Promise.all([readProfiles(), readAnalytics()]).then(([data, analytics]) => {
      if (live) {
        setProfiles(data.profiles);
        setRows(analytics);
      }
    }).catch(err => { if (live) setError(err.message); });
    return () => { live = false; };
  }, []);

  async function apply(action) {
    setPending(true);
    setError('');
    try {
      await action();
    } catch (err) {
      setError(err.message);
    } finally {
      setPending(false);
    }
  }

  function replaceProfile(updated) {
    setProfiles(items => items.map(item => item.id === updated.id ? updated : item));
    if (active.id === updated.id) onProfileChanged(updated);
  }

  const visibleProfiles = profiles.filter(profile => [profile.name, profile.login].join(' ')
    .toLowerCase().includes(search.trim().toLowerCase()));

  function selectMode(grant) {
    const other = active.grants.filter(key => !verificationModes.some(item => item.grant === key));
    apply(async () => replaceProfile(await updateGrants(active.id, [...other, grant])));
  }

  return <main className="administration">
    <div className="admin-content">
    <div className="registry-heading">
      <h1>Настройки администратора</h1>
      <nav className="admin-links" aria-label="Разделы настроек">
        <a href="#admin-users">Пользователи</a>
        <a href="#admin-quality">Качество</a>
        <a href="#admin-directories">Справочники</a>
        <a href="#admin-registry">Выгрузка и очистка</a>
      </nav>
    </div>
    {error && <p className="error" role="alert">{error}</p>}
    <section className="admin-block" aria-labelledby="admin-mode">
      <h2 id="admin-mode"><ClipboardCheck size={19} /> Мой режим верификации</h2>
      <p>Выбор действует только для вашей учётной записи и применяется к новым пакетам.</p>
      <div className="admin-modes" role="radiogroup" aria-labelledby="admin-mode">
        {verificationModes.map(({ grant, title, hint }) =>
          <label key={grant}>
            <input type="radio" name="verification-mode" disabled={pending}
              checked={active.grants.includes(grant)} onChange={() => selectMode(grant)} />
            <span><strong>{title}</strong><small>{hint}</small></span>
          </label>)}
      </div>
    </section>
    <section id="admin-users" className="admin-block">
      <div className="registry-heading">
        <h2><Users size={19} /> Пользователи и права <small>{profiles.length}</small></h2>
        <label className="registry-search"><input type="search" placeholder="Имя или логин" aria-label="Поиск сотрудников"
          value={search} onChange={event => setSearch(event.target.value)} /></label>
      </div>
      <p>Сотруднику можно назначить оба маршрута. Изменения прав сохраняются сразу.</p>
    <details className="admin-create">
    <summary>Добавить сотрудника</summary>
    <form className="profile-card new-profile" onSubmit={event => {
      event.preventDefault();
      apply(async () => {
        const profile = await createProfile({ name: name.trim(), login, password, grants });
        setProfiles(items => [...items, profile]);
        setName('');
        setLogin('');
        setPassword('');
        setGrants([]);
        setRows(await readAnalytics());
      });
    }}>
      <h2>Новый пользователь</h2>
      <div className="new-profile-fields">
        <label className="new-profile-name">Имя
          <input value={name} maxLength={100} required placeholder="Имя сотрудника"
            onChange={event => setName(event.target.value)} />
        </label>
        <label>Логин или почта
          <input value={login} maxLength={254} inputMode="email" autoCapitalize="none" required autoComplete="off" placeholder="ivanov или ivanov@example.ru"
            onChange={event => setLogin(event.target.value)} />
        </label>
        <label>Пароль
          <input type="password" value={password} required minLength={8} maxLength={128}
            placeholder="От 8 символов" autoComplete="new-password" onChange={event => setPassword(event.target.value)} />
        </label>
      </div>
      <fieldset className="new-profile-grants">
        <legend>Рабочие права</legend>
        <GrantCheckboxes definitions={definitions} selected={grants} disabled={pending} onChange={setGrants} />
      </fieldset>
      <button className="primary" disabled={pending || !name.trim()}>Создать пользователя</button>
    </form>
    </details>
    {!visibleProfiles.length && search && <p role="status">Пользователи не найдены</p>}
    <div className="profile-grid">
      {visibleProfiles.map(profile => <section className="profile-card" key={profile.id}>
        <h3>{profile.name}{profile.is_admin && ' · администратор'}</h3>
        <p>{profile.login || 'Логин не назначен'}</p>
        <GrantCheckboxes definitions={profile.is_admin
          ? Object.fromEntries(Object.entries(definitions).filter(([key]) => !['verify1', 'verify'].includes(key)))
          : definitions} selected={profile.grants} disabled={pending}
          onChange={next => apply(async () => replaceProfile(await updateGrants(profile.id, next)))} />
        <details><summary>Имя и данные входа</summary>
        <DisplayNameForm profile={profile} pending={pending} onSave={nextName => apply(async () => {
          const updated = await updateDisplayName(profile.id, nextName);
          replaceProfile(updated);
          setRows(items => items.map(item => item.id === updated.id ? { ...item, name: updated.name } : item));
        })} />
        <CredentialsForm profile={profile} pending={pending} onSave={(nextLogin, nextPassword) => apply(async () => {
          const updated = await updateCredentials(profile.id, nextLogin, nextPassword);
          if (active.id === updated.id) onSessionEnded();
          else replaceProfile(updated);
        })} />
        </details>
      </section>)}
    </div>
    <details className="admin-analytics">
      <summary><ChartColumn size={16} /> Статистика операций</summary>
      <button type="button" className="subtle" disabled={pending}
        onClick={() => apply(async () => setRows(await readAnalytics()))}>Обновить статистику</button>
    <div className="profile-table">
      <table>
        <thead><tr><th>Пользователь</th><th>Верификация</th><th>Внесение</th><th>Сверка</th><th>Печать</th></tr></thead>
        <tbody>{rows.map(row => <tr key={row.id}>
          <th scope="row">{row.name}</th>
          {['verify', 'enter', 'check', 'print'].map(key => <td key={key}>{row.operations[key]}</td>)}
        </tr>)}</tbody>
      </table>
    </div>
    </details>
    </section>
    <section id="admin-quality" className="admin-block">
      <h2><SlidersHorizontal size={19} /> Качество распознавания</h2>
      <OcrSettings />
    </section>
    <section id="admin-directories" className="admin-block">
      <h2><BookOpen size={19} /> Справочники</h2>
      <OspDirectory />
    </section>
    <section className="registry-clear" id="admin-registry">
      <h2><Database size={19} /> Обслуживание реестра</h2>
      <p>Excel включает оба маршрута, историю, счета, операции и сравнение распознанных и проверенных полей.</p>
      <button type="button" className="primary" disabled={pending} onClick={() => apply(downloadRegistry)}>
        <Download size={16} /> Выгрузить весь реестр · Excel
      </button>
      <h3>Очистка базы реестра</h3>
      <p>Удаляет документы, карточки должников, историю и статистику для всех сотрудников. Учётные записи, права, справочник ОСП и настройки распознавания сохраняются.</p>
      <button type="button" disabled={pending} onClick={confirmClear}>Очистить базу реестра</button>
      {clearMessage && <p role="status">{clearMessage}</p>}
    </section>
    </div>
  </main>;
}
