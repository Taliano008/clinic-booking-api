import { Component, type ReactNode } from "react";

/** A crash shows a way back instead of a blank page. */
export class Crash extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError = () => ({ failed: true });

  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <main className="mx-auto max-w-md space-y-3 p-6 text-center">
        <h1 className="text-2xl font-bold">Something went wrong</h1>
        <a href="/app/" className="font-semibold text-accent underline">
          Reload the app
        </a>
      </main>
    );
  }
}
