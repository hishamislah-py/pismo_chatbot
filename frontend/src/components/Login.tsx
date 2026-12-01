import { useState } from 'react'
import { api, ApiError, type AuthSession } from '../api'

/** Demo sign-in screen (shared POC credentials, checked by the backend). */
export function Login({ onSignedIn, notice }: { onSignedIn: (s: AuthSession) => void; notice?: string | null }) {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (busy) return
    setBusy(true)
    setError(null)
    try {
      onSignedIn(await api.login(username, password))
    } catch (err) {
      setError(err instanceof ApiError && err.status === 401 ? 'Incorrect username or password.'
        : err instanceof ApiError ? err.message : 'Sign-in failed. Please try again.')
      setPassword('')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="login-page">
      <form className="login-card" onSubmit={submit} aria-labelledby="login-title">
        <div className="login-brand">
          <div>
            <h1 id="login-title">Pismo Assist</h1>
            <p>Client implementation &amp; ramp-up assistant</p>
          </div>
        </div>
        {notice && !error && <div className="login-notice" role="status">{notice}</div>}
        {error && <div className="login-error" role="alert">{error}</div>}
        <label className="login-field">
          <span>Username</span>
          <input type="text" autoComplete="username" autoCapitalize="none" spellCheck={false} value={username} onChange={e => setUsername(e.target.value)} required autoFocus />
        </label>
        <label className="login-field">
          <span>Password</span>
          <input type="password" autoComplete="current-password" value={password} onChange={e => setPassword(e.target.value)} required />
        </label>
        <button className="btn-primary login-submit" type="submit" disabled={busy || !username || !password}>
          {busy ? <span className="spinner" /> : null}{busy ? 'Signing in…' : 'Sign in'}
        </button>
      </form>
    </div>
  )
}
