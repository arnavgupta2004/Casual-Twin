import { useId, useMemo, useRef, useState } from 'react'
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { ApiErrorView } from '../../components/ui/ApiErrorView'
import { Button, Callout, EmptyState, KeyValue, Panel, Spinner } from '../../components/ui/primitives'
import { fmtNum, fmtRisk } from '../../domain/format'
import { SCENARIO_LABEL } from '../../domain/meta'
import { SCENARIOS, type GenerateRequest, type GenerateResponse, type ScenarioName, type TelemetryView } from '../../domain/types'
import { useApi } from '../../hooks/useApi'
import { TELEMETRY_SERIES } from './series'
import type { SystemStatus } from '../../hooks/useSystemStatus'

const MAX_STEPS = 2880

function SeriesChart({ data, dataKey, title, unit, legend }: {
  data: Record<string, number | string | null>[]
  dataKey: string
  title: string
  unit: string
  legend: string
}) {
  unit = unit === 'degC' ? '°C' : unit
  const fmt = (v: number) => (dataKey === 'failure_risk' ? fmtRisk(v, 3) : fmtNum(v, 2))
  return (
    <figure className="m-0 rounded-md border border-ink-700 bg-ink-900/60 px-3 pt-2.5 pb-2" data-testid={`series-${dataKey}`}>
      <figcaption className="flex items-baseline justify-between gap-2">
        <span className="text-[12.5px] font-medium text-fg">{title}</span>
        <span className="font-mono text-[10.5px] text-fg-subtle">{dataKey} · {unit}</span>
      </figcaption>
      <div className="mt-1 h-[150px]">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} margin={{ top: 6, right: 8, bottom: 14, left: 0 }}>
            <CartesianGrid vertical={false} stroke="var(--color-ink-700)" />
            <XAxis dataKey="time_minutes" type="number" domain={['dataMin', 'dataMax']} tickCount={7}
              tick={{ fill: 'var(--color-fg-subtle)', fontSize: 10, fontFamily: 'var(--font-mono)' }} tickLine={false}
              axisLine={{ stroke: 'var(--color-ink-600)' }}
              label={{ value: 'time (min)', position: 'insideBottom', offset: -8, fill: 'var(--color-fg-subtle)', fontSize: 10 }} />
            <YAxis width={46} tick={{ fill: 'var(--color-fg-subtle)', fontSize: 10, fontFamily: 'var(--font-mono)' }} tickLine={false} axisLine={false}
              domain={['auto', 'auto']} tickFormatter={fmt} />
            <Tooltip
              contentStyle={{ background: 'var(--color-ink-850)', border: '1px solid var(--color-ink-600)', borderRadius: 6, fontSize: 12 }}
              labelStyle={{ color: 'var(--color-fg-muted)' }}
              itemStyle={{ color: 'var(--color-fg)' }}
              labelFormatter={(l) => `t = ${String(l)} min`}
              formatter={(v) => [`${typeof v === 'number' ? fmt(v) : String(v)} ${unit}`, legend]} />
            <Line type="monotone" dataKey={dataKey} name={legend} dot={false} strokeWidth={1.6}
              stroke={dataKey === 'failure_risk' ? 'var(--color-warn)' : 'var(--color-accent)'} isAnimationActive={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </figure>
  )
}

export function TelemetryPage({ status }: { status: SystemStatus }) {
  const api = useApi()
  const [scenario, setScenario] = useState<ScenarioName>('COOLING_BLOCKAGE')
  const [seed, setSeed] = useState('7')
  const [steps, setSteps] = useState('720')
  const [view, setView] = useState<TelemetryView>('observed')
  const [res, setRes] = useState<{ req: GenerateRequest; data: GenerateResponse } | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [loading, setLoading] = useState(false)
  const ctl = useRef<AbortController | null>(null)
  const ids = { scenario: useId(), seed: useId(), steps: useId(), view: useId() }

  const seedN = Number(seed)
  const stepsN = Number(steps)
  const errors: string[] = []
  if (!/^\d+$/.test(seed.trim())) errors.push('Seed must be a non-negative integer.')
  if (!/^\d+$/.test(steps.trim()) || stepsN < 2 || stepsN > MAX_STEPS) errors.push(`Steps must be an integer from 2 to ${MAX_STEPS}.`)

  const generate = async () => {
    if (errors.length) return
    ctl.current?.abort()
    const c = new AbortController()
    ctl.current = c
    const req: GenerateRequest = {
      scenarios: [scenario], n_episodes_per_scenario: 1, n_steps: stepsN, seed: seedN, view, include_telemetry: true,
    }
    setLoading(true)
    setError(null)
    try {
      const data = await api.generate(req, c.signal)
      setRes({ req, data })
    } catch (e) {
      if (e instanceof DOMException && e.name === 'AbortError') return
      setRes(null)
      setError(e)
    } finally {
      if (ctl.current === c) setLoading(false)
    }
  }

  const units = useMemo(() => new Map((status.scenarios?.variables ?? []).map((v) => [v.name, v.unit])), [status.scenarios])
  const info = status.scenarios?.scenarios.find((s) => s.name === scenario)
  const rows = res?.data.telemetry ?? []
  const legend = res ? `${SCENARIO_LABEL[res.req.scenarios[0] ?? scenario]} · seed ${res.req.seed}` : ''
  const available = TELEMETRY_SERIES.filter((s) => res?.data.columns.includes(s.key))

  return (
    <div className="space-y-5">
      <Callout tone="conditional" title="Synthetic telemetry">
        These traces are generated on request by the CausalTwin simulator (POST /api/v1/simulator/generate). They are not
        measurements from a real compressor, and nothing is streamed live.
      </Callout>

      <Panel title="Generate one synthetic episode" subtitle="Same scenario and seed always reproduce the same episode.">
        <form className="flex flex-wrap items-end gap-4" onSubmit={(e) => { e.preventDefault(); void generate() }}>
          <div>
            <label htmlFor={ids.scenario} className="label-caps mb-1 block">Scenario</label>
            <select id={ids.scenario} value={scenario} onChange={(e) => setScenario(e.target.value as ScenarioName)}
              className="rounded border border-ink-600 bg-ink-950 px-2 py-1.5 text-[13px] text-fg">
              {SCENARIOS.map((s) => <option key={s} value={s}>{SCENARIO_LABEL[s]}</option>)}
            </select>
          </div>
          <div>
            <label htmlFor={ids.seed} className="label-caps mb-1 block">Seed</label>
            <input id={ids.seed} inputMode="numeric" value={seed} onChange={(e) => setSeed(e.target.value)}
              className="num w-24 rounded border border-ink-600 bg-ink-950 px-2 py-1.5 text-[13px] text-fg" />
          </div>
          <div>
            <label htmlFor={ids.steps} className="label-caps mb-1 block">Steps (minutes)</label>
            <input id={ids.steps} inputMode="numeric" value={steps} onChange={(e) => setSteps(e.target.value)}
              className="num w-24 rounded border border-ink-600 bg-ink-950 px-2 py-1.5 text-[13px] text-fg" />
          </div>
          <div>
            <label htmlFor={ids.view} className="label-caps mb-1 block">View</label>
            <select id={ids.view} value={view} onChange={(e) => setView(e.target.value as TelemetryView)}
              className="rounded border border-ink-600 bg-ink-950 px-2 py-1.5 text-[13px] text-fg">
              <option value="observed">observed (with sensor noise)</option>
              <option value="latent">latent (noise-free states)</option>
            </select>
          </div>
          <Button type="submit" variant="primary" disabled={errors.length > 0 || loading}>Generate</Button>
          {loading && <Spinner label="Simulating…" />}
        </form>
        {errors.length > 0 && <ul className="mt-2 text-[12px] text-warn">{errors.map((e) => <li key={e}>• {e}</li>)}</ul>}
        {info && <p className="mt-3 text-[12px] leading-relaxed text-fg-muted">{info.description}</p>}
      </Panel>

      {error != null && <ApiErrorView error={error} context="POST /api/v1/simulator/generate" />}

      {!res && !loading && error == null && (
        <EmptyState title="No telemetry generated">Choose a scenario and seed, then generate an episode.</EmptyState>
      )}

      {res && (
        <>
          <Panel title={`Telemetry · ${legend}`} subtitle={`${res.data.n_rows} rows · ${res.data.view} view · 1 step = ${status.scenarios?.timestep_minutes ?? 1} min`}>
            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
              {available.map((s) => (
                <SeriesChart key={s.key} data={rows} dataKey={s.key} title={s.title} unit={units.get(s.key) ?? ''} legend={legend} />
              ))}
            </div>
          </Panel>
          <Panel title="Episode risk summary" subtitle="scenario_summary returned with the telemetry.">
            {res.data.scenario_summary.map((s) => (
              <KeyValue key={s.scenario} items={[
                ['scenario', s.scenario],
                ['episodes', s.n_episodes],
                ['mean failure risk', fmtRisk(s.mean_risk, 4)],
                ['median failure risk', fmtRisk(s.median_risk, 4)],
                ['95th percentile', fmtRisk(s.p95_risk, 4)],
                ['maximum', fmtRisk(s.max_risk, 4)],
                ['failure events per episode', fmtNum(s.events_per_episode, 2)],
              ]} />
            ))}
          </Panel>
        </>
      )}
    </div>
  )
}
