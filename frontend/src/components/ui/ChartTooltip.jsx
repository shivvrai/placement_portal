/**
 * Shared theme-aware Recharts tooltip component.
 */

export default function ChartTooltip({ active, payload, label, unit = '' }) {
  if (!active || !payload?.length) return null;
  return (
    <div
      style={{
        background: 'var(--bg-elevated)',
        border: '1px solid var(--border-color)',
        borderRadius: 'var(--border-radius-sm)',
        padding: 'var(--space-3) var(--space-4)',
        boxShadow: 'var(--shadow-lg)',
        backdropFilter: 'var(--backdrop-blur)',
      }}
    >
      {label != null && (
        <div style={{ fontWeight: 600, marginBottom: 4, color: 'var(--text-primary)', fontSize: 'var(--font-size-xs)' }}>
          {label}
        </div>
      )}
      {payload.map((entry, idx) => (
        <div
          key={`${entry.name || entry.dataKey}-${idx}`}
          style={{
            color: entry.color || 'var(--accent-primary)',
            fontSize: 'var(--font-size-xs)',
            fontWeight: 500,
            display: 'flex',
            justifyContent: 'space-between',
            gap: 12,
          }}
        >
          <span>{entry.name}:</span>
          <strong>
            {entry.value}
            {unit}
          </strong>
        </div>
      ))}
    </div>
  );
}
