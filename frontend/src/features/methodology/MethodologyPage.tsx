import { Panel } from '../../components/ui/primitives'
import { MODEL_NOTICE } from '../../components/layout/ModelNotice'

/**
 * Static methodology page. Works without the API. Every figure is copied from the
 * committed reports (README.md, docs/validation_report.md, docs/discovery_results.md,
 * docs/causal_effect_results.md, docs/optimization_results.md).
 */

interface Phase {
  n: number
  name: string
  objective: string
  method: string[]
  output: { label: string; value: string }[]
  limitation: string
  source: string
}

const PHASES: Phase[] = [
  {
    n: 1,
    name: 'Synthetic digital twin',
    objective: 'Build a structural causal model of a compressor cooling loop whose true causal graph is known, so every later claim can be checked.',
    method: [
      '16 variables, 1-minute steps, 720 recorded steps per episode after a 120-step warm-up.',
      'Five scenarios change only exogenous distributions (fault onset and rates), never the equations.',
      'Proportional, rate-limited coolant controller reacting to the previous outlet temperature.',
      'Ground-truth graph: 26 contemporaneous and 11 lagged edges, generated from the equation registry.',
    ],
    output: [
      { label: 'Tests', value: '101 passed' },
      { label: 'Mean risk, cooling blockage', value: '0.215' },
      { label: 'coolant_command ↔ outlet temp.', value: 'ρ = +0.98, yet do() effect −19.5 °C/unit' },
    ],
    limitation: 'The equations are designed, not fitted to a real compressor. Results hold for this model only.',
    source: 'docs/validation_report.md · docs/model_specification.md',
  },
  {
    n: 2,
    name: 'Causal discovery',
    objective: 'Propose candidate causal relationships from observed telemetry alone, without access to the simulator or the true graph.',
    method: [
      'PCMCI+ with the ParCorr test, tau_max = 1, episodes as separate datasets, Benjamini–Hochberg FDR.',
      'Baselines: two-slice PC (with and without temporal tiers) and GES; GPDC as a nonlinear check.',
      'Experiments over sample size, measurement noise, time windows, alpha and edge stability.',
    ],
    output: [
      { label: 'Contemporaneous skeleton', value: 'precision 0.55, recall 0.89 (TP 17, FP 14, FN 2)' },
      { label: 'Lag-1 edges', value: 'precision 0.19, recall 0.91' },
      { label: 'Structural Hamming distance', value: '71 (pooled, 180,000 points)' },
    ],
    limitation: 'False positives are systematic: they grow with more data and with more sensor noise. Discovered edges are hypotheses, not facts.',
    source: 'docs/discovery_results.md',
  },
  {
    n: 3,
    name: 'Interventional evidence',
    objective: 'Test the candidates and seven maintenance or operating actions by intervention, keeping association, total effect and direct edge separate.',
    method: [
      'Pulse experiment: each variable forced from q20 to q80 for one step, 50 paired episodes per scenario, responses at 0–60 min.',
      'Sustained action study: seven actions from step 360 to episode end, 30 paired episodes per scenario.',
      'Audit of the 96 Phase 2 candidates by intervention at the candidate lag.',
    ],
    output: [
      { label: 'Phase 2 candidates with no influence', value: '54 tests' },
      { label: 'Supported tests that are indirect', value: '22 of 49' },
      { label: 'Coolant 100% in cooling blockage', value: 'raises risk by 0.22 [0.19, 0.25]' },
    ],
    limitation: '95% intervals cover the reference at 0.94 where effects are well behaved, but only about 0.80 for heavy-tailed effects and 0.70 in cooling blockage.',
    source: 'docs/causal_effect_results.md',
  },
  {
    n: 4,
    name: 'Scenario-aware decisions',
    objective: 'Choose among the tested actions under known, robust or probability-weighted scenario information, from fresh interventional evidence only.',
    method: [
      'Screening with 100 paired episodes (seed 9090); flagged cells confirmed with 400 new episodes (seed 9191), never pooled.',
      'Conservative envelope of t and bootstrap intervals; decision bounds widened 2× when reliability is reduced.',
      'Deterministic status rules; harm in any plausible scenario is never averaged away.',
    ],
    output: [
      { label: 'Blockage → CLEAN_EXCHANGER', value: 'ARR 0.42, decision LB 0.39 (conditional)' },
      { label: 'Validation', value: '16/16 selected actions beneficial, max regret 0.0007' },
      { label: 'Harmful rejections confirmed', value: '4 of 4' },
    ],
    limitation: 'No selection is RECOMMENDED outright: every material estimate has reduced reliability. Only seven discrete actions are searched.',
    source: 'docs/optimization_results.md',
  },
]

const NOT_CLAIMED = [
  'It does not establish that the synthetic model represents a real compressor.',
  'It does not certify industrial safety.',
  'Its seven tested interventions are not an exhaustive action space.',
  'Its scenario probabilities are not automatically inferred; in weighted mode they are supplied by the operator.',
  'Its current recommendations are conditional on the model and on the scenario information supplied.',
]

const STATUS_RULES: [string, string][] = [
  ['RECOMMENDED', 'decision lower bound > 0, material, higher reliability, all hard limits satisfied'],
  ['CONDITIONAL_RECOMMENDATION', 'decision lower bound > 0 and material, but reliability is reduced or scenarios are uncertain'],
  ['NEGLIGIBLE_BENEFIT', 'decision lower bound > 0 but the point estimate is below the materiality threshold (0.01)'],
  ['POSSIBLE_BENEFIT', 'positive point estimate, but the decision lower bound is ≤ 0'],
  ['NO_BENEFIT_DETECTED', 'point estimate ≤ 0, harm not established'],
  ['REJECTED_HARMFUL', 'conservative upper bound < 0: the action confidently increases modelled risk'],
  ['REJECTED_CONSTRAINT', 'violates an operator-supplied hard limit (only when limits are configured)'],
]

export function MethodologyPage() {
  return (
    <div className="space-y-5">
      <Panel title="Evidence & methodology" subtitle="How the console's numbers were produced. This page is static and works without the API.">
        <p className="max-w-3xl text-[13px] leading-relaxed text-fg-muted">
          CausalTwin does not stop at predicting that a compressor is at risk. It investigates which mechanisms drive the
          risk, tests candidate interventions in a model where they can be run, measures how uncertain each effect is, and
          explains which action is defensible under the stated operating conditions.
        </p>
      </Panel>

      <ol className="grid gap-5 xl:grid-cols-2">
        {PHASES.map((p) => (
          <li key={p.n} className="panel animate-rise px-5 py-4">
            <div className="flex items-baseline gap-3">
              <span className="num text-[12px] text-accent">PHASE {p.n}</span>
              <h2 className="text-[15px] font-semibold text-fg">{p.name}</h2>
            </div>
            <dl className="mt-3 space-y-3 text-[12.5px]">
              <div>
                <dt className="label-caps">Objective</dt>
                <dd className="mt-1 leading-relaxed text-fg-muted">{p.objective}</dd>
              </div>
              <div>
                <dt className="label-caps">Method</dt>
                <dd className="mt-1">
                  <ul className="list-disc space-y-0.5 pl-4 leading-relaxed text-fg-muted">
                    {p.method.map((m) => <li key={m}>{m}</li>)}
                  </ul>
                </dd>
              </div>
              <div>
                <dt className="label-caps">Key output</dt>
                <dd className="mt-1 grid gap-1.5">
                  {p.output.map((o) => (
                    <div key={o.label} className="flex flex-wrap items-baseline justify-between gap-x-3 rounded border border-ink-700 bg-ink-900/60 px-3 py-1.5">
                      <span className="text-fg-subtle">{o.label}</span>
                      <span className="num text-[12px] text-fg">{o.value}</span>
                    </div>
                  ))}
                </dd>
              </div>
              <div>
                <dt className="label-caps text-warn">Limitation</dt>
                <dd className="mt-1 leading-relaxed text-fg-muted">{p.limitation}</dd>
              </div>
            </dl>
            <p className="mt-3 font-mono text-[10.5px] text-fg-subtle">source: {p.source}</p>
          </li>
        ))}
      </ol>

      <Panel title="Decision status rules" subtitle="From the Phase 4 decision policy (default settings).">
        <dl className="grid gap-x-6 gap-y-2 text-[12.5px] md:grid-cols-[auto_1fr]">
          {STATUS_RULES.map(([k, v]) => (
            <div key={k} className="contents">
              <dt className="font-mono text-[11.5px] text-fg">{k}</dt>
              <dd className="text-fg-muted">{v}</dd>
            </div>
          ))}
        </dl>
      </Panel>

      <Panel title="What CausalTwin Does Not Claim">
        <ul className="space-y-2" data-testid="not-claimed">
          {NOT_CLAIMED.map((c) => (
            <li key={c} className="flex gap-3 text-[13px] leading-relaxed text-fg-muted">
              <span aria-hidden className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-warn" />
              {c}
            </li>
          ))}
        </ul>
        <p className="mt-4 text-[12px] text-fg-subtle">{MODEL_NOTICE}</p>
      </Panel>
    </div>
  )
}
