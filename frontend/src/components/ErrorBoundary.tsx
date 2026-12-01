import { Component, type ErrorInfo, type ReactNode } from "react";
import { AlertCircle, RefreshCw, Home } from "lucide-react";

interface Props {
  children: ReactNode;
  fallback?: ReactNode;
}

interface State {
  hasError: boolean;
  error: Error | null;
  errorInfo: ErrorInfo | null;
}

export class ErrorBoundary extends Component<Props, State> {
  constructor(props: Props) {
    super(props);
    this.state = {
      hasError: false,
      error: null,
      errorInfo: null,
    };
  }

  static getDerivedStateFromError(error: Error): State {
    return {
      hasError: true,
      error,
      errorInfo: null,
    };
  }

  componentDidCatch(error: Error, errorInfo: ErrorInfo) {
    console.error("[TOBI SHORTS STUDIO] Caught unhandled React error:", error, errorInfo);
    this.setState({ errorInfo });
  }

  handleReload = () => {
    window.location.reload();
  };

  handleGoHome = () => {
    window.location.href = "/dashboard";
  };

  render() {
    if (this.state.hasError) {
      if (this.props.fallback) {
        return this.props.fallback;
      }

      return (
        <div className="min-h-screen bg-bg text-text flex items-center justify-center p-6 select-none">
          <div className="card rounded-3xl max-w-lg w-full p-8 border border-red-500/30 shadow-2xl bg-card">
            <div className="w-12 h-12 rounded-2xl bg-red-500/10 border border-red-500/20 flex items-center justify-center text-primary mb-5">
              <AlertCircle className="w-6 h-6" />
            </div>

            <h2 className="text-xl font-bold text-text mb-2">Something went wrong</h2>
            <p className="text-secondary text-sm mb-4">
              An unexpected render error occurred in TOBI SHORTS STUDIO. You can reload the page or return to the dashboard.
            </p>

            {this.state.error && (
              <div className="mb-6 p-3 rounded-xl bg-black/40 border border-white/5 font-mono text-xs text-red-400 overflow-x-auto">
                <p className="font-semibold">{this.state.error.name}: {this.state.error.message}</p>
              </div>
            )}

            <div className="flex flex-col sm:flex-row gap-3">
              <button
                onClick={this.handleReload}
                className="btn-primary py-2.5 px-4 flex items-center justify-center gap-2 flex-1 text-sm"
              >
                <RefreshCw className="w-4 h-4" /> Reload Page
              </button>
              <button
                onClick={this.handleGoHome}
                className="bg-white/10 hover:bg-white/15 text-text py-2.5 px-4 rounded-xl flex items-center justify-center gap-2 flex-1 text-sm transition-colors border border-white/10"
              >
                <Home className="w-4 h-4" /> Go to Dashboard
              </button>
            </div>
          </div>
        </div>
      );
    }

    return this.props.children;
  }
}
