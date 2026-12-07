import { Component, type ErrorInfo, type ReactNode } from "react";

type Props = { children: ReactNode; resetKey?: string; variant?: "app" | "page" };
type State = { error: Error | null };

/**
 * Catches render-time exceptions. Without it React unmounts the whole tree and the user sees only the
 * page background (near-black in dark mode). Styles are inline with fallbacks so the message stays
 * readable even if the stylesheet or theme variables failed to load.
 */
export class ErrorBoundary extends Component<Props, State> {
  state: State = { error: null };
  static getDerivedStateFromError(error: Error): State { return { error }; }
  componentDidCatch(error: Error, info: ErrorInfo) { console.error("ARS UI error:", error, info.componentStack); }
  componentDidUpdate(prev: Props) { if (this.state.error && prev.resetKey !== this.props.resetKey) this.setState({ error: null }); }

  render() {
    const { error } = this.state;
    if (!error) return this.props.children;
    const page = this.props.variant === "page";
    const btn = { padding: "8px 14px", borderRadius: 6, border: "1px solid var(--border-strong, #64748B)", background: "var(--surface, #FFFFFF)", color: "var(--text, #0F172A)", font: "inherit", cursor: "pointer", textDecoration: "none", display: "inline-block" } as const;
    return (
      <div style={page ? { padding: 0 } : { minHeight: "100vh", background: "var(--bg, #F8FAFC)", color: "var(--text, #0F172A)", padding: 24, fontFamily: "var(--font-sans, system-ui, 'Segoe UI', sans-serif)" }}>
        <div role="alert" style={{ maxWidth: 720, margin: page ? 0 : "40px auto", padding: 20, border: "1px solid var(--danger, #B91C1C)", borderRadius: 6, background: "var(--surface, #FFFFFF)", color: "var(--text, #0F172A)" }}>
          <h2 style={{ margin: "0 0 8px", fontSize: 18 }}>{page ? "This page could not be displayed" : "ARS Scan Detector hit an unexpected error"}</h2>
          <p style={{ margin: "0 0 12px", color: "var(--text-muted, #475569)" }}>
            The rest of the application is not affected. This is often caused by the backend returning data in an unexpected format, so make sure the frontend and backend are from the same version.
          </p>
          <pre style={{ whiteSpace: "pre-wrap", wordBreak: "break-word", margin: "0 0 12px", padding: 10, borderRadius: 4, background: "var(--surface-muted, #F1F5F9)", color: "var(--text, #0F172A)", fontSize: 13 }}>{error.message}</pre>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            {page && <button type="button" style={btn} onClick={() => this.setState({ error: null })}>Try again</button>}
            <button type="button" style={btn} onClick={() => window.location.reload()}>Reload</button>
            <a href="/" style={btn}>Go to dashboard</a>
          </div>
        </div>
      </div>
    );
  }
}
