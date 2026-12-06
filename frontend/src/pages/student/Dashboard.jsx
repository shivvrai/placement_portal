/**
 * Student Dashboard — main landing page for students.
 * Connected to live DB-derived summary (/students/me/dashboard), ML matching,
 * skill gap analysis, assessments, and campus drives.
 */

import { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { intelligenceApi, placementApi, studentApi } from '../../api/endpoints';
import {
  RadarChart, Radar, PolarGrid, PolarAngleAxis, ResponsiveContainer,
  BarChart, Bar, XAxis, YAxis, Tooltip, Cell, CartesianGrid,
} from 'recharts';
import { DashboardSkeleton, ErrorBanner, EmptyState } from '../../components/ui/StateViews';
import ChartTooltip from '../../components/ui/ChartTooltip';

const STATUS_COLORS = {
  applied: '#6366f1',
  shortlisted: '#06b6d4',
  in_progress: '#f59e0b',
  selected: '#22c55e',
  rejected: '#ef4444',
  withdrawn: '#64748b',
};

function StatCard({ label, value, unit, sub, icon, to }) {
  const inner = (
    <div className="stat-card" style={{ cursor: to ? 'pointer' : 'default' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
        <div className="stat-card-label">{label}</div>
        <span style={{ fontSize: '1.4rem' }}>{icon}</span>
      </div>
      <div className="stat-card-value">
        {value}<span style={{ fontSize: 'var(--font-size-lg)' }}>{unit}</span>
      </div>
      {sub && (
        <div style={{ fontSize: 'var(--font-size-xs)', color: 'var(--text-muted)', marginTop: 4 }}>
          {sub}
        </div>
      )}
    </div>
  );
  return to ? <Link to={to} style={{ textDecoration: 'none' }}>{inner}</Link> : inner;
}

function SectionHeader({ title, action }) {
  return (
    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 'var(--space-4)' }}>
      <h2 style={{ fontSize: 'var(--font-size-lg)', fontWeight: 600 }}>{title}</h2>
      {action}
    </div>
  );
}

export default function StudentDashboard() {
  const { user } = useAuth();
  const [summary, setSummary] = useState(null);
  const [stats, setStats] = useState({
    skill_score: 0,
    match_count: 0,
    applications: 0,
  });
  const [matches, setMatches] = useState([]);
  const [gaps, setGaps] = useState([]);
  const [drives, setDrives] = useState([]);
  const [radarData, setRadarData] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const fetchDashboard = async () => {
    try {
      setLoading(true);
      setError(null);

      const [summaryRes, matchesRes, gapRes, drivesRes, skillsRes, applicationsRes] =
        await Promise.allSettled([
          studentApi.getMyDashboard(),
          intelligenceApi.getMatches(user.id, { limit: 10 }),
          intelligenceApi.getSkillGap(user.id, 'Software Engineer'),
          placementApi.getDrives({ per_page: 50 }),
          studentApi.getMySkills(),
          placementApi.getMyApplications(),
        ]);

      if (summaryRes.status === 'rejected' && matchesRes.status === 'rejected' && drivesRes.status === 'rejected') {
        throw new Error('Unable to reach backend services');
      }

      const dashData = summaryRes.status === 'fulfilled' ? summaryRes.value.data : null;
      setSummary(dashData);

      const matchesData = matchesRes.status === 'fulfilled' ? (matchesRes.value.data || []) : [];
      const gapData = gapRes.status === 'fulfilled' ? gapRes.value.data : null;
      const drivesData = drivesRes.status === 'fulfilled' ? (drivesRes.value.data?.data || drivesRes.value.data || []) : [];
      const skillsData = skillsRes.status === 'fulfilled' ? (skillsRes.value.data || []) : [];
      const applicationsData = applicationsRes.status === 'fulfilled' ? (applicationsRes.value.data || []) : [];

      const skillScore = Math.round(
        gapData?.overall_score ?? dashData?.skills_overview?.avg_confidence_pct ?? 0
      );
      const matchCount = matchesData.length;
      const applicationsCount = dashData?.application_summary?.total ?? applicationsData.length;

      setStats({
        skill_score: skillScore,
        match_count: matchCount,
        applications: applicationsCount,
      });

      setMatches(
        matchesData.slice(0, 3).map((job) => ({
          id: job.job_id || job.id,
          title: job.title,
          company: job.company_name || job.company || 'Recruiter',
          role_category: job.role_category || 'General',
          match_score: Math.round(job.match_score || 0),
        }))
      );

      setGaps(
        (gapData?.gaps || []).slice(0, 5).map((g) => ({
          skill: g.skill_name,
          gap: Math.round(g.gap > 1 ? g.gap : g.gap * 100),
        }))
      );

      setDrives(
        drivesData
          .filter((d) => ['open', 'upcoming', 'in_progress'].includes(d.status))
          .slice(0, 4)
          .map((d) => ({
            id: d.id,
            company: d.company?.name || d.company || 'Recruiter',
            role: d.title || (d.roles_offered?.[0]) || 'Campus Placement',
            deadline: d.registration_deadline ? d.registration_deadline.split('T')[0] : 'Open',
            min_cgpa: d.min_cgpa ? Number(d.min_cgpa).toFixed(1) : 'None',
            ctc: d.salary_ctc ? `₹${d.salary_ctc}L` : null,
          }))
      );

      if (skillsData.length > 0) {
        setRadarData(
          skillsData.slice(0, 6).map((s) => ({
            skill: s.skill?.name || s.skill_name || 'Skill',
            score: Math.round((s.confidence || 0) * (s.confidence <= 1 ? 100 : 1)),
          }))
        );
      } else if (dashData?.skills_overview?.top_skills?.length > 0) {
        setRadarData(
          dashData.skills_overview.top_skills.slice(0, 6).map((s) => ({
            skill: s.name,
            score: Math.round(s.confidence || 0),
          }))
        );
      } else if (gapData?.gaps?.length > 0) {
        setRadarData(
          gapData.gaps.slice(0, 6).map((g) => ({
            skill: g.skill_name,
            score: Math.round(g.current_score > 1 ? g.current_score : g.current_score * 100),
          }))
        );
      } else {
        setRadarData([]);
      }
    } catch (err) {
      console.error('Failed to load dashboard:', err);
      setError('Failed to load career intelligence dashboard. Please retry.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (user?.id) {
      fetchDashboard();
    }
  }, [user]);

  const matchColor = (score) =>
    score >= 80 ? 'var(--accent-success)' : score >= 65 ? 'var(--accent-warning)' : 'var(--accent-danger)';

  if (loading) {
    return (
      <div>
        <div className="page-header">
          <h1>Welcome back, {user?.first_name || 'Student'} 👋</h1>
          <p>Loading your live career intelligence snapshot...</p>
        </div>
        <DashboardSkeleton cards={5} panels={2} />
      </div>
    );
  }

  if (error) {
    return (
      <div className="page-body">
        <ErrorBanner message={error} onRetry={fetchDashboard} />
      </div>
    );
  }

  const profilePct = summary?.profile_completion?.percentage ?? 0;
  const acad = summary?.academic_performance;
  const assess = summary?.assessment_performance;
  const elig = summary?.placement_eligibility;
  const appSummary = summary?.application_summary;
  const appStatusData = Object.entries(appSummary?.by_status || {}).map(([status, count]) => ({
    status: status.replace('_', ' '),
    rawStatus: status,
    count,
    color: STATUS_COLORS[status] || '#6366f1',
  }));
  const recPrep = summary?.recommended_prep;

  return (
    <div>
      <div className="page-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: 'var(--space-4)' }}>
        <div>
          <h1>Welcome back, {user?.first_name || 'Student'} 👋</h1>
          <p>
            {acad?.department_name ? `${acad.department_name} · Sem ${acad.current_semester}` : "Here's your live career intelligence snapshot"}
          </p>
        </div>
        {elig && (
          <span className={`badge ${elig.is_cgpa_eligible ? 'badge-success' : 'badge-warning'}`} style={{ fontSize: 'var(--font-size-xs)', padding: '6px 12px' }}>
            {elig.is_cgpa_eligible
              ? `✓ Placement Eligible (${elig.eligible_open_drives}/${elig.total_open_drives} active drives)`
              : `Below CGPA floor (${elig.cgpa_floor})`}
          </span>
        )}
      </div>

      <div className="page-body" style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-8)' }}>
        {/* KPI Row */}
        <div className="stat-grid">
          <StatCard
            label="Profile Completion"
            value={profilePct}
            unit="%"
            sub={`${summary?.profile_completion?.completed_checks ?? 0}/${summary?.profile_completion?.total_checks ?? 8} milestones`}
            icon="👤"
            to="/student/profile"
          />
          <StatCard
            label="Academic CGPA"
            value={acad?.cgpa != null ? acad.cgpa.toFixed(2) : '—'}
            unit=""
            sub={acad?.attendance_pct != null ? `Attendance ${acad.attendance_pct}% · Marks ${acad.avg_marks_pct ?? '—'}%` : `Semester ${acad?.current_semester ?? '—'}`}
            icon="🎓"
            to="/student/profile"
          />
          <StatCard
            label="Skill Readiness"
            value={stats.skill_score}
            unit="%"
            sub={`${summary?.skills_overview?.verified_skills ?? 0}/${summary?.skills_overview?.total_skills ?? 0} verified skills`}
            icon="🎯"
            to="/student/skill-gap"
          />
          <StatCard
            label="Assessment Avg"
            value={assess?.completed_attempts ? assess.avg_score : '—'}
            unit={assess?.completed_attempts ? '%' : ''}
            sub={assess?.completed_attempts ? `${assess.completed_attempts} attempts · Best ${assess.best_score}%` : 'No attempts yet'}
            icon="📝"
            to="/student/assessments"
          />
          <StatCard
            label="Applications & Offers"
            value={stats.applications}
            unit=""
            sub={appSummary?.offers_count ? `${appSummary.offers_count} offer(s) · Max ₹${appSummary.highest_offer_ctc ?? '—'}L` : `${stats.match_count} job matches`}
            icon="📋"
            to="/student/applications"
          />
        </div>

        {/* Profile Completion + Application Status Breakdown */}
        <div className="grid-2">
          <div className="card">
            <SectionHeader
              title="Profile & Eligibility Readiness"
              action={<Link to="/student/profile" className="btn btn-ghost" style={{ height: 32, fontSize: 'var(--font-size-xs)' }}>Update →</Link>}
            />
            <div style={{ marginBottom: 'var(--space-4)' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 'var(--font-size-sm)', marginBottom: 6 }}>
                <span>Completion Progress</span>
                <strong>{profilePct}%</strong>
              </div>
              <div style={{ height: 10, borderRadius: 999, background: 'var(--bg-tertiary)', overflow: 'hidden' }}>
                <div style={{ width: `${profilePct}%`, height: '100%', background: profilePct >= 80 ? '#22c55e' : '#6366f1', transition: 'width 0.3s ease' }} />
              </div>
            </div>
            {summary?.profile_completion?.missing?.length > 0 ? (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                <div style={{ fontSize: 'var(--font-size-xs)', color: 'var(--text-muted)', fontWeight: 600 }}>Next steps to reach 100%:</div>
                {summary.profile_completion.missing.slice(0, 4).map((m) => (
                  <div key={m} style={{ fontSize: 'var(--font-size-xs)', color: 'var(--text-secondary)', padding: '6px 10px', background: 'var(--bg-tertiary)', borderRadius: 6 }}>
                    ○ {m}
                  </div>
                ))}
              </div>
            ) : (
              <div style={{ padding: 'var(--space-4)', background: 'rgba(34,197,94,0.1)', color: '#22c55e', borderRadius: 8, fontSize: 'var(--font-size-sm)' }}>
                ✓ All profile milestones completed — ready for recruiter shortlisting!
              </div>
            )}
          </div>

          <div className="card">
            <SectionHeader
              title="Application Status Breakdown"
              action={<Link to="/student/applications" className="btn btn-ghost" style={{ height: 32, fontSize: 'var(--font-size-xs)' }}>Tracker →</Link>}
            />
            {appStatusData.length > 0 ? (
              <ResponsiveContainer width="100%" height={200}>
                <BarChart data={appStatusData} margin={{ left: -12, right: 8, top: 6, bottom: 4 }}>
                  <CartesianGrid stroke="var(--border-color)" strokeDasharray="4 4" vertical={false} />
                  <XAxis dataKey="status" tick={{ fill: 'var(--text-muted)', fontSize: 11 }} />
                  <YAxis allowDecimals={false} tick={{ fill: 'var(--text-muted)', fontSize: 11 }} />
                  <Tooltip content={<ChartTooltip />} />
                  <Bar dataKey="count" name="Applications" radius={[6, 6, 0, 0]}>
                    {appStatusData.map((entry, idx) => (
                      <Cell key={idx} fill={entry.color} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <EmptyState
                icon="📋"
                title="No applications submitted yet"
                description="Explore open campus drives and submit your first application."
                action={<Link to="/student/drives" className="btn btn-secondary" style={{ height: 30, fontSize: 'var(--font-size-xs)' }}>Browse Drives</Link>}
              />
            )}
          </div>
        </div>

        {/* Two-column section: radar + top matches */}
        <div className="grid-2">
          <div className="card">
            <SectionHeader
              title="Skills Overview"
              action={<Link to="/student/profile" className="btn btn-ghost" style={{ height: 32, fontSize: 'var(--font-size-xs)' }}>Skills →</Link>}
            />
            {radarData.length > 0 ? (
              <ResponsiveContainer width="100%" height={260}>
                <RadarChart data={radarData}>
                  <PolarGrid stroke="var(--border-color)" />
                  <PolarAngleAxis dataKey="skill" tick={{ fill: 'var(--text-muted)', fontSize: 12 }} />
                  <Radar name="Confidence %" dataKey="score" stroke="#6366f1" fill="#6366f1" fillOpacity={0.25} />
                </RadarChart>
              </ResponsiveContainer>
            ) : (
              <div style={{ textAlign: 'center', padding: 'var(--space-8)', color: 'var(--text-muted)' }}>
                Add skills to your profile to visualize your skill radar.
              </div>
            )}
          </div>

          <div className="card">
            <SectionHeader
              title="Top Job Matches"
              action={<Link to="/student/matches" className="btn btn-ghost" style={{ height: 32, fontSize: 'var(--font-size-xs)' }}>View all →</Link>}
            />
            {matches.length > 0 ? (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-3)' }}>
                {matches.map((job) => (
                  <div
                    key={job.id}
                    style={{
                      display: 'flex',
                      justifyContent: 'space-between',
                      alignItems: 'center',
                      padding: 'var(--space-3) var(--space-4)',
                      background: 'var(--bg-tertiary)',
                      borderRadius: 'var(--border-radius-sm)',
                    }}
                  >
                    <div>
                      <div style={{ fontWeight: 500, fontSize: 'var(--font-size-sm)' }}>{job.title}</div>
                      <div style={{ fontSize: 'var(--font-size-xs)', color: 'var(--text-muted)' }}>
                        {job.company} · {job.role_category}
                      </div>
                    </div>
                    <div style={{ fontWeight: 700, fontSize: 'var(--font-size-lg)', color: matchColor(job.match_score) }}>
                      {job.match_score}%
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div style={{ textAlign: 'center', padding: 'var(--space-6)', color: 'var(--text-muted)' }}>
                No job matches available yet. Complete your profile to get matched.
              </div>
            )}
          </div>
        </div>

        {/* Two-column section: recommended prep + upcoming drives */}
        <div className="grid-2">
          <div className="card">
            <SectionHeader
              title="Skill Gaps & Recommended Prep"
              action={<Link to="/student/prep" className="btn btn-ghost" style={{ height: 32, fontSize: 'var(--font-size-xs)' }}>Prep Hub →</Link>}
            />
            {gaps.length > 0 && (
              <ResponsiveContainer width="100%" height={175}>
                <BarChart data={gaps} layout="vertical" margin={{ left: 8 }}>
                  <XAxis type="number" domain={[0, 100]} tick={{ fill: 'var(--text-muted)', fontSize: 11 }} />
                  <YAxis type="category" dataKey="skill" width={90} tick={{ fill: 'var(--text-secondary)', fontSize: 12 }} />
                  <Tooltip content={<ChartTooltip unit="%" />} />
                  <Bar dataKey="gap" fill="#ef4444" radius={[0, 4, 4, 0]} name="Gap" />
                </BarChart>
              </ResponsiveContainer>
            )}
            {recPrep?.items?.length > 0 ? (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 6, marginTop: 'var(--space-3)' }}>
                {recPrep.items.slice(0, 3).map((item, idx) => (
                  <div key={idx} style={{ padding: '8px 12px', background: 'var(--bg-tertiary)', borderRadius: 6, fontSize: 'var(--font-size-xs)', display: 'flex', justifyContent: 'space-between', gap: 8 }}>
                    <strong>{item.area}</strong>
                    <span style={{ color: 'var(--text-muted)' }}>{item.reason}</span>
                  </div>
                ))}
              </div>
            ) : gaps.length === 0 && (
              <div style={{ textAlign: 'center', padding: 'var(--space-6)', color: 'var(--text-muted)' }}>
                No major skill gaps identified. Keep practicing in the Quiz Center!
              </div>
            )}
          </div>

          <div className="card">
            <SectionHeader
              title="Open & Upcoming Drives"
              action={<Link to="/student/drives" className="btn btn-ghost" style={{ height: 32, fontSize: 'var(--font-size-xs)' }}>View all →</Link>}
            />
            {drives.length > 0 ? (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-3)' }}>
                {drives.map((drive) => (
                  <div
                    key={drive.id}
                    style={{
                      padding: 'var(--space-4)',
                      background: 'var(--bg-tertiary)',
                      borderRadius: 'var(--border-radius-sm)',
                      borderLeft: '3px solid var(--accent-primary)',
                    }}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}>
                      <div style={{ fontWeight: 600, fontSize: 'var(--font-size-sm)' }}>{drive.company}</div>
                      <span className="badge badge-warning">Deadline: {drive.deadline}</span>
                    </div>
                    <div style={{ fontSize: 'var(--font-size-xs)', color: 'var(--text-muted)', marginTop: 'var(--space-1)' }}>
                      {drive.role} · Min CGPA {drive.min_cgpa}{drive.ctc ? ` · ${drive.ctc}` : ''}
                    </div>
                    <Link to={`/student/drives/${drive.id}`}>
                      <button
                        className="btn btn-primary"
                        style={{ height: 28, fontSize: 'var(--font-size-xs)', marginTop: 'var(--space-3)', padding: '0 var(--space-3)' }}
                      >
                        View & Apply
                      </button>
                    </Link>
                  </div>
                ))}
              </div>
            ) : (
              <div style={{ textAlign: 'center', padding: 'var(--space-6)', color: 'var(--text-muted)' }}>
                No upcoming placement drives at the moment.
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
