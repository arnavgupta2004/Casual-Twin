import { useId, useRef, useState } from 'react'
import { ApiErrorView } from '../../components/ui/ApiErrorView'
import { DecisionBadge, StatusBadge } from '../../components/ui/badges'
import { Button, Callout, EmptyState, Panel, Spinner } from '../../components/ui/primitives'
import { cx } from '../../components/ui/tone'
import { fmtSigned } from '../../domain/format'
import { actionLabel } from '../../domain/meta'
import {
  DEFAULT_POLICY, POLICY_LIMITS, buildRecommendRequest, describeConfig, validateConfig, validatePolicy,
  type DecisionConfig, type PolicyOverrides,
} from '../../domain/request'
import { compareDecisions, type SensitivityComparison } from '../../domain/sensitivity'
import type { RecommendRequest } from '../../domain/types'
import { useApi } from '../../hooks/useApi'
import type { SystemStatus } from '../../hooks/useSystemStatus'
import { DecisionConfigPanel } from '../decision/DecisionConfigPanel'

interface Run {
  defaultRequest: RecommendRequest
  modifiedRequest: RecommendRequest
  comparison: SensitivityComparison
}

function PolicyControl({ label, help, value, onChange, min, max, step, def }: {
  label: string
  help: string
  value: string
  onChange: (v: string) => void
  min: number
  max: number
  step: number
  def: number
}) {
  const id = useId()
  const n = Number(value)
  const changed = value.trim() !== '' && Number.isFinite(n) && n !== def
  return (
    <div className="space-y-1.5">
      <div className="flex items-baseline justify-between gap-2">
        <label htmlFor={id} className="text-[13px] font-medium text-fg">{label}</label>
        <span className="text-[11px] text-fg-subtle">default <span className="num">{def}</span>{changed && <span className="ml-1 text-warn">· modified</span>}</span>
      </div>
      <div className="flex items-center gap-3">
        <input type="range" aria-label={`${label} slider`} min={min} max={max} step={step}
          value={Number.isFinite(n) ? n : def} onChange={(e) => onChange(e.target.value)}
          className="h-1 flex-1 accent-[var(--color-accent)]" />
        <input id={id} type="number" min={min} max={max} step={step} value={value} onChange={(e) => onChange(e.target.value)}
          className="num w-24 rounded border border-ink-600 bg-ink-950 px-2 py-1 text-right text-[13px] text-fg" />
      </div>
      <p className="text-[11.5px] leading-relaxed text-fg-subtle">{help}</p>
    </div>
  )
}

function parsePolicy(m: string, k: string): PolicyOverrides {
  return {
    materiality_risk_reduction: m.trim() === '' ? Number.NaN : Number(m),
    reduced_reliability_inflation: k.trim() === '' ? Number.NaN : Number(k),
  }
}

export function SensitivityPage({ config, onConfigChange, status }: {
  config: DecisionConfig
  onConfigChange: (c: DecisionConfig) => void
  status: SystemStatus
}) {
  const api = useApi()
  const [m, setM] = useState(String(DEFAULT_POLICY.materiality_risk_reduction))
  const [k, setK] = useState(String(DEFAULT_POLICY.reduced_reliability_inflation))
  const [run, setRun] = useState<Run | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [loading, setLoading] = useState(false)
  const ctl = useRef<AbortController | null>(null)

  const policy = parsePolicy(m, k)
  const pv = validatePolicy(policy)
  const cv = validateConfig(config)

  const execute = async () => {
    if (!pv.valid || !cv.valid) return
    ctl.current?.abort()
    const c = new AbortController()
    ctl.current = c
    setLoading(true)
    setError(null)
    setRun(null)
    try {
      const defaultRequest = buildRecommendRequest(config)
      const modifiedRequest = buildRecommendRequest(config, policy)
      const [base, mod] = await Promise.all([api.recommend(defaultRequest, c.signal), api.recommend(modifiedRequest, c.signal)])
      setRun({ defaultRequest, modifiedRequest, comparison: compareDecisions(base, mod) })
    } catch (e) {
      if (e instanceof DOMException && e.name === 'AbortError') return
      setError(e)
    } finally {
      if (ctl.current === c) setLoading(false)
    }
  }

  const reset = () => {
    ctl.current?.abort()
    setM(String(DEFAULT_POLICY.materiality_risk_reduction))
    setK(String(DEFAULT_POLICY.reduced_reliability_inflation))
    setRun(null)
    setError(null)
    setLoading(false)
  }

  return (
    <div className="space-y-5">
      <Callout tone="conditional" title="Policy experiment — not evidence">
        This sandbox re-runs the same decision on the same evidence package with different decision-policy settings.
        It shows how sensitive the recommendation is to those settings. It produces no new experimental evidence and
        nothing here is saved; reloading the page restores the defaults.
      </Callout>

      <div className="grid items-start gap-5 lg:grid-cols-[minmax(320px,400px)_1fr]">
        <div className="space-y-5">
          <Panel title="Decision policy" subtitle="Two settings of the Phase 4 decision rules."
            actions={<Button variant="ghost" className="px-2 py-1 text-[12px]" onClick={reset}>Reset to defaults</Button>}>
            <div className="space-y-5">
              <PolicyControl label="Materiality threshold" def={DEFAULT_POLICY.materiality_risk_reduction}
                min={POLICY_LIMITS.materiality.min} max={POLICY_LIMITS.materiality.max} step={POLICY_LIMITS.materiality.step}
                value={m} onChange={setM}
                help="materiality_risk_reduction: the smallest point-estimate risk reduction treated as material. A positive decision lower bound below this is NEGLIGIBLE_BENEFIT rather than a recommendation." />
              <PolicyControl label="Reduced-reliability inflation" def={DEFAULT_POLICY.reduced_reliability_inflation}
                min={POLICY_LIMITS.inflation.min} max={POLICY_LIMITS.inflation.max} step={POLICY_LIMITS.inflation.step}
                value={k} onChange={setK}
                help="reduced_reliability_inflation: how much the conservative envelope is widened when evidence carries reliability flags. Larger values make decision lower bounds more cautious." />
              {!pv.valid && <ul className="text-[12px] text-warn">{pv.errors.map((e) => <li key={e}>• {e}</li>)}</ul>}
            </div>
          </Panel>
          <DecisionConfigPanel title="Scenario configuration" config={config} onChange={onConfigChange} onSubmit={() => void execute()}
            loading={loading} disabled={!pv.valid || status.conn === 'offline'} scenarioInfo={status.scenarios?.scenarios ?? null}
            submitLabel="Compare default vs modified policy" />
        </div>

        <div className="min-w-0 space-y-5" aria-live="polite">
          {error != null && <ApiErrorView error={error} context="policy sensitivity run" />}
          {loading && <Panel><Spinner label="Running the default and the modified policy…" /></Panel>}
          {!run && !loading && error == null && (
            <EmptyState title="No comparison yet">
              Choose a scenario configuration and adjust the policy, then compare. Two requests are sent for the same configuration:
              one with the default policy and one with your overrides.
            </EmptyState>
          )}
          {run && <ComparisonView run={run} label={describeConfig(config)} />}
        </div>
      </div>
    </div>
  )
}

function ComparisonView({ run, label }: { run: Run; label: string }) {
  const c = run.comparison
  return (
    <>
      <Panel title="Stability verdict" subtitle={label}>
        <div className={cx('rounded-md border px-4 py-3', c.stable ? 'border-accent/40 bg-accent/[0.06]' : 'border-warn/40 bg-warn/[0.07]')}
          data-testid="stability-verdict">
          <div className={cx('text-[15px] font-semibold', c.stable ? 'text-accent' : 'text-warn')}>
            {c.stable ? 'Decision is stable under this policy change' : 'Decision changes under this policy change'}
          </div>
          <p className="mt-1 text-[12.5px] text-fg-muted">
            {c.stable
              ? `Same decision category and same selected action. ${c.statusChanges} action status${c.statusChanges === 1 ? '' : 'es'} and ${c.rankChanges} rank${c.rankChanges === 1 ? '' : 's'} changed.`
              : `${c.selectionChanged ? 'The selected action differs. ' : ''}${c.decisionChanged ? 'The decision category differs. ' : ''}${c.statusChanges} status and ${c.rankChanges} rank changes.`}
          </p>
        </div>
        <div className="mt-4 grid gap-4 md:grid-cols-2">
          {([['Default policy', c.defaultPolicy, c.defaultDecision, c.defaultSelected], ['Modified policy', c.modifiedPolicy, c.modifiedDecision, c.modifiedSelected]] as const).map(([t, p, d, s]) => (
            <div key={t} className="rounded-md border border-ink-700 bg-ink-900/60 px-4 py-3">
              <div className="label-caps">{t}</div>
              <div className="num mt-1 text-[11.5px] text-fg-subtle">materiality {p.materiality_risk_reduction} · inflation ×{p.reduced_reliability_inflation}</div>
              <div className="mt-2 flex flex-wrap items-center gap-2">
                <DecisionBadge decision={d} />
                <span className="text-[13px] text-fg">{s ? actionLabel(s) : "no action (abstained)"}</span>
              </div>
            </div>
          ))}
        </div>
        <details className="mt-3 text-[11.5px] text-fg-subtle">
          <summary className="cursor-pointer hover:text-fg-muted">Request bodies sent</summary>
          <pre className="mt-2 overflow-x-auto rounded bg-ink-950 p-3 font-mono text-[11px] text-fg-muted">{JSON.stringify({ default: run.defaultRequest, modified: run.modifiedRequest }, null, 2)}</pre>
        </details>
      </Panel>

      <Panel title="Ranking and lower-bound changes" subtitle="Rank, status and decision lower bound (ranking objective) for every tested action, default vs modified.">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[760px] text-left text-[12.5px]" data-testid="sensitivity-table">
            <thead className="label-caps">
              <tr className="border-b border-ink-700">
                <th scope="col" className="py-2 pr-3 font-semibold">Action</th>
                <th scope="col" className="py-2 pr-3 text-right font-semibold">Rank</th>
                <th scope="col" className="py-2 pr-3 font-semibold">Status (default → modified)</th>
                <th scope="col" className="py-2 pr-3 text-right font-semibold">LB default</th>
                <th scope="col" className="py-2 pr-3 text-right font-semibold">LB modified</th>
                <th scope="col" className="py-2 text-right font-semibold">Δ LB</th>
              </tr>
            </thead>
            <tbody>
              {c.rows.map((row) => (
                <tr key={row.action_id} className={cx('border-b border-ink-700/60', (row.statusChanged || row.rankChanged) && 'bg-warn/[0.04]')}>
                  <td className="py-2 pr-3 text-fg">{actionLabel(row.action_id)}</td>
                  <td className={cx('num py-2 pr-3 text-right', row.rankChanged ? 'text-warn' : 'text-fg-muted')}>
                    {row.defaultRank ?? '—'}{row.rankChanged && <> → {row.modifiedRank ?? '—'}</>}
                  </td>
                  <td className="py-2 pr-3">
                    <span className="inline-flex flex-wrap items-center gap-1.5">
                      {row.defaultStatus && <StatusBadge status={row.defaultStatus} />}
                      {row.statusChanged && <><span className="text-fg-subtle">→</span>{row.modifiedStatus && <StatusBadge status={row.modifiedStatus} />}</>}
                    </span>
                  </td>
                  <td className="num py-2 pr-3 text-right text-fg-muted">{fmtSigned(row.defaultObjective)}</td>
                  <td className="num py-2 pr-3 text-right text-fg">{fmtSigned(row.modifiedObjective)}</td>
                  <td className={cx('num py-2 text-right', row.objectiveDelta && row.objectiveDelta < 0 ? 'text-warn' : 'text-fg-muted')}>
                    {fmtSigned(row.objectiveDelta)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>
    </>
  )
}
