import { useState, useEffect } from 'react'

const CLS_COLORS = {
  public: '#22c55e',
  internal: '#3b82f6',
  hr_confidential: '#a855f7',
  finance_confidential: '#f59e0b',
  executive_only: '#ef4444',
}

function Badge({ classification }) {
  const color = CLS_COLORS[classification] ?? '#64748b'
  return (
    <span className="cls-badge" style={{ background: color + '22', color, borderColor: color + '55' }}>
      {classification?.replace(/_/g, ' ')}
    </span>
  )
}

function PermissionMatrix({ matrix }) {
  if (!matrix) return null
  const { roles, classifications } = matrix
  const roleEntries = Object.entries(roles)
  const clsEntries = Object.entries(classifications)

  return (
    <div className="matrix-wrap">
      <table className="matrix-table">
        <thead>
          <tr>
            <th className="matrix-th-role">Role</th>
            {clsEntries.map(([cls, label]) => (
              <th key={cls} className="matrix-th-cls">
                <span style={{ color: CLS_COLORS[cls] ?? '#64748b' }}>{label}</span>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {roleEntries.map(([rid, data]) => (
            <tr key={rid} className="matrix-row">
              <td className="matrix-td-role">
                <div className="matrix-role-name">{data.display_name}</div>
                <div className="matrix-role-desc">{data.description}</div>
              </td>
              {clsEntries.map(([cls]) => (
                <td key={cls} className="matrix-td-access">
                  {data.access[cls]
                    ? <span className="access-yes">✓</span>
                    : <span className="access-no">—</span>}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export default function AdminConsole({ apiBase, token }) {
  const [matrix, setMatrix]           = useState(null)
  const [classifications, setClasses] = useState([])
  const [users, setUsers]             = useState([])
  const [tab, setTab]                 = useState('matrix')
  const [editDoc, setEditDoc]         = useState(null)
  const [newCls, setNewCls]           = useState('')
  const [saving, setSaving]           = useState(false)
  const [saveMsg, setSaveMsg]         = useState('')

  const headers = { Authorization: `Bearer ${token}` }

  useEffect(() => {
    fetch(`${apiBase}/admin/permission-matrix`, { headers }).then(r => r.json()).then(setMatrix)
    fetch(`${apiBase}/admin/classifications`, { headers }).then(r => r.json()).then(setClasses)
    fetch(`${apiBase}/admin/users`, { headers }).then(r => r.json()).then(setUsers)
  }, [])

  async function saveClassification(docId) {
    setSaving(true)
    setSaveMsg('')
    try {
      const res = await fetch(`${apiBase}/admin/classifications/${docId}`, {
        method: 'PATCH',
        headers: { ...headers, 'Content-Type': 'application/json' },
        body: JSON.stringify({ classification: newCls }),
      })
      if (!res.ok) throw new Error((await res.json()).detail)
      const updated = await res.json()
      setClasses(prev => prev.map(c => c.doc_id === docId ? { ...c, ...updated, human_reviewed: true } : c))
      setSaveMsg('Saved')
      setEditDoc(null)
    } catch (err) {
      setSaveMsg(`Error: ${err.message}`)
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="admin-console">
      <div className="admin-header">
        <h2 className="admin-title">Admin Console</h2>
        <p className="admin-subtitle">Manage roles, access policies, and document classifications</p>
      </div>

      <div className="admin-tabs">
        {[['matrix', 'Permission Matrix'], ['documents', 'Document Access'], ['users', 'Users']].map(([id, label]) => (
          <button
            key={id}
            className={`admin-tab${tab === id ? ' active' : ''}`}
            onClick={() => setTab(id)}
          >{label}</button>
        ))}
      </div>

      {tab === 'matrix' && (
        <div className="admin-panel">
          <p className="admin-panel-desc">
            Role × classification access grid. Green checkmarks show what each role can read.
            Update via the Document Access tab or the roles API.
          </p>
          <PermissionMatrix matrix={matrix} />
        </div>
      )}

      {tab === 'documents' && (
        <div className="admin-panel">
          <p className="admin-panel-desc">
            Auto-classified at ingest time. Human reviewers can override the classification here.
          </p>
          <table className="cls-table">
            <thead>
              <tr>
                <th>Document</th>
                <th>Classification</th>
                <th>Confidence</th>
                <th>Patterns detected</th>
                <th>Reviewed</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {classifications.map(c => (
                <tr key={c.doc_id} className={editDoc === c.doc_id ? 'editing' : ''}>
                  <td className="cls-doc-id">{c.doc_id}</td>
                  <td>
                    {editDoc === c.doc_id ? (
                      <select
                        className="cls-select"
                        value={newCls}
                        onChange={e => setNewCls(e.target.value)}
                      >
                        {['public','internal','hr_confidential','finance_confidential','executive_only'].map(l => (
                          <option key={l} value={l}>{l.replace(/_/g,' ')}</option>
                        ))}
                      </select>
                    ) : <Badge classification={c.classification} />}
                  </td>
                  <td className="cls-conf">{Math.round((c.classifier_confidence ?? 0) * 100)}%</td>
                  <td className="cls-patterns">
                    {(c.sensitive_patterns_found ?? []).map(p => (
                      <span key={p} className="pattern-tag">{p}</span>
                    ))}
                  </td>
                  <td>{c.human_reviewed ? <span className="reviewed-yes">✓ {c.reviewed_by}</span> : <span className="reviewed-no">auto</span>}</td>
                  <td>
                    {editDoc === c.doc_id ? (
                      <span className="cls-actions">
                        <button className="cls-save-btn" onClick={() => saveClassification(c.doc_id)} disabled={saving}>
                          {saving ? '…' : 'Save'}
                        </button>
                        <button className="cls-cancel-btn" onClick={() => setEditDoc(null)}>Cancel</button>
                        {saveMsg && <span className="cls-save-msg">{saveMsg}</span>}
                      </span>
                    ) : (
                      <button className="cls-edit-btn" onClick={() => { setEditDoc(c.doc_id); setNewCls(c.classification); setSaveMsg('') }}>
                        Edit
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === 'users' && (
        <div className="admin-panel">
          <table className="cls-table">
            <thead>
              <tr><th>Name</th><th>Email</th><th>Roles</th><th>Status</th><th>Demo</th></tr>
            </thead>
            <tbody>
              {users.map(u => (
                <tr key={u.user_id}>
                  <td>{u.name}</td>
                  <td className="cls-doc-id">{u.email}</td>
                  <td>{(u.roles ?? []).map(r => <span key={r} className="role-tag">{r.replace(/_/g,' ')}</span>)}</td>
                  <td>{u.is_active ? <span className="reviewed-yes">Active</span> : <span className="reviewed-no">Inactive</span>}</td>
                  <td>{u.is_demo ? <span className="pattern-tag">demo</span> : null}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
