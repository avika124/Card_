import { Component, type ErrorInfo, type ReactNode } from "react";

import { ErrorState } from "@/components/ui/feedback";

interface Props {
  children: ReactNode;
}

/** Keeps a crash in one page from blanking the whole app: the menu stays usable. */
export class ErrorBoundary extends Component<Props, { error: Error | null }> {
  state = { error: null as Error | null };

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("page crashed", error, info.componentStack);
  }

  render() {
    if (!this.state.error) return this.props.children;
    return (
      <ErrorState
        what="this page"
        error={new Error("Something went wrong while showing this page. Reloading usually fixes it.")}
        onRetry={() => window.location.reload()}
        className="py-24"
      />
    );
  }
}
