import { useId } from 'react'
import { MODE_META, SCENARIO_LABEL } from '../../domain/meta'
import { summariseWeights, validateConfig, type DecisionConfig } from '../../domain/request'
import type { DecisionMode, ScenarioInfo, ScenarioName } from '../../domain/types'
import { SCENARIOS } from '../../domain/types'
import { Button, Callout, Panel, Spinner } from '../../components/ui/primitives'
import { cx } from '../../components/ui/tone'

const MODES: DecisionMode[] = ['known', 'robust', 'weighted']

export function DecisionConfigPanel({ config, onChange, onSubmit, loading, scenarioInfo, disabled, submitLabel = 'Run recommendation', title = 'Scenario & decision configuration' }: {
  config: DecisionConfig
  onChange: (c: DecisionConfig) => void
  onSubmit: () => void
  loading: boolean
  scenarioInfo: ScenarioInfo[] | null
  disabled?: boolean
  submitLabel?: string
  title?: string
}) {
  const validation = validateConfig(config)
  const describe = (s: ScenarioName) => scenarioInfo?.find((i) => i.name === s)?.description
  return (
    <Panel title={title} subtitle="Choose how much is known about the operating condition.">
      <div role="radiogroup" aria-label="Decision mode" className="grid grid-cols-3 gap-1 rounded-md border border-ink-700 bg-ink-900 p-1">
        {MODES.map((m) => (
          <button
            key={m}
            type="button"
            role="radio"
            aria-checked={config.mode === m}
            onClick={() => onChange({ ...config, mode: m })}
            className={cx('rounded px-2 py-1.5 text-[12.5px] font-medium transition-colors',
              config.mode === m ? 'bg-ink-700 text-fg shadow-sm' : 'text-fg-muted hover:text-fg')}
          >
            {MODE_META[m].label}
          </button>
        ))}
      </div>
      <p className="mt-3 text-[12.5px] leading-relaxed text-fg-muted">{MODE_META[config.mode].explanation}</p>

      <div className="mt-4">
        {config.mode === 'known' && <KnownPicker config={config} onChange={onChange} describe={describe} />}
        {config.mode === 'robust' && <RobustPicker config={config} onChange={onChange} describe={describe} />}
        {config.mode === 'weighted' && <WeightedEditor config={config} onChange={onChange} />}
      </div>

      {!validation.valid && (
        <ul className="mt-3 space-y-0.5 text-[12px] text-warn" aria-live="polite" data-testid="config-errors">
          {validation.errors.map((e) => <li key={e}>• {e}</li>)}
        </ul>
      )}

      <div className="mt-4 flex items-center gap-3">
        <Button variant="primary" onClick={onSubmit} disabled={!validation.valid || loading || disabled}>
          {submitLabel}
        </Button>
        {loading && <Spinner label="Querying the optimizer…" />}
      </div>
    </Panel>
  )
}

function ScenarioOption({ name, selected, onToggle, kind, description }: {
  name: ScenarioName
  selected: boolean
  onToggle: () => void
  kind: 'radio' | 'checkbox'
  description?: string
}) {
  return (
    <label className={cx('flex cursor-pointer items-start gap-3 rounded-md border px-3 py-2 transition-colors',
      selected ? 'border-accent/60 bg-accent/[0.07]' : 'border-ink-700 bg-ink-900/60 hover:border-ink-600')}>
      <input type={kind} name={kind === 'radio' ? 'known-scenario' : undefined} checked={selected} onChange={onToggle}
        aria-label={SCENARIO_LABEL[name]}
        className="mt-0.5 accent-[var(--color-accent)]" />
      <span className="min-w-0">
        <span className="block text-[13px] font-medium text-fg">{SCENARIO_LABEL[name]}</span>
        <span className="block font-mono text-[10.5px] text-fg-subtle">{name}</span>
        {description && <span className="mt-0.5 block text-[11.5px] leading-snug text-fg-muted">{description}</span>}
      </span>
    </label>
  )
}

function KnownPicker({ config, onChange, describe }: {
  config: DecisionConfig
  onChange: (c: DecisionConfig) => void
  describe: (s: ScenarioName) => string | undefined
}) {
  return (
    <fieldset className="space-y-1.5">
      <legend className="label-caps mb-2">Diagnosed scenario (exactly one)</legend>
      {SCENARIOS.map((s) => (
        <ScenarioOption key={s} name={s} kind="radio" selected={config.knownScenario === s} description={describe(s)}
          onToggle={() => onChange({ ...config, knownScenario: s })} />
      ))}
    </fieldset>
  )
}

function RobustPicker({ config, onChange, describe }: {
  config: DecisionConfig
  onChange: (c: DecisionConfig) => void
  describe: (s: ScenarioName) => string | undefined
}) {
  const toggle = (s: ScenarioName) => {
    const has = config.robustScenarios.includes(s)
    onChange({ ...config, robustScenarios: has ? config.robustScenarios.filter((x) => x !== s) : [...config.robustScenarios, s] })
  }
  return (
    <fieldset className="space-y-1.5">
      <legend className="label-caps mb-2">Plausible scenarios (two or more) · {config.robustScenarios.length} selected</legend>
      {SCENARIOS.map((s) => (
        <ScenarioOption key={s} name={s} kind="checkbox" selected={config.robustScenarios.includes(s)} description={describe(s)}
          onToggle={() => toggle(s)} />
      ))}
    </fieldset>
  )
}

function WeightedEditor({ config, onChange }: { config: DecisionConfig; onChange: (c: DecisionConfig) => void }) {
  const summary = summariseWeights(config)
  const sourceId = useId()
  const toggle = (s: ScenarioName) => {
    const next = { ...config.weightedPercents }
    if (s in next) delete next[s]
    else next[s] = ''
    onChange({ ...config, weightedPercents: next })
  }
  const setPct = (s: ScenarioName, v: string) => onChange({ ...config, weightedPercents: { ...config.weightedPercents, [s]: v } })
  const total = summary.totalPercent
  const totalOk = total !== null && Math.round(total * 100) === 10000
  return (
    <div className="space-y-3">
      <Callout tone="conditional" title="Operator-supplied probabilities">
        CausalTwin does not estimate scenario probabilities. Enter your own figures; they are sent exactly as typed
        (no normalisation, no default or equal weights).
      </Callout>
      <fieldset>
        <legend className="label-caps mb-2">Scenario probabilities</legend>
        <div className="space-y-1.5">
          {SCENARIOS.map((s) => {
            const on = s in config.weightedPercents
            return (
              <div key={s} className={cx('flex items-center gap-3 rounded-md border px-3 py-2',
                on ? 'border-accent/50 bg-accent/[0.06]' : 'border-ink-700 bg-ink-900/60')}>
                <label className="flex min-w-0 flex-1 cursor-pointer items-center gap-3">
                  <input type="checkbox" checked={on} onChange={() => toggle(s)} aria-label={`Include ${SCENARIO_LABEL[s]}`} className="accent-[var(--color-accent)]" />
                  <span className="truncate text-[13px] text-fg">{SCENARIO_LABEL[s]}</span>
                </label>
                <div className="flex items-center gap-1">
                  <input
                    type="text"
                    inputMode="decimal"
                    aria-label={`Probability of ${SCENARIO_LABEL[s]} in percent`}
                    disabled={!on}
                    value={config.weightedPercents[s] ?? ''}
                    placeholder={on ? '0–100' : '—'}
                    onChange={(e) => setPct(s, e.target.value)}
                    className="num w-20 rounded border border-ink-600 bg-ink-950 px-2 py-1 text-right text-[13px] text-fg disabled:opacity-40"
                  />
                  <span className="text-[12px] text-fg-subtle">%</span>
                </div>
              </div>
            )
          })}
        </div>
      </fieldset>
      <div className="flex items-center justify-between rounded-md border border-ink-700 bg-ink-900 px-3 py-2" aria-live="polite">
        <span className="label-caps">Live total</span>
        <span data-testid="weights-total" className={cx('num text-[15px]', totalOk ? 'text-good' : 'text-warn')}>
          {total === null ? 'invalid entry' : `${total.toFixed(2)}%`}
        </span>
      </div>
      <div>
        <label htmlFor={sourceId} className="label-caps mb-1.5 block">Probability source (required)</label>
        <textarea
          id={sourceId}
          rows={2}
          value={config.probabilitySource}
          onChange={(e) => onChange({ ...config, probabilitySource: e.target.value })}
          placeholder="e.g. shift engineer's judgement after inspection, 14:20"
          className="w-full rounded-md border border-ink-600 bg-ink-950 px-3 py-2 text-[13px] text-fg placeholder:text-fg-subtle"
        />
      </div>
    </div>
  )
}
