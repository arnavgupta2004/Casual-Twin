import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import App from './App'
import { MODEL_NOTICE } from './components/layout/ModelNotice'
import { backend, fx, renderWithApi } from './test/helpers'

async function runKnownBlockage(user: ReturnType<typeof userEvent.setup>) {
  await user.click(screen.getByRole('link', { name: 'Decision Console' }))
  await user.click(screen.getByRole('radio', { name: 'Cooling blockage' }))
  await user.click(screen.getByRole('button', { name: 'Run recommendation' }))
}

describe('App', () => {
  it('shows the header, live API status and the scientific-model notice', async () => {
    renderWithApi(<App />)
    expect(screen.getByText('Industrial Compressor Cooling Loop')).toBeInTheDocument()
    expect(screen.getByText('Synthetic Digital Twin')).toBeInTheDocument()
    expect(screen.getAllByText(MODEL_NOTICE, { exact: false }).length).toBeGreaterThan(0)
    expect(await screen.findByText('API online · v0.1.0')).toBeInTheDocument()
    expect(screen.getByText('Evidence package loaded')).toBeInTheDocument()
    expect(screen.getByText('Nothing decided yet')).toBeInTheDocument()
  })

  it('sends the known-mode request and renders the API response', async () => {
    const user = userEvent.setup()
    const { calls } = renderWithApi(<App />)
    await screen.findByText('API online · v0.1.0')
    await runKnownBlockage(user)
    expect(await screen.findByTestId('selected-action')).toHaveTextContent('Clean heat exchanger')
    const post = calls.find((c) => c.url.endsWith('/recommend'))
    expect(post?.method).toBe('POST')
    expect(post?.body).toEqual({ mode: 'known', scenario: 'COOLING_BLOCKAGE' })
    expect(screen.getByTestId('alternatives-table')).toBeInTheDocument()
    expect(screen.getByTestId('reasoning-trace')).toBeInTheDocument()
  })

  it('renders HTTP 422 reasons and shows no result', async () => {
    const user = userEvent.setup()
    renderWithApi(<App />, backend(() => ({ status: 422, body: fx.error422Pydantic })))
    await screen.findByText('API online · v0.1.0')
    await runKnownBlockage(user)
    expect(await screen.findByText('Request rejected (HTTP 422)')).toBeInTheDocument()
    expect(screen.getByTestId('validation-details')).toHaveTextContent("known mode requires 'scenario'")
    expect(screen.queryByTestId('selected-action')).not.toBeInTheDocument()
  })

  it('renders HTTP 503 and clears a previous result instead of showing it as current', async () => {
    const user = userEvent.setup()
    let fail = false
    renderWithApi(<App />, backend(() => (fail ? { status: 503, body: fx.error503 } : { status: 200, body: fx.knownBlockage })))
    await screen.findByText('API online · v0.1.0')
    await runKnownBlockage(user)
    expect(await screen.findByTestId('selected-action')).toBeInTheDocument()
    fail = true
    await user.click(screen.getByRole('button', { name: 'Run recommendation' }))
    expect(await screen.findByText('Evidence package unavailable (HTTP 503)')).toBeInTheDocument()
    expect(screen.queryByTestId('selected-action')).not.toBeInTheDocument()
  })

  it('reports an unreachable API without substituting data', async () => {
    renderWithApi(<App />, () => { throw new TypeError('Failed to fetch') })
    expect(await screen.findByText('API unreachable')).toBeInTheDocument()
    expect(screen.getByText('Scenario catalogue unavailable: the API could not be reached.')).toBeInTheDocument()
  })

  it('methodology page works without the API', async () => {
    const user = userEvent.setup()
    renderWithApi(<App />, () => { throw new TypeError('Failed to fetch') })
    await user.click(screen.getByRole('link', { name: 'Evidence & Methodology' }))
    expect(screen.getByText('What CausalTwin Does Not Claim')).toBeInTheDocument()
    const items = screen.getByTestId('not-claimed').querySelectorAll('li')
    expect(items).toHaveLength(5)
    expect(screen.getByText('It does not certify industrial safety.')).toBeInTheDocument()
    expect(screen.getByText('PHASE 4')).toBeInTheDocument()
  })

  it('overview reflects the decision after a run', async () => {
    const user = userEvent.setup()
    renderWithApi(<App />)
    await screen.findByText('API online · v0.1.0')
    await runKnownBlockage(user)
    await screen.findByTestId('selected-action')
    await user.click(screen.getByRole('link', { name: 'Overview' }))
    await waitFor(() => expect(screen.getByText('Open console')).toBeInTheDocument())
    expect(document.querySelector('[data-component="exchanger"]')).toHaveAttribute('data-fault', 'true')
    expect(document.querySelector('[data-component="exchanger"]')).toHaveAttribute('data-action', 'true')
  })
})
