import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { fx } from '../../test/helpers'
import { AlternativesTable } from './AlternativesTable'
import { DecisionSummary } from './DecisionSummary'
import { ReasoningTrace } from './ReasoningTrace'
import { RiskComparisonChart } from './RiskComparisonChart'
import { WarningsPanel } from './WarningsPanel'

describe('decision summary', () => {
  it('renders a conditional recommendation from the API response', () => {
    render(<DecisionSummary r={fx.knownBlockage} />)
    expect(screen.getByText('Conditional recommendation')).toBeInTheDocument()
    expect(screen.getByTestId('selected-action')).toHaveTextContent('Clean heat exchanger')
    expect(screen.getByText('+0.4216')).toBeInTheDocument() // estimated ARR, not a percentage
    expect(screen.getByText('+0.3851')).toBeInTheDocument() // decision lower bound
    expect(screen.getByText('400')).toBeInTheDocument()
    expect(screen.getByText('confirmation')).toBeInTheDocument()
    expect(screen.getByText('Reduced')).toBeInTheDocument()
    expect(screen.queryByText(/%$/)).not.toBeInTheDocument()
  })

  it('labels robust results by their worst-case scenario', () => {
    render(<DecisionSummary r={fx.robust} />)
    expect(screen.getByText('Worst-case ARR')).toBeInTheDocument()
    expect(screen.getByText('Worst-case decision lower bound')).toBeInTheDocument()
    expect(screen.getByText('Pump degradation')).toBeInTheDocument()
  })

  it('renders NO_ACTION_SUPPORTED without inventing bounds', () => {
    render(<DecisionSummary r={fx.knownNormal} />)
    expect(screen.getByText('No action supported')).toBeInTheDocument()
    expect(screen.getByTestId('selected-action')).toHaveTextContent('No intervention')
    expect(screen.getByText(fx.knownNormal.abstention_reason)).toBeInTheDocument()
    expect(screen.queryByText('Decision lower bound')).not.toBeInTheDocument()
  })

  it('renders ABSTAIN with selected_action null', () => {
    render(<DecisionSummary r={fx.knownPumpMateriality} />)
    expect(screen.getByText('Abstain')).toBeInTheDocument()
    expect(screen.getByTestId('selected-action')).toHaveTextContent('No action selected')
    expect(screen.getByText('Why the engine abstained')).toBeInTheDocument()
  })
})

describe('alternatives table', () => {
  it('lists every tested action plus the no-intervention baseline', () => {
    render(<AlternativesTable r={fx.knownBlockage} />)
    for (const a of fx.knownBlockage.alternatives) expect(screen.getByTestId(`alt-row-${a.action_id}`)).toBeInTheDocument()
    const baseline = screen.getByTestId('alt-row-NO_INTERVENTION')
    expect(within(baseline).getByText('Baseline option')).toBeInTheDocument()
  })

  it('renders harmful actions distinctly from low-benefit ones', () => {
    render(<AlternativesTable r={fx.knownBlockage} />)
    const harmful = screen.getByTestId('alt-row-COOLANT_COMMAND_100')
    expect(harmful).toHaveAttribute('data-status', 'REJECTED_HARMFUL')
    expect(within(harmful).getByText('Rejected · harmful')).toBeInTheDocument()
    expect(within(harmful).getByTestId('harmful-in')).toHaveTextContent('Cooling blockage')
    const negligible = screen.getByTestId('alt-row-REPLACE_BEARING')
    expect(within(negligible).getByText('Negligible')).toBeInTheDocument()
    expect(within(negligible).queryByTestId('harmful-in')).not.toBeInTheDocument()
  })

  it('sorts by decision lower bound and expands per-scenario evidence', async () => {
    const user = userEvent.setup()
    render(<AlternativesTable r={fx.robust} />)
    await user.click(screen.getByRole('button', { name: /Decision LB/ }))
    let rows = screen.getAllByTestId(/^alt-row-/)
    expect(rows[0]).toHaveAttribute('data-testid', 'alt-row-CLEAN_EXCHANGER')
    await user.click(screen.getByRole('button', { name: /Decision LB/ }))
    rows = screen.getAllByTestId(/^alt-row-/)
    expect(rows[0]).toHaveAttribute('data-testid', 'alt-row-COOLANT_COMMAND_100')

    await user.click(screen.getByRole('button', { name: /Clean heat exchanger/ }))
    expect(screen.getByText('Interval (shared axis)')).toBeInTheDocument()
    expect(screen.getAllByText(/confirmation · 9191/).length).toBe(2)
  })
})

describe('risk comparison chart', () => {
  it('shows baseline and intervened risk from the evidence cells', () => {
    render(<RiskComparisonChart r={fx.knownBlockage} />)
    expect(screen.getByText('Synthetic-model failure-risk estimate')).toBeInTheDocument()
    expect(screen.getByText('0.4332')).toBeInTheDocument()
    expect(screen.getByText('0.0117')).toBeInTheDocument()
    expect(screen.getByText(/It is not a percentage/)).toBeInTheDocument()
  })
})

describe('warnings panel', () => {
  it('separates statistical flags, model-reference warnings and hard constraints', async () => {
    const user = userEvent.setup()
    render(<WarningsPanel r={fx.knownBlockage} />)
    expect(screen.getByText('Statistical uncertainty')).toBeInTheDocument()
    expect(screen.getByText('Documented scenario under-coverage')).toBeInTheDocument()
    expect(screen.getByText('Model-reference warnings')).toBeInTheDocument()
    expect(screen.getByTestId('no-hard-limits')).toHaveTextContent('No operator hard limits were supplied')

    await user.click(screen.getByText(/warnings for other tested actions/))
    const warnings = screen.getAllByTestId('model-warning')
    expect(warnings).toHaveLength(fx.knownBlockage.all_model_warnings.length)
    const pressure = warnings.find((w) => w.textContent?.includes('coolant_pressure'))
    expect(pressure).toBeDefined()
    expect(pressure).toHaveTextContent('Coolant pressure beyond the synthetic risk model’s reference level')
    expect(pressure).toHaveTextContent('3 bar')
    expect(pressure).toHaveTextContent('This is a model reference, not a certified safety limit.')
  })
})

describe('reasoning trace', () => {
  it('shows backend lines verbatim with structured evidence', async () => {
    const user = userEvent.setup()
    render(<ReasoningTrace r={fx.knownBlockage} />)
    await user.click(screen.getByRole('button', { name: 'Expand all' }))
    for (const line of fx.knownBlockage.reasoning_trace) expect(screen.getAllByText(line).length).toBeGreaterThan(0)
    expect(screen.getByText('400 paired episodes')).toBeInTheDocument()
    expect(screen.getByText('confirmation · 9191')).toBeInTheDocument()
    expect(screen.getAllByText('No-intervention comparison').length).toBe(1)
  })
})
