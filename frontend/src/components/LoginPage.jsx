import { useState } from 'react'

const DEMO_CREDENTIALS = [
  { email: 'exec@demo.com',     password: 'exec123',    role: 'Executive Management',  note: 'full access' },
  { email: 'hr@demo.com',       password: 'hr123',      role: 'Human Resources',       note: 'HR + internal' },
  { email: 'finance@demo.com',  password: 'finance123', role: 'Finance',               note: 'finance + internal' },
  { email: 'sales@demo.com',    password: 'sales123',   role: 'Sales',                 note: 'internal only' },
  { email: 'engineer@demo.com', password: 'eng123',     role: 'Engineering / IT',      note: 'internal only' },
  { email: 'vp@demo.com',       password: 'vp123',      role: 'VP Finance',            note: 'exec + finance (multi-role)' },
]

export default function LoginPage({ apiBase, onLogin }) {
  const [email, setEmail]       = useState('')
  const [password, setPassword] = useState('')
  const [error, setError]       = useState('')
  const [busy, setBusy]         = useState(false)

  async function submit(e) {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      const res = await fetch(`${apiBase}/auth/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email, password }),
      })
      const data = await res.json()
      if (!res.ok) throw new Error(data.detail ?? `HTTP ${res.status}`)
      onLogin(data)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  function fillDemo(cred) {
    setEmail(cred.email)
    setPassword(cred.password)
    setError('')
  }

  return (
    <div className="login-page">
      <div className="login-card">
        <div className="login-header">
          <div className="login-logo">
            <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
              <ellipse cx="12" cy="5" rx="9" ry="3"/>
              <path d="M3 5v14c0 1.66 4.03 3 9 3s9-1.34 9-3V5"/>
              <path d="M3 12c0 1.66 4.03 3 9 3s9-1.34 9-3"/>
            </svg>
          </div>
          <h1 className="login-title">Knowledge Assistant</h1>
          <p className="login-subtitle">Sign in to access your organisation's documents</p>
        </div>

        <form className="login-form" onSubmit={submit}>
          <div className="login-field">
            <label className="login-label">Email</label>
            <input
              className="login-input"
              type="email"
              value={email}
              onChange={e => setEmail(e.target.value)}
              placeholder="you@company.com"
              required
              autoFocus
            />
          </div>
          <div className="login-field">
            <label className="login-label">Password</label>
            <input
              className="login-input"
              type="password"
              value={password}
              onChange={e => setPassword(e.target.value)}
              placeholder="••••••••"
              required
            />
          </div>
          {error && <p className="login-error">{error}</p>}
          <button className="login-btn" type="submit" disabled={busy}>
            {busy ? 'Signing in…' : 'Sign in'}
          </button>
        </form>

        <div className="demo-section">
          <p className="demo-heading">Demo accounts — click to pre-fill</p>
          <div className="demo-grid">
            {DEMO_CREDENTIALS.map(c => (
              <button key={c.email} className="demo-chip" onClick={() => fillDemo(c)} type="button">
                <span className="demo-role">{c.role}</span>
                <span className="demo-note">{c.note}</span>
              </button>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}
