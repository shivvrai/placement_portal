/**
 * Shared loading skeletons, page loader, error banner, and empty states.
 */

export function PageLoader({ label = 'Loading workspace...' }) {
  return (
    <div
      style={{
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
        minHeight: '55vh',
        gap: 'var(--space-3)',
        color: 'var(--text-muted)',
      }}
    >
      <div
        style={{
          width: 32,
          height: 32,
          borderRadius: '50%',
          border: '3px solid var(--border-color)',
          borderTopColor: 'var(--accent-primary)',
          animation: 'spin 0.8s linear infinite',
        }}
      />
      <span style={{ fontSize: 'var(--font-size-sm)' }}>{label}</span>
    </div>
  );
}

export function DashboardSkeleton({ cards = 4, panels = 2 }) {
  return (
    <div className="page-body" style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-6)' }}>
      <div className="stat-grid">
        {Array.from({ length: cards }).map((_, i) => (
          <div key={i} className="stat-card" style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <div className="skeleton" style={{ height: 12, width: '55%' }} />
            <div className="skeleton" style={{ height: 28, width: '40%' }} />
            <div className="skeleton" style={{ height: 10, width: '70%' }} />
          </div>
        ))}
      </div>
      <div className="grid-2">
        {Array.from({ length: panels }).map((_, i) => (
          <div key={i} className="card" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <div className="skeleton" style={{ height: 16, width: '42%' }} />
            <div className="skeleton" style={{ height: 200, width: '100%' }} />
          </div>
        ))}
      </div>
    </div>
  );
}

export function ErrorBanner({ message, onRetry }) {
  if (!message) return null;
  return (
    <div
      role="alert"
      style={{
        padding: 'var(--space-4)',
        marginBottom: 'var(--space-5)',
        background: 'rgba(239, 68, 68, 0.1)',
        border: '1px solid rgba(239, 68, 68, 0.35)',
        borderRadius: 'var(--border-radius)',
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'center',
        flexWrap: 'wrap',
        gap: 'var(--space-3)',
        color: 'var(--accent-danger)',
      }}
    >
      <span style={{ fontSize: 'var(--font-size-sm)', fontWeight: 500 }}>{message}</span>
      {onRetry && (
        <button
          type="button"
          className="btn btn-primary"
          onClick={onRetry}
          style={{ height: 30, fontSize: 'var(--font-size-xs)', padding: '0 var(--space-3)' }}
        >
          Retry
        </button>
      )}
    </div>
  );
}

export function EmptyState({ icon = '📭', title, description, action }) {
  return (
    <div
      style={{
        textAlign: 'center',
        padding: 'var(--space-8) var(--space-4)',
        color: 'var(--text-muted)',
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        gap: 'var(--space-2)',
      }}
    >
      <div style={{ fontSize: '1.75rem', lineHeight: 1 }}>{icon}</div>
      {title && <div style={{ fontWeight: 600, color: 'var(--text-secondary)', fontSize: 'var(--font-size-sm)' }}>{title}</div>}
      {description && <div style={{ fontSize: 'var(--font-size-xs)', maxWidth: 360 }}>{description}</div>}
      {action && <div style={{ marginTop: 'var(--space-2)' }}>{action}</div>}
    </div>
  );
}
