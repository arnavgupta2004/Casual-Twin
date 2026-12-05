import type { ScenarioName } from '../../domain/types'
import { ACTION_COMPONENT, SCENARIO_COMPONENT, type Component } from './components'

/**
 * Explanatory diagram of the synthetic cooling loop.
 *
 * Arrows are the DESIGNED mechanisms of the Phase 1 structural causal model
 * (docs/simulator_design.md), drawn to orient the reader. They are not
 * edges discovered by PCMCI+ and are not presented as proven by data.
 */

interface Box {
  id: Component
  title: string
  x: number
  y: number
  w: number
  h: number
  vars: string[]
}

const BOXES: Box[] = [
  { id: 'compressor', title: 'Compressor', x: 24, y: 40, w: 214, h: 118, vars: ['operating_load', 'motor_current', 'heat_generation'] },
  { id: 'bearing', title: 'Bearing assembly', x: 24, y: 226, w: 214, h: 118, vars: ['bearing_wear', 'vibration', 'bearing_temperature'] },
  { id: 'exchanger', title: 'Heat exchanger', x: 352, y: 40, w: 214, h: 118, vars: ['blockage_index', 'inlet_temperature', 'outlet_temperature'] },
  { id: 'pump', title: 'Cooling pump', x: 352, y: 226, w: 214, h: 118, vars: ['coolant_command', 'pump_efficiency', 'effective_coolant_flow', 'coolant_pressure'] },
]

function ComponentBox({ b, fault, action }: { b: Box; fault: boolean; action: boolean }) {
  const stroke = fault ? 'var(--color-warn)' : action ? 'var(--color-accent)' : 'var(--color-ink-600)'
  return (
    <g data-component={b.id} data-fault={fault || undefined} data-action={action || undefined}>
      <rect x={b.x} y={b.y} width={b.w} height={b.h} rx={8} fill="var(--color-ink-800)" stroke={stroke} strokeWidth={fault || action ? 1.6 : 1} />
      <text x={b.x + 12} y={b.y + 22} fontSize={13} fontWeight={600} fill="var(--color-fg)">{b.title}</text>
      {(fault || action) && (
        <text x={b.x + b.w - 10} y={b.y + 22} fontSize={10} textAnchor="end" fontWeight={600}
          fill={fault ? 'var(--color-warn)' : 'var(--color-accent)'}>
          {fault && action ? 'FAULT · ACTION' : fault ? 'SCENARIO FAULT' : 'ACTION TARGET'}
        </text>
      )}
      {b.vars.map((v, i) => (
        <text key={v} x={b.x + 12} y={b.y + 44 + i * 17} fontSize={11} fill="var(--color-fg-muted)" fontFamily="var(--font-mono)">{v}</text>
      ))}
    </g>
  )
}

export function ProcessDiagram({ scenario, action }: { scenario: ScenarioName | null; action: string | null }) {
  const fault = scenario ? SCENARIO_COMPONENT[scenario] : undefined
  const target = action ? ACTION_COMPONENT[action] : undefined
  const arrow = 'url(#ct-arrow)'
  const mech = { stroke: 'var(--color-fg-subtle)', strokeWidth: 1.3, fill: 'none', markerEnd: arrow }
  return (
    <figure className="m-0">
      <svg viewBox="0 0 860 400" role="img" className="h-auto w-full"
        aria-label="Cooling-loop diagram: compressor, bearing assembly, heat exchanger, cooling pump and failure risk, connected by the designed mechanisms of the synthetic model.">
        <defs>
          <marker id="ct-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
            <path d="M0 0 10 5 0 10z" fill="var(--color-fg-subtle)" />
          </marker>
          <marker id="ct-arrow-flow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
            <path d="M0 0 10 5 0 10z" fill="var(--color-accent)" />
          </marker>
        </defs>

        {/* cooling loop: pump → exchanger (supply) and exchanger → pump (return) */}
        <path d="M540 226 V158" stroke="var(--color-accent)" strokeOpacity={0.7} strokeWidth={2} markerEnd="url(#ct-arrow-flow)" fill="none" className="ct-flow" />
        <path d="M378 158 V226" stroke="var(--color-accent)" strokeOpacity={0.7} strokeWidth={2} markerEnd="url(#ct-arrow-flow)" fill="none" className="ct-flow" />
        <text x={459} y={196} fontSize={10.5} textAnchor="middle" fill="var(--color-accent)">cooling loop</text>

        {/* compressor heat → exchanger */}
        <path d="M238 82 H352" {...mech} />
        <text x={295} y={74} fontSize={10} textAnchor="middle" fill="var(--color-fg-subtle)">heat</text>
        {/* exchanger outlet temperature → bearing temperature */}
        <path d="M352 132 C300 132 300 270 238 270" {...mech} />
        <text x={300} y={214} fontSize={10} textAnchor="middle" fill="var(--color-fg-subtle)">outlet temp.</text>
        {/* load → bearing (vibration, bearing temperature) */}
        <path d="M110 158 V226" {...mech} />
        <text x={116} y={196} fontSize={10} fill="var(--color-fg-subtle)">load</text>
        {/* controller feedback: outlet temperature → coolant command (lagged) */}
        <path d="M566 120 C640 120 640 300 566 300" stroke="var(--color-fg-subtle)" strokeWidth={1.2} strokeDasharray="4 3" fill="none" markerEnd={arrow} />
        <text x={644} y={206} fontSize={10} fill="var(--color-fg-subtle)">controller</text>
        <text x={644} y={219} fontSize={10} fill="var(--color-fg-subtle)">(lag 1)</text>

        {/* stressors → failure risk */}
        <rect x={706} y={160} width={140} height={64} rx={8} fill="var(--color-ink-800)" stroke="var(--color-ink-500)" />
        <text x={776} y={186} fontSize={13} fontWeight={600} textAnchor="middle" fill="var(--color-fg)">Failure risk</text>
        <text x={776} y={204} fontSize={10.5} textAnchor="middle" fill="var(--color-fg-muted)" fontFamily="var(--font-mono)">failure_risk</text>
        <path d="M566 72 C660 72 676 168 706 178" {...mech} />
        <path d="M566 330 C660 330 676 214 706 206" {...mech} />
        <path d="M238 320 C420 392 660 380 740 224" {...mech} />
        <path d="M238 50 C420 4 680 20 760 160" {...mech} />

        {BOXES.map((b) => <ComponentBox key={b.id} b={b} fault={fault === b.id} action={target === b.id} />)}
      </svg>
      <figcaption className="mt-2 flex flex-wrap items-center gap-x-5 gap-y-1 text-[11.5px] text-fg-subtle">
        <span>Arrows show the <strong className="font-medium text-fg-muted">designed mechanisms of the synthetic SCM</strong> (Phase 1 specification) — not edges discovered from data and not proven relationships.</span>
        <span className="inline-flex items-center gap-1.5"><span className="h-0.5 w-5 bg-accent/70" />coolant circulation</span>
        <span className="inline-flex items-center gap-1.5"><span className="h-px w-5 border-t border-dashed border-fg-subtle" />lagged controller feedback</span>
        <span className="inline-flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm border border-warn" />scenario fault</span>
        <span className="inline-flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm border border-accent" />selected action target</span>
      </figcaption>
    </figure>
  )
}
