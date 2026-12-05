/** Typed endpoint functions. One function per backend route used by the console. */

import type {
  ActionsResponse,
  GenerateRequest,
  GenerateResponse,
  HealthResponse,
  RecommendRequest,
  RecommendResponse,
  ScenariosResponse,
} from '../domain/types'
import { ApiClient } from './client'

export class CausalTwinApi {
  readonly client: ApiClient

  constructor(client: ApiClient = new ApiClient()) {
    this.client = client
  }

  get baseUrl(): string {
    return this.client.baseUrl
  }

  health(signal?: AbortSignal): Promise<HealthResponse> {
    return this.client.get('/health', signal)
  }

  scenarios(signal?: AbortSignal): Promise<ScenariosResponse> {
    return this.client.get('/api/v1/simulator/scenarios', signal)
  }

  generate(req: GenerateRequest, signal?: AbortSignal): Promise<GenerateResponse> {
    return this.client.post('/api/v1/simulator/generate', req, signal)
  }

  actions(signal?: AbortSignal): Promise<ActionsResponse> {
    return this.client.get('/api/v1/optimizer/actions', signal)
  }

  recommend(req: RecommendRequest, signal?: AbortSignal): Promise<RecommendResponse> {
    return this.client.post('/api/v1/optimizer/recommend', req, signal)
  }
}
