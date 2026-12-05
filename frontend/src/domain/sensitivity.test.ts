import { describe, expect, it } from 'vitest'
import { fx } from '../test/helpers'
import { compareDecisions } from './sensitivity'

describe('policy sensitivity comparison', () => {
  it('reports a stable decision when selection and category are unchanged', () => {
    const c = compareDecisions(fx.knownBlockage, fx.knownBlockageModified)
    expect(c.stable).toBe(true)
    expect(c.defaultSelected).toBe('CLEAN_EXCHANGER')
    expect(c.modifiedPolicy.materiality_risk_reduction).toBe(0.2)
    expect(c.modifiedPolicy.reduced_reliability_inflation).toBe(4)
    expect(c.rows).toHaveLength(fx.knownBlockage.alternatives.length)
  })

  it('detects a change of selection and decision', () => {
    const c = compareDecisions(fx.knownPump, fx.knownPumpMateriality)
    expect(c.stable).toBe(false)
    expect(c.selectionChanged).toBe(true)
    expect(c.defaultDecision).toBe('CONDITIONAL_RECOMMENDATION')
    expect(c.modifiedDecision).toBe('ABSTAIN')
    expect(c.modifiedSelected).toBeNull()
    expect(c.statusChanges).toBeGreaterThan(0)
  })

  it('computes lower-bound deltas from the API objectives', () => {
    const c = compareDecisions(fx.knownBlockage, fx.knownBlockageModified)
    for (const row of c.rows) {
      const a = fx.knownBlockage.alternatives.find((x) => x.action_id === row.action_id)
      const b = fx.knownBlockageModified.alternatives.find((x) => x.action_id === row.action_id)
      expect(row.objectiveDelta).toBeCloseTo((b?.objective ?? 0) - (a?.objective ?? 0), 12)
    }
  })
})
