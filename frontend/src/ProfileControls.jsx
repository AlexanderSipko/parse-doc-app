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
      <label>Логин <input value={login} required maxLength={64} onChange={event => setLogin(event.target.value)} /></label>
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

  return <main className="administration">
    <div className="registry-heading">
      <h1>Настройки администратора</h1>
      <a className="subtle" href="#operations">Статистика операций</a>
    </div>
    <p>Рабочие права можно выдать по отдельности. Права администратора не зависят от этих галочек.</p>
    {error && <p role="alert">{error}</p>}
    <fieldset className="profile-card">
      <legend>Мой режим верификации</legend>
      <div className="grant-list">
        {['Верификация 1 · сразу в печать', 'Верификация 2 · внесение и второй контроль'].map((label, index) =>
          <label key={label}><input type="radio" name="verification-mode" disabled={pending}
            checked={active.grants.includes(index === 0 ? 'verify1' : 'verify')}
            onChange={() => apply(async () => {
              const other = active.grants.filter(key => !['verify1', 'verify'].includes(key));
              replaceProfile(await updateGrants(active.id, [...other, index === 0 ? 'verify1' : 'verify']));
            })} />{label}</label>)}
      </div>
      <p>Выбор действует только для администратора. В карточке сотрудника отметьте один или оба маршрута.</p>
    </fieldset>
    <OcrSettings />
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
        <label>Логин
          <input value={login} maxLength={64} required autoComplete="off" placeholder="Например, ivanov"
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
    <div className="registry-heading">
      <h2>Сотрудники · {profiles.length}</h2>
      <label className="registry-search"><input type="search" placeholder="Имя или логин" aria-label="Поиск сотрудников"
        value={search} onChange={event => setSearch(event.target.value)} /></label>
    </div>
    <div className="profile-grid">
      {profiles.filter(profile => [profile.name, profile.login].join(' ').toLowerCase()
        .includes(search.trim().toLowerCase())).map(profile => <section className="profile-card" key={profile.id}>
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
    <div className="registry-heading">
      <h2 id="operations">Выполненные операции</h2>
      <button type="button" className="subtle" disabled={pending}
        onClick={() => apply(async () => setRows(await readAnalytics()))}>Обновить статистику</button>
    </div>
    <div className="profile-table">
      <table>
        <thead><tr><th>Пользователь</th><th>Верификация</th><th>Внесение</th><th>Сверка</th><th>Печать</th></tr></thead>
        <tbody>{rows.map(row => <tr key={row.id}>
          <th scope="row">{row.name}</th>
          {['verify', 'enter', 'check', 'print'].map(key => <td key={key}>{row.operations[key]}</td>)}
        </tr>)}</tbody>
      </table>
    </div>
    <section className="profile-card registry-clear">
      <h3>Очистка базы реестра</h3>
      <p>Удаляет документы, карточки должников, историю и статистику для всех сотрудников. Учётные записи, права и настройки распознавания сохраняются.</p>
      <button type="button" disabled={pending} onClick={confirmClear}>Очистить базу реестра</button>
      {clearMessage && <p role="status">{clearMessage}</p>}
    </section>
  </main>;
}
