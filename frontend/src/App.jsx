import { useState, useEffect, useRef } from 'react'
import './App.css'
import LoginPage from './components/LoginPage.jsx'
import AdminConsole from './components/AdminConsole.jsx'
import AnalyticsDashboard from './components/AnalyticsDashboard.jsx'

const API_BASE = import.meta.env.VITE_API_BASE ?? 'http://localhost:8080'

const PROVIDER_LABELS = { gemini: 'Gemini (Vertex AI)', openai: 'OpenAI', vllm: 'Qwen3-4B (Local)' }
const ACCEPTED = '.pdf,.pptx,.xlsx'

function IconBot() {
  return (
    <svg width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.5" viewBox="0 0 24 24">
      <path strokeLinecap="round" strokeLinejoin="round" d="M9.813 15.904L9 18.75l-.813-2.846a4.5 4.5 0 00-3.09-3.09L2.25 12l2.846-.813a4.5 4.5 0 003.09-3.09L9 5.25l.813 2.846a4.5 4.5 0 003.09 3.09L15.75 12l-2.846.813a4.5 4.5 0 00-3.09 3.09zM18.259 8.715L18 9.75l-.259-1.035a3.375 3.375 0 00-2.455-2.456L14.25 6l1.036-.259a3.375 3.375 0 002.455-2.456L18 2.25l.259 1.035a3.375 3.375 0 002.456 2.456L21.75 6l-1.035.259a3.375 3.375 0 00-2.456 2.456z" />
    </svg>
  )
}

function IconUpload() {
  return (
    <svg width="22" height="22" fill="none" stroke="currentColor" strokeWidth="1.5" viewBox="0 0 24 24">
      <path strokeLinecap="round" strokeLinejoin="round" d="M3 16.5v2.25A2.25 2.25 0 005.25 21h13.5A2.25 2.25 0 0021 18.75V16.5m-13.5-9L12 3m0 0l4.5 4.5M12 3v13.5" />
    </svg>
  )
}

function IconDoc() {
  return (
    <svg width="13" height="13" fill="none" stroke="currentColor" strokeWidth="1.5" viewBox="0 0 24 24">
      <path strokeLinecap="round" strokeLinejoin="round" d="M19.5 14.25v-2.625a3.375 3.375 0 00-3.375-3.375h-1.5A1.125 1.125 0 0113.5 7.125v-1.5a3.375 3.375 0 00-3.375-3.375H8.25m2.25 0H5.625c-.621 0-1.125.504-1.125 1.125v17.25c0 .621.504 1.125 1.125 1.125h12.75c.621 0 1.125-.504 1.125-1.125V11.25a9 9 0 00-9-9z" />
    </svg>
  )
}

function IconSend() {
  return (
    <svg width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
      <path strokeLinecap="round" strokeLinejoin="round" d="M6 12L3.269 3.126A59.768 59.768 0 0121.485 12 59.77 59.77 0 013.27 20.876L5.999 12zm0 0h7.5" />
    </svg>
  )
}

function ExportButton({ apiBase, token }) {
  const [busy, setBusy] = useState(false)

  async function download() {
    setBusy(true)
    try {
      const res = await fetch(`${apiBase}/export/documents.xlsx?doc_type=purchase_order`, {
        headers: { Authorization: `Bearer ${token}` },
      })
      if (!res.ok) throw new Error(`Export failed: ${res.status}`)
      const blob = await res.blob()
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = 'purchase_orders.xlsx'
      a.click()
      URL.revokeObjectURL(url)
    } catch (err) {
      alert(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <button className="export-btn" onClick={download} disabled={busy} title="Download all documents as Excel">
      {busy
        ? <span className="export-spinner" />
        : <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>
            <polyline points="7 10 12 15 17 10"/>
            <line x1="12" y1="15" x2="12" y2="3"/>
          </svg>
      }
      {busy ? ' Extracting…' : ' Excel'}
    </button>
  )
}

const ROLE_COLORS = {
  executive_management: '#ef4444',
  human_resources: '#a855f7',
  finance: '#f59e0b',
  sales: '#3b82f6',
  engineering_it: '#22c55e',
}

function RolePill({ name }) {
  const key = name.toLowerCase().replace(/[\s/]+/g, '_')
  const color = ROLE_COLORS[key] ?? '#64748b'
  return (
    <span className="role-pill" style={{ background: color + '22', color, border: `1px solid ${color}55` }}>
      {name}
    </span>
  )
}

export default function App() {
  // ── Auth state ──────────────────────────────────────────────────────────
  const [authUser, setAuthUser] = useState(() => {
    try { return JSON.parse(localStorage.getItem('rag_user') ?? 'null') } catch { return null }
  })
  const token = authUser?.token ?? null

  function handleLogin(userData) {
    localStorage.setItem('rag_user', JSON.stringify(userData))
    setAuthUser(userData)
  }

  function handleLogout() {
    if (token) {
      fetch(`${API_BASE}/auth/logout`, { method: 'POST', headers: { Authorization: `Bearer ${token}` } }).catch(() => {})
    }
    localStorage.removeItem('rag_user')
    setAuthUser(null)
    setMessages([])
  }

  // ── View state ──────────────────────────────────────────────────────────
  const [view, setView] = useState('chat') // chat | admin | analytics

  const [input, setInput] = useState('')
  const [messages, setMessages] = useState([])
  const [chatLoading, setChatLoading] = useState(false)
  const [providers, setProviders] = useState(['gemini', 'openai'])
  const [selectedProvider, setSelectedProvider] = useState('gemini')
  const [uploadStatus, setUploadStatus] = useState('idle') // idle | form | uploading | success | error
  const [uploadMessage, setUploadMessage] = useState('')
  const [pendingFile, setPendingFile] = useState(null)
  const [formTitle, setFormTitle] = useState('')
  const [formDocId, setFormDocId] = useState('')
  const [formAuthor, setFormAuthor] = useState('')
  const [formDescription, setFormDescription] = useState('')
  const [formClassification, setFormClassification] = useState('internal')
  const [formDocType, setFormDocType] = useState('other')
  const [documents, setDocuments] = useState([])
  const [dragOver, setDragOver] = useState(false)
  const [expandedSources, setExpandedSources] = useState({})
  const bottomRef = useRef(null)
  const fileRef = useRef(null)

  const authHeaders = token ? { Authorization: `Bearer ${token}` } : {}

  useEffect(() => {
    fetch(`${API_BASE}/providers`)
      .then((r) => r.json())
      .then((list) => { setProviders(list); if (list.length > 0) setSelectedProvider(list[0]) })
      .catch(() => setProviders(['gemini']))
  }, [])

  useEffect(() => {
    if (!token) return
    fetch(`${API_BASE}/documents`, { headers: authHeaders })
      .then((r) => r.ok ? r.json() : [])
      .then(setDocuments)
      .catch(() => {})
  }, [token])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, chatLoading])

  function stagefile(file) {
    if (!file) return
    const ext = file.name.split('.').pop().toLowerCase()
    if (!['pdf', 'pptx', 'xlsx'].includes(ext)) {
      setUploadStatus('error')
      setUploadMessage(`Unsupported type .${ext} — use PDF, PPTX or XLSX`)
      return
    }
    const stem = file.name.replace(/\.[^.]+$/, '')
    const slug = stem.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '')
    setPendingFile(file)
    setFormTitle(stem)
    setFormDocId(slug)
    setFormAuthor('')
    setFormDescription('')
    setFormClassification('internal')
    setFormDocType('other')
    setUploadStatus('form')
  }

  async function submitIngest(e) {
    e.preventDefault()
    if (!pendingFile || uploadStatus === 'uploading') return
    setUploadStatus('uploading')
    setUploadMessage(pendingFile.name)

    const form = new FormData()
    form.append('file', pendingFile)
    form.append('doc_id', formDocId)
    form.append('title', formTitle)
    form.append('author', formAuthor)
    form.append('description', formDescription)
    form.append('classification', formClassification)

    try {
      const res = await fetch(`${API_BASE}/ingest`, { method: 'POST', body: form, headers: authHeaders })
      const data = await res.json()
      if (!res.ok) throw new Error(data.detail ?? 'Upload failed')
      const typeLabel = (data.doc_type ?? 'other').replace(/_/g, ' ')
      setUploadStatus('success')
      setUploadMessage(`${data.title} · ${typeLabel} · ${data.chunk_count} chunks`)
      setDocuments((prev) => [data, ...prev.filter(d => d.doc_id !== data.doc_id)])
    } catch (err) {
      setUploadStatus('error')
      setUploadMessage(err.message)
    }
  }

  function handleDrop(e) {
    e.preventDefault()
    setDragOver(false)
    stagefile(e.dataTransfer.files[0])
  }

  function handleFileInput(e) {
    stagefile(e.target.files[0])
    e.target.value = ''
  }

  function resetUpload(e) {
    e.stopPropagation()
    setPendingFile(null)
    setUploadStatus('idle')
    setUploadMessage('')
  }

  const EXPORT_INTENTS = [
    /excel/i, /download/i, /export/i, /spreadsheet/i,
    /give me.*file/i, /\.xlsx/i, /in excel/i, /as excel/i,
  ]

  const DOC_TYPE_HINTS = {
    'purchase order': 'purchase_order',
    'purchase requisition': 'purchase_order',
    'po': 'purchase_order',
    'invoice': 'invoice',
    'contract': 'contract',
    'financial report': 'financial_report',
    'hr': 'hr_document',
  }

  function detectExportDocType(text) {
    const lower = text.toLowerCase()
    for (const [hint, type] of Object.entries(DOC_TYPE_HINTS)) {
      if (lower.includes(hint)) return type
    }
    return 'purchase_order' // sensible default
  }

  async function triggerExport(docType) {
    setChatLoading(true)
    setMessages(prev => [...prev, {
      role: 'assistant',
      text: `Preparing Excel export for "${docType.replace(/_/g, ' ')}" documents…`,
      isExportPending: true,
    }])
    try {
      const res = await fetch(`${API_BASE}/export/documents.xlsx?doc_type=${docType}`, {
        headers: authHeaders,
      })
      if (!res.ok) throw new Error(`Export failed (${res.status})`)
      const blob = await res.blob()
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `${docType}.xlsx`
      a.click()
      URL.revokeObjectURL(url)
      setMessages(prev => {
        const updated = [...prev]
        const last = updated[updated.length - 1]
        if (last?.isExportPending) {
          updated[updated.length - 1] = {
            role: 'assistant',
            text: `✓ Excel file downloaded — "${docType.replace(/_/g, ' ')}.xlsx". Open it to see all extracted fields (PO number, vendor, rates, totals, payment terms, etc.).`,
            isExport: true,
          }
        }
        return updated
      })
    } catch (err) {
      setMessages(prev => {
        const updated = [...prev]
        const last = updated[updated.length - 1]
        if (last?.isExportPending) {
          updated[updated.length - 1] = {
            role: 'assistant',
            text: `Export failed: ${err.message}`,
            isError: true,
          }
        }
        return updated
      })
    } finally {
      setChatLoading(false)
    }
  }

  async function sendMessage(e) {
    e.preventDefault()
    const text = input.trim()
    if (!text || chatLoading) return

    setMessages((prev) => [...prev, { role: 'user', text }])
    setInput('')

    // Intercept export intent — don't send to chat API, trigger download directly
    if (EXPORT_INTENTS.some(re => re.test(text))) {
      const docType = detectExportDocType(text)
      await triggerExport(docType)
      return
    }

    setChatLoading(true)
    try {
      const res = await fetch(`${API_BASE}/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...authHeaders },
        body: JSON.stringify({ message: text, provider: selectedProvider }),
      })
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const data = await res.json()
      setMessages((prev) => [...prev, {
        role: 'assistant',
        text: data.answer,
        sources: data.sources ?? [],
        accessNote: data.access_note ?? '',
      }])
    } catch (err) {
      setMessages((prev) => [...prev, { role: 'assistant', text: `Error: ${err.message}`, sources: [], isError: true }])
    } finally {
      setChatLoading(false)
    }
  }

  function toggleSources(i) {
    setExpandedSources((prev) => ({ ...prev, [i]: !prev[i] }))
  }

  function sourceLabel(s) {
    const p = s.provenance
    if (!p) return s.chunk_id
    let label = p.title ?? ''
    if (p.page != null) label += `, p. ${p.page}`
    else if (p.slide != null) label += `, slide ${p.slide}`
    else if (p.sheet != null) label += `, sheet "${p.sheet}"`
    return label
  }

  // ── Login gate ───────────────────────────────────────────────────────────
  if (!authUser) {
    return <LoginPage apiBase={API_BASE} onLogin={handleLogin} />
  }

  const isAdmin = authUser.roles?.some(r => ['executive_management','engineering_it'].includes(r))

  return (
    <div className="app">
      {/* ── Navbar ── */}
      <nav className="navbar">
        <div className="nav-brand">
          <div className="nav-logo"><IconBot /></div>
          <span className="nav-title">Knowledge Assistant</span>
        </div>

        {/* ── View tabs ── */}
        <div className="nav-tabs">
          <button className={`nav-tab${view === 'chat' ? ' active' : ''}`} onClick={() => setView('chat')}>Chat</button>
          {isAdmin && <button className={`nav-tab${view === 'admin' ? ' active' : ''}`} onClick={() => setView('admin')}>Admin</button>}
          <button className={`nav-tab${view === 'analytics' ? ' active' : ''}`} onClick={() => setView('analytics')}>Analytics</button>
        </div>

        <div className="nav-controls">
          {/* ── Role indicator ── */}
          <div className="nav-role-indicator">
            <span className="nav-user-name">{authUser.name}</span>
            {authUser.role_display_names?.map(r => <RolePill key={r} name={r} />)}
          </div>
          {providers.length > 0 && (
            <>
              <span className="nav-label">Model</span>
              <select className="provider-select" value={selectedProvider} onChange={e => setSelectedProvider(e.target.value)}>
                {providers.map(p => <option key={p} value={p}>{PROVIDER_LABELS[p] ?? p}</option>)}
              </select>
            </>
          )}
          <button className="nav-logout-btn" onClick={handleLogout}>Sign out</button>
        </div>
      </nav>

      {/* ── Admin console ── */}
      {view === 'admin' && isAdmin && (
        <div className="full-page-view">
          <AdminConsole apiBase={API_BASE} token={token} />
        </div>
      )}

      {/* ── Analytics ── */}
      {view === 'analytics' && (
        <div className="full-page-view">
          <AnalyticsDashboard apiBase={API_BASE} token={token} />
        </div>
      )}

      {/* ── Chat view ── */}
      {view === 'chat' && (
        <div className="workspace">
          {/* ── Sidebar ── */}
          <aside className="sidebar">
            <div className="sidebar-block">
              <p className="block-heading">Upload Document</p>

              <input ref={fileRef} type="file" accept={ACCEPTED} style={{ display: 'none' }} onChange={handleFileInput} />

              {(uploadStatus === 'idle' || uploadStatus === 'error') && (
                <div
                  className={`upload-zone${dragOver ? ' drag-over' : ''}`}
                  onDragOver={e => { e.preventDefault(); setDragOver(true) }}
                  onDragLeave={() => setDragOver(false)}
                  onDrop={handleDrop}
                  onClick={() => fileRef.current?.click()}
                >
                  {uploadStatus === 'idle' && (
                    <div className="upload-idle">
                      <IconUpload />
                      <span className="upload-label">Drop file or click to upload</span>
                      <span className="upload-hint">PDF · PPTX · XLSX</span>
                    </div>
                  )}
                  {uploadStatus === 'error' && (
                    <div className="upload-feedback error">
                      <span className="status-dot error" />
                      <span className="upload-label">{uploadMessage}</span>
                      <button className="reset-btn" onClick={resetUpload}>Try again</button>
                    </div>
                  )}
                </div>
              )}

              {uploadStatus === 'form' && (
                <form className="meta-form" onSubmit={submitIngest}>
                  <p className="meta-filename">{pendingFile?.name}</p>
                  <div className="meta-field">
                    <label className="meta-label">Title</label>
                    <input className="meta-input" value={formTitle} onChange={e => setFormTitle(e.target.value)} required />
                  </div>
                  <div className="meta-field">
                    <label className="meta-label">Doc ID</label>
                    <input className="meta-input" value={formDocId} onChange={e => setFormDocId(e.target.value)} required />
                  </div>
                  <div className="meta-field">
                    <label className="meta-label">Author <span className="meta-optional">(optional)</span></label>
                    <input className="meta-input" value={formAuthor} onChange={e => setFormAuthor(e.target.value)} placeholder="e.g. Finance Team" />
                  </div>
                  <div className="meta-field">
                    <label className="meta-label">Description <span className="meta-optional">(optional)</span></label>
                    <textarea className="meta-textarea" value={formDescription} onChange={e => setFormDescription(e.target.value)} rows={2} placeholder="Brief description of this document…" />
                  </div>
                  <div className="meta-field">
                    <label className="meta-label">Access level</label>
                    <select className="meta-input meta-select" value={formClassification} onChange={e => setFormClassification(e.target.value)}>
                      <option value="public">Public — all employees</option>
                      <option value="internal">Internal — all employees (default)</option>
                      <option value="hr_confidential">HR Confidential — HR + Exec only</option>
                      <option value="finance_confidential">Finance Confidential — Finance + Exec only</option>
                      <option value="executive_only">Executive Only — Exec Management only</option>
                    </select>
                  </div>
                  <div className="meta-actions">
                    <button type="submit" className="meta-btn-primary">Ingest</button>
                    <button type="button" className="meta-btn-ghost" onClick={resetUpload}>Cancel</button>
                  </div>
                </form>
              )}

              {uploadStatus === 'uploading' && (
                <div className="upload-zone">
                  <div className="upload-feedback">
                    <div className="spinner" />
                    <span className="upload-label">Ingesting…</span>
                    <span className="upload-hint">{uploadMessage}</span>
                  </div>
                </div>
              )}

              {uploadStatus === 'success' && (
                <div className="ingest-success">
                  <div className="ingest-success-row">
                    <span className="status-dot success" />
                    <span className="upload-label">{uploadMessage}</span>
                  </div>
                  <button className="reset-btn" style={{ marginTop: '0.4rem' }} onClick={resetUpload}>Ingest another</button>
                </div>
              )}
            </div>

            <div className="sidebar-block">
              <div className="block-heading-row">
                <p className="block-heading" style={{ margin: 0 }}>Indexed Documents</p>
                {documents.length > 0 && (
                  <ExportButton apiBase={API_BASE} token={token} />
                )}
              </div>
              {documents.length === 0
                ? <p className="doc-empty">No documents yet</p>
                : <ul className="doc-list">
                    {documents.map(d => (
                      <li key={d.doc_id} className="doc-item">
                        <span className="doc-icon"><IconDoc /></span>
                        <div className="doc-meta">
                          <span className="doc-name" title={d.title}>{d.title}</span>
                          <span className="doc-chunks">
                            {d.doc_type ? <span className="doc-type-tag">{d.doc_type.replace(/_/g,' ')}</span> : null}
                            {d.chunk_count} chunks
                          </span>
                        </div>
                      </li>
                    ))}
                  </ul>
              }
            </div>
          </aside>

          {/* ── Chat ── */}
          <main className="chat-main">
            <div className="chat-feed">
              {messages.length === 0 && (
                <div className="empty-state">
                  <div className="empty-icon"><IconBot /></div>
                  <h2>Ask anything about your documents</h2>
                  <p>
                    Signed in as <strong>{authUser.name}</strong>
                    {' · '}access level: {authUser.role_display_names?.join(', ')}
                  </p>
                </div>
              )}

              {messages.map((m, i) => (
                <div key={i} className={`msg ${m.role}${m.isError ? ' err' : ''}`}>
                  {m.role === 'assistant' && <div className="msg-avatar"><IconBot /></div>}
                  <div className={`msg-card${m.isExport || m.isExportPending ? ' export' : ''}`}>
                    <p className="msg-text">{m.text}</p>
                    {m.accessNote && (
                      <div className="access-note">
                        <span className="access-note-icon">🔒</span> {m.accessNote}
                      </div>
                    )}
                    {m.sources?.length > 0 && (
                      <div className="sources-wrap">
                        <button className="sources-btn" onClick={() => toggleSources(i)}>
                          {expandedSources[i] ? '▾' : '▸'}&nbsp;
                          {m.sources.length} source{m.sources.length !== 1 ? 's' : ''}
                        </button>
                        {expandedSources[i] && (
                          <ul className="sources-list">
                            {m.sources.map((s, j) => (
                              <li key={j} className="source-row">
                                <IconDoc />
                                <span>{sourceLabel(s)}</span>
                              </li>
                            ))}
                          </ul>
                        )}
                      </div>
                    )}
                  </div>
                </div>
              ))}

              {chatLoading && (
                <div className="msg assistant">
                  <div className="msg-avatar"><IconBot /></div>
                  <div className="msg-card typing"><span /><span /><span /></div>
                </div>
              )}

              <div ref={bottomRef} />
            </div>

            <form className="composer" onSubmit={sendMessage}>
              <input
                className="composer-input"
                type="text"
                value={input}
                onChange={e => setInput(e.target.value)}
                placeholder="Ask a question about your documents…"
                disabled={chatLoading}
              />
              <button className="composer-btn" type="submit" disabled={chatLoading || !input.trim()}>
                <IconSend />
              </button>
            </form>
          </main>
        </div>
      )}
    </div>
  )
}
