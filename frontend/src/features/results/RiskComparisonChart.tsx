import { useId, useState } from 'react'
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Panel } from '../../components/ui/primitives'
import { cellsFor, hasActionSelection } from '../../domain/evidence'
import { fmtRisk, fmtSigned } from '../../domain/format'
import { SCENARIO_SHORT, actionLabel, scenarioLabel } from '../../domain/meta'
import type { RecommendResponse, ScenarioName } from '../../domain/types'

interface Row {
  scenario: ScenarioName
  label: string
  baseline: number
  intervened: number
  arr: number
}

function TooltipBody({ active, payload }: { active?: boolean; payload?: { payload: Row }[] }) {
  const row = active ? payload?.[0]?.payload : undefined
  if (!row) return null
  return (
    <div className="rounded-md border border-ink-600 bg-ink-850 px-3 py-2 text-[12px] shadow-lg">
      <div className="mb-1 font-medium text-fg">{scenarioLabel(row.scenario)}</div>
      <div className="num text-fg-muted">no intervention: <span className="text-fg">{fmtRisk(row.baseline, 4)}</span></div>
      <div className="num text-fg-muted">with action: <span className="text-fg">{fmtRisk(row.intervened, 4)}</span></div>
      <div className="num mt-1 text-fg-muted">ARR: <span className="text-fg">{fmtSigned(row.arr)}</span></div>
    </div>
  )
}

/** Baseline vs intervened window-mean failure risk for one action, per scenario in play. */
export function RiskComparisonChart({ r }: { r: RecommendResponse }) {
  const ids = r.alternatives.map((a) => a.action_id)
  const initial = hasActionSelection(r) && r.selected_action ? r.selected_action : ids[0] ?? ''
  const [action, setAction] = useState(initial)
  const selectId = useId()
  const current = ids.includes(action) ? action : initial
  const rows: Row[] = cellsFor(r, current).map((c) => ({
    scenario: c.scenario,
    label: SCENARIO_SHORT[c.scenario] ?? c.scenario,
    baseline: c.baseline_mean_risk,
    intervened: c.intervened_mean_risk,
    arr: c.mean,
  }))
  return (
    <Panel
      title="Synthetic-model failure-risk estimate"
      subtitle="Window-mean failure_risk over the 6-hour action window, with and without the action (same simulated episodes). Values are probabilities from the synthetic model."
      actions={
        <div className="flex items-center gap-2">
          <label htmlFor={selectId} className="label-caps">Action</label>
          <select id={selectId} value={current} onChange={(e) => setAction(e.target.value)}
            className="rounded border border-ink-600 bg-ink-900 px-2 py-1 text-[12.5px] text-fg">
            {ids.map((id) => <option key={id} value={id}>{actionLabel(id)}{id === r.selected_action ? ' (selected)' : ''}</option>)}
          </select>
        </div>
      }
    >
      {rows.length === 0 ? (
        <p className="text-[12.5px] text-fg-subtle">No per-scenario evidence cells were returned for this action.</p>
      ) : (
        <>
          <div className="h-[240px] w-full" data-testid="risk-chart">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={rows} margin={{ top: 8, right: 8, bottom: 4, left: 4 }} barGap={2} barCategoryGap="28%">
                <CartesianGrid vertical={false} stroke="var(--color-ink-700)" />
                <XAxis dataKey="label" tick={{ fill: 'var(--color-fg-muted)', fontSize: 11.5 }} axisLine={{ stroke: 'var(--color-ink-600)' }} tickLine={false} />
                <YAxis tick={{ fill: 'var(--color-fg-subtle)', fontSize: 11, fontFamily: 'var(--font-mono)' }} axisLine={false} tickLine={false}
                  width={48} tickFormatter={(v: number) => v.toFixed(2)}
                  label={{ value: 'failure risk (probability)', angle: -90, position: 'insideLeft', fill: 'var(--color-fg-subtle)', fontSize: 10.5, dy: 70 }} />
                <Tooltip content={<TooltipBody />} cursor={{ fill: 'rgb(255 255 255 / 0.03)' }} />
                <Legend wrapperStyle={{ fontSize: 11.5, color: 'var(--color-fg-muted)' }} iconType="square" />
                <Bar name="No intervention (baseline)" dataKey="baseline" fill="var(--color-ink-500)" radius={[4, 4, 0, 0]} maxBarSize={56} isAnimationActive={false} />
                <Bar name={`With ${actionLabel(current)}`} dataKey="intervened" fill="var(--color-accent)" radius={[4, 4, 0, 0]} maxBarSize={56} isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </div>
          <table className="mt-3 w-full text-left text-[12px]">
            <caption className="sr-only">Baseline and intervened window-mean failure risk by scenario</caption>
            <thead className="label-caps">
              <tr className="border-b border-ink-700">
                <th scope="col" className="py-1.5 font-semibold">Scenario</th>
                <th scope="col" className="py-1.5 text-right font-semibold">Baseline</th>
                <th scope="col" className="py-1.5 text-right font-semibold">With action</th>
                <th scope="col" className="py-1.5 text-right font-semibold">ARR</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.scenario} className="border-b border-ink-700/50 last:border-0">
                  <td className="py-1.5 text-fg-muted">{scenarioLabel(row.scenario)}</td>
                  <td className="num py-1.5 text-right text-fg">{fmtRisk(row.baseline, 4)}</td>
                  <td className="num py-1.5 text-right text-fg">{fmtRisk(row.intervened, 4)}</td>
                  <td className={`num py-1.5 text-right ${row.arr < 0 ? 'text-harm' : 'text-fg'}`}>{fmtSigned(row.arr)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-2 text-[11.5px] text-fg-subtle">
            ARR (absolute risk reduction) = baseline − intervened, in probability units. It is not a percentage, and a negative ARR means the action raised modelled risk.
          </p>
        </>
      )}
    </Panel>
  )
}
