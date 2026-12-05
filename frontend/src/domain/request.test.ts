import { describe, expect, it } from 'vitest'
import {
  DEFAULT_POLICY, EMPTY_CONFIG, buildRecommendRequest, parsePercent, summariseWeights, validateConfig, validatePolicy,
  type DecisionConfig,
} from './request'

const cfg = (over: Partial<DecisionConfig>): DecisionConfig => ({ ...EMPTY_CONFIG, ...over })

describe('scenario configuration', () => {
  it('known mode needs exactly one diagnosed scenario', () => {
    expect(validateConfig(cfg({ mode: 'known' })).valid).toBe(false)
    expect(validateConfig(cfg({ mode: 'known', knownScenario: 'BEARING_WEAR' })).valid).toBe(true)
  })

  it('robust mode needs at least two scenarios', () => {
    expect(validateConfig(cfg({ mode: 'robust', robustScenarios: ['COOLING_BLOCKAGE'] })).valid).toBe(false)
    expect(validateConfig(cfg({ mode: 'robust', robustScenarios: ['COOLING_BLOCKAGE', 'PUMP_DEGRADATION'] })).valid).toBe(true)
  })
})

describe('weighted validation', () => {
  it('parses only 0–100 with at most two decimals', () => {
    expect(parsePercent('60')).toBe(60)
    expect(parsePercent(' 33.33 ')).toBe(33.33)
    expect(parsePercent('100')).toBe(100)
    expect(parsePercent('100.01')).toBeNull()
    expect(parsePercent('-5')).toBeNull()
    expect(parsePercent('1e2')).toBeNull()
    expect(parsePercent('33.333')).toBeNull()
    expect(parsePercent('')).toBeNull()
  })

  it('reports a live total and requires exactly 100%', () => {
    const w = summariseWeights(cfg({ mode: 'weighted', weightedPercents: { COOLING_BLOCKAGE: '60', PUMP_DEGRADATION: '30' }, probabilitySource: 'x' }))
    expect(w.totalPercent).toBe(90)
    expect(w.valid).toBe(false)
    expect(w.errors.join(' ')).toMatch(/total exactly 100%/)
  })

  it('accepts thirds that sum to exactly 100.00 without floating-point drift', () => {
    const w = summariseWeights(cfg({
      mode: 'weighted',
      weightedPercents: { COOLING_BLOCKAGE: '33.33', PUMP_DEGRADATION: '33.33', BEARING_WEAR: '33.34' },
      probabilitySource: 'inspection',
    }))
    expect(w.totalPercent).toBe(100)
    expect(w.valid).toBe(true)
  })

  it('requires a probability source', () => {
    const w = summariseWeights(cfg({ mode: 'weighted', weightedPercents: { COOLING_BLOCKAGE: '100' }, probabilitySource: '   ' }))
    expect(w.valid).toBe(false)
    expect(w.errors.join(' ')).toMatch(/source/)
  })

  it('marks a malformed entry instead of guessing a value', () => {
    const w = summariseWeights(cfg({ mode: 'weighted', weightedPercents: { COOLING_BLOCKAGE: '60', PUMP_DEGRADATION: 'forty' }, probabilitySource: 'x' }))
    expect(w.totalPercent).toBeNull()
    expect(w.valid).toBe(false)
  })

  it('a selected scenario with an empty field is not given a default weight', () => {
    const w = summariseWeights(cfg({ mode: 'weighted', weightedPercents: { COOLING_BLOCKAGE: '100', PUMP_DEGRADATION: '' }, probabilitySource: 'x' }))
    expect(w.valid).toBe(false)
  })
})

describe('request construction', () => {
  it('known mode sends only mode and scenario', () => {
    expect(buildRecommendRequest(cfg({ mode: 'known', knownScenario: 'COOLING_BLOCKAGE' })))
      .toEqual({ mode: 'known', scenario: 'COOLING_BLOCKAGE' })
  })

  it('robust mode orders scenarios canonically', () => {
    expect(buildRecommendRequest(cfg({ mode: 'robust', robustScenarios: ['PUMP_DEGRADATION', 'COOLING_BLOCKAGE'] })))
      .toEqual({ mode: 'robust', scenarios: ['COOLING_BLOCKAGE', 'PUMP_DEGRADATION'] })
  })

  it('weighted mode converts percentages to probabilities exactly as typed', () => {
    expect(buildRecommendRequest(cfg({
      mode: 'weighted', weightedPercents: { PUMP_DEGRADATION: '40', COOLING_BLOCKAGE: '60' }, probabilitySource: '  shift lead  ',
    }))).toEqual({
      mode: 'weighted', probabilities: { COOLING_BLOCKAGE: 0.6, PUMP_DEGRADATION: 0.4 }, probability_source: 'shift lead',
    })
  })

  it('keeps two-decimal percentages without rounding error', () => {
    const req = buildRecommendRequest(cfg({
      mode: 'weighted', weightedPercents: { COOLING_BLOCKAGE: '33.33', PUMP_DEGRADATION: '66.67' }, probabilitySource: 'x',
    }))
    expect(req.probabilities).toEqual({ COOLING_BLOCKAGE: 0.3333, PUMP_DEGRADATION: 0.6667 })
  })

  it('adds policy overrides only when given', () => {
    const base = cfg({ mode: 'known', knownScenario: 'BEARING_WEAR' })
    expect(buildRecommendRequest(base, {})).toEqual({ mode: 'known', scenario: 'BEARING_WEAR' })
    expect(buildRecommendRequest(base, { materiality_risk_reduction: 0.05, reduced_reliability_inflation: 3 }))
      .toEqual({ mode: 'known', scenario: 'BEARING_WEAR', materiality_risk_reduction: 0.05, reduced_reliability_inflation: 3 })
  })

  it('refuses to build an invalid request', () => {
    expect(() => buildRecommendRequest(cfg({ mode: 'robust', robustScenarios: [] }))).toThrow(/two plausible/)
    expect(() => buildRecommendRequest(cfg({ mode: 'known', knownScenario: 'BEARING_WEAR' }), { reduced_reliability_inflation: 0.5 }))
      .toThrow(/inflation/)
  })

  it('validates the policy against the API minimums', () => {
    expect(validatePolicy(DEFAULT_POLICY).valid).toBe(true)
    expect(validatePolicy({ materiality_risk_reduction: -0.01 }).valid).toBe(false)
    expect(validatePolicy({ reduced_reliability_inflation: Number.NaN }).valid).toBe(false)
  })
})
