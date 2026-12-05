import { ApiError } from '../../api/client'
import { Callout } from './primitives'

/** Renders an API failure explicitly. Never substitutes cached or sample results. */
export function ApiErrorView({ error, context }: { error: unknown; context?: string }) {
  if (error instanceof ApiError) {
    if (error.kind === 'validation') {
      return (
        <Callout tone="harm" title="Request rejected (HTTP 422)">
          <p>The backend validated the request and refused it{context ? ` (${context})` : ''}:</p>
          <ul className="mt-1 list-disc space-y-0.5 pl-5" data-testid="validation-details">
            {(error.details.length ? error.details : [error.message]).map((d, i) => <li key={i} className="font-mono text-[12px] text-fg">{d}</li>)}
          </ul>
        </Callout>
      )
    }
    if (error.kind === 'unavailable') {
      return (
        <Callout tone="conditional" title="Evidence package unavailable (HTTP 503)">
          <p>
            The API is running but has no valid Phase 4 optimization package, so it cannot produce recommendations.
            Generate one with <code className="font-mono text-fg">python scripts/run_optimizer.py</code> or point
            <code className="font-mono text-fg"> CAUSALTWIN_OPTIMIZATION_PACKAGE_DIR</code> at a valid package.
          </p>
          {error.details[0] && <p className="mt-1 font-mono text-[11.5px] text-fg-subtle">{error.details[0]}</p>}
        </Callout>
      )
    }
    if (error.kind === 'network') {
      return (
        <Callout tone="harm" title="API unreachable">
          <p>{error.message} No results are shown because none were received. Start the backend with
            <code className="font-mono text-fg"> scripts/run_demo.sh</code> or
            <code className="font-mono text-fg"> uvicorn app.main:app --port 8000</code>.</p>
        </Callout>
      )
    }
    return (
      <Callout tone="harm" title={error.message}>
        {error.details.length > 0 && <p className="font-mono text-[12px]">{error.details.join(' · ')}</p>}
      </Callout>
    )
  }
  return <Callout tone="harm" title="Unexpected error">{error instanceof Error ? error.message : String(error)}</Callout>
}
