import { Component, type ErrorInfo, type ReactNode } from "react";

interface State {
  error: Error | null;
}

/** A screen that fails says so, with the reason, instead of leaving a blank page. */
export class ErrorBoundary extends Component<{ children: ReactNode; resetKey?: string }, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("Screen failed:", error, info.componentStack);
  }

  componentDidUpdate(previous: { resetKey?: string }) {
    if (this.state.error && previous.resetKey !== this.props.resetKey) this.setState({ error: null });
  }

  render() {
    if (!this.state.error) return this.props.children;
    return (
      <main className="page narrow">
        <div className="callout callout-bad">
          <strong>This screen hit an error.</strong> {this.state.error.message}
        </div>
        <p className="muted small">
          Going back usually helps; the run itself is safe on the server. <a href="/">Start page</a>
        </p>
      </main>
    );
  }
}
