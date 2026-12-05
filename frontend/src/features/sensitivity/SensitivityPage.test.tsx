import { fireEvent, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { describe, expect, it } from 'vitest'
import { EMPTY_CONFIG, type DecisionConfig } from '../../domain/request'
import type { SystemStatus } from '../../hooks/useSystemStatus'
import { backend, fx, renderWithApi } from '../../test/helpers'
import { SensitivityPage } from './SensitivityPage'

const status: SystemStatus = {
  conn: 'online', health: fx.health, actions: fx.actions, scenarios: fx.scenarios, checkedAt: null, error: null, refresh: () => {},
}

function Harness() {
  const [c, setC] = useState<DecisionConfig>({ ...EMPTY_CONFIG, knownScenario: 'PUMP_DEGRADATION' })
  return <SensitivityPage config={c} onConfigChange={setC} status={status} />
}

describe('policy sensitivity sandbox', () => {
  it('is labelled as a policy experiment', () => {
    renderWithApi(<Harness />)
    expect(screen.getByText('Policy experiment — not evidence')).toBeInTheDocument()
  })

  it('sends a default request and a request with the overrides, then compares them', async () => {
    const user = userEvent.setup()
    const { calls } = renderWithApi(<Harness />, backend((call) => ({
      status: 200,
      body: (call.body as Record<string, unknown>).materiality_risk_reduction === undefined ? fx.knownPump : fx.knownPumpMateriality,
    })))
    fireEvent.change(screen.getByRole('spinbutton', { name: 'Materiality threshold' }), { target: { value: '0.05' } })
    await user.click(screen.getByRole('button', { name: 'Compare default vs modified policy' }))
    expect(await screen.findByTestId('stability-verdict')).toHaveTextContent('Decision changes under this policy change')
    const bodies = calls.filter((c) => c.url.endsWith('/recommend')).map((c) => c.body)
    expect(bodies).toEqual([
      { mode: 'known', scenario: 'PUMP_DEGRADATION' },
      { mode: 'known', scenario: 'PUMP_DEGRADATION', materiality_risk_reduction: 0.05, reduced_reliability_inflation: 2 },
    ])
    expect(screen.getByText('no action (abstained)')).toBeInTheDocument()
  })

  it('reports stability when the decision does not change', async () => {
    const user = userEvent.setup()
    renderWithApi(<Harness />, backend((call) => ({
      status: 200,
      body: (call.body as Record<string, unknown>).materiality_risk_reduction === undefined ? fx.knownBlockage : fx.knownBlockageModified,
    })))
    fireEvent.change(screen.getByRole('spinbutton', { name: 'Reduced-reliability inflation' }), { target: { value: '4' } })
    await user.click(screen.getByRole('button', { name: 'Compare default vs modified policy' }))
    expect(await screen.findByTestId('stability-verdict')).toHaveTextContent('Decision is stable under this policy change')
  })

  it('blocks out-of-range values and resets to defaults', async () => {
    const user = userEvent.setup()
    renderWithApi(<Harness />)
    const k = screen.getByRole('spinbutton', { name: 'Reduced-reliability inflation' })
    fireEvent.change(k, { target: { value: '0.5' } })
    expect(screen.getByRole('button', { name: 'Compare default vs modified policy' })).toBeDisabled()
    await user.click(screen.getByRole('button', { name: 'Reset to defaults' }))
    expect(k).toHaveValue(2)
    expect(screen.getByRole('spinbutton', { name: 'Materiality threshold' })).toHaveValue(0.01)
  })
})
