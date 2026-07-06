import { useState, useEffect } from 'react'

function Stat({ label, value, sub }) {
  return (
    <div className="stat-card">
      <div className="stat-value">{value}</div>
      <div className="stat-label">{label}</div>
      {sub && <div className="stat-sub">{sub}</div>}
    </div>
  )
}

function RoleBar({ role, count, max }) {
  const pct = max ? Math.round((count / max) * 100) : 0
  return (
    <div className="role-bar-row">
      <span className="role-bar-label">{role.replace(/_/g, ' ')}</span>
      <div className="role-bar-track">
        <div className="role-bar-fill" style={{ width: `${pct}%` }} />
      </div>
      <span className="role-bar-count">{count}</span>
    </div>
  )
}

export default function AnalyticsDashboard({ apiBase, token }) {
  const [overview, setOverview]   = useState(null)
  const [activity, setActivity]   = useState([])
  const [loading, setLoading]     = useState(true)

  const headers = { Authorization: `Bearer ${token}` }

  useEffect(() => {
    Promise.all([
      fetch(`${apiBase}/analytics/overview`, { headers }).then(r => r.json()),
      fetch(`${apiBase}/analytics/recent-activity`, { headers }).then(r => r.json()),
    ]).then(([ov, act]) => {
      setOverview(ov)
      setActivity(act)
    }).finally(() => setLoading(false))
  }, [])

  if (loading) return <div className="analytics-loading">Loading analytics…</div>
  if (!overview) return <div className="analytics-loading">Failed to load analytics</div>

  const roleEntries = Object.entries(overview.queries_by_role ?? {})
  const maxRoleCount = Math.max(...roleEntries.map(([, c]) => c), 1)

  return (
    <div className="analytics-dashboard">
      <div className="analytics-header">
        <h2 className="admin-title">Usage Analytics</h2>
        <p className="admin-subtitle">Query volume, access patterns, and access wall events</p>
      </div>

      {/* ── KPI row ── */}
      <div className="stats-row">
        <Stat label="Total queries" value={overview.total_queries} />
        <Stat label="Ingestions" value={overview.total_ingestions} />
        <Stat
          label="Access-denied events"
          value={overview.total_access_denied_events}
          sub={`${Math.round((overview.access_denied_rate ?? 0) * 100)}% of queries`}
        />
        <Stat
          label="Denial rate"
          value={`${Math.round((overview.access_denied_rate ?? 0) * 100)}%`}
          sub="queries that hit an access wall"
        />
      </div>

      <div className="analytics-grid">
        {/* ── Queries by role ── */}
        <div className="analytics-card">
          <h3 className="analytics-card-title">Queries by Role</h3>
          {roleEntries.length === 0
            ? <p className="analytics-empty">No data yet</p>
            : roleEntries
                .sort((a, b) => b[1] - a[1])
                .map(([role, count]) => (
                  <RoleBar key={role} role={role} count={count} max={maxRoleCount} />
                ))
          }
        </div>

        {/* ── Top queries ── */}
        <div className="analytics-card">
          <h3 className="analytics-card-title">Top Queries</h3>
          {overview.top_queries?.length === 0
            ? <p className="analytics-empty">No queries yet</p>
            : <ol className="top-list">
                {overview.top_queries?.map((q, i) => (
                  <li key={i} className="top-list-item">
                    <span className="top-query">{q.query}</span>
                    <span className="top-count">{q.count}×</span>
                  </li>
                ))}
              </ol>
          }
        </div>

        {/* ── Access walls ── */}
        {overview.top_denied_documents?.length > 0 && (
          <div className="analytics-card">
            <h3 className="analytics-card-title">Top Access-Wall Documents</h3>
            <ol className="top-list">
              {overview.top_denied_documents.map((d, i) => (
                <li key={i} className="top-list-item">
                  <span className="top-query">{d.doc_id}</span>
                  <span className="top-count denied">{d.deny_count} denied</span>
                </li>
              ))}
            </ol>
          </div>
        )}
      </div>

      {/* ── Recent activity ── */}
      <div className="analytics-card full-width">
        <h3 className="analytics-card-title">Recent Activity</h3>
        <table className="activity-table">
          <thead>
            <tr><th>Time</th><th>User</th><th>Role(s)</th><th>Action</th><th>Detail</th><th>Access</th></tr>
          </thead>
          <tbody>
            {activity.slice(0, 20).map((log, i) => (
              <tr key={i} className={log.access_denied_event ? 'denied-row' : ''}>
                <td className="activity-time">{new Date(log.timestamp).toLocaleTimeString()}</td>
                <td className="activity-user">{log.user_name || log.user_email}</td>
                <td className="activity-roles">
                  {(log.roles ?? []).map(r => (
                    <span key={r} className="role-tag small">{r.replace(/_/g,' ')}</span>
                  ))}
                </td>
                <td><span className={`action-tag ${log.action}`}>{log.action}</span></td>
                <td className="activity-detail">
                  {log.action === 'chat_query' ? log.query?.slice(0, 60) : log.doc_id ?? ''}
                </td>
                <td>
                  {log.access_denied_event
                    ? <span className="access-denied-tag">⚠ {log.chunks_denied} denied</span>
                    : log.action === 'chat_query'
                      ? <span className="access-ok-tag">✓ {log.chunks_allowed}</span>
                      : null
                  }
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
