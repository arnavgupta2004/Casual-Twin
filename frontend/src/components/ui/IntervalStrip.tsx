import { fmtSigned } from '../../domain/format'

export interface IntervalValues {
  estimate: number
  envelopeLow: number
  envelopeHigh: number
  decisionLow: number
  decisionHigh?: number
}

/**
 * One-dimensional interval glyph that keeps the three quantities visually distinct:
 *   ● point estimate   ━ conservative envelope (t ∪ bootstrap)   ┄ decision bounds
 * with a zero reference line. Domain is shared when `domain` is supplied.
 */
export function IntervalStrip({ v, domain, width = 220, height = 28, showAxis = false, label }: {
  v: IntervalValues
  domain?: [number, number]
  width?: number
  height?: number
  showAxis?: boolean
  label?: string
}) {
  const lo = domain ? domain[0] : Math.min(0, v.decisionLow, v.envelopeLow)
  const hi = domain ? domain[1] : Math.max(0, v.decisionHigh ?? v.envelopeHigh, v.envelopeHigh, v.estimate)
  const span = hi - lo || 1
  const pad = 8
  const x = (t: number) => pad + ((t - lo) / span) * (width - 2 * pad)
  const cy = showAxis ? height / 2 - 4 : height / 2
  const dHigh = v.decisionHigh ?? v.envelopeHigh
  const positive = v.decisionLow > 0
  const harmful = v.envelopeHigh < 0
  const color = harmful ? 'var(--color-harm)' : positive ? 'var(--color-accent)' : 'var(--color-fg-muted)'
  const aria = label ??
    `estimate ${fmtSigned(v.estimate)}, envelope ${fmtSigned(v.envelopeLow)} to ${fmtSigned(v.envelopeHigh)}, decision lower bound ${fmtSigned(v.decisionLow)}`
  return (
    <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={aria} className="block max-w-full overflow-visible">
      {lo < 0 && hi > 0 && (
        <line x1={x(0)} x2={x(0)} y1={2} y2={showAxis ? height - 10 : height - 2} stroke="var(--color-ink-500)" strokeDasharray="2 2" />
      )}
      {/* decision bounds (thin, dashed) */}
      <line x1={x(v.decisionLow)} x2={x(dHigh)} y1={cy} y2={cy} stroke={color} strokeOpacity={0.55} strokeWidth={1.25} strokeDasharray="3 2" />
      <line x1={x(v.decisionLow)} x2={x(v.decisionLow)} y1={cy - 5} y2={cy + 5} stroke={color} strokeWidth={1.5} />
      {/* conservative envelope (thick) */}
      <line x1={x(v.envelopeLow)} x2={x(v.envelopeHigh)} y1={cy} y2={cy} stroke={color} strokeWidth={4} strokeLinecap="round" />
      {/* estimate */}
      <circle cx={x(v.estimate)} cy={cy} r={4.2} fill="var(--color-ink-900)" stroke={color} strokeWidth={2} />
      {showAxis && (
        <g fontSize={9.5} fill="var(--color-fg-subtle)" fontFamily="var(--font-mono)">
          <text x={x(lo)} y={height - 1} textAnchor="start">{fmtSigned(lo, 3)}</text>
          {lo < 0 && hi > 0 && <text x={x(0)} y={height - 1} textAnchor="middle">0</text>}
          <text x={x(hi)} y={height - 1} textAnchor="end">{fmtSigned(hi, 3)}</text>
        </g>
      )}
    </svg>
  )
}

export function IntervalLegend() {
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-fg-subtle">
      <span className="inline-flex items-center gap-1.5">
        <svg width="12" height="12" aria-hidden><circle cx="6" cy="6" r="4" fill="none" stroke="var(--color-accent)" strokeWidth="2" /></svg>
        point estimate
      </span>
      <span className="inline-flex items-center gap-1.5">
        <svg width="22" height="12" aria-hidden><line x1="2" x2="20" y1="6" y2="6" stroke="var(--color-accent)" strokeWidth="4" strokeLinecap="round" /></svg>
        conservative envelope (t ∪ bootstrap)
      </span>
      <span className="inline-flex items-center gap-1.5">
        <svg width="22" height="12" aria-hidden><line x1="2" x2="2" y1="1" y2="11" stroke="var(--color-accent)" strokeWidth="1.5" /><line x1="2" x2="20" y1="6" y2="6" stroke="var(--color-accent)" strokeOpacity=".55" strokeDasharray="3 2" /></svg>
        decision bounds (lower tick = decision lower bound)
      </span>
      <span className="inline-flex items-center gap-1.5">
        <svg width="10" height="12" aria-hidden><line x1="5" x2="5" y1="0" y2="12" stroke="var(--color-ink-500)" strokeDasharray="2 2" /></svg>
        zero
      </span>
    </div>
  )
}
