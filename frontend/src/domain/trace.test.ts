import { describe, expect, it } from 'vitest'
import { fx } from '../test/helpers'
import { classifyLine, groupTrace } from './trace'

describe('reasoning trace grouping', () => {
  it('keeps every backend line verbatim and in order', () => {
    for (const r of [fx.knownBlockage, fx.robust, fx.weighted, fx.knownNormal, fx.knownPumpMateriality]) {
      const stages = groupTrace(r.reasoning_trace)
      expect(stages.flatMap((s) => s.lines.map((l) => l.text))).toEqual(r.reasoning_trace)
    }
  })

  it('recognises the stages produced by the backend', () => {
    const kinds = groupTrace(fx.knownBlockage.reasoning_trace).map((s) => s.kind)
    expect(kinds).toEqual([
      'request', 'candidates', 'evidence_basis', 'selected_evidence', 'alternatives', 'hard_limits', 'costs', 'decision',
      'causal_claim', 'validity',
    ])
  })

  it('parses action and status from alternative lines', () => {
    const c = classifyLine('COOLANT_COMMAND_100: REJECTED_HARMFUL — conservative upper bound … (objective -0.2273)')
    expect(c).toEqual({ kind: 'alternatives', actionId: 'COOLANT_COMMAND_100', status: 'REJECTED_HARMFUL' })
  })

  it('never drops an unknown line', () => {
    const stages = groupTrace(['Mode: known.', 'something new from a future backend'])
    expect(stages[1]?.kind).toBe('other')
  })
})
