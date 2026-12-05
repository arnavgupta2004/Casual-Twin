import { useState } from 'react'
import { ErrorBoundary } from './components/layout/ErrorBoundary'
import { Header } from './components/layout/Header'
import { ModelNotice } from './components/layout/ModelNotice'
import { Nav } from './components/layout/Nav'
import { useHashRoute } from './components/layout/routes'
import { buildRecommendRequest, EMPTY_CONFIG, validateConfig, type DecisionConfig } from './domain/request'
import { DecisionConsole } from './features/results/DecisionConsole'
import { MethodologyPage } from './features/methodology/MethodologyPage'
import { OverviewPage } from './features/overview/OverviewPage'
import { SensitivityPage } from './features/sensitivity/SensitivityPage'
import { TelemetryPage } from './features/telemetry/TelemetryPage'
import { useApi } from './hooks/useApi'
import { useRecommendation } from './hooks/useRecommendation'
import { useSystemStatus } from './hooks/useSystemStatus'

export default function App() {
  const api = useApi()
  const status = useSystemStatus()
  const rec = useRecommendation()
  const [config, setConfig] = useState<DecisionConfig>(EMPTY_CONFIG)
  const [page, go] = useHashRoute()

  const submit = () => {
    if (!validateConfig(config).valid) return
    void rec.run(buildRecommendRequest(config))
  }

  return (
    <div className="flex min-h-screen flex-col">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-3 focus:top-3 focus:z-50 focus:rounded focus:bg-ink-800 focus:px-3 focus:py-2">
        Skip to content
      </a>
      <Header status={status} apiBase={api.baseUrl} />
      <Nav page={page} onNavigate={go} />
      <main id="main" className="mx-auto w-full max-w-[1440px] flex-1 space-y-5 px-3 py-5 sm:px-5">
        <ModelNotice />
        {page === 'overview' && (
          <ErrorBoundary label="overview">
            <OverviewPage status={status} config={config} rec={rec} onOpenConsole={() => go('console')} />
          </ErrorBoundary>
        )}
        {page === 'console' && (
          <ErrorBoundary label="decision console">
            <DecisionConsole status={status} config={config} onConfigChange={setConfig} onSubmit={submit} rec={rec} />
          </ErrorBoundary>
        )}
        {page === 'sensitivity' && (
          <ErrorBoundary label="policy sandbox">
            <SensitivityPage config={config} onConfigChange={setConfig} status={status} />
          </ErrorBoundary>
        )}
        {page === 'telemetry' && (
          <ErrorBoundary label="telemetry">
            <TelemetryPage status={status} />
          </ErrorBoundary>
        )}
        {page === 'methodology' && (
          <ErrorBoundary label="methodology">
            <MethodologyPage />
          </ErrorBoundary>
        )}
      </main>
      <footer className="border-t border-ink-700 px-5 py-4">
        <div className="mx-auto max-w-[1440px] space-y-1">
          <ModelNotice compact />
          <p className="text-[11px] text-fg-subtle">
            CausalTwin · Phase 5 operator console · API {api.baseUrl}
            {status.checkedAt && <> · status last checked {status.checkedAt.toLocaleTimeString()}</>}
          </p>
        </div>
      </footer>
    </div>
  )
}
