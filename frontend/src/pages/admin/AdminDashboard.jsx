import React, { useState, useEffect } from 'react';
import { Card, Result, Spin, Row, Col, Typography, Statistic, List, Tag, Progress, Table, Button } from 'antd';
import {
  UserOutlined, AimOutlined, WarningOutlined, BankOutlined,
  TrophyOutlined, RiseOutlined,
} from '@ant-design/icons';
import { api } from '../../api/client';

const { Title } = Typography;

export default function AdminDashboard() {
  const [metrics, setMetrics] = useState(null);
  const [health, setHealth] = useState(null);
  const [audits, setAudits] = useState([]);
  const [loading, setLoading] = useState(true);

  const fetchDashboardData = async () => {
    try {
      const results = await Promise.allSettled([
        api.get('/admin/metrics/summary'),
        api.get('/health'),
        api.get('/system/audit-logs?page_size=10'),
      ]);
      if (results[0].status === 'fulfilled') setMetrics(results[0].value.data);
      if (results[1].status === 'fulfilled') setHealth(results[1].value.data);
      if (results[2].status === 'fulfilled') setAudits(results[2].value.data?.data || []);
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchDashboardData();
    const intv30 = setInterval(fetchDashboardData, 30000);
    return () => clearInterval(intv30);
  }, []);

  useEffect(() => {
    const fetchAudits = async () => {
      try {
        const audRes = await api.get('/system/audit-logs?page_size=10');
        setAudits(audRes.data?.data || []);
      } catch (e) { /* silent polling */ }
    };
    const intv10 = setInterval(fetchAudits, 10000);
    return () => clearInterval(intv10);
  }, []);

  if (loading) return <Spin size="large" style={{ display: 'block', margin: '3rem auto' }} />;
  if (!metrics) {
    return (
      <Result
        status="error"
        title="Failed to load admin metrics"
        subTitle="Check that the backend server is reachable and try again."
        extra={<Button type="primary" onClick={fetchDashboardData}>Retry</Button>}
      />
    );
  }

  const roleEntries = Object.entries(metrics.role_breakdown || {});
  const deptStats = metrics.department_stats || [];
  const recruiterStats = metrics.recruiter_stats || {};
  const activity = metrics.platform_activity || {};
  const placement = metrics.placement_performance || {};

  const deptColumns = [
    { title: 'Code', dataIndex: 'code', key: 'code', width: 72, render: (v) => <Tag color="blue">{v}</Tag> },
    { title: 'Department', dataIndex: 'name', key: 'name', ellipsis: true },
    { title: 'Students', dataIndex: 'students', key: 'students', align: 'right', width: 84 },
    { title: 'Placed', dataIndex: 'placed', key: 'placed', align: 'right', width: 76 },
    {
      title: 'Rate',
      dataIndex: 'placement_pct',
      key: 'placement_pct',
      align: 'right',
      width: 78,
      render: (pct) => <Tag color={pct >= 40 ? 'green' : pct >= 20 ? 'gold' : 'default'}>{pct}%</Tag>,
    },
  ];

  return (
    <div style={{ padding: '24px' }}>
      <Title level={2}>Admin Super Panel</Title>

      {/* Primary KPI Row */}
      <Row gutter={[16, 16]}>
        <Col xs={24} sm={12} md={6}>
          <Card>
            <Statistic title="Total Users" value={metrics.total_users} prefix={<UserOutlined />} />
            <div style={{ marginTop: 6, fontSize: 12, color: '#888' }}>
              {roleEntries.map(([r, c]) => `${r}: ${c}`).join(' · ') || 'No role data'}
            </div>
          </Card>
        </Col>
        <Col xs={24} sm={12} md={6}>
          <Card>
            <Statistic
              title="Active / Eligible Students"
              value={metrics.active_students}
              suffix={metrics.eligible_students != null ? `/ ${metrics.eligible_students} elig.` : ''}
              valueStyle={{ color: '#3f8600' }}
            />
            <div style={{ marginTop: 6, fontSize: 12, color: '#888' }}>
              Across {metrics.total_departments ?? deptStats.length} departments
            </div>
          </Card>
        </Col>
        <Col xs={24} sm={12} md={6}>
          <Card>
            <Statistic
              title="Active Drives & Recruiters"
              value={metrics.drives_open}
              suffix={`/ ${metrics.total_drives ?? metrics.drives_open} total`}
              prefix={<AimOutlined />}
            />
            <div style={{ marginTop: 6, fontSize: 12, color: '#888' }}>
              {recruiterStats.total_companies ?? 0} companies · {recruiterStats.active_jobs ?? 0} active jobs
            </div>
          </Card>
        </Col>
        <Col xs={24} sm={12} md={6}>
          <Card>
            <Statistic
              title="Placement Rate & Offers"
              value={placement.placement_pct ?? 0}
              suffix="%"
              prefix={<TrophyOutlined />}
              valueStyle={{ color: '#6366f1' }}
            />
            <div style={{ marginTop: 6, fontSize: 12, color: '#888' }}>
              {placement.unique_placed ?? 0} placed ({placement.total_offers ?? 0} offers) · Avg ₹{placement.avg_ctc_lpa ?? 0}L
            </div>
          </Card>
        </Col>
      </Row>

      {/* Platform Activity & Error Rate Row */}
      <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
        <Col xs={24} sm={12} md={6}>
          <Card size="small">
            <Statistic title="Total Applications" value={activity.total_applications ?? 0} prefix={<RiseOutlined />} />
          </Card>
        </Col>
        <Col xs={24} sm={12} md={6}>
          <Card size="small">
            <Statistic title="Assessment Attempts" value={activity.assessment_sessions ?? 0} />
          </Card>
        </Col>
        <Col xs={24} sm={12} md={6}>
          <Card size="small">
            <Statistic title="Exam Uploads / Prep Items" value={`${activity.exam_uploads ?? 0} / ${activity.prep_resources ?? 0}`} prefix={<BankOutlined />} />
          </Card>
        </Col>
        <Col xs={24} sm={12} md={6}>
          <Card size="small">
            <Statistic
              title="System Errors (24h)"
              value={metrics.error_rate_24h_percent}
              suffix="%"
              prefix={<WarningOutlined />}
              valueStyle={{ color: metrics.error_rate_24h_percent > 5 ? '#cf1322' : '#3f8600' }}
            />
          </Card>
        </Col>
      </Row>

      {/* Department Statistics & System Health */}
      <Row gutter={[16, 16]} style={{ marginTop: 24 }}>
        <Col xs={24} lg={16}>
          <Card title="Department Placement Statistics">
            <Table
              size="small"
              rowKey="code"
              columns={deptColumns}
              dataSource={deptStats}
              pagination={false}
              scroll={{ x: 'max-content' }}
              locale={{ emptyText: 'No department statistics available' }}
            />
          </Card>
        </Col>
        <Col xs={24} lg={8}>
          <Card title="System Health Gauges">
            <div style={{ display: 'flex', flexDirection: 'column', gap: '20px', alignItems: 'center' }}>
              <div style={{ textAlign: 'center' }}>
                <h4>Database</h4>
                <Progress
                  type="dashboard"
                  size={96}
                  percent={health?.db?.connected ? 100 : 0}
                  format={() => (
                    <span style={{ color: 'var(--text-primary)', fontSize: 13, fontWeight: 600 }}>
                      {`${health?.db?.latency_ms ?? 0}ms`}
                    </span>
                  )}
                  status={health?.db?.connected ? 'success' : 'exception'}
                />
              </div>
              <div style={{ textAlign: 'center' }}>
                <h4>Redis Engine</h4>
                <Progress
                  type="dashboard"
                  size={96}
                  percent={health?.redis?.connected ? 100 : 0}
                  format={() => (
                    <span style={{ color: 'var(--text-primary)', fontSize: 13, fontWeight: 600 }}>
                      {health?.redis?.connected ? `${health?.redis?.latency_ms ?? 0}ms` : 'Fallback'}
                    </span>
                  )}
                  status={health?.redis?.connected ? 'success' : 'normal'}
                />
              </div>
              <div>
                <small>Uptime: {health?.uptime_seconds ?? 0}s</small>
              </div>
            </div>
          </Card>
        </Col>
      </Row>

      {/* Live Audit Logs */}
      <Row gutter={[16, 16]} style={{ marginTop: 24 }}>
        <Col span={24}>
          <Card title="Recent Activity Logs (Live)">
            <List
              size="small"
              dataSource={audits}
              locale={{ emptyText: 'No recent audit events recorded.' }}
              renderItem={(item) => (
                <List.Item>
                  <div style={{ width: '100%', display: 'flex', justifyContent: 'space-between', gap: 12 }}>
                    <div>
                      <Tag color={item.event_type?.includes('ERROR') || item.event_type?.includes('UNAUTH') ? 'red' : 'blue'}>
                        {item.event_type}
                      </Tag>
                      <Typography.Text strong>{item.resource_type}</Typography.Text> — {JSON.stringify(item.details)}
                    </div>
                    <div style={{ color: '#888', fontSize: '12px', whiteSpace: 'nowrap' }}>
                      {item.created_at ? new Date(item.created_at).toLocaleString() : ''}
                    </div>
                  </div>
                </List.Item>
              )}
            />
          </Card>
        </Col>
      </Row>
    </div>
  );
}
