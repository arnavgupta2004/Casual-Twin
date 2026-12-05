/**
 * Groups the backend's `reasoning_trace` into display stages.
 *
 * The text of every line is shown verbatim; grouping only uses each line's
 * fixed prefix (see backend/causaltwin/optimization/explanation.py). Lines that
 * match no known prefix are kept in their own stage, so nothing is dropped.
 */

export type TraceStageKind =
  | 'request'
  | 'candidates'
  | 'evidence_basis'
  | 'selected_evidence'
  | 'alternatives'
  | 'model_warnings'
  | 'hard_limits'
  | 'costs'
  | 'decision'
  | 'causal_claim'
  | 'validity'
  | 'other'

export interface TraceLine {
  index: number
  text: string
  /** action id when the line is about one alternative ("REPLACE_PUMP: POSSIBLE_BENEFIT — …") */
  actionId?: string
  /** action status parsed from an alternative line */
  status?: string
}

export interface TraceStage {
  kind: TraceStageKind
  title: string
  lines: TraceLine[]
}

export const STAGE_TITLE: Record<TraceStageKind, string> = {
  request: 'Scenario request validated',
  candidates: 'Candidate actions defined',
  evidence_basis: 'Intervention evidence basis',
  selected_evidence: 'Selected-action evidence assessed',
  alternatives: 'Alternatives evaluated and ranked',
  model_warnings: 'Model-reference warnings',
  hard_limits: 'Operator hard limits',
  costs: 'Cost information',
  decision: 'Final decision',
  causal_claim: 'Causal claim scope',
  validity: 'Validity statement',
  other: 'Additional note',
}

const ALTERNATIVE_LINE = /^([A-Z][A-Z0-9_]+): ([A-Z_]+) — /

export function classifyLine(text: string): { kind: TraceStageKind; actionId?: string; status?: string } {
  if (text.startsWith('Mode:')) return { kind: 'request' }
  if (text.startsWith('Candidates:')) return { kind: 'candidates' }
  if (text.startsWith('Primary evidence:')) return { kind: 'evidence_basis' }
  if (text.startsWith('Selected-action evidence:') || text.startsWith('Worst case for ') ||
    text.startsWith('Expected risk reduction') || text.startsWith('Caution:')) {
    return { kind: 'selected_evidence' }
  }
  if (text.startsWith('Model warning for')) return { kind: 'model_warnings' }
  if (text.startsWith('Hard limits:')) return { kind: 'hard_limits' }
  if (text.startsWith('Costs:')) return { kind: 'costs' }
  if (text.startsWith('Decision ')) return { kind: 'decision' }
  if (text.startsWith('Causal claim:')) return { kind: 'causal_claim' }
  if (text.startsWith('Validity:')) return { kind: 'validity' }
  const m = ALTERNATIVE_LINE.exec(text)
  if (m) return { kind: 'alternatives', actionId: m[1], status: m[2] }
  return { kind: 'other' }
}

/** Consecutive lines of the same kind form one stage; order follows the trace. */
export function groupTrace(trace: string[]): TraceStage[] {
  const stages: TraceStage[] = []
  trace.forEach((text, index) => {
    const c = classifyLine(text)
    const line: TraceLine = { index, text, actionId: c.actionId, status: c.status }
    const last = stages[stages.length - 1]
    if (last && last.kind === c.kind) last.lines.push(line)
    else stages.push({ kind: c.kind, title: STAGE_TITLE[c.kind], lines: [line] })
  })
  return stages
}
