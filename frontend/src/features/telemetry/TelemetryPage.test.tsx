import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { SystemStatus } from '../../hooks/useSystemStatus'
import { fx, renderWithApi } from '../../test/helpers'
import { TelemetryPage } from './TelemetryPage'

const status: SystemStatus = {
  conn: 'online', health: fx.health, actions: fx.actions, scenarios: fx.scenarios, checkedAt: null, error: null, refresh: () => {},
}

describe('telemetry page', () => {
  it('requests one synthetic episode and charts the seven series with units', async () => {
    const user = userEvent.setup()
    const { calls } = renderWithApi(<TelemetryPage status={status} />)
    expect(screen.getByText('Synthetic telemetry')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Generate' }))
    expect(await screen.findByTestId('series-outlet_temperature')).toHaveTextContent('°C')
    expect(screen.getByTestId('series-coolant_pressure')).toHaveTextContent('bar')
    expect(screen.getAllByTestId(/^series-/)).toHaveLength(7)
    expect(calls.find((c) => c.url.endsWith('/generate'))?.body).toEqual({
      scenarios: ['COOLING_BLOCKAGE'], n_episodes_per_scenario: 1, n_steps: 720, seed: 7, view: 'observed', include_telemetry: true,
    })
  })
})
