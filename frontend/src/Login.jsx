import logo from './logo.svg';
import { useState } from 'react';
import { signIn } from './accessApi.js';
import { APP_NAME, APP_SUBTITLE } from './config.js';

export default function Login({ onLogin, startupError }) {
  const [login, setLogin] = useState('');
  const [password, setPassword] = useState('');
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');

  async function submit(event) {
    event.preventDefault();
    if (pending) return;
    setPending(true);
    setError('');
    try {
      onLogin(await signIn(login.trim(), password));
    } catch (err) {
      setError(err.message);
    } finally {
      setPending(false);
    }
  }

  return <main className="login-screen">
    <form className="profile-card login-card" onSubmit={submit}>
      <h1 className="login-brand"><img src={logo} width="48" height="48" alt="" />{APP_NAME}</h1>
      <p>{APP_SUBTITLE}</p>
      <label>Логин или почта<input autoCapitalize="none" maxLength={254} value={login} required autoComplete="username" onChange={event => setLogin(event.target.value)} /></label>
      <label>Пароль<input type="password" value={password} required autoComplete="current-password"
        onChange={event => setPassword(event.target.value)} /></label>
      {(error || startupError) && <p role="alert">{error || startupError}</p>}
      <button className="primary" disabled={pending}>{pending ? 'Входим…' : 'Войти'}</button>
    </form>
  </main>;
}
