import { DecisionBadge, ReliabilityBadge } from '../../components/ui/badges'
import { IntervalLegend, IntervalStrip } from '../../components/ui/IntervalStrip'
import { Callout, Panel, Stat } from '../../components/ui/primitives'
import { cellsFor, hasActionSelection } from '../../domain/evidence'
import { fmtSigned } from '../../domain/format'
import { DECISION_META, MODE_META, OBJECTIVE_LABEL, actionLabel, flagMeta, scenarioLabel, splitFlags } from '../../domain/meta'
import type { RecommendResponse } from '../../domain/types'

export function DecisionSummary({ r }: { r: RecommendResponse }) {
  const meta = DECISION_META[r.decision]
  const mode = MODE_META[r.scenario_mode]
  const acting = hasActionSelection(r)
  const boundsCell = acting && r.selected_action
    ? cellsFor(r, r.selected_action).find((c) => c.scenario === r.bounds_refer_to_scenario)
    : undefined
  const flags = splitFlags(boundsCell?.reliability_flags)
  const haveInterval = r.estimated_risk_reduction !== null && r.decision_lower_bound !== null
  return (
    <Panel title="Decision summary" subtitle={`${mode.label} · objective: ${OBJECTIVE_LABEL[r.objective_name] ?? r.objective_name}`}>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0 space-y-2">
          <DecisionBadge decision={r.decision} large />
          <div className="text-2xl font-semibold tracking-tight text-fg" data-testid="selected-action">
            {r.selected_action ? actionLabel(r.selected_action) : 'No action selected'}
          </div>
          <div className="font-mono text-[11px] text-fg-subtle">{r.selected_action ?? 'selected_action = null (abstained)'}</div>
          <p className="max-w-xl text-[12.5px] leading-relaxed text-fg-muted">{meta.summary}</p>
        </div>
        {acting && (
          <div className="flex items-center gap-2">
            <span className="label-caps">Reliability</span>
            <ReliabilityBadge reliability={r.uncertainty_reliability} />
          </div>
        )}
      </div>

      {r.abstention_reason && (
        <Callout tone={r.decision === 'ABSTAIN' ? 'conditional' : 'neutral'} className="mt-4"
          title={r.decision === 'ABSTAIN' ? 'Why the engine abstained' : 'Why no action is supported'}>
          {r.abstention_reason}
        </Callout>
      )}

      {acting && haveInterval && (
        <>
          <div className="mt-5 grid grid-cols-2 gap-x-6 gap-y-4 md:grid-cols-4">
            <Stat label={mode.estimateLabel} value={fmtSigned(r.estimated_risk_reduction)} hint="point estimate" />
            <Stat label={OBJECTIVE_LABEL[r.objective_name] ?? 'Decision lower bound'} tone="info" value={fmtSigned(r.decision_lower_bound)}
              hint="the ranking objective" />
            <Stat label="Conservative envelope" value={`[${fmtSigned(r.conservative_lower_bound)}, ${fmtSigned(r.conservative_upper_bound)}]`}
              hint={r.scenario_mode === 'known' ? 't ∪ bootstrap interval' : 't ∪ bootstrap, in the scenario below'} />
            <Stat label={r.scenario_mode === 'known' ? 'Scenario' : 'Worst-case scenario'} mono={false}
              value={r.bounds_refer_to_scenario ? scenarioLabel(r.bounds_refer_to_scenario) : '—'}
              hint={r.scenario_mode === 'known' ? undefined : 'lowest decision lower bound for this action'} />
            <Stat label="Paired episodes (n)" value={r.n_episodes ?? '—'} />
            <Stat label="Evidence stage" mono={false} value={boundsCell?.evidence_stage ?? '—'}
              hint={boundsCell ? `seed ${boundsCell.seed}` : undefined} />
            <Stat label="Hard constraints" mono={false} value={r.hard_constraints.configured ? (r.hard_constraints_satisfied ? 'Satisfied' : 'Violated') : 'None configured'} />
            <Stat label="Cost optimisation" mono={false} value={r.cost_optimization_available ? 'Available' : 'Not available'}
              hint={r.cost.cost_profile_supplied ? undefined : 'no cost profile supplied'} />
          </div>

          {boundsCell && (
            <div className="mt-5 rounded-md border border-ink-700 bg-ink-900/60 px-4 py-3">
              <div className="mb-2 flex flex-wrap items-baseline justify-between gap-2">
                <span className="label-caps">Absolute risk reduction (probability units, not %)</span>
                <span className="text-[11px] text-fg-subtle">evidence cell: {scenarioLabel(boundsCell.scenario)} · n = {boundsCell.n_episodes}</span>
              </div>
              <IntervalStrip width={560} height={40} showAxis
                v={{
                  estimate: boundsCell.mean,
                  envelopeLow: boundsCell.conservative_lower,
                  envelopeHigh: boundsCell.conservative_upper,
                  decisionLow: boundsCell.decision_lower,
                  decisionHigh: boundsCell.decision_upper,
                }} />
              <div className="mt-2"><IntervalLegend /></div>
            </div>
          )}

          {flags.length > 0 && (
            <p className="mt-3 text-[12px] text-fg-muted">
              <span className="text-warn">Reliability flags: </span>
              {flags.map((f) => flagMeta(f).label).join(' · ')} — see the warnings panel.
            </p>
          )}
        </>
      )}
    </Panel>
  )
}
