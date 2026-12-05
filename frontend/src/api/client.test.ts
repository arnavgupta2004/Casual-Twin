import { describe, expect, it } from 'vitest'
import { fakeFetch, fx } from '../test/helpers'
import { ApiClient, ApiError, parseErrorDetails } from './client'
import { CausalTwinApi } from './endpoints'

const apiWith = (status: number, body: unknown) => {
  const ff = fakeFetch(() => ({ status, body }))
  return { api: new CausalTwinApi(new ApiClient({ baseUrl: 'http://api.test/', fetchImpl: ff.impl })), calls: ff.calls }
}

describe('API client', () => {
  it('posts JSON to the exact endpoint and strips a trailing slash from the base URL', async () => {
    const { api, calls } = apiWith(200, fx.knownBlockage)
    const r = await api.recommend({ mode: 'known', scenario: 'COOLING_BLOCKAGE' })
    expect(r.selected_action).toBe('CLEAN_EXCHANGER')
    expect(calls[0]).toEqual({ url: 'http://api.test/api/v1/optimizer/recommend', method: 'POST', body: { mode: 'known', scenario: 'COOLING_BLOCKAGE' } })
  })

  it('maps a 422 with a string detail to a validation error', async () => {
    const { api } = apiWith(422, fx.error422Probabilities)
    const err = await api.recommend({ mode: 'weighted' }).catch((e: unknown) => e)
    expect(err).toBeInstanceOf(ApiError)
    expect((err as ApiError).kind).toBe('validation')
    expect((err as ApiError).status).toBe(422)
    expect((err as ApiError).details).toEqual(['probabilities sum to 1.1, not 1 (tolerance 1e-06)'])
  })

  it('maps a pydantic 422 list to readable reasons', () => {
    expect(parseErrorDetails(fx.error422Pydantic).details).toEqual(["known mode requires 'scenario'"])
  })

  it('maps a 503 to an unavailable error, keeping the backend message', async () => {
    const { api } = apiWith(503, fx.error503)
    const err = (await api.recommend({ mode: 'known', scenario: 'BEARING_WEAR' }).catch((e: unknown) => e)) as ApiError
    expect(err.kind).toBe('unavailable')
    expect(err.errorType).toBe('optimizer_unavailable')
    expect(err.details[0]).toMatch(/optimization package not found/)
  })

  it('maps a refused connection to a network error, never to data', async () => {
    const api = new CausalTwinApi(new ApiClient({ baseUrl: 'http://api.test', fetchImpl: () => Promise.reject(new TypeError('Failed to fetch')) }))
    const err = (await api.health().catch((e: unknown) => e)) as ApiError
    expect(err.kind).toBe('network')
    expect(err.status).toBeNull()
  })
})
