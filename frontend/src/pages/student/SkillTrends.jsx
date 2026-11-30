import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { analyticsApi, intelligenceApi, studentApi } from '../../api/endpoints';

export default function SkillTrends() {
  const navigate = useNavigate();
  const [fullTrends, setFullTrends] = useState([]);
  const [emerging, setEmerging] = useState([]);
  const [heatmap, setHeatmap] = useState({});
  const [mySkills, setMySkills] = useState([]);
  const [loading, setLoading] = useState(true);
  const [addingSkill, setAddingSkill] = useState(null);

  useEffect(() => {
    async function fetchTrends() {
      try {
        setLoading(true);
        const [fullRes, emergingRes, heatmapRes, skillsRes] = await Promise.all([
          analyticsApi.getSkillTrendsFull().catch(() => ({ data: [] })),
          analyticsApi.getSkillTrendsEmerging().catch(() => ({ data: [] })),
          analyticsApi.getSkillTrendsHeatmap().catch(() => ({ data: {} })),
          studentApi.getMySkills().catch(() => ({ data: [] }))
        ]);
        setFullTrends(fullRes.data || []);
        setEmerging(emergingRes.data || []);
        setHeatmap(heatmapRes.data || {});
        setMySkills(skillsRes.data || []);
      } catch (err) {
        console.error(err);
      } finally {
        setLoading(false);
      }
    }
    fetchTrends();
  }, []);

  if (loading) return <div className="page-body">Loading trends...</div>;

  const topSkills = fullTrends.slice(0, 10).map(s => s.skill);
  const mySkillNames = new Set(mySkills.map(s => s.skill?.name?.toLowerCase() || s.skill_name?.toLowerCase()));
  
  const strong = topSkills.filter(s => mySkillNames.has(s.toLowerCase()));
  const missing = topSkills.filter(s => !mySkillNames.has(s.toLowerCase()));

  // Fallback data if API returns empty
  const mockTrending = [
    { skill: 'React', count: 45, growth: 12 },
    { skill: 'Python', count: 38, growth: -2 },
    { skill: 'AWS', count: 32, growth: 25 },
    { skill: 'Docker', count: 28, growth: 15 }
  ];
  const displayTrends = fullTrends.length ? fullTrends : mockTrending;

  const mockEmerging = [
    { skill: 'GenAI', insight: 'Generative AI is seeing massive adoption in recent placement drives.' },
    { skill: 'Rust', insight: 'Systems programming roles are shifting towards Rust for memory safety.' }
  ];
  const displayEmerging = emerging.length ? emerging : mockEmerging;

  const depts = Array.isArray(heatmap?.departments) ? heatmap.departments : ['CS', 'IT', 'ECE', 'ME'];
  const skillsForHeatmap = Array.isArray(heatmap?.skills) && heatmap.skills.length > 0
    ? heatmap.skills
    : ['Python', 'Java', 'C++', 'React', 'AWS', 'SQL'];

  const getHeatmapValue = (dept, skill) => {
    if (Array.isArray(heatmap?.departments) && Array.isArray(heatmap?.skills) && Array.isArray(heatmap?.matrix)) {
      const rIdx = heatmap.departments.indexOf(dept);
      const cIdx = heatmap.skills.indexOf(skill);
      if (rIdx >= 0 && cIdx >= 0 && heatmap.matrix[rIdx]?.[cIdx] !== undefined) {
        return Number(heatmap.matrix[rIdx][cIdx]) || 0;
      }
      return 0;
    }
    return Number(heatmap?.[dept]?.[skill] ?? 0);
  };

  const handleAddSkillToRoadmap = async (skillName) => {
    try {
      setAddingSkill(skillName);
      await intelligenceApi.injectRemedialTask({
        title: `Learn Trending Skill: ${skillName}`,
        description: `Market demand analysis flagged ${skillName} as a key missing skill in active placement drives.`,
        assessment_topic: skillName,
        hours_estimated: 6,
      });
      navigate('/student/roadmap');
    } catch (err) {
      console.error('Failed to add skill to roadmap:', err);
      navigate('/student/roadmap');
    } finally {
      setAddingSkill(null);
    }
  };

  const getHeatmapColor = (val) => {
    if (!val) return 'transparent';
    if (val < 5) return '#fef08a'; // light yellow
    if (val < 15) return '#fb923c'; // orange
    return '#ef4444'; // red
  };

  return (
    <div>
      <div className="page-header">
        <h1>Skill Trends & Intelligence</h1>
        <p>Market demands and emerging technologies</p>
      </div>

      <div className="page-body" style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-8)' }}>
        
        {/* Trending Now */}
        <div>
          <h2 style={{ fontSize: 'var(--font-size-xl)', marginBottom: 'var(--space-4)' }}>🔥 Trending Now</h2>
          <div style={{ display: 'flex', gap: 'var(--space-4)', overflowX: 'auto', paddingBottom: 'var(--space-2)' }}>
            {displayTrends.map(t => {
              const growthPct = t.growth_rate != null ? Math.round(t.growth_rate * 100) : (t.growth ?? 0);
              const driveCount = t.demand_count ?? t.count ?? 0;
              return (
              <div key={t.skill} className="card" style={{ minWidth: 200, flexShrink: 0 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <span style={{ fontWeight: 700, fontSize: 'var(--font-size-lg)' }}>{t.skill}</span>
                  <span style={{ 
                    fontSize: 'var(--font-size-xs)', fontWeight: 600,
                    color: growthPct >= 0 ? '#22c55e' : '#ef4444',
                    background: growthPct >= 0 ? 'rgba(34,197,94,0.1)' : 'rgba(239,68,68,0.1)',
                    padding: '2px 8px', borderRadius: 999
                  }}>
                    {growthPct >= 0 ? '↑' : '↓'} {Math.abs(growthPct)}%
                  </span>
                </div>
                <div style={{ marginTop: 'var(--space-3)' }}>
                  <div style={{ height: 6, background: 'var(--bg-secondary)', borderRadius: 3, overflow: 'hidden' }}>
                    <div style={{ width: `${Math.min(100, driveCount * 2)}%`, height: '100%', background: 'var(--accent-primary)', borderRadius: 3 }} />
                  </div>
                  <div style={{ fontSize: 'var(--font-size-xs)', color: 'var(--text-muted)', marginTop: 4 }}>
                    {driveCount} drives require this
                  </div>
                </div>
              </div>
              );
            })}
          </div>
        </div>

        {/* ML Insights */}
        <div>
          <h2 style={{ fontSize: 'var(--font-size-xl)', marginBottom: 'var(--space-4)' }}>💡 ML Insights</h2>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(300px, 1fr))', gap: 'var(--space-4)' }}>
            {displayEmerging.map(e => (
              <div key={e.skill} className="card" style={{ borderLeft: '4px solid #a855f7' }}>
                <div style={{ fontWeight: 700, marginBottom: 'var(--space-2)' }}>{e.skill_name || e.skill}</div>
                <div style={{ fontStyle: 'italic', fontSize: 'var(--font-size-sm)', color: 'var(--text-secondary)' }}>
                  "💡 Insight: {e.narrative || e.forecast_narrative || e.insight || 'High growth skill across upcoming drives.'}"
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Demand Heatmap */}
        <div className="card">
          <h2 style={{ fontSize: 'var(--font-size-xl)', marginBottom: 'var(--space-4)' }}>Demand Heatmap</h2>
          <div style={{ overflowX: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'center' }}>
              <thead>
                <tr>
                  <th style={{ padding: 'var(--space-2)', borderBottom: '1px solid var(--border-color)', textAlign: 'left' }}>Department</th>
                  {skillsForHeatmap.map(s => <th key={s} style={{ padding: 'var(--space-2)', borderBottom: '1px solid var(--border-color)' }}>{s}</th>)}
                </tr>
              </thead>
              <tbody>
                {depts.map(d => (
                  <tr key={d} style={{ borderBottom: '1px solid var(--bg-tertiary)' }}>
                    <td style={{ padding: 'var(--space-3)', fontWeight: 600, textAlign: 'left' }}>{d}</td>
                    {skillsForHeatmap.map(s => {
                      const val = getHeatmapValue(d, s);
                      return (
                        <td key={s} style={{ padding: 'var(--space-1)' }}>
                          <div style={{ 
                            background: getHeatmapColor(val), 
                            padding: 'var(--space-2)', 
                            borderRadius: 'var(--border-radius-sm)',
                            color: val > 15 ? 'white' : 'var(--text-primary)',
                            fontSize: 'var(--font-size-xs)',
                            fontWeight: 600
                          }}>
                            {val}
                          </div>
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* Exposure Gap */}
        <div className="card" style={{ background: 'var(--bg-secondary)' }}>
          <h2 style={{ fontSize: 'var(--font-size-xl)', marginBottom: 'var(--space-4)' }}>Your Exposure Gap</h2>
          <p style={{ fontSize: 'var(--font-size-sm)', color: 'var(--text-secondary)', marginBottom: 'var(--space-4)' }}>
            Of the top {topSkills.length || 10} trending skills, you are strong in {strong.length}, missing {missing.length}.
          </p>
          <div style={{ display: 'flex', gap: 'var(--space-3)', flexWrap: 'wrap' }}>
            {missing.slice(0, 5).map(s => (
              <div key={s} style={{ 
                display: 'flex', alignItems: 'center', gap: 'var(--space-2)', 
                background: 'var(--bg-card)', padding: 'var(--space-2) var(--space-4)', 
                borderRadius: 999, border: '1px solid var(--border-color)' 
              }}>
                <span style={{ fontWeight: 600, fontSize: 'var(--font-size-sm)' }}>{s}</span>
                <button
                  type="button"
                  className="btn btn-secondary"
                  style={{ padding: '2px 8px', fontSize: '10px', height: 'auto' }}
                  disabled={addingSkill === s}
                  onClick={() => handleAddSkillToRoadmap(s)}
                >
                  {addingSkill === s ? 'Adding...' : 'Add to Roadmap +'}
                </button>
              </div>
            ))}
          </div>
        </div>

      </div>
    </div>
  );
}
