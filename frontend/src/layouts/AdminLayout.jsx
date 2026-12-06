/**
 * Admin portal layout — sidebar + outlet.
 */

import { Outlet } from 'react-router-dom';
import AppSidebar from '../components/AppSidebar';
import NotificationBell from '../components/NotificationBell';

const ADMIN_NAV = [
  {
    label: null,
    items: [
      { path: '/admin/dashboard', icon: '⚡', label: 'Dashboard' },
    ],
  },
  {
    label: 'Administration',
    items: [
      { path: '/admin/migration', icon: '📦', label: 'Data Migration' },
      { path: '/admin/users', icon: '👥', label: 'User Management' },
      { path: '/admin/settings', icon: '⚙️', label: 'System Settings' },
    ],
  },
  {
    label: 'Platform Views',
    items: [
      { path: '/tpo/dashboard', icon: '🏢', label: 'TPO Portal' },
      { path: '/faculty/dashboard', icon: '🎓', label: 'Faculty Portal' },
      { path: '/recruiter/dashboard', icon: '💼', label: 'Recruiter Portal' },
    ],
  },
];

export default function AdminLayout() {
  return (
    <div className="layout">
      <AppSidebar logo="CCIP" subtitle="Admin Panel" navItems={ADMIN_NAV} />
      <main className="main-content">
        <header className="portal-topbar">
          <span className="badge badge-success">System Admin</span>
          <NotificationBell />
        </header>
        <Outlet />
      </main>
    </div>
  );
}
