import type { SystemStatus } from '../../hooks/useSystemStatus'
import { Button } from '../ui/primitives'
import { cx } from '../ui/tone'

function Wordmark() {
  return (
    <div className="flex items-center gap-3">
      <svg width="30" height="30" viewBox="0 0 32 32" aria-hidden>
        <rect width="32" height="32" rx="6" fill="var(--color-ink-800)" stroke="var(--color-ink-600)" />
        <circle cx="16" cy="16" r="8.5" fill="none" stroke="var(--color-accent)" strokeWidth="2.2" />
        <path d="M16 7.5v17M7.5 16h17" stroke="var(--color-accent)" strokeWidth="1" opacity=".5" />
        <circle cx="16" cy="16" r="2.4" fill="var(--color-fg)" />
      </svg>
      <div className="leading-tight">
        <div className="text-[15px] font-semibold tracking-[0.18em] text-fg">CAUSALTWIN</div>
        <div className="text-[11px] tracking-wide text-fg-muted">Causal Intelligence Console</div>
      </div>
    </div>
  )
}

function Indicator({ state, label, title }: { state: 'ok' | 'warn' | 'bad' | 'pending'; label: string; title?: string }) {
  const dot = { ok: 'bg-good', warn: 'bg-warn', bad: 'bg-harm', pending: 'bg-fg-subtle' }[state]
  return (
    <span title={title} className="inline-flex items-center gap-1.5 rounded border border-ink-700 bg-ink-850 px-2 py-1 text-[11.5px] text-fg-muted">
      <span aria-hidden className={cx('h-1.5 w-1.5 rounded-full', dot)} />
      {label}
    </span>
  )
}

export function Header({ status, apiBase }: { status: SystemStatus; apiBase: string }) {
  const apiState = status.conn === 'online' ? 'ok' : status.conn === 'offline' ? 'bad' : 'pending'
  const apiLabel = status.conn === 'online' ? `API online · v${status.health?.version ?? '?'}` :
    status.conn === 'offline' ? 'API unreachable' : 'Checking API…'
  const pkg = status.actions?.evidence_package_available
  const pkgState = status.conn !== 'online' ? 'pending' : pkg ? 'ok' : 'warn'
  const pkgLabel = status.conn !== 'online' ? 'Evidence package: unknown' : pkg ? 'Evidence package loaded' : 'Evidence package missing'
  return (
    <header className="z-30 border-b md:sticky md:top-0 border-ink-700 bg-ink-900/90 backdrop-blur">
      <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-x-6 gap-y-3 px-5 py-3">
        <div className="flex flex-wrap items-center gap-x-6 gap-y-2">
          <Wordmark />
          <div className="hidden h-8 w-px bg-ink-700 md:block" />
          <div className="leading-tight">
            <div className="text-[13px] font-medium text-fg">Industrial Compressor Cooling Loop</div>
            <div className="text-[11px] text-fg-muted">Environment: <span className="text-warn">Synthetic Digital Twin</span></div>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2" aria-live="polite">
          <Indicator state={apiState} label={apiLabel} title={apiBase} />
          <Indicator state={pkgState} label={pkgLabel}
            title={status.actions ? `Scenarios in package: ${status.actions.evidence_scenarios.join(', ') || 'none'}` : undefined} />
          <Button variant="ghost" className="px-2 py-1 text-[11.5px]" onClick={status.refresh} aria-label="Re-check API status">
            Re-check
          </Button>
        </div>
      </div>
    </header>
  )
}
