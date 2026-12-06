/**
 * Typed API functions for all CCIP endpoints.
 * Frontend developers call these — not axios directly.
 * 
 * When VITE_USE_MOCKS=true, these return stub data from /public/mocks/
 */

import { api } from './client';

const USE_MOCKS = import.meta.env.VITE_USE_MOCKS === 'true';

async function mockOr(mockFile, apiFn) {
  if (USE_MOCKS) {
    try {
      const res = await fetch(`/mocks/${mockFile}`);
      if (res.ok) {
        return { data: await res.json() };
      }
    } catch {
      // fallback to api
    }
  }
  return apiFn();
}


// ─── Auth ─────────────────────────────────────────────────────────
export const authApi = {
  login: (email, password) => api.post('/auth/login', { email, password }),
  register: (data) => api.post('/auth/register', data),
  refresh: (token) => api.post('/auth/refresh', { refresh_token: token }),
  me: () => api.get('/auth/me'),
  resetPassword: (token, newPassword) => api.post('/auth/reset-password', { token, new_password: newPassword }),
};

// ─── Student Profile ──────────────────────────────────────────────
export const studentApi = {
  // My (current) student profile endpoints - use JWT token for authentication
  getMyProfile: () => mockOr('student_profile.json', () => api.get('/students/me')),
  updateMyProfile: (data) => api.patch('/students/me', data),
  getMySkills: () => mockOr('student_skills.json', () => api.get('/students/me/skills')),
  addMySkill: (data) => api.post('/students/me/skills', data),
  deleteMySkill: (skillId) => {
    if (USE_MOCKS) {
      return Promise.resolve({ data: { message: 'Skill removed successfully' } });
    }
    return api.delete(`/students/me/skills/${encodeURIComponent(skillId)}`);
  },
  getMyAcademicRecords: () => mockOr('academic_records.json', () => api.get('/students/me/academic-records')),
  updateMyConsent: (consent) => api.patch('/students/me/consent', consent),

  // Portfolio: Projects
  getMyProjects: () => mockOr('student_projects.json', () => api.get('/students/me/projects')),
  addProject: (data) => api.post('/students/me/projects', data),
  updateProject: (id, data) => api.patch(`/students/me/projects/${id}`, data),
  deleteProject: (id) => api.delete(`/students/me/projects/${id}`),

  // Portfolio: Certifications
  getMyCertifications: () => mockOr('student_certifications.json', () => api.get('/students/me/certifications')),
  addCertification: (data) => api.post('/students/me/certifications', data),
  updateCertification: (id, data) => api.patch(`/students/me/certifications/${id}`, data),
  deleteCertification: (id) => api.delete(`/students/me/certifications/${id}`),

  // Portfolio: Work Experience / Internships
  getMyExperience: () => mockOr('student_experience.json', () => api.get('/students/me/experience')),
  addExperience: (data) => api.post('/students/me/experience', data),
  updateExperience: (id, data) => api.patch(`/students/me/experience/${id}`, data),
  deleteExperience: (id) => api.delete(`/students/me/experience/${id}`),

  // Career Goals
  getMyCareerGoals: () => api.get('/students/me/career-goals'),
  updateMyCareerGoals: (data) => api.patch('/students/me/career-goals', data),

  // Bulk Skills Confirmation
  bulkConfirmSkills: (data) => {
    if (USE_MOCKS) {
      return Promise.resolve({
        data: (data.skills || []).map((name, i) => ({
          id: `mock-skill-${i}-${Date.now()}`,
          skill: { name, category: 'tool' },
          confidence: 0.9,
          source: data.source || 'resume_verified',
          is_verified: true,
        }))
      });
    }
    return api.post('/students/me/skills/bulk', data);
  },

  // Public Recruiter Portfolio (No Auth Required)
  getPublicProfile: (id) => mockOr('public_profile.json', () => api.get(`/students/${id}/public-profile`)),

  // Legacy endpoints for backward compatibility (still work but require student ID)
  // Deprecated: prefer using the /me endpoints above
  getMyDashboard: () => api.get('/students/me/dashboard'),
  getProfile: (id) => mockOr('student_profile.json', () => (id ? api.get(`/students/${id}`) : api.get('/students/me'))),
  updateProfile: (id, data) => (data ? api.patch(`/students/${id}`, data) : api.patch('/students/me', id)),
  getSkills: (id) => mockOr('student_skills.json', () => (id ? api.get(`/students/${id}/skills`) : api.get('/students/me/skills'))),
  addSkill: (data) => api.post('/students/me/skills', data),
  deleteSkill: (skillId) => {
    if (USE_MOCKS) {
      return Promise.resolve({ data: { message: 'Skill removed successfully' } });
    }
    return api.delete(`/students/me/skills/${encodeURIComponent(skillId)}`);
  },
  getAcademicRecords: (id) => mockOr('academic_records.json', () => (id ? api.get(`/students/${id}/academic-records`) : api.get('/students/me/academic-records'))),
  uploadResume: (idOrFile, file) => {
    const fileObj = (idOrFile instanceof File || idOrFile instanceof Blob) ? idOrFile : file;
    if (USE_MOCKS) {
      return Promise.resolve({
        data: {
          message: 'Resume uploaded. Review and confirm extracted skills.',
          status: 'processing',
          extracted_skills: [
            { name: 'Python', confidence: 0.95, raw: 'Python' },
            { name: 'React', confidence: 0.92, raw: 'React' },
            { name: 'FastAPI', confidence: 0.90, raw: 'FastAPI' },
            { name: 'PostgreSQL', confidence: 0.88, raw: 'PostgreSQL' },
            { name: 'Docker', confidence: 0.86, raw: 'Docker' },
            { name: 'REST APIs', confidence: 0.85, raw: 'REST APIs' },
            { name: 'Git', confidence: 0.92, raw: 'Git' },
            { name: 'SQL', confidence: 0.89, raw: 'SQL' },
            { name: 'Machine Learning', confidence: 0.78, raw: 'ML project' },
            { name: 'Java', confidence: 0.65, raw: 'JavaScript' },
            { name: 'Kubernetes', confidence: 0.72, raw: 'k8s' },
          ],
        },
      });
    }
    const form = new FormData();
    form.append('file', fileObj);
    return api.post('/resume/upload', form, {
      headers: { 'Content-Type': 'multipart/form-data' },
    });
  },
  updateConsent: (idOrConsent, consent) => {
    const payload = consent !== undefined ? consent : idOrConsent;
    return api.patch('/students/me/consent', payload);
  },
};

// ─── Resume & NLP ────────────────────────────────────────────────
export const resumeApi = {
  upload: (file) => {
    if (USE_MOCKS) {
      return Promise.resolve({
        data: {
          message: 'Resume uploaded. Review and confirm extracted skills.',
          status: 'processing',
          extracted_skills: [
            { name: 'Python', confidence: 0.95, raw: 'Python' },
            { name: 'React', confidence: 0.92, raw: 'React' },
            { name: 'FastAPI', confidence: 0.90, raw: 'FastAPI' },
            { name: 'PostgreSQL', confidence: 0.88, raw: 'PostgreSQL' },
            { name: 'Docker', confidence: 0.86, raw: 'Docker' },
            { name: 'REST APIs', confidence: 0.85, raw: 'REST APIs' },
            { name: 'Git', confidence: 0.92, raw: 'Git' },
            { name: 'SQL', confidence: 0.89, raw: 'SQL' },
            { name: 'Machine Learning', confidence: 0.78, raw: 'ML project' },
            { name: 'Java', confidence: 0.65, raw: 'JavaScript' },
            { name: 'Kubernetes', confidence: 0.72, raw: 'k8s' },
          ],
        },
      });
    }
    const form = new FormData();
    form.append('file', file);
    return api.post('/resume/upload', form, {
      headers: { 'Content-Type': 'multipart/form-data' },
    });
  },
  getStatus: () => api.get('/resume/status'),
  reparse: () => api.post('/resume/reparse'),
  getAtsScore: (data) => api.post('/resume/ats-score', data || {}),
};

// ─── Portfolio & Identity ─────────────────────────────────────────
export const portfolioApi = {
  getById: (studentId) => api.get(`/portfolio/${studentId}`),
  getBySlug: (customSlug) => api.get(`/portfolio/slug/${customSlug}`),
  getCompleteness: () => api.get('/portfolio/me/completeness'),
  updateSettings: (data) => api.patch('/portfolio/me/settings', data),
};


// ─── Matching & Intelligence ──────────────────────────────────────
export const intelligenceApi = {
  getMatches: (studentId, params) =>
    mockOr('job_matches.json', () => api.get(`/matching/students/${studentId}/jobs`, { params })),
  getMyMatches: (params) => api.get('/matching/me', { params }),
  getSkillGap: (studentId, targetRole) =>
    mockOr('skill_gap.json', () => api.get(`/matching/students/${studentId}/gap`, { params: { target_role: targetRole } })),
  getMySkillGap: (targetRole) =>
    api.get('/gaps/me', { params: { target_role: targetRole } }),
  getRoadmap: (studentId) =>
    mockOr('roadmap.json', () => studentId ? api.get(`/roadmap/students/${studentId}`) : api.get('/roadmap/me')),
  generateRoadmap: (roleOrId, targetRole) =>
    api.post('/roadmap/me/generate', { target_role: targetRole || roleOrId }),
  updateTask: (taskId, status) =>
    api.patch(`/roadmap/tasks/${taskId}`, { status }),
  injectRemedialTask: (payload) =>
    api.post('/roadmap/me/tasks', payload),
};

export const roadmapApi = intelligenceApi;

export const matchingApi = {
  getDriveMatch: (driveId) => api.get(`/matching/drives/${driveId}`),
  getTopDrives: () => api.get('/matching/my-top-drives'),
  getMyTopDrives: () => api.get('/matching/my-top-drives'),
  getDriveSkillGap: (driveId) => api.get(`/matching/skill-gap/${driveId}`),
  getJobFit: (jobId) => api.get(`/matching/job-fit/${jobId}`),
  getRankCohort: () => api.get('/matching/rank-cohort'),
  whatIf: (data) => api.post('/matching/what-if', data),
  getBenchmark: (scope) => api.get('/matching/benchmark', { params: { scope } }),
  getLeaderboard: (dept, metric) => api.get(`/matching/leaderboard/${dept}`, { params: { metric } }),
  getReadiness: () => api.get('/matching/readiness'),
};

// ─── Placement Drives ─────────────────────────────────────────────
export const placementApi = {
  getDrives: (params) => mockOr('drives.json', () => api.get('/drives', { params })),
  getDrive: (id) => mockOr('drive_detail.json', () => api.get(`/drives/${id}`)),
  apply: (driveId) => api.post(`/drives/${driveId}/apply`),
  getMyApplications: () => mockOr('applications.json', () => api.get('/applications/mine')),
  // TPO
  createDrive: (data) => api.post('/drives', data),
  updateDrive: (id, data) => api.patch(`/drives/${id}`, data),
  shortlistStudents: (driveId) => api.get(`/drives/${driveId}/shortlisted`),
  getAllApplicants: (driveId) => api.get(`/drives/${driveId}/applicants`),
  updateApplicationStage: (driveId, appId, data) => api.patch(`/drives/${driveId}/applications/${appId}`, data),
  recordOffer: (driveId, appId, data) => api.post(`/drives/${driveId}/applications/${appId}/offer`, data),
  postAnnouncement: (driveId, data) => api.post(`/drives/${driveId}/announcements`, data),
  getAnnouncements: (driveId) => api.get(`/drives/${driveId}/announcements`),
  // Shortlisting Engine
  bulkShortlist: (driveId, criteria) => api.post(`/drives/${driveId}/bulk-shortlist`, criteria),
  shortlistDryRun: (driveId, criteria) => api.post(`/drives/${driveId}/shortlist/dry-run`, criteria),
  shortlistExecute: (driveId, criteria) => api.post(`/drives/${driveId}/shortlist/execute`, criteria),
  overrideApplication: (driveId, appId, newStatus, reason) => api.post(`/drives/${driveId}/applicants/${appId}/override`, { new_status: newStatus, reason }),
  shortlistSummary: (driveId) => api.get(`/drives/${driveId}/shortlist/summary`),
  bulkUpdateStatus: (driveId, applicationIds, newStatus) => Promise.all(applicationIds.map(appId => api.post(`/drives/${driveId}/applicants/${appId}/override`, { new_status: newStatus, reason: 'Bulk action' }))),
};

// ─── Analytics ────────────────────────────────────────────────────
export const analyticsApi = {
  getPlacementStats: (params) =>
    mockOr('placement_stats.json', () => api.get('/analytics/placement', { params })),
  getSkillDemand: (params) =>
    mockOr('skill_demand.json', () => api.get('/analytics/skill-demand', { params })),
  getCurriculumGaps: (deptCode) =>
    mockOr('curriculum_gaps.json', () => api.get(`/analytics/curriculum-gaps/${deptCode}`)),
  getDepartmentOverview: (deptCode) =>
    mockOr('dept_overview.json', () => api.get(`/analytics/departments/${deptCode}`)),
  getDeptPlacement: (params) =>
    mockOr('dept_placement.json', () => api.get('/analytics/placement/departments', { params })),
  getTopRecruiters: (params) =>
    mockOr('top_recruiters.json', () => api.get('/analytics/top-recruiters', { params })),
  getPlacementTrends: (params) =>
    mockOr('placement_trends.json', () => api.get('/analytics/trends', { params })),
  getPackageDistribution: () =>
    mockOr('package_dist.json', () => api.get('/analytics/package-distribution')),
  getYoYStats: () =>
    mockOr('yoy_stats.json', () => api.get('/analytics/yoy')),
  getSectorDistribution: () =>
    mockOr('sector_dist.json', () => api.get('/analytics/sectors')),
  getSkillTrends: () => api.get('/analytics/skills/trends'),
  getSkillTrendsFull: () => api.get('/analytics/skill-trends/full'),
  getSkillTrendsEmerging: () => api.get('/analytics/skill-trends/emerging'),
  getSkillTrendsHeatmap: () => api.get('/analytics/skill-trends/heatmap'),
  getSkillTrendDetail: (skill) => api.get(`/analytics/skill-trends/${encodeURIComponent(skill)}`),
  getBenchmark: () => api.get('/analytics/benchmark'),
  // ─── Accreditation ──────────────────────────────────────────────
  getAccreditationPreview: (year = '2026-27') =>
    api.get('/analytics/accreditation/preview', { params: { academic_year: year } }),
  getAccreditationReport: (year = '2026-27') =>
    api.get('/analytics/accreditation/report', { params: { academic_year: year, format: 'json' } }),
  downloadAccreditationCSV: (year = '2026-27') =>
    api.get('/analytics/accreditation/report', {
      params: { academic_year: year, format: 'csv' },
      responseType: 'blob',
    }),
};

// ─── Curriculum ───────────────────────────────────────────────────
export const curriculumApi = {
  getSubjects: (dept, semester) =>
    mockOr('subjects.json', () => api.get('/curriculum/subjects', { params: { dept, semester } })),
  getSubjectSkills: (subjectId) =>
    api.get(`/curriculum/subjects/${subjectId}/skills`),
  suggestSkillMappings: (subjectId, skillName = null) => {
    const payload = skillName ? { skill_name: skillName } : {};
    return api.post(`/curriculum/subjects/${subjectId}/suggest-mappings`, payload);
  },
  generateBoSProposal: (subjectId) => 
    api.post(`/curriculum/subjects/${subjectId}/generate-proposal`),
  // V2: Department gap analysis & proposals
  getGapAnalysis: (dept) => api.get(`/curriculum/gap-analysis/${dept}`),
  createProposal: (data) => api.post('/curriculum/proposals', data),
  listProposals: () => api.get('/curriculum/proposals'),
  getProposal: (id) => api.get(`/curriculum/proposals/${id}`),
  updateProposalStatus: (id, status, comments) =>
    api.patch(`/curriculum/proposals/${id}/status`, { status, comments }),
  downloadProposal: (id) =>
    api.get(`/curriculum/proposals/${id}/download`, { responseType: 'blob' }),
  submitProposal: (id) => api.post(`/curriculum/proposals/${id}/submit`),
  getCoverageHeatmap: (dept) => api.get(`/curriculum/coverage-heatmap/${dept}`),
};


// ─── Skills Taxonomy ──────────────────────────────────────────────
export const skillsApi = {
  getAll: (params) => mockOr('skills.json', () => api.get('/skills', { params })),
  search: (query) => api.get('/skills/search', { params: { q: query } }),
};

// ─── TPO / Admin ──────────────────────────────────────────────────
export const tpoApi = {
  getStudents: (params) => mockOr('students_list.json', () => api.get('/students', { params })),
  getStudent: (id) => api.get(`/students/${id}`),
  syncUMS: (rollNumber) => api.post('/ums/sync', { roll_number: rollNumber }),
  // Cohort Builder & Recruiter Search
  queryStudents: (query, params) => api.post('/tpo/cohorts/query', query, { params }),
  saveCohort: (data) => api.post('/tpo/cohorts', data),
  getCohorts: () => api.get('/tpo/cohorts'),
  exportCohortCSV: (cohortId) => api.get(`/tpo/cohorts/${cohortId}/export`, { responseType: 'blob' }),
  inviteCohortToDrive: (cohortId, driveId) =>
    api.post(`/tpo/cohorts/${cohortId}/invite-to-drive`, null, { params: { drive_id: driveId } }),
  archiveCohort: (cohortId) => api.delete(`/tpo/cohorts/${cohortId}`),
  // Credential verification (students can no longer self-verify)
  getStudentCertifications: (studentId) => api.get(`/students/${studentId}/certifications`),
  getStudentExperience: (studentId) => api.get(`/students/${studentId}/experience`),
  verifyCertification: (studentId, certId, isVerified = true) =>
    api.patch(`/students/${studentId}/certifications/${certId}/verify`, { is_verified: isVerified }),
  verifyExperience: (studentId, expId, isVerified = true) =>
    api.patch(`/students/${studentId}/experience/${expId}/verify`, { is_verified: isVerified }),
};


// ─── Assessments ──────────────────────────────────────────────────
export const assessmentsApi = {
  getSkills: () => api.get('/assessments/skills'),
  start: (topic, difficulty) => api.post('/assessments/start', { topic, difficulty }),
  getSession: (sessionId) => api.get(`/assessments/${sessionId}`),
  submit: (sessionId, answers) => api.post(`/assessments/${sessionId}/submit`, { answers }),
  getHistory: () => api.get('/assessments/history'),
  // V2: Quiz center features
  startQuickQuiz: (topic, difficulty) => api.post('/assessments/quiz/quick', { topic, difficulty }),
  getRecommended: () => api.get('/assessments/quiz/recommended'),
  generateRemediation: (sessionId) => api.post(`/assessments/quiz/${sessionId}/remediate`),
  getTrends: () => api.get('/assessments/performance/trends'),
  submitCode: (sessionId, data) => api.post(`/assessments/${sessionId}/submit-code`, data),
  getDetailedHistory: () => api.get('/assessments/history/detailed'),
  getMyAnalytics: () => api.get('/assessments/analytics/my'),
  getCohortAnalytics: (skill) => api.get(`/assessments/analytics/cohort/${encodeURIComponent(skill)}`),
  reportTabSwitch: (sessionId, count) => api.post(`/assessments/${sessionId}/tab-switch`, { tab_switches: count }),
};


// ─── System & Audit ───────────────────────────────────────────────
export const systemApi = {
  getAuditLogs: (params) => api.get('/system/audit-logs', { params }),
  getAiStatus: () => api.get('/system/ai-status'),
  setGeminiKey: (apiKey) => api.post('/system/gemini-key', { api_key: apiKey }),
};

// ─── Interview Experiences & Questions ─────────────────────────────
export const experiencesApi = {
  getExperiences: (params) => mockOr('experiences.json', () => api.get('/experiences', { params })),
  submitExperience: (data) => api.post('/experiences', data),
  upvoteExperience: (id) => api.post(`/experiences/${id}/upvote`),
};

// ─── In-App Notifications ─────────────────────────────────────────
export const notificationsApi = {
  getMine: (params) => mockOr('notifications.json', () => api.get('/notifications/mine', { params })),
  markRead: (id) => api.patch(`/notifications/${id}/read`),
  markAllRead: () => api.patch('/notifications/read-all'),
};
// ─── Drive Calendar ───────────────────────────────────────────────
export const calendarApi = {
  getEvents: () => api.get('/calendar/events'),
  getDrives: () => api.get('/calendar/drives'),
  getDrivesForMonth: (year, month) => api.get('/calendar/drives/month', { params: { year, month } }),
  rescheduleDrive: (id, data) => api.post(`/calendar/drives/${id}/reschedule`, data),
  getConflicts: () => api.get('/calendar/conflicts'),
};

// ─── Offer Letters ────────────────────────────────────────────────
export const offerLetterApi = {
  releaseOffer: (applicationId, data) =>
    api.post('/offer-letters/release', data, { params: { application_id: applicationId } }),
  upload: (applicationId, file) => {
    const form = new FormData();
    form.append('file', file);
    return api.post(`/offer-letters/${applicationId}/upload`, form, {
      headers: { 'Content-Type': 'multipart/form-data' },
    });
  },
  download: (applicationId) => api.get(`/offer-letters/${applicationId}/download`, { responseType: 'blob' }),
  accept: (applicationId) => api.post(`/offer-letters/${applicationId}/accept`),
  decline: (applicationId, reason) => api.post(`/offer-letters/${applicationId}/decline`, { reason }),
  confirmJoining: (applicationId, joiningDate) => api.patch(`/offer-letters/${applicationId}/joining`, { joining_date: joiningDate }),
  listPending: () => api.get('/offer-letters/tpo/pending'),
  listAccepted: () => api.get('/offer-letters/tpo/accepted'),
};

// ─── Recruiter CRM ────────────────────────────────────────────────
export const recruiterApi = {
  getDrives: () => api.get('/recruiter/drives'),
  getDriveApplicants: (driveId) => api.get(`/recruiter/drives/${driveId}/applicants`),
  getApplicant: (appId) => api.get(`/recruiter/applicants/${appId}`),
  submitFeedback: (appId, data) => api.post(`/recruiter/applicants/${appId}/feedback`, data),
  getDashboard: () => api.get('/recruiter/dashboard'),
};

// ─── Company Reviews & Intelligence ───────────────────────────────
export const companyReviewsApi = {
  getReviews: (params) => api.get('/companies/reviews', { params }),
  submitReview: (data) => api.post('/companies/reviews', data),
  upvoteReview: (id) => api.post(`/companies/reviews/${id}/upvote`),
  getInsights: () => api.get('/companies/insights'),
  getCompanyInsight: (name) => api.get(`/companies/insights/${name}`),
};

// ─── Application Tracker & Document Vault ─────────────────────────
export const trackerVaultApi = {
  getApplications: () => api.get('/tracker/applications'),
  getTimeline: (appId) => api.get(`/tracker/timeline/${appId}`),
  getDocuments: (params) => api.get('/vault/documents', { params }),
  getDocument: (id) => api.get(`/vault/documents/${id}`),
  uploadDocument: (data) => api.post('/vault/documents', data),
  updateDocument: (id, data) => api.patch(`/vault/documents/${id}`, data),
  deleteDocument: (id) => api.delete(`/vault/documents/${id}`),
  verifyDocument: (id) => api.patch(`/vault/documents/${id}/verify`),
  getSharedDocuments: (params) => api.get('/vault/shared', { params }),
};

// ─── Faculty Department Placement & Curriculum Analytics ───────────
export const facultyApi = {
  getDashboard: (departmentCode) => api.get('/faculty/dashboard', { params: { department_code: departmentCode } }),
  getStudents: (params) => api.get('/faculty/students', { params }),
  assignMentor: (studentId, data) => api.post(`/faculty/students/${studentId}/assign-mentor`, data),
};

// ─── Exam Upload / Assessment Sheet ───────────────────────────────
export const examUploadApi = {
  upload: (formData) => api.post('/exam-uploads/upload', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
  }),
  list: (params) => api.get('/exam-uploads', { params }),
  getDetail: (id) => api.get(`/exam-uploads/${id}`),
  getStats: (id) => api.get(`/exam-uploads/${id}/stats`),
  getMyResults: () => api.get('/exam-uploads/my/results'),
  getSectionResults: (id, params) => api.get(`/exam-uploads/${id}/section`, { params }),
  delete: (id) => api.delete(`/exam-uploads/${id}`),
};

// ─── Admin & Data Migration ─────────────────────────────────────────
export const adminApi = {
  getMetricsSummary: () => api.get('/admin/metrics/summary'),
  getUsers: (params) => api.get('/admin/users', { params }),
  updateUserRole: (userId, role) => api.patch(`/admin/users/${userId}/role`, null, { params: { new_role: role } }),
  updateUserStatus: (userId, isActive) => api.patch(`/admin/users/${userId}/status`, null, { params: { is_active: isActive } }),
  generateResetLink: (userId) => api.post(`/admin/users/${userId}/generate-reset-link`),
  getSettings: () => api.get('/admin/settings'),
  updateSettings: (data) => api.patch('/admin/settings', data),
  // Data Migration & Bulk Ingestion
  getSchemaGuide: () => api.get('/admin/migration/schema-guide'),
  downloadTemplate: (entity = 'students', format = 'xlsx') =>
    api.get(`/admin/migration/template/${entity}`, { params: { format }, responseType: 'blob' }),
  previewStudents: (formData) => api.post('/admin/migration/students/preview', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
  }),
  commitStudents: (formData, defaultPassword = '', conflictStrategy = 'skip') =>
    api.post('/admin/migration/students/commit', formData, {
      // Empty password => backend generates a unique random password per student
      params: { ...(defaultPassword ? { default_password: defaultPassword } : {}), conflict_strategy: conflictStrategy },
      headers: { 'Content-Type': 'multipart/form-data' },
    }),
};

// ─── Alumni Mentorship & Prep Hub ───────────────────────────────────
export const alumniApi = {
  listAlumni: (params) => api.get('/alumni', { params }),
  getMyMentorships: () => api.get('/alumni/mentorship/mine'),
  requestMentorship: (data) => api.post('/alumni/mentorship', data),
  updateMentorshipStatus: (connectionId, newStatus) =>
    api.patch(`/alumni/mentorship/${connectionId}`, null, { params: { new_status: newStatus } }),
  createSession: (data) => api.post('/alumni/sessions', data),
  rateSession: (sessionId, data) => api.post(`/alumni/sessions/${sessionId}/feedback`, data),
};

export const prepApi = {
  listResources: (params) => api.get('/prep/resources', { params }),
  getResource: (id) => api.get(`/prep/resources/${id}`),
  createResource: (data) => api.post('/prep/resources', data),
  upvoteResource: (id) => api.post(`/prep/resources/${id}/upvote`),
  updateProgress: (resourceId, data) => api.post(`/prep/progress/${resourceId}`, data),
  getMyProgress: () => api.get('/prep/progress/mine'),
  listCollections: () => api.get('/prep/collections'),
  createCollection: (data) => api.post('/prep/collections', data),
};

export const prepResourcesApi = {
  getResources: (params) => prepApi.listResources(params),
  getResource: (id) => prepApi.getResource(id),
  createResource: (data) => prepApi.createResource(data),
  upvoteResource: (id) => prepApi.upvoteResource(id),
  getCollections: () => prepApi.listCollections(),
  createCollection: (data) => prepApi.createCollection(data),
  updateProgress: (id, data) => prepApi.updateProgress(id, data),
  getMyProgress: () => prepApi.getMyProgress(),
};
