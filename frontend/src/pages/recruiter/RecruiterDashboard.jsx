/**
 * Recruiter CRM portal dashboard — backed by `/recruiter/*` endpoints.
 * Fixes API response keys (`shortlisted_total`, `selected_total`) and adds
 * interactive anonymized applicant review + interview feedback submission.
 */
import { useEffect, useState, useCallback } from 'react';
import { Outlet } from 'react-router-dom';
import AppSidebar from '../../components/AppSidebar';
import NotificationBell from '../../components/NotificationBell';
import { DashboardSkeleton, ErrorBanner, EmptyState } from '../../components/ui/StateViews';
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
        <header className="portal-topbar">
          <span className="badge badge-primary">Recruiter CRM</span>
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
  const [selectedDrive, setSelectedDrive] = useState(null);
  const [applicants, setApplicants] = useState([]);
  const [loadingApplicants, setLoadingApplicants] = useState(false);
  const [applicantsError, setApplicantsError] = useState('');
  const [feedbackApp, setFeedbackApp] = useState(null);
  const [feedbackForm, setFeedbackForm] = useState({ stage: 'Technical Interview', rating: 4, outcome: 'pass', comments: '' });
  const [feedbackSaving, setFeedbackSaving] = useState(false);
  const [feedbackNotice, setFeedbackNotice] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    try {
      setLoading(true);
      setError('');
      const [dashRes, drivesRes] = await Promise.all([
        recruiterApi.getDashboard(),
        recruiterApi.getDrives(),
      ]);
      setStats(dashRes.data);
      const list = Array.isArray(drivesRes.data) ? drivesRes.data : [];
      setDrives(list);
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to load recruiter portal.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const loadDriveApplicants = async (drive) => {
    setSelectedDrive(drive);
    setFeedbackApp(null);
    setFeedbackNotice('');
    setApplicantsError('');
    try {
      setLoadingApplicants(true);
      const res = await recruiterApi.getDriveApplicants(drive.id);
      setApplicants(Array.isArray(res.data) ? res.data : []);
    } catch (err) {
      setApplicants([]);
      setApplicantsError(err.response?.data?.detail || 'Failed to load drive applicants.');
    } finally {
      setLoadingApplicants(false);
    }
  };

  const handleFeedbackSubmit = async (e) => {
    e.preventDefault();
    if (!feedbackApp) return;
    try {
      setFeedbackSaving(true);
      await recruiterApi.submitFeedback(feedbackApp.application_id, {
        ...feedbackForm,
        rating: Number(feedbackForm.rating),
      });
      setFeedbackNotice(`Feedback saved for ${feedbackApp.display_name}.`);
      setFeedbackApp(null);
      if (selectedDrive) await loadDriveApplicants(selectedDrive);
    } catch (err) {
      setFeedbackNotice(err.response?.data?.detail || 'Failed to submit feedback.');
    } finally {
      setFeedbackSaving(false);
    }
  };

  return (
    <div>
      <div className="page-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: 'var(--space-3)' }}>
        <div>
          <h1>Recruiter Portal</h1>
          <p>Review company campus drives, anonymized shortlisted talent, and submit interview evaluations</p>
        </div>
        <button className="btn btn-secondary" onClick={load} disabled={loading} style={{ fontSize: 'var(--font-size-xs)' }}>
          {loading ? 'Refreshing...' : '🔄 Refresh'}
        </button>
      </div>

      <div className="page-body" style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-6)' }}>
        <ErrorBanner message={error} onRetry={load} />

        {loading ? (
          <DashboardSkeleton cards={3} panels={2} />
        ) : (
          <>
            <div className="stat-grid">
              <div className="stat-card">
                <div className="stat-card-label">Active Drives</div>
                <div className="stat-card-value">{stats?.active_drives ?? drives.length}</div>
                <div style={{ fontSize: 'var(--font-size-xs)', color: 'var(--text-muted)', marginTop: 4 }}>
                  {drives.length} total drives for company
                </div>
              </div>
              <div className="stat-card">
                <div className="stat-card-label">Shortlisted Candidates</div>
                <div className="stat-card-value" style={{ color: 'var(--accent-primary)' }}>
                  {stats?.shortlisted_total ?? 0}
                </div>
                <div style={{ fontSize: 'var(--font-size-xs)', color: 'var(--text-muted)', marginTop: 4 }}>
                  In screening &amp; technical rounds
                </div>
              </div>
              <div className="stat-card">
                <div className="stat-card-label">Selected / Offers</div>
                <div className="stat-card-value" style={{ color: 'var(--accent-success)' }}>
                  {stats?.selected_total ?? 0}
                </div>
                <div style={{ fontSize: 'var(--font-size-xs)', color: 'var(--text-muted)', marginTop: 4 }}>
                  Candidates extended campus offers
                </div>
              </div>
            </div>

            <div className="grid-2">
              <div className="card">
                <h2 style={{ fontSize: 'var(--font-size-lg)', fontWeight: 600, marginBottom: 'var(--space-4)' }}>
                  Company Placement Drives
                </h2>
                {drives.length === 0 ? (
                  <EmptyState icon="💼" title="No active drives linked to your company yet" />
                ) : (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                    {drives.map((d) => {
                      const isSel = selectedDrive?.id === d.id;
                      return (
                        <div
                          key={d.id}
                          onClick={() => loadDriveApplicants(d)}
                          style={{
                            padding: 14,
                            borderRadius: 'var(--border-radius)',
                            border: `1px solid ${isSel ? 'var(--accent-primary)' : 'var(--border-color)'}`,
                            background: isSel ? 'var(--accent-primary-subtle)' : 'var(--bg-tertiary)',
                            display: 'flex',
                            justifyContent: 'space-between',
                            alignItems: 'center',
                            gap: 12,
                            cursor: 'pointer',
                          }}
                        >
                          <div>
                            <div style={{ fontWeight: 700, fontSize: 'var(--font-size-sm)' }}>{d.title}</div>
                            <div style={{ fontSize: 'var(--font-size-xs)', color: 'var(--text-muted)', marginTop: 2 }}>
                              {d.company_name} · Status: <strong>{d.status}</strong>
                              {d.drive_date ? ` · ${d.drive_date}` : ''}
                            </div>
                          </div>
                          <div style={{ fontSize: 'var(--font-size-xs)', textAlign: 'right', whiteSpace: 'nowrap' }}>
                            <div>Shortlisted: <strong>{d.shortlisted_count}</strong></div>
                            <div style={{ color: 'var(--accent-success)' }}>Selected: <strong>{d.selected_count}</strong></div>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>

              <div className="card">
                <h2 style={{ fontSize: 'var(--font-size-lg)', fontWeight: 600, marginBottom: 'var(--space-4)' }}>
                  {selectedDrive ? `Anonymized Applicants — ${selectedDrive.title}` : 'Select a Drive to Inspect Candidates'}
                </h2>
                {feedbackNotice && (
                  <div style={{ marginBottom: 12, padding: '8px 12px', borderRadius: 8, background: 'rgba(16,185,129,0.12)', color: 'var(--accent-success)', fontSize: 'var(--font-size-xs)' }}>
                    {feedbackNotice}
                  </div>
                )}
                {applicantsError && (
                  <ErrorBanner message={applicantsError} onRetry={() => loadDriveApplicants(selectedDrive)} />
                )}
                {!selectedDrive ? (
                  <EmptyState icon="👈" title="Choose a company drive" description="Click any drive on the left to review anonymized shortlisted and selected candidates." />
                ) : loadingApplicants ? (
                  <div style={{ padding: 'var(--space-6)', textAlign: 'center', color: 'var(--text-muted)' }}>Loading anonymized candidates...</div>
                ) : applicantsError ? null : applicants.length === 0 ? (
                  <EmptyState icon="👥" title="No shortlisted or selected candidates yet" />
                ) : (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                    {applicants.map((a) => (
                      <div key={a.application_id} style={{ padding: 12, borderRadius: 10, background: 'var(--bg-tertiary)', border: '1px solid var(--border-color)' }}>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                          <div>
                            <strong style={{ fontSize: 'var(--font-size-sm)' }}>{a.display_name}</strong>
                            <div style={{ fontSize: 'var(--font-size-xs)', color: 'var(--text-muted)' }}>
                              {a.department || 'Dept'} · CGPA {a.cgpa ?? '—'} · {a.project_count} project(s)
                            </div>
                          </div>
                          <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
                            <span className={`badge ${a.status === 'selected' ? 'badge-success' : 'badge-primary'}`}>
                              {a.status}
                            </span>
                            <button
                              type="button"
                              className="btn btn-secondary"
                              style={{ height: 28, fontSize: 'var(--font-size-xs)', padding: '0 10px' }}
                              onClick={() => setFeedbackApp(a)}
                            >
                              Evaluate
                            </button>
                          </div>
                        </div>
                        {a.skills?.length > 0 && (
                          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4, marginTop: 8 }}>
                            {a.skills.slice(0, 6).map((sk, idx) => (
                              <span key={idx} className="badge badge-primary" style={{ fontSize: '0.68rem', padding: '1px 8px' }}>
                                {sk.name}
                              </span>
                            ))}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                )}

                {feedbackApp && (
                  <form onSubmit={handleFeedbackSubmit} style={{ marginTop: 16, padding: 14, borderRadius: 10, background: 'var(--bg-secondary)', border: '1px solid var(--accent-primary)', display: 'flex', flexDirection: 'column', gap: 10 }}>
                    <div style={{ fontWeight: 600, fontSize: 'var(--font-size-sm)' }}>
                      Submit Interview Evaluation — {feedbackApp.display_name}
                    </div>
                    <div className="grid-3">
                      <input
                        className="input"
                        value={feedbackForm.stage}
                        onChange={(e) => setFeedbackForm({ ...feedbackForm, stage: e.target.value })}
                        placeholder="Stage"
                        required
                      />
                      <select
                        className="input"
                        value={feedbackForm.rating}
                        onChange={(e) => setFeedbackForm({ ...feedbackForm, rating: Number(e.target.value) })}
                      >
                        {[5, 4, 3, 2, 1].map((r) => <option key={r} value={r}>Rating: {r}/5</option>)}
                      </select>
                      <select
                        className="input"
                        value={feedbackForm.outcome}
                        onChange={(e) => setFeedbackForm({ ...feedbackForm, outcome: e.target.value })}
                      >
                        <option value="pass">Pass</option>
                        <option value="on_hold">On Hold</option>
                        <option value="fail">Fail</option>
                      </select>
                    </div>
                    <textarea
                      className="input"
                      style={{ height: 68, paddingTop: 8 }}
                      value={feedbackForm.comments}
                      onChange={(e) => setFeedbackForm({ ...feedbackForm, comments: e.target.value })}
                      placeholder="Technical & problem-solving notes..."
                    />
                    <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end' }}>
                      <button type="button" className="btn btn-ghost" onClick={() => setFeedbackApp(null)}>Cancel</button>
                      <button type="submit" className="btn btn-primary" disabled={feedbackSaving}>
                        {feedbackSaving ? 'Saving...' : 'Save Evaluation'}
                      </button>
                    </div>
                  </form>
                )}
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
