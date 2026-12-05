/**
 * Decision configuration → validated `RecommendRequest`.
 *
 * Pure functions so they can be unit-tested. Probabilities are only ever the
 * operator's own numbers: nothing is normalised, defaulted or filled in.
 */

import type { DecisionMode, RecommendRequest, ScenarioName } from './types'
import { SCENARIOS } from './types'

export interface DecisionConfig {
  mode: DecisionMode
  /** known mode */
  knownScenario: ScenarioName | null
  /** robust mode */
  robustScenarios: ScenarioName[]
  /** weighted mode: selected scenarios with the operator's percentages as typed (strings keep partial input) */
  weightedPercents: Partial<Record<ScenarioName, string>>
  probabilitySource: string
}

export const EMPTY_CONFIG: DecisionConfig = {
  mode: 'known',
  knownScenario: null,
  robustScenarios: [],
  weightedPercents: {},
  probabilitySource: '',
}

export interface PolicyOverrides {
  materiality_risk_reduction?: number
  reduced_reliability_inflation?: number
}

/** Defaults of the Phase 4 DecisionPolicy (backend/causaltwin/optimization/config.py). */
export const DEFAULT_POLICY = { materiality_risk_reduction: 0.01, reduced_reliability_inflation: 2.0 } as const

/**
 * Sandbox ranges. The API only requires materiality >= 0 and inflation >= 1; the upper ends
 * are interface choices (risk reductions are probabilities, so materiality above 0.5 is moot).
 */
export const POLICY_LIMITS = {
  materiality: { min: 0, max: 0.5, step: 0.001 },
  inflation: { min: 1, max: 10, step: 0.1 },
} as const

export interface WeightedSummary {
  /** sum of the parsed percentages, or null if any entry is not a valid number */
  totalPercent: number | null
  valid: boolean
  errors: string[]
}

const PERCENT_PATTERN = /^\d{1,3}(\.\d{1,2})?$/

/** Parse one percentage field ("60", "33.33"). Returns null when it is not a valid 0–100 value. */
export function parsePercent(raw: string | undefined): number | null {
  if (raw === undefined) return null
  const s = raw.trim()
  if (!PERCENT_PATTERN.test(s)) return null
  const v = Number(s)
  return Number.isFinite(v) && v >= 0 && v <= 100 ? v : null
}

export function summariseWeights(cfg: DecisionConfig): WeightedSummary {
  const selected = SCENARIOS.filter((s) => s in cfg.weightedPercents)
  const errors: string[] = []
  if (selected.length < 1) errors.push('Select at least one scenario and enter its probability.')
  let allParsed = true
  for (const s of selected) {
    if (parsePercent(cfg.weightedPercents[s]) === null) {
      allParsed = false
      errors.push(`${s}: enter a percentage between 0 and 100 (up to two decimals).`)
    }
  }
  // integer arithmetic in hundredths of a percent avoids floating-point drift
  const totalHundredths = allParsed
    ? selected.reduce((acc, s) => acc + Math.round((parsePercent(cfg.weightedPercents[s]) ?? 0) * 100), 0)
    : null
  const totalPercent = totalHundredths === null ? null : totalHundredths / 100
  if (totalPercent !== null && selected.length > 0 && totalHundredths !== 10000) {
    errors.push(`Probabilities must total exactly 100% (currently ${totalPercent.toFixed(2)}%).`)
  }
  if (!cfg.probabilitySource.trim()) errors.push('Describe the source of these probabilities.')
  return { totalPercent, valid: errors.length === 0, errors }
}

export interface ValidationResult {
  valid: boolean
  errors: string[]
}

export function validateConfig(cfg: DecisionConfig): ValidationResult {
  switch (cfg.mode) {
    case 'known':
      return cfg.knownScenario
        ? { valid: true, errors: [] }
        : { valid: false, errors: ['Select the diagnosed operating scenario.'] }
    case 'robust':
      return cfg.robustScenarios.length >= 2
        ? { valid: true, errors: [] }
        : { valid: false, errors: ['Select at least two plausible scenarios for robust analysis.'] }
    case 'weighted': {
      const w = summariseWeights(cfg)
      return { valid: w.valid, errors: w.errors }
    }
  }
}

export function validatePolicy(p: PolicyOverrides): ValidationResult {
  const errors: string[] = []
  const m = p.materiality_risk_reduction
  const k = p.reduced_reliability_inflation
  if (m !== undefined && (!Number.isFinite(m) || m < POLICY_LIMITS.materiality.min || m > POLICY_LIMITS.materiality.max)) {
    errors.push(`Materiality threshold must be between ${POLICY_LIMITS.materiality.min} and ${POLICY_LIMITS.materiality.max}.`)
  }
  if (k !== undefined && (!Number.isFinite(k) || k < POLICY_LIMITS.inflation.min || k > POLICY_LIMITS.inflation.max)) {
    errors.push(`Reduced-reliability inflation must be between ${POLICY_LIMITS.inflation.min} and ${POLICY_LIMITS.inflation.max}.`)
  }
  return { valid: errors.length === 0, errors }
}

/**
 * Build the exact request body for POST /api/v1/optimizer/recommend.
 * Throws if the configuration is invalid (callers validate first and disable submission).
 */
export function buildRecommendRequest(cfg: DecisionConfig, policy?: PolicyOverrides): RecommendRequest {
  const v = validateConfig(cfg)
  if (!v.valid) throw new Error(v.errors.join(' '))
  let req: RecommendRequest
  if (cfg.mode === 'known') {
    req = { mode: 'known', scenario: cfg.knownScenario as ScenarioName }
  } else if (cfg.mode === 'robust') {
    req = { mode: 'robust', scenarios: SCENARIOS.filter((s) => cfg.robustScenarios.includes(s)) }
  } else {
    const probabilities: Partial<Record<ScenarioName, number>> = {}
    for (const s of SCENARIOS) {
      if (s in cfg.weightedPercents) {
        // percent → probability, rounded to the input precision (hundredths of a percent)
        probabilities[s] = Math.round((parsePercent(cfg.weightedPercents[s]) ?? 0) * 100) / 10000
      }
    }
    req = { mode: 'weighted', probabilities, probability_source: cfg.probabilitySource.trim() }
  }
  if (policy) {
    const pv = validatePolicy(policy)
    if (!pv.valid) throw new Error(pv.errors.join(' '))
    if (policy.materiality_risk_reduction !== undefined) {
      req.materiality_risk_reduction = policy.materiality_risk_reduction
    }
    if (policy.reduced_reliability_inflation !== undefined) {
      req.reduced_reliability_inflation = policy.reduced_reliability_inflation
    }
  }
  return req
}

/** Short human description of a configuration ("Known: COOLING_BLOCKAGE"). */
export function describeConfig(cfg: DecisionConfig): string {
  if (cfg.mode === 'known') return cfg.knownScenario ? `Known scenario · ${cfg.knownScenario}` : 'Known scenario'
  if (cfg.mode === 'robust') return `Robust maximin · ${cfg.robustScenarios.length} scenarios`
  return `Probability-weighted · ${Object.keys(cfg.weightedPercents).length} scenarios`
}
