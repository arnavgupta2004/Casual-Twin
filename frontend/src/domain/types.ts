/**
 * Domain types mirroring the CausalTwin FastAPI schemas.
 *
 * Sources of truth (backend):
 *   - backend/app/schemas/optimizer.py   (RecommendRequest, RecommendResponse, ActionsResponse)
 *   - backend/app/schemas/simulator.py   (HealthResponse, ScenariosResponse, GenerateRequest/Response)
 *   - backend/causaltwin/optimization/   (shape of the nested decision dictionaries)
 * Field names are copied verbatim; nothing here is invented.
 */

export const SCENARIOS = [
  'NORMAL_OPERATION',
  'COOLING_BLOCKAGE',
  'PUMP_DEGRADATION',
  'BEARING_WEAR',
  'OVERLOAD_CONDITION',
] as const
export type ScenarioName = (typeof SCENARIOS)[number]

export const NO_INTERVENTION = 'NO_INTERVENTION'

export type DecisionMode = 'known' | 'robust' | 'weighted'

/** Final decision categories returned in `decision`. */
export type DecisionCategory =
  | 'RECOMMENDED'
  | 'CONDITIONAL_RECOMMENDATION'
  | 'NO_ACTION_SUPPORTED'
  | 'ABSTAIN'

/** Per-action / per-cell statuses (scenario_policy.py). */
export type ActionStatus =
  | 'RECOMMENDED'
  | 'CONDITIONAL_RECOMMENDATION'
  | 'POSSIBLE_BENEFIT'
  | 'NEGLIGIBLE_BENEFIT'
  | 'NO_BENEFIT_DETECTED'
  | 'REJECTED_HARMFUL'
  | 'REJECTED_CONSTRAINT'
  | 'INSUFFICIENT_EVIDENCE'
  | 'BASELINE_OPTION'

export type Reliability =
  | 'HIGHER_RELIABILITY'
  | 'REDUCED_RELIABILITY'
  | 'INSUFFICIENT_SAMPLE'
  | 'CONFIRMATION_REQUIRED'

// ---------------------------------------------------------------- health / simulator

export interface HealthResponse {
  status: 'ok'
  service: string
  version: string
}

export interface ScenarioInfo {
  name: ScenarioName
  description: string
  context_distribution: Record<string, unknown>
}

export interface VariableInfo {
  name: string
  unit: string
  description: string
  role: string
  subsystem: string
  valid_min: number
  valid_max: number
  intervenable: boolean
  actionable: boolean
}

export interface ScenariosResponse {
  scenarios: ScenarioInfo[]
  variables: VariableInfo[]
  timestep_minutes: number
  risk_horizon_minutes: number
}

export type TelemetryView = 'observed' | 'latent'

export interface GenerateRequest {
  scenarios: ScenarioName[]
  n_episodes_per_scenario: number
  n_steps: number
  seed: number
  view: TelemetryView
  include_telemetry: boolean
}

export interface ScenarioRiskStats {
  scenario: string
  n_episodes: number
  mean_risk: number
  median_risk: number
  p95_risk: number
  max_risk: number
  events_per_episode: number
}

export type TelemetryRow = Record<string, number | string | null>

export interface GenerateResponse {
  n_rows: number
  n_episodes: number
  columns: string[]
  seed: number
  view: TelemetryView
  scenario_summary: ScenarioRiskStats[]
  telemetry: TelemetryRow[] | null
}

// ---------------------------------------------------------------- optimizer

export interface ActionTemplate {
  action_id: string
  intervention: string
  variable: string
  value: number
  description: string
  semantics: string
}

export interface ActionsResponse {
  actions: ActionTemplate[]
  note: string
  evidence_package_available: boolean
  evidence_scenarios: string[]
}

export interface RecommendRequest {
  mode: DecisionMode
  scenario?: ScenarioName
  scenarios?: ScenarioName[]
  probabilities?: Partial<Record<ScenarioName, number>>
  probability_source?: string
  excluded_actions?: string[]
  materiality_risk_reduction?: number
  reduced_reliability_inflation?: number
}

/** One scenario × action evidence cell (CellAssessment.as_dict()). */
export interface EvidenceCell {
  scenario: ScenarioName
  action_id: string
  status: ActionStatus
  mean: number
  conservative_lower: number
  conservative_upper: number
  decision_lower: number
  decision_upper: number
  reliability: Reliability
  reliability_flags: string
  n_episodes: number
  evidence_stage: string
  seed: number
  baseline_mean_risk: number
  intervened_mean_risk: number
  possibly_harmful: boolean
}

export interface Phase3ExploratoryEstimate {
  n_episodes: number
  seed: number
  absolute_risk_reduction: number
  ci95: [number, number]
  bootstrap_ci95: [number, number]
  role: string
}

export interface HardLimitCheck {
  hard_constraints_configured: boolean
  hard_constraints_satisfied: boolean
  violations: { variable: string; detail: string; source?: string; rationale?: string }[]
  baseline_violations?: { variable: string; detail: string }[]
}

/** Primary evidence entry for the selected action (one per scenario). */
export interface PrimaryEvidence extends EvidenceCell {
  evidence_type: string
  intervention: string
  phase3_exploratory_estimate: Phase3ExploratoryEstimate | null
  hard_limit_check: HardLimitCheck
}

export interface Phase2Candidate {
  candidate_id: string
  tested_target: string
  lag: number
  tested_horizon: number
  audit_classification: string
  scenarios_with_interventional_support: string | null
  phase2_scenario_votes: number
  phase2_provenance: string
}

/** Supplementary evidence entry (observational discovery + pulse interventions). */
export interface SupplementaryEvidence {
  evidence_type: string
  intervention_variable?: string
  pulse_total_effect_on_failure_risk?: Record<string, { detected_horizons: number[]; sign: string | null }>
  pulse_detected_downstream_variables?: Record<string, string[]>
  phase2_candidate_relationships_from_variable?: Phase2Candidate[]
  direct_edge_to_failure_risk_claimed?: boolean
  [key: string]: unknown
}

export type EvidenceEntry = PrimaryEvidence | SupplementaryEvidence

export interface Alternative {
  action_id: string
  status: ActionStatus
  objective: number
  point_estimate: number
  worst_case_scenario: string | null
  harmful_scenarios: string[]
  possibly_harmful_scenarios: string[]
  non_positive_scenarios: Record<string, string>
  rule: string
}

export interface ModelWarning {
  scenario: ScenarioName
  action_id: string
  code: string
  kind: 'NEW_EXCEEDANCE' | 'WORSENED_EXCEEDANCE' | string
  variable: string
  unit: string
  model_reference: number
  reference_direction: 'above' | 'below' | string
  model_parameter: string
  baseline_mean: number
  intervened_mean: number
  estimated_change: number
  change_ci_low: number
  change_ci_high: number
  n_episodes: number
  note: string
}

export interface NoInterventionInfo {
  status: 'BASELINE_OPTION'
  risk_reduction: number
  per_scenario: Record<string, { baseline_mean_risk: number; hard_limits: HardLimitCheck }>
}

export interface CostInfo {
  cost_profile_supplied: boolean
  cost_optimization_available: boolean
  pareto_available: boolean
  complete_fields: string[]
  reason: string
  [key: string]: unknown
}

export interface DecisionPolicyInfo {
  materiality_risk_reduction: number
  reduced_reliability_inflation: number
  status_rules: Record<string, string>
  envelope_note: string
}

export interface EvidencePackageInfo {
  directory: string
  run_id: string | null
  seeds: Record<string, unknown> | null
  model_specification: Record<string, string> | null
}

export interface RecommendResponse {
  decision: DecisionCategory
  selected_action: string | null
  scenario_mode: DecisionMode
  scenario: ScenarioName | null
  scenarios: ScenarioName[]
  scenario_probabilities: Partial<Record<ScenarioName, number>> | null
  probability_source: string | null
  objective_name: string
  estimated_risk_reduction: number | null
  conservative_lower_bound: number | null
  conservative_upper_bound: number | null
  decision_lower_bound: number | null
  bounds_refer_to_scenario: ScenarioName | null
  n_episodes: number | null
  uncertainty_reliability: Reliability | null
  cost_optimization_available: boolean
  hard_constraints_satisfied: boolean
  model_warnings: ModelWarning[]
  all_model_warnings: ModelWarning[]
  evidence: EvidenceEntry[]
  alternatives: Alternative[]
  action_cells: Record<string, EvidenceCell[]>
  no_intervention: NoInterventionInfo
  cost: CostInfo
  utility: Record<string, unknown>[] | null
  pareto: { available: boolean; note?: string; points: Record<string, unknown>[] }
  hard_constraints: { configured: boolean; n_limits: number; limits: unknown[]; rejected_actions: string[] }
  policy: DecisionPolicyInfo
  abstention_reason: string
  reasoning_trace: string[]
  direct_edge_claimed: boolean
  search_scope: string
  validity_warning: string
  evidence_package: EvidencePackageInfo
}

/** FastAPI validation error item (HTTP 422 from request-model validation). */
export interface ValidationErrorItem {
  type: string
  loc: (string | number)[]
  msg: string
}
