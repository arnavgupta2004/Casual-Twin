/**
 * Smoke test of the live backend contract the console depends on. It uses the same
 * client code as the UI, so a renamed or missing field fails here before it reaches a user.
 */
import { beforeAll, describe, expect, it } from 'vitest'
import { ApiClient, ApiError } from '../api/client'
import { CausalTwinApi } from '../api/endpoints'
import { buildRecommendRequest, EMPTY_CONFIG } from '../domain/request'
import { SCENARIOS, type RecommendResponse } from '../domain/types'

// base URL from VITE_API_BASE_URL, defaulting to http://localhost:8000 (same rule as the console)
const api = new CausalTwinApi(new ApiClient())

const RESPONSE_KEYS: (keyof RecommendResponse)[] = [
  'decision', 'selected_action', 'scenario_mode', 'scenario', 'scenarios', 'scenario_probabilities', 'probability_source',
  'objective_name', 'estimated_risk_reduction', 'conservative_lower_bound', 'conservative_upper_bound', 'decision_lower_bound',
  'bounds_refer_to_scenario', 'n_episodes', 'uncertainty_reliability', 'cost_optimization_available', 'hard_constraints_satisfied',
  'model_warnings', 'all_model_warnings', 'evidence', 'alternatives', 'action_cells', 'no_intervention', 'cost', 'hard_constraints',
  'policy', 'abstention_reason', 'reasoning_trace', 'direct_edge_claimed', 'search_scope', 'validity_warning', 'evidence_package',
]

function expectContract(r: RecommendResponse) {
  for (const k of RESPONSE_KEYS) expect(r, `missing ${k}`).toHaveProperty(k)
  for (const a of r.alternatives) {
    expect(Object.keys(a)).toEqual(expect.arrayContaining(['action_id', 'status', 'objective', 'point_estimate', 'harmful_scenarios', 'possibly_harmful_scenarios', 'rule']))
    for (const c of r.action_cells[a.action_id] ?? []) {
      expect(Object.keys(c)).toEqual(expect.arrayContaining([
        'scenario', 'status', 'mean', 'conservative_lower', 'conservative_upper', 'decision_lower', 'decision_upper', 'reliability',
        'reliability_flags', 'n_episodes', 'evidence_stage', 'seed', 'baseline_mean_risk', 'intervened_mean_risk',
      ]))
    }
  }
  expect(r.reasoning_trace.length).toBeGreaterThan(0)
}

describe('live backend contract', () => {
  beforeAll(async () => {
    await api.health().catch((e: unknown) => {
      throw new Error(`Backend not reachable at ${api.baseUrl}. Start it before running test:e2e. (${String(e)})`)
    })
  })

  it('reports status, scenarios and the action catalogue', async () => {
    const [health, scenarios, actions] = await Promise.all([api.health(), api.scenarios(), api.actions()])
    expect(health.status).toBe('ok')
    expect(scenarios.scenarios.map((s) => s.name).sort()).toEqual([...SCENARIOS].sort())
    expect(actions.actions).toHaveLength(7)
    expect(actions.evidence_package_available).toBe(true)
  })

  it('answers all three decision modes with the expected shape', async () => {
    const known = await api.recommend(buildRecommendRequest({ ...EMPTY_CONFIG, mode: 'known', knownScenario: 'COOLING_BLOCKAGE' }))
    const robust = await api.recommend(buildRecommendRequest({ ...EMPTY_CONFIG, mode: 'robust', robustScenarios: ['COOLING_BLOCKAGE', 'PUMP_DEGRADATION'] }))
    const weighted = await api.recommend(buildRecommendRequest({
      ...EMPTY_CONFIG, mode: 'weighted', weightedPercents: { COOLING_BLOCKAGE: '60', PUMP_DEGRADATION: '40' }, probabilitySource: 'e2e smoke test',
    }))
    for (const r of [known, robust, weighted]) expectContract(r)
    expect(known.objective_name).toBe('decision_lower_bound')
    expect(robust.objective_name).toBe('min_over_scenarios_decision_lower_bound')
    expect(weighted.objective_name).toBe('expected_decision_lower_bound')
    expect(weighted.scenario_probabilities).toEqual({ COOLING_BLOCKAGE: 0.6, PUMP_DEGRADATION: 0.4 })
  })

  it('applies the sandbox policy overrides', async () => {
    const r = await api.recommend(buildRecommendRequest(
      { ...EMPTY_CONFIG, mode: 'known', knownScenario: 'PUMP_DEGRADATION' },
      { materiality_risk_reduction: 0.05, reduced_reliability_inflation: 3 },
    ))
    expect(r.policy.materiality_risk_reduction).toBe(0.05)
    expect(r.policy.reduced_reliability_inflation).toBe(3)
  })

  it('rejects inconsistent probabilities with HTTP 422', async () => {
    const err = await api.recommend({ mode: 'weighted', probabilities: { COOLING_BLOCKAGE: 0.6, PUMP_DEGRADATION: 0.5 }, probability_source: 'x' })
      .catch((e: unknown) => e)
    expect(err).toBeInstanceOf(ApiError)
    expect((err as ApiError).status).toBe(422)
  })

  it('generates synthetic telemetry with the charted columns', async () => {
    const g = await api.generate({ scenarios: ['BEARING_WEAR'], n_episodes_per_scenario: 1, n_steps: 20, seed: 1, view: 'observed', include_telemetry: true })
    expect(g.n_rows).toBe(20)
    for (const c of ['time_minutes', 'outlet_temperature', 'coolant_pressure', 'effective_coolant_flow', 'coolant_command', 'bearing_temperature', 'vibration', 'failure_risk']) {
      expect(g.columns).toContain(c)
    }
  })
})
