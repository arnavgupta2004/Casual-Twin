/** Read-only selectors over a RecommendResponse. They only pick and group fields the API returned. */

import { splitFlags } from './meta'
import type { EvidenceCell, EvidenceEntry, PrimaryEvidence, RecommendResponse, ScenarioName, SupplementaryEvidence } from './types'
import { NO_INTERVENTION } from './types'

export function isPrimary(e: EvidenceEntry): e is PrimaryEvidence {
  return typeof (e as PrimaryEvidence).scenario === 'string' && typeof (e as PrimaryEvidence).action_id === 'string'
}

export function primaryEvidence(r: RecommendResponse): PrimaryEvidence[] {
  return r.evidence.filter(isPrimary)
}

export function supplementaryEvidence(r: RecommendResponse): SupplementaryEvidence[] {
  return r.evidence.filter((e): e is SupplementaryEvidence => !isPrimary(e))
}

/** Scenarios the decision was made over (known → one, robust/weighted → the listed set). */
export function scenariosInPlay(r: RecommendResponse): ScenarioName[] {
  if (r.scenarios.length) return r.scenarios
  return r.scenario ? [r.scenario] : []
}

/** Evidence cells for one action, restricted to the scenarios in play. */
export function cellsFor(r: RecommendResponse, actionId: string): EvidenceCell[] {
  const inPlay = new Set<string>(scenariosInPlay(r))
  const cells = r.action_cells?.[actionId]
  if (cells) return cells.filter((c) => inPlay.has(c.scenario))
  // older responses without action_cells: only the selected action's evidence is available
  return primaryEvidence(r).filter((e) => e.action_id === actionId && inPlay.has(e.scenario))
}

const RELIABILITY_ORDER = ['INSUFFICIENT_SAMPLE', 'CONFIRMATION_REQUIRED', 'REDUCED_RELIABILITY', 'HIGHER_RELIABILITY']

/** Weakest reliability class among the cells (null when there are none). */
export function weakestReliability(cells: EvidenceCell[]): string | null {
  let best: string | null = null
  for (const c of cells) {
    if (best === null || RELIABILITY_ORDER.indexOf(c.reliability) < RELIABILITY_ORDER.indexOf(best)) best = c.reliability
  }
  return best
}

export function flagsByScenario(cells: EvidenceCell[]): Map<string, ScenarioName[]> {
  const out = new Map<string, ScenarioName[]>()
  for (const c of cells) {
    for (const f of splitFlags(c.reliability_flags)) {
      const list = out.get(f) ?? []
      list.push(c.scenario)
      out.set(f, list)
    }
  }
  return out
}

/** Whether the response recommends taking a tested action (as opposed to no action / abstain). */
export function hasActionSelection(r: RecommendResponse): boolean {
  return r.selected_action !== null && r.selected_action !== NO_INTERVENTION
}
