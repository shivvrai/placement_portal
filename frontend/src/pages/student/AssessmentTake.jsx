import { useState, useEffect, useRef } from 'react';
import { useParams, useNavigate, useLocation } from 'react-router-dom';
import { assessmentsApi, roadmapApi, intelligenceApi } from '../../api/endpoints';
import { Card } from '../../components/ui/Card';
import { Button } from '../../components/ui/Button';
import './Assessments.css';

export default function AssessmentTake() {
  const { id } = useParams();
  const location = useLocation();
  const navigate = useNavigate();
  
  const [session, setSession] = useState(location.state?.session || null);
  const [loading, setLoading] = useState(!session);
  const [answers, setAnswers] = useState({});
  const answersRef = useRef({});
  const [codeLanguages, setCodeLanguages] = useState({});
  const [codeResults, setCodeResults] = useState({});
  const [runningCodeId, setRunningCodeId] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState(null);
  const [remediationInjected, setRemediationInjected] = useState(false);
  
  // Basic integrity: optional timer
  const [timeLeft, setTimeLeft] = useState(30 * 60); // 30 minutes
  const [tabSwitches, setTabSwitches] = useState(0);

  useEffect(() => {
    if (result) return;
    const handleVisibilityChange = () => {
      if (document.hidden) {
        setTabSwitches(prev => {
          const next = prev + 1;
          assessmentsApi.reportTabSwitch(id, next).catch(() => {});
          return next;
        });
      }
    };
    document.addEventListener('visibilitychange', handleVisibilityChange);
    return () => document.removeEventListener('visibilitychange', handleVisibilityChange);
  }, [id, result]);

  useEffect(() => {
    if (session) return;
    let active = true;
    assessmentsApi.getSession(id)
      .then((res) => {
        if (active) setSession(res.data);
      })
      .catch(() => {
        if (active) navigate('/student/assessments');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, [id, session, navigate]);

  useEffect(() => {
    answersRef.current = answers;
  }, [answers]);

  useEffect(() => {
    if (result || !session) return;
    
    const timer = setInterval(() => {
      setTimeLeft(prev => {
        if (prev <= 1) {
          clearInterval(timer);
          handleSubmit(); // Auto-submit latest answers when time's up
          return 0;
        }
        return prev - 1;
      });
    }, 1000);
    
    return () => clearInterval(timer);
  }, [result, session]);

  const handleSelect = (questionId, option) => {
    setAnswers(prev => {
      const next = { ...prev, [questionId]: option };
      answersRef.current = next;
      return next;
    });
  };

  const handleRunCode = async (questionId) => {
    const code = answersRef.current[questionId] || '';
    const language = codeLanguages[questionId] || 'python';
    if (!code.trim()) {
      alert('Please write some code before running tests.');
      return;
    }
    try {
      setRunningCodeId(questionId);
      const res = await assessmentsApi.submitCode(id, { question_id: questionId, code, language });
      setCodeResults(prev => ({ ...prev, [questionId]: res.data }));
    } catch (err) {
      setCodeResults(prev => ({
        ...prev,
        [questionId]: { error: err.response?.data?.detail || 'Failed to execute tests', results: [] },
      }));
    } finally {
      setRunningCodeId(null);
    }
  };

  const handleSubmit = async (e) => {
    if (e) e.preventDefault();
    if (submitting || result) return;
    setSubmitting(true);
    
    const formattedAnswers = Object.entries(answersRef.current).map(([qId, opt]) => ({
      question_id: qId,
      selected_option: opt
    }));
    
    try {
      const res = await assessmentsApi.submit(id, formattedAnswers);
      const submissionResult = res.data;
      setResult(submissionResult);

      const scoreNormalized = submissionResult.score / 100;
      const topic = session.topic;

      if (scoreNormalized < 0.70) {
        const resources = getRemediationResources(topic, submissionResult.weak_subtopics || []);
        
        await roadmapApi.injectRemedialTask({
            title: `Remedial Practice: ${topic} (Score: ${Math.round(scoreNormalized * 100)}%)`,
            description: `Your ${topic} assessment revealed gaps in foundational concepts. Complete these targeted resources before your next attempt.`,
            assessment_topic: topic,
            assessment_score: scoreNormalized,
            hours_estimated: scoreNormalized < 0.4 ? 8.0 : 3.0,
            resources: resources,
            source: "quiz_remediation",
        });
        
        setRemediationInjected(true);
      }
    } catch (err) {
      console.error(err);
      alert('Failed to submit assessment');
    } finally {
      setSubmitting(false);
    }
  };

  const getRemediationResources = (topic, weakSubtopics) => {
    const RESOURCE_MAP = {
        "Data Structures": [
            { title: "Stacks & Queues — Visualized", url: "https://visualgo.net/en/list", type: "tool" },
            { title: "LeetCode DS Practice Set", url: "https://leetcode.com/tag/array/", type: "practice" },
        ],
        "Algorithms": [
            { title: "Sorting Algorithms Animated", url: "https://www.sorting.at/", type: "tool" },
        ],
        "Python": [
            { title: "Python OOP Crash Course", url: "https://realpython.com/python3-object-oriented-programming/", type: "article" },
        ]
    };
    return RESOURCE_MAP[topic] || [
        { title: `${topic} — Practice Problems`, url: `https://leetcode.com/search/?q=${encodeURIComponent(topic)}`, type: "practice" }
    ];
  };

  const formatTime = (seconds) => {
    const m = Math.floor(seconds / 60);
    const s = seconds % 60;
    return `${m}:${s.toString().padStart(2, '0')}`;
  };

  if (loading) return <div>Loading...</div>;

  if (result) {
    return (
      <div className="assessment-take page-container">
        <Card className="result-card">
          <div className="result-header">
            <h2>Assessment Complete</h2>
            <div className="final-score">
              <span className="score-number">{Math.round(result.score)}%</span>
            </div>
            <p>{result.correct} correct out of {result.total_questions || session.questions.length}</p>
            <div style={{ display: 'flex', justifyContent: 'center', gap: 16, marginTop: 8, fontSize: '0.9rem', color: 'var(--text-secondary)' }}>
              <span>🎯 Accuracy: <strong>{result.accuracy !== undefined && result.accuracy !== null ? result.accuracy : (result.total_questions > 0 ? Math.round((result.correct / result.total_questions) * 100) : 0)}%</strong></span>
              <span>⚡ Total Answered: <strong>{result.total_questions || session.questions.length}</strong></span>
            </div>
            {result.weak_subtopics && result.weak_subtopics.length > 0 && (
              <div style={{ marginTop: 12 }}>
                <div style={{ fontSize: '0.8rem', fontWeight: 700, color: '#ef4444', textTransform: 'uppercase', marginBottom: 6 }}>
                  ⚠️ Topic Weaknesses Identified
                </div>
                <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'center', gap: 6 }}>
                  {result.weak_subtopics.map(tag => (
                    <span key={tag} style={{ background: 'rgba(239,68,68,0.12)', color: '#ef4444', padding: '3px 10px', borderRadius: 999, fontSize: '0.78rem', fontWeight: 600 }}>
                      🏷️ {tag}
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>
          
          {remediationInjected && (
            <div style={{
              margin: '20px 0', padding: '16px 20px', borderRadius: 'var(--border-radius)',
              background: 'rgba(56, 189, 248, 0.1)', border: '1px solid rgba(56, 189, 248, 0.3)',
              display: 'flex', flexDirection: 'column', gap: 10
            }}>
              <div style={{ fontWeight: 600, color: 'var(--accent-primary)', fontSize: '1.05rem' }}>
                🎯 Remediation tasks added to your Career Roadmap
              </div>
              <div style={{ fontSize: '0.9rem', color: 'var(--text-secondary)' }}>
                We've created focused practice tasks to help you improve on <strong>{session.topic}</strong>. 
                Visit your Roadmap to start working through them.
              </div>
              <div style={{ alignSelf: 'flex-start', marginTop: 5 }}>
                <Button variant="secondary" onClick={() => navigate('/student/roadmap')}>
                  → Go to Roadmap
                </Button>
              </div>
            </div>
          )}

          <div className="result-breakdown">
            {result.questions.map((q, i) => (
              <div key={q.id} className={`review-question ${q.is_correct ? 'correct' : 'incorrect'}`}>
                <h4>Q{i + 1}. {q.question_text}</h4>
                <div className="review-options">
                  <div className="option-row">
                    <strong>Your Answer:</strong> {q.selected_option || <em>Skipped</em>}
                  </div>
                  {!q.is_correct && (
                    <div className="option-row correct-row">
                      <strong>Correct Answer:</strong> {q.correct_answer}
                    </div>
                  )}
                </div>
                {q.explanation && (
                  <div className="explanation">
                    <strong>Explanation:</strong> {q.explanation}
                  </div>
                )}
              </div>
            ))}
          </div>
          
          <Button variant="primary" onClick={() => navigate('/student/assessments')}>
            Back to Assessments
          </Button>
        </Card>
      </div>
    );
  }

  return (
    <div className="assessment-take page-container">
      <div className="assessment-header">
        <div>
          <h2>{session.topic.toUpperCase()} Assessment</h2>
          <div style={{ display: 'flex', gap: 'var(--space-2)', alignItems: 'center', marginTop: 'var(--space-1)' }}>
            <span className={`difficulty-badge ${session.difficulty}`}>
              {session.difficulty}
            </span>
            <span style={{ fontSize: 'var(--font-size-xs)', fontWeight: 600, color: 'var(--accent-warning)', padding: '2px 8px', borderRadius: 999, background: 'rgba(245,158,11,0.1)' }}>
              Current difficulty: Medium 🟡
            </span>
            <span style={{ fontSize: 'var(--font-size-xs)', fontWeight: 600, color: 'var(--accent-success)' }}>
              🔥 3 in a row correct → next: Hard
            </span>
          </div>
        </div>
        <div className="timer">
          Time Left: <strong>{formatTime(timeLeft)}</strong>
        </div>
      </div>
      
      {tabSwitches > 0 && (
        <div style={{
          padding: '12px 18px',
          marginBottom: '20px',
          borderRadius: '8px',
          background: 'rgba(239, 68, 68, 0.12)',
          border: '1px solid rgba(239, 68, 68, 0.4)',
          color: '#ef4444',
          fontSize: '0.85rem',
          fontWeight: 600,
          display: 'flex',
          alignItems: 'center',
          gap: '8px'
        }}>
          ⚠️ Warning: Tab switch detected ({tabSwitches} time{tabSwitches > 1 ? 's' : ''}). Please remain on this tab during the assessment.
        </div>
      )}
      
      <form onSubmit={handleSubmit} className="assessment-form">
        {session.questions.map((q, idx) => (
          <Card key={q.id} className="question-card">
            <h4><span className="q-num">{idx + 1}.</span> {q.question_text}</h4>
            {q.type === 'coding' ? (
              <div style={{ marginTop: 'var(--space-4)' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 'var(--space-2)' }}>
                  <select
                    className="input"
                    style={{ width: 150, padding: '4px 8px' }}
                    value={codeLanguages[q.id] || 'python'}
                    onChange={(e) => setCodeLanguages(prev => ({ ...prev, [q.id]: e.target.value }))}
                  >
                    <option value="python">Python</option>
                    <option value="java">Java</option>
                    <option value="cpp">C++</option>
                  </select>
                  <button
                    type="button"
                    className="btn btn-secondary"
                    style={{ padding: '4px 12px' }}
                    disabled={runningCodeId === q.id}
                    onClick={() => handleRunCode(q.id)}
                  >
                    {runningCodeId === q.id ? 'Running...' : '▶️ Run Tests'}
                  </button>
                </div>
                <textarea 
                  className="input" 
                  style={{ fontFamily: 'monospace', width: '100%', minHeight: 200, padding: 'var(--space-3)' }}
                  placeholder="Write your code here..."
                  value={answers[q.id] || ''}
                  onChange={e => handleSelect(q.id, e.target.value)}
                />
                {codeResults[q.id] && (
                  <div style={{ marginTop: 'var(--space-3)', background: 'var(--bg-secondary)', padding: 'var(--space-3)', borderRadius: 'var(--border-radius-sm)', fontSize: 'var(--font-size-sm)' }}>
                    <div style={{ fontWeight: 600, marginBottom: 'var(--space-2)' }}>
                      Test Results ({codeResults[q.id].passed ?? 0}/{codeResults[q.id].total ?? 0} passed)
                    </div>
                    {codeResults[q.id].error && (
                      <div style={{ color: '#ef4444', marginBottom: 4 }}>{codeResults[q.id].error}</div>
                    )}
                    {(codeResults[q.id].results || []).map((tc, tcIdx) => (
                      <div key={tcIdx} style={{ color: tc.passed ? '#22c55e' : '#ef4444' }}>
                        {tc.passed ? `✓ Test case ${tcIdx + 1}: Passed` : `✗ Test case ${tcIdx + 1}: Failed${tc.error ? ` (${tc.error})` : ''}`}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ) : (
              <div className="options-list">
                {q.options.map((opt, oIdx) => {
                  const optVal = typeof opt === 'object' ? (opt.id || opt.text) : opt;
                  const optLabel = typeof opt === 'object' ? `${opt.id ? opt.id + '. ' : ''}${opt.text}` : opt;
                  return (
                    <label key={oIdx} className="option-label">
                      <input
                        type="radio"
                        name={`q_${q.id}`}
                        value={optVal}
                        checked={answers[q.id] === optVal}
                        onChange={() => handleSelect(q.id, optVal)}
                      />
                      <span>{optLabel}</span>
                    </label>
                  );
                })}
              </div>
            )}
          </Card>
        ))}
        
        <div className="form-actions">
          <Button type="submit" variant="primary" size="lg" disabled={submitting}>
            {submitting ? 'Submitting...' : 'Submit Assessment'}
          </Button>
        </div>
      </form>
    </div>
  );
}
