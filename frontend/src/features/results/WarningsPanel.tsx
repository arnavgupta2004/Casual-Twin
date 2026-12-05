import { ReliabilityBadge } from '../../components/ui/badges'
import { Panel } from '../../components/ui/primitives'
import { cx } from '../../components/ui/tone'
import { cellsFor, flagsByScenario, hasActionSelection } from '../../domain/evidence'
import { fmtNum, fmtSigned } from '../../domain/format'
import { WARNING_CODE_META, WARNING_KIND_META, actionLabel, flagMeta, scenarioLabel } from '../../domain/meta'
import type { ModelWarning, RecommendResponse } from '../../domain/types'

function Section({ tone, title, kicker, children }: {
  tone: 'warn' | 'limit' | 'accent'
  title: string
  kicker: string
  children: React.ReactNode
}) {
  const bar = { warn: 'bg-warn', limit: 'bg-limit', accent: 'bg-accent' }[tone]
  return (
    <section className="relative rounded-md border border-ink-700 bg-ink-900/60 py-3 pr-4 pl-5" aria-label={title}>
      <span aria-hidden className={cx('absolute inset-y-3 left-0 w-[3px] rounded-r', bar)} />
      <h3 className="text-[13px] font-semibold text-fg">{title}</h3>
      <p className="mt-0.5 text-[11.5px] text-fg-subtle">{kicker}</p>
      <div className="mt-3">{children}</div>
    </section>
  )
}

export function ModelWarningItem({ w, showAction }: { w: ModelWarning; showAction: boolean }) {
  const direction = w.reference_direction === 'below' ? 'below' : 'above'
  return (
    <li className="rounded border border-limit/30 bg-limit/[0.05] px-3 py-2 text-[12px]" data-testid="model-warning">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <span className="font-medium text-limit">{WARNING_CODE_META[w.code] ?? w.code}</span>
        <span className="text-[11px] text-fg-subtle">{showAction ? `${actionLabel(w.action_id)} · ` : ''}{scenarioLabel(w.scenario)}</span>
      </div>
      <p className="mt-1 text-fg-muted">
        Under the action, mean <span className="font-mono text-fg">{w.variable}</span> is{' '}
        <span className="num text-fg">{fmtNum(w.intervened_mean, 3)} {w.unit}</span> (baseline{' '}
        <span className="num">{fmtNum(w.baseline_mean, 3)} {w.unit}</span>; change{' '}
        <span className="num">{fmtSigned(w.estimated_change, 3)}</span>, interval{' '}
        <span className="num">[{fmtSigned(w.change_ci_low, 3)}, {fmtSigned(w.change_ci_high, 3)}]</span>, n = {w.n_episodes}).
        It is {direction} the model reference of <span className="num text-fg">{fmtNum(w.model_reference, 3)} {w.unit}</span>{' '}
        (<span className="font-mono">{w.model_parameter}</span>).
      </p>
      <p className="mt-1 text-fg-subtle">{WARNING_KIND_META[w.kind] ?? w.kind}</p>
      <p className="mt-1 font-medium text-fg-muted">This is a model reference, not a certified safety limit.</p>
    </li>
  )
}

export function WarningsPanel({ r }: { r: RecommendResponse }) {
  const acting = hasActionSelection(r) && r.selected_action
  const selCells = acting && r.selected_action ? cellsFor(r, r.selected_action) : []
  const flags = flagsByScenario(selCells)
  const otherWarnings = (r.all_model_warnings ?? []).filter((w) => w.action_id !== r.selected_action)
  const hc = r.hard_constraints
  return (
    <Panel title="Warnings & limits" subtitle="Three different kinds of caution, kept separate on purpose.">
      <div className="grid gap-4 lg:grid-cols-3">
        <Section tone="warn" title="Statistical uncertainty"
          kicker="How far the Monte Carlo estimate itself can be trusted. Says nothing about the physical plant.">
          {!acting ? (
            <p className="text-[12px] text-fg-muted">No action was selected, so there is no selected-action evidence to qualify. Per-action reliability is shown in the alternatives table.</p>
          ) : (
            <div className="space-y-3">
              <ul className="space-y-1">
                {selCells.map((c) => (
                  <li key={c.scenario} className="flex items-center justify-between gap-2 text-[12px]">
                    <span className="text-fg-muted">{scenarioLabel(c.scenario)}</span>
                    <ReliabilityBadge reliability={c.reliability} />
                  </li>
                ))}
              </ul>
              {flags.size === 0 ? (
                <p className="text-[12px] text-fg-muted">No reliability flags were raised for the selected action.</p>
              ) : (
                <ul className="space-y-2" data-testid="reliability-flags">
                  {[...flags.entries()].map(([f, scen]) => (
                    <li key={f} className="text-[12px]">
                      <div className="font-medium text-warn">{flagMeta(f).label} <span className="font-mono text-[10.5px] text-fg-subtle">{f}</span></div>
                      <div className="text-fg-muted">{flagMeta(f).meaning}</div>
                      <div className="text-[11px] text-fg-subtle">in {scen.map(scenarioLabel).join(', ')}</div>
                    </li>
                  ))}
                </ul>
              )}
              {r.uncertainty_reliability === 'REDUCED_RELIABILITY' && (
                <p className="text-[11.5px] text-fg-subtle">
                  Because reliability is reduced, the decision bounds are the conservative envelope widened by a factor of {r.policy.reduced_reliability_inflation}.
                </p>
              )}
            </div>
          )}
        </Section>

        <Section tone="limit" title="Model-reference warnings"
          kicker="A variable moves past a reference level inside the synthetic risk model. Not a safety limit, not a rejection.">
          {r.model_warnings.length === 0 && otherWarnings.length === 0 ? (
            <p className="text-[12px] text-fg-muted">No action crosses a model reference level in the scenarios considered.</p>
          ) : (
            <div className="space-y-3">
              {r.model_warnings.length > 0 ? (
                <ul className="space-y-2">{r.model_warnings.map((w, i) => <ModelWarningItem key={i} w={w} showAction={false} />)}</ul>
              ) : (
                <p className="text-[12px] text-fg-muted">The selected option crosses no model reference level.</p>
              )}
              {otherWarnings.length > 0 && (
                <details className="group">
                  <summary className="cursor-pointer text-[12px] text-fg-muted hover:text-fg">
                    {otherWarnings.length} warning{otherWarnings.length === 1 ? '' : 's'} for other tested actions
                  </summary>
                  <ul className="mt-2 space-y-2">{otherWarnings.map((w, i) => <ModelWarningItem key={i} w={w} showAction />)}</ul>
                </details>
              )}
            </div>
          )}
        </Section>

        <Section tone="accent" title="Operator hard constraints"
          kicker="Limits an operator supplies explicitly. Only these can reject an action as REJECTED_CONSTRAINT.">
          {!hc.configured ? (
            <p className="text-[12px] text-fg-muted" data-testid="no-hard-limits">
              No operator hard limits were supplied, and CausalTwin does not invent any. No action was rejected for violating a limit.
            </p>
          ) : (
            <div className="space-y-2 text-[12px]">
              <p className="text-fg-muted">{hc.n_limits} limit{hc.n_limits === 1 ? '' : 's'} configured · selected option {r.hard_constraints_satisfied ? 'satisfies all of them' : 'violates at least one'}.</p>
              {hc.rejected_actions.length > 0 && (
                <p className="text-limit">Rejected by a limit: {hc.rejected_actions.map(actionLabel).join(', ')}</p>
              )}
            </div>
          )}
        </Section>
      </div>
    </Panel>
  )
}
