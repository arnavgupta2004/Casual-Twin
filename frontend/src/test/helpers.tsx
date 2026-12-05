/**
 * Test helpers. Fixtures in ./fixtures are real responses captured from the running
 * backend (see docs/phase5_frontend.md); nothing in them is hand-made except error_503.json,
 * which reproduces the backend's 503 handler body for a missing evidence package.
 */
import { render } from '@testing-library/react'
import type { ReactElement } from 'react'
import { ApiClient } from '../api/client'
import { CausalTwinApi } from '../api/endpoints'
import type { ActionsResponse, GenerateResponse, HealthResponse, RecommendResponse, ScenariosResponse } from '../domain/types'
import { ApiProvider } from '../hooks/ApiContext'
import actions from './fixtures/actions.json'
import error422Pydantic from './fixtures/error_422_pydantic.json'
import error422Probabilities from './fixtures/error_422_probabilities.json'
import error503 from './fixtures/error_503.json'
import generate from './fixtures/generate_blockage_30.json'
import health from './fixtures/health.json'
import knownBlockage from './fixtures/recommend_known_blockage.json'
import knownBlockageModified from './fixtures/recommend_known_blockage_modified.json'
import knownNormal from './fixtures/recommend_known_normal.json'
import knownPump from './fixtures/recommend_known_pump.json'
import knownPumpMateriality from './fixtures/recommend_known_pump_materiality_005.json'
import robust from './fixtures/recommend_robust.json'
import weighted from './fixtures/recommend_weighted.json'
import scenarios from './fixtures/scenarios.json'

const rec = (x: unknown) => x as RecommendResponse

export const fx = {
  health: health as HealthResponse,
  actions: actions as ActionsResponse,
  scenarios: scenarios as unknown as ScenariosResponse,
  generate: generate as unknown as GenerateResponse,
  knownBlockage: rec(knownBlockage),
  knownBlockageModified: rec(knownBlockageModified),
  knownNormal: rec(knownNormal),
  knownPump: rec(knownPump),
  knownPumpMateriality: rec(knownPumpMateriality),
  robust: rec(robust),
  weighted: rec(weighted),
  error422Pydantic,
  error422Probabilities,
  error503,
}

export interface Call {
  url: string
  method: string
  body: unknown
}

type Handler = (call: Call) => { status: number; body: unknown } | Promise<{ status: number; body: unknown }>

/** A fetch replacement that records calls and answers from a handler. */
export function fakeFetch(handler: Handler) {
  const calls: Call[] = []
  const impl = async (input: string, init?: RequestInit): Promise<Response> => {
    const call: Call = {
      url: input,
      method: init?.method ?? 'GET',
      body: typeof init?.body === 'string' ? JSON.parse(init.body) : undefined,
    }
    calls.push(call)
    const { status, body } = await handler(call)
    return new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } })
  }
  return { impl, calls }
}

/** Default handler: the status endpoints succeed with captured fixtures; recommend uses `recommend`. */
export function backend(recommend: Handler = () => ({ status: 200, body: fx.knownBlockage })): Handler {
  return (call) => {
    if (call.url.endsWith('/health')) return { status: 200, body: fx.health }
    if (call.url.endsWith('/api/v1/optimizer/actions')) return { status: 200, body: fx.actions }
    if (call.url.endsWith('/api/v1/simulator/scenarios')) return { status: 200, body: fx.scenarios }
    if (call.url.endsWith('/api/v1/simulator/generate')) return { status: 200, body: fx.generate }
    if (call.url.endsWith('/api/v1/optimizer/recommend')) return recommend(call)
    return { status: 404, body: { detail: 'Not Found' } }
  }
}

export function renderWithApi(ui: ReactElement, handler: Handler = backend()) {
  const ff = fakeFetch(handler)
  const api = new CausalTwinApi(new ApiClient({ baseUrl: 'http://api.test', fetchImpl: ff.impl }))
  const utils = render(<ApiProvider api={api}>{ui}</ApiProvider>)
  return { ...utils, calls: ff.calls, api }
}
