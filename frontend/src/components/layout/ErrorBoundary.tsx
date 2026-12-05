import { Component, type ErrorInfo, type ReactNode } from 'react'

interface State {
  error: Error | null
}

/** Contains rendering failures to one section so the rest of the console stays usable. */
export class ErrorBoundary extends Component<{ children: ReactNode; label: string }, State> {
  state: State = { error: null }

  static getDerivedStateFromError(error: Error): State {
    return { error }
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    // Surface in the console for debugging; the UI shows a contained message.
    console.error(`[${this.props.label}] render error`, error, info.componentStack)
  }

  render() {
    if (this.state.error) {
      return (
        <div role="alert" className="rounded-md border border-harm/40 bg-harm/10 px-4 py-3 text-[12.5px] text-fg-muted">
          <div className="font-semibold text-harm">The {this.props.label} section failed to render.</div>
          <div className="mt-1 font-mono text-[11.5px]">{this.state.error.message}</div>
          <button type="button" className="mt-2 text-accent underline" onClick={() => this.setState({ error: null })}>
            Try again
          </button>
        </div>
      )
    }
    return this.props.children
  }
}
