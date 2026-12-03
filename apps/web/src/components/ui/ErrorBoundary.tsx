import { Component, type ErrorInfo, type ReactNode } from 'react';

interface Props {
  sectionName: string;
  children: ReactNode;
}

interface State {
  hasError: boolean;
  message: string;
}

export class SectionErrorBoundary extends Component<Props, State> {
  public state: State = {
    hasError: false,
    message: '',
  };

  public static getDerivedStateFromError(error: Error): State {
    return { hasError: true, message: error.message };
  }

  public componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error(`[Boundary:${this.props.sectionName}]`, error, info.componentStack);
  }

  public render() {
    if (this.state.hasError) {
      return (
        <div
          role="alert"
          className="rounded-xl border border-[var(--border-strong)] bg-[var(--surface-sheet)] p-6"
        >
          <h2 className="font-[family-name:var(--font-editorial)] text-2xl text-[var(--ink-primary)]">
            Gangguan pada modul {this.props.sectionName}
          </h2>
          <p className="mt-2 text-sm text-[var(--ink-secondary)]">{this.state.message}</p>
          <button
            type="button"
            onClick={() => this.setState({ hasError: false, message: '' })}
            className="tactile-btn-secondary mt-4 rounded-lg px-4 py-2 text-sm font-medium"
          >
            Muat Ulang Bagian Ini
          </button>
        </div>
      );
    }
    return this.props.children;
  }
}

