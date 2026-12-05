import { cellsFor, weakestReliability } from './evidence'
import type { EvidenceCell, RecommendResponse } from './types'
import { NO_INTERVENTION } from './types'

export interface TableRow {
  rank: number | null
  action_id: string
  status: string
  arr: number
  objective: number
  reliability: string | null
  harmful: string[]
  possiblyHarmful: string[]
  reason: string
  cells: EvidenceCell[]
  selected: boolean
}

/** Ranked alternatives from the API, plus the no-intervention baseline row (status BASELINE_OPTION, ARR 0). */
export function buildRows(r: RecommendResponse): TableRow[] {
  const rows: TableRow[] = r.alternatives.map((a, i) => {
    const cells = cellsFor(r, a.action_id)
    return {
      rank: i + 1,
      action_id: a.action_id,
      status: a.status,
      arr: a.point_estimate,
      objective: a.objective,
      reliability: weakestReliability(cells),
      harmful: a.harmful_scenarios,
      possiblyHarmful: a.possibly_harmful_scenarios,
      reason: a.rule,
      cells,
      selected: a.action_id === r.selected_action,
    }
  })
  rows.push({
    rank: null,
    action_id: NO_INTERVENTION,
    status: r.no_intervention.status,
    arr: r.no_intervention.risk_reduction,
    objective: r.no_intervention.risk_reduction,
    reliability: null,
    harmful: [],
    possiblyHarmful: [],
    reason: 'Baseline option: keep current operation. Risk reduction is 0 by definition.',
    cells: [],
    selected: r.selected_action === NO_INTERVENTION,
  })
  return rows
}
