/**
 * Faculty & HOD portal dashboard — backed by `/faculty/*` endpoints.
 * Includes department switcher, placement & readiness KPIs, Recharts
 * skill/curriculum/batch visualizations, and filterable at-risk student roster.
 */
import { useEffect, useState, useCallback } from 'react';
import { Outlet } from 'react-router-dom';
import {
  RadarChart, Radar, PolarGrid, PolarAngleAxis, ResponsiveContainer,
  BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid,
} from 'recharts';
import AppSidebar from '../../components/AppSidebar';
import NotificationBell from '../../components/NotificationBell';
import { DashboardSkeleton, ErrorBanner, EmptyState } from '../../components/ui/StateViews';
import ChartTooltip from '../../components/ui/ChartTooltip';
import { facultyApi } from '../../api/endpoints';
import { useAuth } from '../../context/AuthContext';

const FACULTY_NAV = [
  {
    label: null,
    items: [
      { path: '/faculty/dashboard', icon: '🎓', label: 'Department Analytics' },
      { path: '/faculty/notifications', icon: '🔔', label: 'Notifications' },
    ],
  },
];

const DEPT_CODES = ['CS', 'IT', 'ECE', 'AIDS', 'ME', 'EEE'];

export function FacultyLayout() {
  return (
    <div className="layout">
      <AppSidebar logo="CCIP" subtitle="Faculty / HOD Portal" navItems={FACULTY_NAV} />
      <main className="main-content">
        <header className="portal-topbar">
          <span className="badge badge-primary">Faculty / HOD Portal</span>
          <NotificationBell />
        </header>
        <Outlet />
      </main>
    </div>
  );
}

export default function FacultyDashboard() {
  const { user } = useAuth();
  // Faculty and HODs are limited to their own department (the server picks it when no code is
  // sent); only admins can switch between departments.
  const canSwitchDept = user?.role === 'admin';
  const [deptCode, setDeptCode] = useState(canSwitchDept ? 'CS' : null);
  const [atRiskOnly, setAtRiskOnly] = useState(false);
  const [dashboard, setDashboard] = useState(null);
  const [students, setStudents] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = useCallback(async (targetDept = deptCode, riskFilter = atRiskOnly) => {
    try {
      setLoading(true);
      setError('');
      const [dashRes, studRes] = await Promise.all([
        facultyApi.getDashboard(targetDept || undefined),
        facultyApi.getStudents({
          department_code: targetDept || undefined,
          at_risk_only: riskFilter || undefined,
          per_page: 25,
        }),
      ]);
      setDashboard(dashRes.data);
      setStudents(studRes.data?.students || studRes.data?.data || []);
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to load faculty analytics.');
    } finally {
      setLoading(false);
    }
  }, [deptCode, atRiskOnly]);

  useEffect(() => {
    load(deptCode, atRiskOnly);
  }, [deptCode, atRiskOnly, load]);

  return (
    <div>
      <div className="page-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: 'var(--space-3)' }}>
        <div>
          <h1>Faculty Intelligence — {dashboard?.department_name || deptCode || 'My Department'}</h1>
          <p>Department placement readiness, curriculum coverage, and at-risk student counseling</p>
        </div>
        <div style={{ display: 'flex', gap: 'var(--space-3)', alignItems: 'center', flexWrap: 'wrap' }}>
          {canSwitchDept && (
            <select
              aria-label="Select department"
              value={deptCode}
              onChange={(e) => setDeptCode(e.target.value)}
              className="input"
              style={{ height: 34, padding: '4px 32px 4px 12px', fontSize: 'var(--font-size-xs)' }}
            >
              {DEPT_CODES.map((c) => (
                <option key={c} value={c}>{c} Department</option>
              ))}
            </select>
          )}
          <button
            type="button"
            className={`btn ${atRiskOnly ? 'btn-primary' : 'btn-secondary'}`}
            onClick={() => setAtRiskOnly((v) => !v)}
            style={{ height: 34, fontSize: 'var(--font-size-xs)' }}
          >
            {atRiskOnly ? '⚠️ Showing At-Risk Only' : 'Filter At-Risk'}
          </button>
        </div>
      </div>

      <div className="page-body" style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-6)' }}>
        <ErrorBanner message={error} onRetry={() => load(deptCode, atRiskOnly)} />

        {loading ? (
          <DashboardSkeleton cards={4} panels={2} />
        ) : (
          <>
            {/* KPI Row (matched to FacultyDashboardResponse schema) */}
            <div className="stat-grid">
              <div className="stat-card">
                <div className="stat-card-label">Students &amp; Placement</div>
                <div className="stat-card-value" style={{ color: 'var(--accent-success)' }}>
                  {dashboard?.placed_count ?? 0}
                  <span style={{ fontSize: 'var(--font-size-base)', color: 'var(--text-muted)' }}>
                    {' '}/ {dashboard?.total_students ?? 0}
                  </span>
                </div>
                <div style={{ fontSize: 'var(--font-size-xs)', color: 'var(--text-muted)', marginTop: 4 }}>
                  {dashboard?.placement_pct ?? 0}% of eligible ({dashboard?.eligible_count ?? 0}) · {dashboard?.total_offers ?? 0} offers
                </div>
              </div>

              <div className="stat-card">
                <div className="stat-card-label">Avg &amp; Median CTC</div>
                <div className="stat-card-value">
                  {dashboard?.avg_ctc_lpa ? `₹${dashboard.avg_ctc_lpa}L` : '—'}
                </div>
                <div style={{ fontSize: 'var(--font-size-xs)', color: 'var(--text-muted)', marginTop: 4 }}>
                  Median ₹{dashboard?.median_ctc_lpa ?? 0}L · High ₹{dashboard?.highest_ctc_lpa ?? 0}L
                </div>
              </div>

              <div className="stat-card">
                <div className="stat-card-label">Curriculum Coverage</div>
                <div className="stat-card-value" style={{ color: 'var(--accent-primary)' }}>
                  {dashboard?.curriculum_coverage ?? 0}%
                </div>
                <div style={{ fontSize: 'var(--font-size-xs)', color: 'var(--text-muted)', marginTop: 4 }}>
                  {dashboard?.subjects_high_gap ?? 0} high-gap subjects · Avg Skill {dashboard?.avg_skill_score ?? 0}%
                </div>
              </div>

              <div className="stat-card">
                <div className="stat-card-label">Students At Risk</div>
                <div className="stat-card-value" style={{ color: (dashboard?.students_at_risk ?? 0) > 0 ? 'var(--accent-danger)' : 'var(--accent-success)' }}>
                  {dashboard?.students_at_risk ?? 0}
                </div>
                <div style={{ fontSize: 'var(--font-size-xs)', color: 'var(--text-muted)', marginTop: 4 }}>
                  CGPA &lt; 7.0 or Skill Score &lt; 50%
                </div>
              </div>
            </div>

            {/* Charts: Skill Radar vs Benchmark & Subject Curriculum Gaps */}
            <div className="grid-2">
              <div className="card">
                <h2 style={{ fontSize: 'var(--font-size-lg)', fontWeight: 600, marginBottom: 'var(--space-4)' }}>
                  Skill Profile vs Industry Benchmark
                </h2>
                {dashboard?.skill_radar?.length > 0 ? (
                  <ResponsiveContainer width="100%" height={240}>
                    <RadarChart data={dashboard.skill_radar}>
                      <PolarGrid stroke="var(--border-color)" />
                      <PolarAngleAxis dataKey="skill" tick={{ fill: 'var(--text-muted)', fontSize: 11 }} />
                      <Tooltip content={<ChartTooltip unit="%" />} />
                      <Radar name="Dept Avg" dataKey="score" stroke="#6366f1" fill="#6366f1" fillOpacity={0.28} />
                      <Radar name="Benchmark" dataKey="benchmark" stroke="#10b981" fill="#10b981" fillOpacity={0.12} />
                    </RadarChart>
                  </ResponsiveContainer>
                ) : (
                  <EmptyState icon="🕸️" title="No skill radar data available" />
                )}
              </div>

              <div className="card">
                <h2 style={{ fontSize: 'var(--font-size-lg)', fontWeight: 600, marginBottom: 'var(--space-4)' }}>
                  Top Curriculum Gap Subjects
                </h2>
                {dashboard?.subject_gap_rank?.length > 0 ? (
                  <ResponsiveContainer width="100%" height={240}>
                    <BarChart data={dashboard.subject_gap_rank.slice(0, 5)} layout="vertical" margin={{ left: 10, right: 12 }}>
                      <CartesianGrid stroke="var(--border-color)" strokeDasharray="4 4" horizontal={false} />
                      <XAxis type="number" domain={[0, 100]} tick={{ fill: 'var(--text-muted)', fontSize: 11 }} />
                      <YAxis type="category" dataKey="subject" width={130} tick={{ fill: 'var(--text-secondary)', fontSize: 11 }} />
                      <Tooltip content={<ChartTooltip unit="%" />} />
                      <Bar dataKey="gap" name="Gap Score" fill="#f59e0b" radius={[0, 6, 6, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                ) : (
                  <EmptyState icon="📚" title="No curriculum gaps found" />
                )}
              </div>
            </div>

            {/* Batch Skill Progression + Top Recruiters */}
            <div className="grid-2">
              <div className="card">
                <h2 style={{ fontSize: 'var(--font-size-lg)', fontWeight: 600, marginBottom: 'var(--space-4)' }}>
                  Batch-wise Average Skill Score
                </h2>
                {dashboard?.batch_skill?.length > 0 ? (
                  <ResponsiveContainer width="100%" height={200}>
                    <BarChart data={dashboard.batch_skill} margin={{ left: -8, right: 8 }}>
                      <CartesianGrid stroke="var(--border-color)" strokeDasharray="4 4" vertical={false} />
                      <XAxis dataKey="batch" tick={{ fill: 'var(--text-muted)', fontSize: 11 }} />
                      <YAxis domain={[0, 100]} tick={{ fill: 'var(--text-muted)', fontSize: 11 }} />
                      <Tooltip content={<ChartTooltip unit="%" />} />
                      <Bar dataKey="score" name="Skill Score" fill="#06b6d4" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                ) : (
                  <EmptyState icon="📊" title="No batch skill history" />
                )}
              </div>

              <div className="card">
                <h2 style={{ fontSize: 'var(--font-size-lg)', fontWeight: 600, marginBottom: 'var(--space-4)' }}>
                  Top Department Recruiters
                </h2>
                {dashboard?.top_recruiters?.length > 0 ? (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-3)' }}>
                    {dashboard.top_recruiters.map((r) => (
                      <div
                        key={r.company_name}
                        style={{
                          display: 'flex',
                          justifyContent: 'space-between',
                          alignItems: 'center',
                          padding: '10px 14px',
                          background: 'var(--bg-tertiary)',
                          borderRadius: 'var(--border-radius-sm)',
                        }}
                      >
                        <span style={{ fontWeight: 600, fontSize: 'var(--font-size-sm)' }}>{r.company_name}</span>
                        <span className="badge badge-success">{r.hires_count} hires</span>
                      </div>
                    ))}
                  </div>
                ) : (
                  <EmptyState icon="🏢" title="No recruiter hires recorded yet for this department" />
                )}
              </div>
            </div>

            {/* Department Student Roster */}
            <div className="card">
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 'var(--space-4)' }}>
                <h2 style={{ fontSize: 'var(--font-size-lg)', fontWeight: 600 }}>Department Student Roster</h2>
                <span className="badge badge-primary">{students.length} shown</span>
              </div>
              <div className="table-container">
                <table>
                  <thead>
                    <tr>
                      <th>Roll No</th>
                      <th>Student</th>
                      <th>CGPA</th>
                      <th>Skill Score</th>
                      <th>Status</th>
                      <th>Risk</th>
                    </tr>
                  </thead>
                  <tbody>
                    {students.map((s) => (
                      <tr key={s.student_id || s.roll_number}>
                        <td style={{ fontFamily: 'var(--font-mono)', fontSize: 'var(--font-size-xs)' }}>{s.roll_number}</td>
                        <td style={{ fontWeight: 500 }}>{s.first_name} {s.last_name}</td>
                        <td>{s.cgpa ?? '—'}</td>
                        <td>{s.skill_score}%</td>
                        <td>
                          <span className={`badge ${s.placement_status === 'placed' ? 'badge-success' : 'badge-primary'}`}>
                            {s.placement_status}
                          </span>
                        </td>
                        <td>
                          <span className={`badge ${s.is_at_risk ? 'badge-danger' : 'badge-success'}`}>
                            {s.is_at_risk ? (s.risk_level || 'at-risk') : 'On Track'}
                          </span>
                        </td>
                      </tr>
                    ))}
                    {students.length === 0 && (
                      <tr>
                        <td colSpan={6}>
                          <EmptyState icon="🎓" title="No students match the current filter" />
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
