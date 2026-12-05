/**
 * Policy sensitivity: compare two backend decisions for the same scenario
 * configuration (default policy vs operator-modified policy). This is a policy
 * experiment on the same evidence package, not new evidence.
 */

import type { DecisionCategory, RecommendResponse } from './types'

export interface ActionDelta {
  action_id: string
  defaultRank: number | null
  modifiedRank: number | null
  defaultStatus: string | null
  modifiedStatus: string | null
  defaultObjective: number | null
  modifiedObjective: number | null
  statusChanged: boolean
  rankChanged: boolean
  objectiveDelta: number | null
}

export interface SensitivityComparison {
  defaultDecision: DecisionCategory
  modifiedDecision: DecisionCategory
  defaultSelected: string | null
  modifiedSelected: string | null
  selectionChanged: boolean
  decisionChanged: boolean
  /** stable = same selected action and same decision category */
  stable: boolean
  rows: ActionDelta[]
  statusChanges: number
  rankChanges: number
  defaultPolicy: { materiality_risk_reduction: number; reduced_reliability_inflation: number }
  modifiedPolicy: { materiality_risk_reduction: number; reduced_reliability_inflation: number }
}

export function compareDecisions(base: RecommendResponse, modified: RecommendResponse): SensitivityComparison {
  const rankOf = (r: RecommendResponse) => new Map(r.alternatives.map((a, i) => [a.action_id, { rank: i + 1, a }]))
  const b = rankOf(base)
  const m = rankOf(modified)
  const ids = Array.from(new Set([...b.keys(), ...m.keys()]))
  const rows: ActionDelta[] = ids.map((id) => {
    const x = b.get(id)
    const y = m.get(id)
    const dObj = x && y ? y.a.objective - x.a.objective : null
    return {
      action_id: id,
      defaultRank: x?.rank ?? null,
      modifiedRank: y?.rank ?? null,
      defaultStatus: x?.a.status ?? null,
      modifiedStatus: y?.a.status ?? null,
      defaultObjective: x?.a.objective ?? null,
      modifiedObjective: y?.a.objective ?? null,
      statusChanged: (x?.a.status ?? null) !== (y?.a.status ?? null),
      rankChanged: (x?.rank ?? null) !== (y?.rank ?? null),
      objectiveDelta: dObj,
    }
  })
  rows.sort((p, q) => (p.defaultRank ?? 99) - (q.defaultRank ?? 99))
  const selectionChanged = base.selected_action !== modified.selected_action
  const decisionChanged = base.decision !== modified.decision
  const pick = (r: RecommendResponse) => ({
    materiality_risk_reduction: r.policy.materiality_risk_reduction,
    reduced_reliability_inflation: r.policy.reduced_reliability_inflation,
  })
  return {
    defaultDecision: base.decision,
    modifiedDecision: modified.decision,
    defaultSelected: base.selected_action,
    modifiedSelected: modified.selected_action,
    selectionChanged,
    decisionChanged,
    stable: !selectionChanged && !decisionChanged,
    rows,
    statusChanges: rows.filter((r) => r.statusChanged).length,
    rankChanges: rows.filter((r) => r.rankChanged).length,
    defaultPolicy: pick(base),
    modifiedPolicy: pick(modified),
  }
}
