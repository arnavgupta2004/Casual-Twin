/**
 * Presentation metadata: labels, tones and plain-language explanations.
 * Explanations paraphrase docs/optimization_methodology.md; they never add claims.
 */

import type { ActionStatus, DecisionCategory, Reliability, ScenarioName } from './types'

export type Tone = 'good' | 'conditional' | 'neutral' | 'harm' | 'constraint' | 'info'

export const SCENARIO_LABEL: Record<ScenarioName, string> = {
  NORMAL_OPERATION: 'Normal operation',
  COOLING_BLOCKAGE: 'Cooling blockage',
  PUMP_DEGRADATION: 'Pump degradation',
  BEARING_WEAR: 'Bearing wear',
  OVERLOAD_CONDITION: 'Overload condition',
}

export const SCENARIO_SHORT: Record<ScenarioName, string> = {
  NORMAL_OPERATION: 'Normal',
  COOLING_BLOCKAGE: 'Blockage',
  PUMP_DEGRADATION: 'Pump',
  BEARING_WEAR: 'Bearing',
  OVERLOAD_CONDITION: 'Overload',
}

export function scenarioLabel(s: string): string {
  return (SCENARIO_LABEL as Record<string, string>)[s] ?? s
}

export const DECISION_META: Record<DecisionCategory, { label: string; tone: Tone; summary: string }> = {
  RECOMMENDED: {
    label: 'Recommended',
    tone: 'good',
    summary: 'Decision lower bound above zero, material benefit, higher-reliability evidence, all limits satisfied.',
  },
  CONDITIONAL_RECOMMENDATION: {
    label: 'Conditional recommendation',
    tone: 'conditional',
    summary: 'Benefit is supported and material, but the evidence carries reliability flags or scenario uncertainty.',
  },
  NO_ACTION_SUPPORTED: {
    label: 'No action supported',
    tone: 'neutral',
    summary: 'No tested action clears the decision rules here; no intervention is the supported choice.',
  },
  ABSTAIN: {
    label: 'Abstain',
    tone: 'conditional',
    summary: 'At least one action shows a possible benefit or lacks evidence; more evidence could change the answer.',
  },
}

export const STATUS_META: Record<ActionStatus, { label: string; tone: Tone }> = {
  RECOMMENDED: { label: 'Recommended', tone: 'good' },
  CONDITIONAL_RECOMMENDATION: { label: 'Conditional', tone: 'conditional' },
  POSSIBLE_BENEFIT: { label: 'Possible benefit', tone: 'neutral' },
  NEGLIGIBLE_BENEFIT: { label: 'Negligible', tone: 'neutral' },
  NO_BENEFIT_DETECTED: { label: 'No benefit', tone: 'neutral' },
  INSUFFICIENT_EVIDENCE: { label: 'Insufficient evidence', tone: 'neutral' },
  REJECTED_HARMFUL: { label: 'Rejected · harmful', tone: 'harm' },
  REJECTED_CONSTRAINT: { label: 'Rejected · limit', tone: 'constraint' },
  BASELINE_OPTION: { label: 'Baseline option', tone: 'info' },
}

export function statusMeta(s: string): { label: string; tone: Tone } {
  return (STATUS_META as Record<string, { label: string; tone: Tone }>)[s] ?? { label: s, tone: 'neutral' }
}

export const RELIABILITY_META: Record<Reliability, { label: string; tone: Tone; meaning: string }> = {
  HIGHER_RELIABILITY: {
    label: 'Higher',
    tone: 'good',
    meaning: 'No reliability flag was raised; decision bounds equal the conservative envelope.',
  },
  REDUCED_RELIABILITY: {
    label: 'Reduced',
    tone: 'conditional',
    meaning: 'At least one reliability flag; decision bounds are the envelope widened by the inflation factor.',
  },
  INSUFFICIENT_SAMPLE: {
    label: 'Insufficient sample',
    tone: 'harm',
    meaning: 'Fewer than 30 paired episodes; the action cannot be recommended on this evidence.',
  },
  CONFIRMATION_REQUIRED: {
    label: 'Confirmation required',
    tone: 'conditional',
    meaning: 'Flagged at screening but the confirmation experiment was not run.',
  },
}

export function reliabilityMeta(r: string | null | undefined) {
  return (RELIABILITY_META as Record<string, (typeof RELIABILITY_META)[Reliability]>)[r ?? ''] ??
    { label: r ?? '—', tone: 'neutral' as Tone, meaning: '' }
}

/** Reliability flags (uncertainty_policy.py) with plain-language meaning. */
export const FLAG_META: Record<string, { label: string; meaning: string }> = {
  SMALL_SAMPLE: {
    label: 'Small sample',
    meaning: 'Fewer than 30 paired episodes, so the t interval is not trustworthy.',
  },
  HEAVY_TAILED_DIFFERENCES: {
    label: 'Heavy-tailed effects',
    meaning:
      'Excess kurtosis above 5: most episodes show a small effect and a few show a large one. Both the t and bootstrap intervals can under-cover.',
  },
  STRONGLY_SKEWED_DIFFERENCES: {
    label: 'Strongly skewed effects',
    meaning: '|Skewness| above 2: the benefit is concentrated in a minority of episodes, so a symmetric interval is misleading.',
  },
  ZERO_INFLATED_DIFFERENCES: {
    label: 'Zero-inflated effects',
    meaning: 'At least 5% of episodes show exactly no effect: the estimate mixes "no effect" and "effect" episodes.',
  },
  T_BOOTSTRAP_DISAGREEMENT: {
    label: 'Interval disagreement',
    meaning: 'The t and bootstrap intervals differ by more than half a standard error at an endpoint.',
  },
  WIDE_INTERVAL: {
    label: 'Wide interval',
    meaning: 'Conservative envelope wider than 0.10 absolute risk: too imprecise to rank confidently.',
  },
  DOCUMENTED_SCENARIO_UNDERCOVERAGE: {
    label: 'Documented scenario under-coverage',
    meaning:
      'In Phase 3, nominal 95% intervals in this scenario covered an independent reference less than 90% of the time (blockage 0.696, bearing 0.886, overload 0.884).',
  },
  SIGN_NOT_RESOLVED: {
    label: 'Sign not resolved at screening',
    meaning: 'The screening envelope straddled zero, so the combination was re-run in the confirmation experiment.',
  },
}

export function flagMeta(f: string) {
  return FLAG_META[f] ?? { label: f, meaning: '' }
}

export function splitFlags(flags: string | null | undefined): string[] {
  return (flags ?? '').split(';').map((f) => f.trim()).filter(Boolean)
}

/** Model-alarm warning codes (risk_constraints.py). */
export const WARNING_CODE_META: Record<string, string> = {
  MODEL_PRESSURE_REFERENCE_EXCEEDED: 'Coolant pressure beyond the synthetic risk model’s reference level',
  MODEL_TEMPERATURE_REFERENCE_EXCEEDED: 'Temperature beyond the synthetic risk model’s reference level',
  MODEL_VIBRATION_REFERENCE_EXCEEDED: 'Vibration beyond the synthetic risk model’s reference level',
  MODEL_CURRENT_REFERENCE_EXCEEDED: 'Motor current beyond the synthetic risk model’s reference level',
  MODEL_FLOW_REFERENCE_UNDERSHOT: 'Coolant flow below the synthetic risk model’s reference level',
}

export const WARNING_KIND_META: Record<string, string> = {
  NEW_EXCEEDANCE: 'The baseline window mean was within the reference; under the action it is beyond it.',
  WORSENED_EXCEEDANCE:
    'The baseline was already beyond the reference and the action moves it further, with a change interval excluding zero.',
}

export const ACTION_LABEL: Record<string, string> = {
  CLEAN_EXCHANGER: 'Clean heat exchanger',
  REPLACE_PUMP: 'Replace coolant pump',
  REPLACE_BEARING: 'Replace bearing',
  REDUCE_LOAD_065: 'Reduce load to 65%',
  REDUCE_LOAD_050: 'Reduce load to 50%',
  COOLANT_COMMAND_090: 'Force coolant command to 90%',
  COOLANT_COMMAND_100: 'Force coolant command to 100%',
  NO_INTERVENTION: 'No intervention',
}

export function actionLabel(a: string | null | undefined): string {
  if (!a) return '—'
  return ACTION_LABEL[a] ?? a
}

export const OBJECTIVE_LABEL: Record<string, string> = {
  decision_lower_bound: 'Decision lower bound',
  min_over_scenarios_decision_lower_bound: 'Worst-case decision lower bound',
  expected_decision_lower_bound: 'Expected decision lower bound',
}

export const MODE_META = {
  known: {
    label: 'Known scenario',
    estimateLabel: 'Estimated ARR',
    explanation: 'The operator has diagnosed exactly one operating scenario. Actions are ranked by their decision lower bound in that scenario.',
  },
  robust: {
    label: 'Robust (maximin)',
    estimateLabel: 'Worst-case ARR',
    explanation:
      'Robust mode uses a maximin objective: it selects an action by considering its weakest decision lower bound across the selected scenarios.',
  },
  weighted: {
    label: 'Probability-weighted',
    estimateLabel: 'Expected ARR',
    explanation:
      'Actions are ranked by the probability-weighted decision lower bound using operator-supplied probabilities. An action that is confidently harmful in any scenario with non-zero probability is rejected outright.',
  },
} as const
