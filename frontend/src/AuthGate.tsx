import { useCallback, useEffect, useState } from 'react'
import App from './App'
import { api, ApiError, setUnauthorizedHandler, type AuthSession } from './api'
import { Login } from './components/Login'

type State = { kind: 'checking' } | { kind: 'signed-out'; notice?: string } | { kind: 'signed-in'; session: AuthSession }

/** Shows the sign-in screen until the backend confirms a session; the app is only mounted when signed in, so none of
 *  its API calls run before login. A 401 from any API call (expired session, backend restart) returns here. */
export function AuthGate() {
  const [state, setState] = useState<State>({ kind: 'checking' })
  const [checkError, setCheckError] = useState<string | null>(null)

  const check = useCallback(() => {
    api.session()
      .then(session => setState({ kind: 'signed-in', session }))
      .catch(e => {
        if (e instanceof ApiError && e.status === 401) setState({ kind: 'signed-out' })
        else setCheckError(e instanceof ApiError ? e.message : 'Could not reach the backend.')
      })
  }, [])

  useEffect(() => { check() }, [check])

  useEffect(() => {
    setUnauthorizedHandler(() => setState(s => (s.kind === 'signed-in' ? { kind: 'signed-out', notice: 'Your session has ended. Please sign in again.' } : s)))
    return () => setUnauthorizedHandler(null)
  }, [])

  // Back/Forward cache: the browser can restore a frozen copy of this page (e.g. Back after signing out). The page is
  // hidden as it is frozen (pagehide) and stays hidden on restore (pageshow) until the server has re-confirmed the
  // session, so stale signed-in content is never shown. Styles: html[data-auth-pending] in styles.css.
  useEffect(() => {
    const root = document.documentElement
    const onHide = (e: PageTransitionEvent) => { if (e.persisted) root.setAttribute('data-auth-pending', '') }
    const onShow = (e: PageTransitionEvent) => {
      if (!e.persisted) return
      root.setAttribute('data-auth-pending', '')
      api.session()
        .then(session => setState({ kind: 'signed-in', session }))
        .catch(err => {
          if (err instanceof ApiError && err.status === 401) setState({ kind: 'signed-out', notice: 'Please sign in again.' })
          else { setState({ kind: 'checking' }); setCheckError(err instanceof ApiError ? err.message : 'Could not reach the backend.') }
        })
        .finally(() => root.removeAttribute('data-auth-pending'))
    }
    window.addEventListener('pagehide', onHide)
    window.addEventListener('pageshow', onShow)
    return () => { window.removeEventListener('pagehide', onHide); window.removeEventListener('pageshow', onShow) }
  }, [])

  const signOut = useCallback(async () => {
    try { await api.logout() } catch { /* the session is ended locally either way */ }
    setState({ kind: 'signed-out', notice: 'You have signed out.' })
  }, [])

  if (state.kind === 'signed-in') {
    return <App username={state.session.username} onSignOut={state.session.auth_required ? signOut : undefined} />
  }
  if (state.kind === 'signed-out') {
    return <Login notice={state.notice} onSignedIn={session => setState({ kind: 'signed-in', session })} />
  }
  return (
    <div className="login-page">
      <div className="center-state">
        {checkError
          ? <>{checkError} <button className="btn-primary login-retry" onClick={() => { setCheckError(null); check() }}>Try again</button></>
          : <><span className="spinner spinner-accent" />Loading…</>}
      </div>
    </div>
  )
}
