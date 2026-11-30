/**
 * Recruiter CRM portal dashboard — backed by `/recruiter/*` endpoints.
 */
import { useEffect, useState } from 'react';
import { Outlet } from 'react-router-dom';
import AppSidebar from '../../components/AppSidebar';
import NotificationBell from '../../components/NotificationBell';
import { recruiterApi } from '../../api/endpoints';

const RECRUITER_NAV = [
  {
    label: null,
    items: [
      { path: '/recruiter/dashboard', icon: '💼', label: 'Recruiter Hub' },
      { path: '/recruiter/notifications', icon: '🔔', label: 'Notifications' },
    ],
  },
];

export function RecruiterLayout() {
  return (
    <div className="layout">
      <AppSidebar logo="CCIP" subtitle="Recruiter CRM" navItems={RECRUITER_NAV} />
      <main className="main-content">
        <header style={{
          display: 'flex', justifyContent: 'flex-end', alignItems: 'center',
          padding: '10px 28px', borderBottom: '1px solid var(--border-color)',
          background: 'var(--bg-secondary)', height: 'var(--header-height)',
        }}>
          <NotificationBell />
        </header>
        <Outlet />
      </main>
    </div>
  );
}

export default function RecruiterDashboard() {
  const [stats, setStats] = useState(null);
  const [drives, setDrives] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        setLoading(true);
        const [dashRes, drivesRes] = await Promise.all([
          recruiterApi.getDashboard(),
          recruiterApi.getDrives(),
        ]);
        if (!active) return;
        setStats(dashRes.data);
        setDrives(Array.isArray(drivesRes.data) ? drivesRes.data : []);
      } catch (err) {
        if (active) setError(err.response?.data?.detail || 'Failed to load recruiter portal.');
      } finally {
        if (active) setLoading(false);
      }
    }
    load();
    return () => { active = false; };
  }, []);

  if (loading) return <div className="page-body">Loading recruiter workspace...</div>;
  if (error) return <div className="page-body" style={{ color: '#ef4444' }}>{error}</div>;

  return (
    <div>
      <div className="page-header">
        <h1>Recruiter Portal</h1>
        <p>Manage company campus drives and shortlisted applicants</p>
      </div>
      <div className="page-body" style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-6)' }}>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: 'var(--space-4)' }}>
          <div className="card">
            <div style={{ color: 'var(--text-muted)', fontSize: 'var(--font-size-xs)' }}>Active Drives</div>
            <div style={{ fontSize: 'var(--font-size-2xl)', fontWeight: 700 }}>{stats?.active_drives ?? drives.length}</div>
          </div>
          <div className="card">
            <div style={{ color: 'var(--text-muted)', fontSize: 'var(--font-size-xs)' }}>Shortlisted Candidates</div>
            <div style={{ fontSize: 'var(--font-size-2xl)', fontWeight: 700, color: '#6366f1' }}>{stats?.shortlisted_candidates ?? 0}</div>
          </div>
          <div className="card">
            <div style={{ color: 'var(--text-muted)', fontSize: 'var(--font-size-xs)' }}>Selected / Offers</div>
            <div style={{ fontSize: 'var(--font-size-2xl)', fontWeight: 700, color: '#22c55e' }}>{stats?.selected_candidates ?? 0}</div>
          </div>
        </div>

        <div className="card">
          <h2 style={{ fontSize: 'var(--font-size-lg)', marginBottom: 'var(--space-4)' }}>Company Placement Drives</h2>
          {drives.length === 0 ? (
            <p style={{ color: 'var(--text-muted)' }}>No active drives linked to your company yet.</p>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              {drives.map((d) => (
                <div key={d.id} style={{ padding: 14, borderRadius: 10, border: '1px solid var(--border-color)', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <div>
                    <div style={{ fontWeight: 700 }}>{d.title}</div>
                    <div style={{ fontSize: 'var(--font-size-xs)', color: 'var(--text-muted)' }}>
                      {d.company_name} · Status: {d.status}
                    </div>
                  </div>
                  <div style={{ fontSize: 'var(--font-size-sm)' }}>
                    Shortlisted: <strong>{d.shortlisted_count}</strong> · Selected: <strong>{d.selected_count}</strong>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
