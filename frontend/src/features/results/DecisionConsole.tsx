import { ApiErrorView } from '../../components/ui/ApiErrorView'
import { Callout, EmptyState, Panel, Spinner } from '../../components/ui/primitives'
import type { DecisionConfig } from '../../domain/request'
import type { useRecommendation } from '../../hooks/useRecommendation'
import type { SystemStatus } from '../../hooks/useSystemStatus'
import { ErrorBoundary } from '../../components/layout/ErrorBoundary'
import { DecisionConfigPanel } from '../decision/DecisionConfigPanel'
import { AlternativesTable } from './AlternativesTable'
import { DecisionSummary } from './DecisionSummary'
import { ReasoningTrace } from './ReasoningTrace'
import { RiskComparisonChart } from './RiskComparisonChart'
import { WarningsPanel } from './WarningsPanel'

type Rec = ReturnType<typeof useRecommendation>

export function DecisionConsole({ status, config, onConfigChange, onSubmit, rec }: {
  status: SystemStatus
  config: DecisionConfig
  onConfigChange: (c: DecisionConfig) => void
  onSubmit: () => void
  rec: Rec
}) {
  const r = rec.result
  return (
    <div className="grid items-start gap-5 lg:grid-cols-[minmax(320px,400px)_1fr]">
      <div className="space-y-4">
        <DecisionConfigPanel config={config} onChange={onConfigChange} onSubmit={onSubmit} loading={rec.loading}
          scenarioInfo={status.scenarios?.scenarios ?? null} />
        {status.conn === 'online' && status.actions && !status.actions.evidence_package_available && (
          <Callout tone="conditional" title="Evidence package missing">
            The API reports no Phase 4 evidence package. Recommendation requests will return HTTP 503.
          </Callout>
        )}
        {status.conn === 'offline' && (
          <Callout tone="harm" title="API unreachable">
            The backend could not be reached at startup. Requests will fail until it is running.
          </Callout>
        )}
      </div>

      <div className="min-w-0 space-y-5" aria-live="polite" aria-busy={rec.loading}>
        {rec.error != null && <ApiErrorView error={rec.error} context="POST /api/v1/optimizer/recommend" />}
        {rec.loading && !r && (
          <Panel><Spinner label="Evaluating the tested actions against the evidence package…" /></Panel>
        )}
        {!r && !rec.loading && rec.error == null && (
          <EmptyState title="No recommendation yet">
            Configure a scenario mode on the left and run the recommendation. Results appear only after the API responds;
            nothing is pre-filled.
          </EmptyState>
        )}
        {r && (
          <div className={rec.loading ? 'pointer-events-none space-y-5 opacity-50 transition-opacity' : 'space-y-5'}>
            <ErrorBoundary label="decision summary"><DecisionSummary r={r} /></ErrorBoundary>
            <ErrorBoundary label="risk chart"><RiskComparisonChart key={rec.receivedAt?.getTime()} r={r} /></ErrorBoundary>
            <ErrorBoundary label="warnings"><WarningsPanel r={r} /></ErrorBoundary>
            <ErrorBoundary label="alternatives"><AlternativesTable r={r} /></ErrorBoundary>
            <ErrorBoundary label="reasoning trace"><ReasoningTrace key={rec.receivedAt?.getTime()} r={r} /></ErrorBoundary>
          </div>
        )}
      </div>
    </div>
  )
}
