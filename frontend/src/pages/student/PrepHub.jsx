/**
 * PrepHub — Placement Preparation Resources Hub for students.
 * Browse resources, track progress, explore collections, connect with mentors.
 *
 * Sprint 3 — Sakshi Kumari
 */

import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { prepApi } from '../../api/endpoints';

const CATEGORIES = [
  { key: 'all', label: 'All Domains', icon: '📚' },
  { key: 'coding', label: 'Coding', icon: '💻' },
  { key: 'aptitude', label: 'Aptitude', icon: '🧮' },
  { key: 'system_design', label: 'System Design', icon: '🏗️' },
  { key: 'behavioral', label: 'Behavioral', icon: '🗣️' },
  { key: 'hr', label: 'HR', icon: '👔' },
  { key: 'resume', label: 'Resume', icon: '📄' },
];

const RESOURCE_TYPES = [
  { key: 'all', label: 'All Formats', icon: '📁' },
  { key: 'problem_set', label: 'Practice Challenges', icon: '🧩' },
  { key: 'cheatsheet', label: 'Cheat Sheets', icon: '📌' },
  { key: 'roadmap', label: 'Interview Roadmaps', icon: '🗺️' },
  { key: 'article', label: 'Articles & Guides', icon: '📝' },
];

const DIFFICULTIES = [
  { key: 'all', label: 'All Levels' },
  { key: 'beginner', label: '🟢 Beginner' },
  { key: 'intermediate', label: '🟡 Intermediate' },
  { key: 'advanced', label: '🔴 Advanced' },
];

const FALLBACK_RESOURCES = [
  { id: '1', title: 'Dynamic Programming Complete Guide', description: 'Master DP from basics to advanced patterns — Fibonacci, Knapsack, LCS, Matrix Chain.', category: 'coding', resource_type: 'article', difficulty: 'advanced', tags: ['DP', 'Competitive'], estimated_minutes: 120, upvotes: 245, view_count: 1200, author_name: 'TPO Cell' },
  { id: '2', title: 'Aptitude Mastery: Quant & Logical Challenges', description: 'Comprehensive practice challenges for TCS, Infosys, and Wipro aptitude rounds.', category: 'aptitude', resource_type: 'problem_set', difficulty: 'intermediate', tags: ['Quant', 'Logical'], estimated_minutes: 90, upvotes: 189, view_count: 980, author_name: 'Placement Team' },
  { id: '3', title: 'System Design Interview Cheatsheet', description: 'Quick reference cheat sheet for load balancers, caching, databases, and microservices architecture.', category: 'system_design', resource_type: 'cheatsheet', difficulty: 'advanced', tags: ['Architecture', 'Scalability'], estimated_minutes: 45, upvotes: 312, view_count: 1500, author_name: 'Alumni Network' },
  { id: '4', title: 'FAANG SDE-1 Interview Roadmap 2026', description: 'Step-by-step interview roadmap covering DSA milestones, system design, mock interviews, and behavioral rounds.', category: 'coding', resource_type: 'roadmap', difficulty: 'intermediate', tags: ['Roadmap', 'FAANG', 'SDE'], estimated_minutes: 60, upvotes: 410, view_count: 2200, author_name: 'Alumni Cell' },
  { id: '5', title: 'STAR Method for Behavioral Interviews', description: 'Learn the Situation-Task-Action-Result framework with real examples.', category: 'behavioral', resource_type: 'article', difficulty: 'beginner', tags: ['STAR', 'Soft Skills'], estimated_minutes: 20, upvotes: 156, view_count: 750, author_name: 'Career Counselor' },
  { id: '6', title: 'Resume Templates for Freshers', description: 'ATS-friendly resume templates optimized for campus placement.', category: 'resume', resource_type: 'cheatsheet', difficulty: 'beginner', tags: ['ATS', 'Freshers'], estimated_minutes: 30, upvotes: 203, view_count: 890, author_name: 'TPO Cell' },
  { id: '7', title: 'Top 50 HR Interview Questions', description: 'Most frequently asked HR questions with model answers and tips.', category: 'hr', resource_type: 'article', difficulty: 'intermediate', tags: ['HR', 'Interview'], estimated_minutes: 40, upvotes: 178, view_count: 670, author_name: 'Placement Team' },
];

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const TYPE_ICONS = { article: '📝', video: '🎬', problem_set: '🧩', mock_test: '📋', cheatsheet: '📌', roadmap: '🗺️', template: '📎' };

export default function PrepHub() {
  const navigate = useNavigate();
  const [resources, setResources] = useState([]);
  const [loading, setLoading] = useState(true);
  const [category, setCategory] = useState('all');
  const [resourceType, setResourceType] = useState('all');
  const [difficulty, setDifficulty] = useState('all');
  const [search, setSearch] = useState('');
  const [progress, setProgress] = useState({});

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        setLoading(true);
        const [resList, progRes] = await Promise.allSettled([
          prepApi.listResources({ per_page: 50 }),
          prepApi.getMyProgress(),
        ]);
        if (!active) return;
        const live = resList.status === 'fulfilled'
          ? (resList.value?.data?.data || resList.value?.data?.items || [])
          : [];
        if (live.length > 0) {
          const existingTitles = new Set(live.map(l => (l.title || '').toLowerCase()));
          const extra = FALLBACK_RESOURCES.filter(m => !existingTitles.has(m.title.toLowerCase()));
          setResources([...live, ...extra]);
        } else {
          setResources(FALLBACK_RESOURCES);
        }
        const progData = progRes.status === 'fulfilled'
          ? (Array.isArray(progRes.value?.data) ? progRes.value.data : (progRes.value?.data?.data || []))
          : [];
        if (progData.length > 0) {
          const map = {};
          progData.forEach(p => { map[String(p.resource_id)] = p.status; });
          setProgress(map);
        }
      } finally {
        if (active) setLoading(false);
      }
    }
    load();
    return () => { active = false; };
  }, []);

  const filtered = resources.filter(r => {
    const tags = Array.isArray(r.tags) ? r.tags : [];
    if (category !== 'all' && r.category !== category) return false;
    if (resourceType !== 'all' && r.resource_type !== resourceType) return false;
    if (difficulty !== 'all' && r.difficulty !== difficulty) return false;
    if (search && !(r.title || '').toLowerCase().includes(search.toLowerCase()) &&
        !tags.some(t => t.toLowerCase().includes(search.toLowerCase()))) return false;
    return true;
  });

  const handleUpvote = async (id) => {
    setResources(prev => prev.map(r => r.id === id ? { ...r, upvotes: (r.upvotes || 0) + 1 } : r));
    if (!UUID_RE.test(String(id))) return;
    try {
      await prepApi.upvoteResource(id);
    } catch (err) {
      console.error('Upvote failed:', err);
    }
  };

  const handleProgressToggle = async (id) => {
    const key = String(id);
    const current = progress[key] || 'not_started';
    const next = current === 'not_started' ? 'in_progress' : current === 'in_progress' ? 'completed' : 'not_started';
    const pct = next === 'completed' ? 100 : next === 'in_progress' ? 50 : 0;
    setProgress(prev => ({ ...prev, [key]: next }));
    if (!UUID_RE.test(key)) return;
    try {
      await prepApi.updateProgress(id, { status: next, progress_pct: pct });
    } catch (err) {
      console.error('Failed to persist prep progress:', err);
    }
  };

  const progressColors = { not_started: 'var(--text-muted)', in_progress: '#f59e0b', completed: '#22c55e' };
  const progressLabels = { not_started: 'Start', in_progress: 'In Progress', completed: 'Completed ✓' };

  const stats = {
    total: resources.length,
    completed: Object.values(progress).filter(v => v === 'completed').length,
    in_progress: Object.values(progress).filter(v => v === 'in_progress').length,
  };

  return (
    <div style={{ padding: '2rem' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: '1rem', marginBottom: '0.5rem' }}>
        <div>
          <h1 style={{ fontSize: '1.8rem', fontWeight: 700, marginBottom: '0.4rem', color: 'var(--text-primary)' }}>
            📚 Placement Prep Hub
          </h1>
          <p style={{ color: 'var(--text-secondary)' }}>
            Curated practice challenges, interview roadmaps, cheat sheets, and alumni mentorship.
          </p>
        </div>
      </div>

      {/* Quick Access Action Banners */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: '1rem', margin: '1.2rem 0 1.5rem' }}>
        <div style={{
          background: 'linear-gradient(135deg, rgba(99,102,241,0.12), rgba(139,92,246,0.12))',
          border: '1px solid rgba(99,102,241,0.3)', borderRadius: '12px', padding: '1rem 1.25rem',
          display: 'flex', alignItems: 'center', justifyContent: 'space-between',
        }}>
          <div>
            <div style={{ fontWeight: 700, fontSize: '0.95rem', color: 'var(--text-primary)' }}>🤝 Alumni Mentorship Network</div>
            <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)', marginTop: '2px' }}>Book 1:1 sessions with alumni from Google, Microsoft, Amazon.</div>
          </div>
          <button onClick={() => navigate('/student/mentorship')} style={{
            background: 'var(--accent-primary)', color: '#fff', border: 'none', padding: '0.45rem 0.9rem',
            borderRadius: '6px', fontSize: '0.8rem', fontWeight: 600, cursor: 'pointer', flexShrink: 0,
          }}>
            Meet Mentors →
          </button>
        </div>

        <div style={{
          background: 'linear-gradient(135deg, rgba(16,185,129,0.12), rgba(5,150,105,0.12))',
          border: '1px solid rgba(16,185,129,0.3)', borderRadius: '12px', padding: '1rem 1.25rem',
          display: 'flex', alignItems: 'center', justifyContent: 'space-between',
        }}>
          <div>
            <div style={{ fontWeight: 700, fontSize: '0.95rem', color: 'var(--text-primary)' }}>🗺️ Personalized Roadmap</div>
            <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)', marginTop: '2px' }}>Skill milestones, AI task assignments & interview readiness.</div>
          </div>
          <button onClick={() => navigate('/student/skill-gap')} style={{
            background: '#10b981', color: '#fff', border: 'none', padding: '0.45rem 0.9rem',
            borderRadius: '6px', fontSize: '0.8rem', fontWeight: 600, cursor: 'pointer', flexShrink: 0,
          }}>
            Skill Gap →
          </button>
        </div>
      </div>

      {/* Stats Bar */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(140px, 1fr))', gap: '1rem', marginBottom: '1.5rem' }}>
        {[
          { label: 'Total Resources', value: stats.total, color: '#6366f1' },
          { label: 'Completed', value: stats.completed, color: '#22c55e' },
          { label: 'In Progress', value: stats.in_progress, color: '#f59e0b' },
        ].map(s => (
          <div key={s.label} style={{ background: 'var(--bg-secondary)', borderRadius: '12px', padding: '1rem', border: '1px solid var(--border-primary)' }}>
            <div style={{ fontSize: '1.5rem', fontWeight: 700, color: s.color }}>{s.value}</div>
            <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>{s.label}</div>
          </div>
        ))}
      </div>

      {/* Format Filter Tabs */}
      <div style={{ display: 'flex', gap: '0.5rem', marginBottom: '0.8rem', flexWrap: 'wrap' }}>
        {RESOURCE_TYPES.map(t => (
          <button key={t.key} onClick={() => setResourceType(t.key)} style={{
            padding: '0.35rem 0.75rem', borderRadius: '8px', border: '1px solid var(--border-primary)', cursor: 'pointer',
            background: resourceType === t.key ? 'var(--accent-primary)' : 'var(--bg-secondary)',
            color: resourceType === t.key ? '#fff' : 'var(--text-primary)',
            fontSize: '0.78rem', fontWeight: 600, transition: 'all 0.15s',
          }}>
            {t.icon} {t.label}
          </button>
        ))}
      </div>

      {/* Domain Category Filter Pills */}
      <div style={{ display: 'flex', gap: '0.5rem', marginBottom: '1rem', flexWrap: 'wrap' }}>
        {CATEGORIES.map(c => (
          <button key={c.key} onClick={() => setCategory(c.key)} style={{
            padding: '0.35rem 0.75rem', borderRadius: '20px', border: 'none', cursor: 'pointer',
            background: category === c.key ? 'var(--accent-primary)' : 'var(--bg-tertiary)',
            color: category === c.key ? '#fff' : 'var(--text-secondary)',
            fontSize: '0.78rem', fontWeight: 500, transition: 'all 0.15s',
          }}>{c.icon} {c.label}</button>
        ))}
      </div>

      {/* Search and Difficulty Filter */}
      <div style={{ display: 'flex', gap: '1rem', marginBottom: '1.5rem', flexWrap: 'wrap' }}>
        <input value={search} onChange={e => setSearch(e.target.value)} placeholder="Search practice challenges, roadmaps, cheatsheets, or tags..."
          style={{ flex: 1, minWidth: '220px', padding: '0.6rem 1rem', borderRadius: '8px', border: '1px solid var(--border-primary)', background: 'var(--bg-secondary)', color: 'var(--text-primary)' }} />
        <select value={difficulty} onChange={e => setDifficulty(e.target.value)} style={{
          padding: '0.6rem 1rem', borderRadius: '8px', border: '1px solid var(--border-primary)',
          background: 'var(--bg-secondary)', color: 'var(--text-primary)',
        }}>
          {DIFFICULTIES.map(d => <option key={d.key} value={d.key}>{d.label}</option>)}
        </select>
      </div>

      {/* Resource Grid */}
      {loading ? (
        <div style={{ padding: '2rem', textAlign: 'center', color: 'var(--text-muted)' }}>Loading prep resources...</div>
      ) : (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(340px, 1fr))', gap: '1.25rem' }}>
          {filtered.map(r => {
            const pStatus = progress[String(r.id)] || 'not_started';
            return (
              <div key={r.id} style={{
                background: 'var(--bg-secondary)', borderRadius: '12px', padding: '1.5rem',
                border: '1px solid var(--border-primary)', display: 'flex', flexDirection: 'column',
                transition: 'transform 0.2s, box-shadow 0.2s',
              }} onMouseEnter={e => { e.currentTarget.style.transform = 'translateY(-2px)'; e.currentTarget.style.boxShadow = '0 8px 25px rgba(0,0,0,0.15)'; }}
                 onMouseLeave={e => { e.currentTarget.style.transform = ''; e.currentTarget.style.boxShadow = ''; }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '0.5rem' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                    <span style={{ fontSize: '1.5rem' }}>{TYPE_ICONS[r.resource_type] || '📝'}</span>
                    <span style={{ fontSize: '0.72rem', textTransform: 'uppercase', color: 'var(--text-muted)', fontWeight: 700, letterSpacing: 0.5 }}>
                      {(r.resource_type || 'article').replace('_', ' ')}
                    </span>
                  </div>
                  <span style={{
                    padding: '0.15rem 0.5rem', borderRadius: '6px', fontSize: '0.7rem', fontWeight: 600,
                    background: r.difficulty === 'beginner' ? 'rgba(34,197,94,0.12)' : r.difficulty === 'intermediate' ? 'rgba(245,158,11,0.12)' : 'rgba(239,68,68,0.12)',
                    color: r.difficulty === 'beginner' ? '#22c55e' : r.difficulty === 'intermediate' ? '#f59e0b' : '#ef4444',
                  }}>{r.difficulty}</span>
                </div>

                <h3 style={{ fontSize: '1rem', fontWeight: 700, color: 'var(--text-primary)', marginBottom: '0.4rem' }}>{r.title}</h3>
                <p style={{ color: 'var(--text-secondary)', fontSize: '0.82rem', lineHeight: 1.4, marginBottom: '0.75rem', flex: 1 }}>{r.description}</p>

                <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.3rem', marginBottom: '0.75rem' }}>
                  {(r.tags || []).map(tag => (
                    <span key={tag} style={{ background: 'rgba(99,102,241,0.1)', color: '#6366f1', padding: '0.1rem 0.4rem', borderRadius: '4px', fontSize: '0.7rem' }}>{tag}</span>
                  ))}
                </div>

                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: '0.78rem', color: 'var(--text-muted)' }}>
                  <span>⏱ {r.estimated_minutes || 30} min · 👁 {r.view_count || 0}</span>
                  <div style={{ display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
                    <button onClick={() => handleUpvote(r.id)} style={{ border: 'none', background: 'transparent', cursor: 'pointer', color: 'var(--text-muted)', fontSize: '0.8rem' }}>
                      👍 {r.upvotes || 0}
                    </button>
                    <button onClick={() => handleProgressToggle(r.id)} style={{
                      padding: '0.3rem 0.7rem', borderRadius: '6px', border: 'none', cursor: 'pointer',
                      background: `${progressColors[pStatus]}22`, color: progressColors[pStatus],
                      fontSize: '0.72rem', fontWeight: 600,
                    }}>{progressLabels[pStatus]}</button>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
