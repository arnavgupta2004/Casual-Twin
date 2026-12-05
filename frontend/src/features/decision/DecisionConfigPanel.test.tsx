import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { describe, expect, it, vi } from 'vitest'
import { EMPTY_CONFIG, type DecisionConfig } from '../../domain/request'
import { DecisionConfigPanel } from './DecisionConfigPanel'

function Harness({ onSubmit, initial = EMPTY_CONFIG }: { onSubmit: (c: DecisionConfig) => void; initial?: DecisionConfig }) {
  const [c, setC] = useState(initial)
  return <DecisionConfigPanel config={c} onChange={setC} onSubmit={() => onSubmit(c)} loading={false} scenarioInfo={null} />
}

const runButton = () => screen.getByRole('button', { name: 'Run recommendation' })

describe('DecisionConfigPanel', () => {
  it('known mode: submission blocked until exactly one scenario is chosen', async () => {
    const user = userEvent.setup()
    const onSubmit = vi.fn()
    render(<Harness onSubmit={onSubmit} />)
    expect(runButton()).toBeDisabled()
    await user.click(screen.getByRole('radio', { name: 'Bearing wear' }))
    await user.click(screen.getByRole('radio', { name: 'Cooling blockage' }))
    expect(runButton()).toBeEnabled()
    await user.click(runButton())
    expect(onSubmit).toHaveBeenCalledWith(expect.objectContaining({ mode: 'known', knownScenario: 'COOLING_BLOCKAGE' }))
  })

  it('robust mode explains maximin and needs two scenarios', async () => {
    const user = userEvent.setup()
    render(<Harness onSubmit={vi.fn()} />)
    await user.click(screen.getByRole('radio', { name: 'Robust (maximin)' }))
    expect(screen.getByText(
      'Robust mode uses a maximin objective: it selects an action by considering its weakest decision lower bound across the selected scenarios.',
    )).toBeInTheDocument()
    await user.click(screen.getByRole('checkbox', { name: 'Cooling blockage' }))
    expect(runButton()).toBeDisabled()
    expect(screen.getByTestId('config-errors')).toHaveTextContent('at least two')
    await user.click(screen.getByRole('checkbox', { name: 'Pump degradation' }))
    expect(runButton()).toBeEnabled()
  })

  it('weighted mode shows a live total, blocks invalid totals and requires a source', async () => {
    const user = userEvent.setup()
    const onSubmit = vi.fn()
    render(<Harness onSubmit={onSubmit} />)
    await user.click(screen.getByRole('radio', { name: 'Probability-weighted' }))
    expect(screen.getByText('Operator-supplied probabilities')).toBeInTheDocument()

    await user.click(screen.getByRole('checkbox', { name: 'Include Cooling blockage' }))
    await user.click(screen.getByRole('checkbox', { name: 'Include Pump degradation' }))
    await user.type(screen.getByRole('textbox', { name: 'Probability of Cooling blockage in percent' }), '60')
    await user.type(screen.getByRole('textbox', { name: 'Probability of Pump degradation in percent' }), '30')
    expect(screen.getByTestId('weights-total')).toHaveTextContent('90.00%')
    expect(runButton()).toBeDisabled()

    const pump = screen.getByRole('textbox', { name: 'Probability of Pump degradation in percent' })
    await user.clear(pump)
    await user.type(pump, '40')
    expect(screen.getByTestId('weights-total')).toHaveTextContent('100.00%')
    expect(runButton()).toBeDisabled() // source still missing
    expect(screen.getByTestId('config-errors')).toHaveTextContent('source')

    await user.type(screen.getByLabelText('Probability source (required)'), 'maintenance log review')
    expect(runButton()).toBeEnabled()
  })

  it('weighted mode never fills in equal weights for unselected or empty scenarios', async () => {
    const user = userEvent.setup()
    render(<Harness onSubmit={vi.fn()} />)
    await user.click(screen.getByRole('radio', { name: 'Probability-weighted' }))
    await user.click(screen.getByRole('checkbox', { name: 'Include Bearing wear' }))
    await user.click(screen.getByRole('checkbox', { name: 'Include Overload condition' }))
    expect(screen.getByRole('textbox', { name: 'Probability of Bearing wear in percent' })).toHaveValue('')
    expect(screen.getByRole('textbox', { name: 'Probability of Normal operation in percent' })).toBeDisabled()
    expect(screen.getByTestId('weights-total')).toHaveTextContent('invalid entry')
    expect(runButton()).toBeDisabled()
  })
})
