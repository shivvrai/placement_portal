/**
 * Faculty & HOD portal dashboard — backed by `/faculty/*` endpoints.
 */
import { useEffect, useState } from 'react';
import { Outlet } from 'react-router-dom';
import AppSidebar from '../../components/AppSidebar';
import NotificationBell from '../../components/NotificationBell';
import { facultyApi } from '../../api/endpoints';

const FACULTY_NAV = [
  {
    label: null,
    items: [
      { path: '/faculty/dashboard', icon: '🎓', label: 'Department Analytics' },
      { path: '/faculty/notifications', icon: '🔔', label: 'Notifications' },
    ],
  },
];

export function FacultyLayout() {
  return (
    <div className="layout">
      <AppSidebar logo="CCIP" subtitle="Faculty / HOD Portal" navItems={FACULTY_NAV} />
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

export default function FacultyDashboard() {
  const [dashboard, setDashboard] = useState(null);
  const [students, setStudents] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        setLoading(true);
        const [dashRes, studRes] = await Promise.all([
          facultyApi.getDashboard(),
          facultyApi.getStudents({ per_page: 25 }),
        ]);
        if (!active) return;
        setDashboard(dashRes.data);
        setStudents(studRes.data?.students || studRes.data?.data || []);
      } catch (err) {
        if (active) setError(err.response?.data?.detail || 'Failed to load faculty analytics.');
      } finally {
        if (active) setLoading(false);
      }
    }
    load();
    return () => { active = false; };
  }, []);

  if (loading) return <div className="page-body">Loading department analytics...</div>;
  if (error) return <div className="page-body" style={{ color: '#ef4444' }}>{error}</div>;

  return (
    <div>
      <div className="page-header">
        <h1>Department Faculty Intelligence ({dashboard?.department_code || 'Dept'})</h1>
        <p>Monitor student readiness, placements, and at-risk cohorts</p>
      </div>
      <div className="page-body" style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-6)' }}>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: 'var(--space-4)' }}>
          <div className="card">
            <div style={{ color: 'var(--text-muted)', fontSize: 'var(--font-size-xs)' }}>Total Students</div>
            <div style={{ fontSize: 'var(--font-size-2xl)', fontWeight: 700 }}>{dashboard?.total_students ?? students.length}</div>
          </div>
          <div className="card">
            <div style={{ color: 'var(--text-muted)', fontSize: 'var(--font-size-xs)' }}>Placed Students</div>
            <div style={{ fontSize: 'var(--font-size-2xl)', fontWeight: 700, color: '#22c55e' }}>{dashboard?.placed_count ?? 0}</div>
          </div>
          <div className="card">
            <div style={{ color: 'var(--text-muted)', fontSize: 'var(--font-size-xs)' }}>At-Risk Students</div>
            <div style={{ fontSize: 'var(--font-size-2xl)', fontWeight: 700, color: '#ef4444' }}>{dashboard?.at_risk_count ?? 0}</div>
          </div>
          <div className="card">
            <div style={{ color: 'var(--text-muted)', fontSize: 'var(--font-size-xs)' }}>Avg CGPA</div>
            <div style={{ fontSize: 'var(--font-size-2xl)', fontWeight: 700 }}>{dashboard?.avg_cgpa ?? '—'}</div>
          </div>
        </div>

        <div className="card">
          <h2 style={{ fontSize: 'var(--font-size-lg)', marginBottom: 'var(--space-4)' }}>Department Roster</h2>
          <div style={{ overflowX: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left' }}>
              <thead>
                <tr style={{ borderBottom: '1px solid var(--border-color)' }}>
                  <th style={{ padding: 10 }}>Roll No</th>
                  <th style={{ padding: 10 }}>Student</th>
                  <th style={{ padding: 10 }}>CGPA</th>
                  <th style={{ padding: 10 }}>Skill Score</th>
                  <th style={{ padding: 10 }}>Status</th>
                  <th style={{ padding: 10 }}>Risk</th>
                </tr>
              </thead>
              <tbody>
                {students.map((s) => (
                  <tr key={s.student_id || s.roll_number} style={{ borderBottom: '1px solid var(--bg-tertiary)' }}>
                    <td style={{ padding: 10 }}>{s.roll_number}</td>
                    <td style={{ padding: 10 }}>{s.first_name} {s.last_name}</td>
                    <td style={{ padding: 10 }}>{s.cgpa ?? '—'}</td>
                    <td style={{ padding: 10 }}>{s.skill_score}%</td>
                    <td style={{ padding: 10 }}>{s.placement_status}</td>
                    <td style={{ padding: 10, color: s.is_at_risk ? '#ef4444' : '#22c55e' }}>
                      {s.is_at_risk ? (s.risk_level || 'at-risk') : 'On Track'}
                    </td>
                  </tr>
                ))}
                {students.length === 0 && (
                  <tr><td colSpan={6} style={{ padding: 16, textAlign: 'center', color: 'var(--text-muted)' }}>No students found in department.</td></tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
