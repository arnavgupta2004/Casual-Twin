import { DecisionBadge, ReliabilityBadge } from '../../components/ui/badges'
import { Button, Callout, EmptyState, Panel, Stat } from '../../components/ui/primitives'
import { cx } from '../../components/ui/tone'
import { fmtProb, fmtSigned } from '../../domain/format'
import { MODE_META, OBJECTIVE_LABEL, SCENARIO_LABEL, actionLabel, scenarioLabel } from '../../domain/meta'
import type { DecisionConfig } from '../../domain/request'
import { SCENARIOS, type ScenarioName } from '../../domain/types'
import type { useRecommendation } from '../../hooks/useRecommendation'
import type { SystemStatus } from '../../hooks/useSystemStatus'
import { SCENARIO_COMPONENT } from './components'
import { ProcessDiagram } from './ProcessDiagram'

type Rec = ReturnType<typeof useRecommendation>

const PIPELINE = [
  { n: 1, title: 'Simulate', text: 'A synthetic structural causal model of the cooling loop generates telemetry for five operating scenarios.' },
  { n: 2, title: 'Discover', text: 'PCMCI+ proposes candidate causal relationships from observational data. These are hypotheses, not facts.' },
  { n: 3, title: 'Intervene', text: 'Each candidate action is tested with paired do()-experiments in the simulator: same episode, with and without the action.' },
  { n: 4, title: 'Decide', text: 'A rule-based engine ranks the tested actions by their decision lower bound and explains why the others lost.' },
]

function focusScenario(config: DecisionConfig, rec: Rec): ScenarioName | null {
  if (rec.result?.scenario) return rec.result.scenario
  if (rec.result?.bounds_refer_to_scenario) return rec.result.bounds_refer_to_scenario
  if (config.mode === 'known') return config.knownScenario
  return null
}

export function OverviewPage({ status, config, rec, onOpenConsole }: {
  status: SystemStatus
  config: DecisionConfig
  rec: Rec
  onOpenConsole: () => void
}) {
  const r = rec.result
  const scenarioSel: ScenarioName[] = r ? (r.scenarios.length ? r.scenarios : r.scenario ? [r.scenario] : [])
    : config.mode === 'known' ? (config.knownScenario ? [config.knownScenario] : [])
      : config.mode === 'robust' ? config.robustScenarios
        : SCENARIOS.filter((s) => s in config.weightedPercents)
  const diagramScenario = focusScenario(config, rec)
  const selectedAction = r?.selected_action && r.selected_action !== 'NO_INTERVENTION' ? r.selected_action : null

  return (
    <div className="space-y-5">
      <section className="grid gap-5 xl:grid-cols-[1.35fr_1fr]">
        <Panel title="Cooling loop under investigation"
          subtitle="Industrial compressor with a closed coolant loop — simulated, not a real asset.">
          <ProcessDiagram scenario={diagramScenario} action={selectedAction} />
        </Panel>

        <div className="space-y-5">
          <Panel title="Current decision" subtitle={r ? 'From the last successful call to /api/v1/optimizer/recommend.' : 'No recommendation has been requested in this session.'}
            actions={<Button variant={r ? 'secondary' : 'primary'} onClick={onOpenConsole}>{r ? 'Open console' : 'Configure a decision'}</Button>}>
            {r ? (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center gap-2">
                  <DecisionBadge decision={r.decision} large />
                  <ReliabilityBadge reliability={r.uncertainty_reliability} />
                </div>
                <div className="grid grid-cols-2 gap-4">
                  <Stat label="Selected action" mono={false} value={actionLabel(r.selected_action)}
                    hint={r.selected_action ?? 'none (abstained)'} />
                  <Stat label="Mode" mono={false} value={MODE_META[r.scenario_mode].label} />
                  <Stat label={MODE_META[r.scenario_mode].estimateLabel} value={fmtSigned(r.estimated_risk_reduction)}
                    hint="absolute risk reduction (probability units)" />
                  <Stat label={OBJECTIVE_LABEL[r.objective_name] ?? 'Decision lower bound'} value={fmtSigned(r.decision_lower_bound)}
                    hint={r.scenario_mode !== 'known' && r.bounds_refer_to_scenario ? `worst case: ${scenarioLabel(r.bounds_refer_to_scenario)}` : 'the ranking objective'} />
                </div>
                {r.abstention_reason && <Callout tone="neutral">{r.abstention_reason}</Callout>}
              </div>
            ) : rec.loading ? (
              <p className="text-[12.5px] text-fg-muted">A recommendation request is in progress…</p>
            ) : (
              <EmptyState title="Nothing decided yet">
                Choose a scenario mode in the Decision Console. CausalTwin will only show results returned by the API.
              </EmptyState>
            )}
          </Panel>

          <Panel title="Scenario selection">
            <div className="flex flex-wrap items-center gap-2 text-[12.5px]">
              <span className="text-fg-subtle">Mode:</span>
              <span className="text-fg">{MODE_META[r?.scenario_mode ?? config.mode].label}</span>
            </div>
            <div className="mt-2 flex flex-wrap gap-1.5">
              {scenarioSel.length === 0 && <span className="text-[12.5px] text-fg-subtle">No scenario selected.</span>}
              {scenarioSel.map((s) => (
                <span key={s} className="rounded border border-ink-600 bg-ink-800 px-2 py-0.5 text-[12px] text-fg">
                  {SCENARIO_LABEL[s]}
                  {r?.scenario_probabilities?.[s] !== undefined && (
                    <span className="num ml-1.5 text-fg-muted">{fmtProb(r.scenario_probabilities[s] ?? 0)}</span>
                  )}
                </span>
              ))}
            </div>
            {r?.probability_source && (
              <p className="mt-2 text-[11.5px] text-fg-subtle">Operator-supplied probabilities · source: <span className="text-fg-muted">{r.probability_source}</span></p>
            )}
          </Panel>
        </div>
      </section>

      <Panel title="How CausalTwin reaches a decision"
        subtitle="Prediction says a compressor is at risk. CausalTwin asks which intervention would change that risk, and how sure it can be.">
        <ol className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {PIPELINE.map((p) => (
            <li key={p.n} className="rounded-md border border-ink-700 bg-ink-900/60 px-4 py-3">
              <div className="flex items-baseline gap-2">
                <span className="num text-[11px] text-accent">0{p.n}</span>
                <span className="text-[13px] font-semibold text-fg">{p.title}</span>
              </div>
              <p className="mt-1 text-[12px] leading-relaxed text-fg-muted">{p.text}</p>
            </li>
          ))}
        </ol>
      </Panel>

      <Panel title="Operating scenarios" subtitle="Descriptions from /api/v1/simulator/scenarios.">
        {status.scenarios ? (
          <ul className="grid gap-3 md:grid-cols-2 xl:grid-cols-5">
            {SCENARIOS.map((s) => {
              const info = status.scenarios?.scenarios.find((x) => x.name === s)
              const active = scenarioSel.includes(s)
              const comp = SCENARIO_COMPONENT[s]
              return (
                <li key={s} className={cx('rounded-md border px-3.5 py-3', active ? 'border-accent/50 bg-accent/[0.05]' : 'border-ink-700 bg-ink-900/60')}>
                  <div className="text-[13px] font-medium text-fg">{SCENARIO_LABEL[s]}</div>
                  <div className="font-mono text-[10.5px] text-fg-subtle">{s}{comp ? ` · ${comp}` : ''}</div>
                  <p className="mt-1.5 text-[12px] leading-relaxed text-fg-muted">{info?.description ?? '—'}</p>
                </li>
              )
            })}
          </ul>
        ) : (
          <p className="text-[12.5px] text-fg-subtle">
            {status.conn === 'checking' ? 'Loading scenario catalogue…' : 'Scenario catalogue unavailable: the API could not be reached.'}
          </p>
        )}
      </Panel>

      <Panel title="Tested intervention catalogue" subtitle="The finite action set evaluated by Phase 4 (from /api/v1/optimizer/actions). It is not an exhaustive action space.">
        {status.actions ? (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[640px] text-left text-[12.5px]">
              <thead className="label-caps">
                <tr className="border-b border-ink-700">
                  <th scope="col" className="py-2 pr-4 font-semibold">Action</th>
                  <th scope="col" className="py-2 pr-4 font-semibold">Intervention</th>
                  <th scope="col" className="py-2 font-semibold">Description</th>
                </tr>
              </thead>
              <tbody>
                {status.actions.actions.map((a) => (
                  <tr key={a.action_id} className="border-b border-ink-700/60 last:border-0">
                    <td className="py-2 pr-4 align-top">
                      <div className="text-fg">{actionLabel(a.action_id)}</div>
                      <div className="font-mono text-[10.5px] text-fg-subtle">{a.action_id}</div>
                    </td>
                    <td className="num py-2 pr-4 align-top text-[11.5px] text-fg-muted">{a.intervention}</td>
                    <td className="py-2 align-top text-fg-muted">{a.description}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="mt-2 text-[11.5px] text-fg-subtle">{status.actions.note}</p>
          </div>
        ) : (
          <p className="text-[12.5px] text-fg-subtle">{status.conn === 'checking' ? 'Loading action catalogue…' : 'Action catalogue unavailable.'}</p>
        )}
      </Panel>
    </div>
  )
}
