import { Component } from "react";

export class AdminErrorBoundary extends Component {
  constructor(props) { super(props); this.state = { err: null }; }
  static getDerivedStateFromError(err) { return { err }; }
  componentDidUpdate(prev) { if (prev.resetKey !== this.props.resetKey && this.state.err) { this.setState({ err: null }); } }
  render() {
    if (!this.state.err) return this.props.children;
    return (
      <div className="m-8 card p-6" data-testid="admin-error-boundary">
        <div className="font-bold text-slate-900">This screen hit an error.</div>
        <div className="text-sm text-slate-500 mt-1">The rest of the admin panel still works. Pick another item, or reload this page.</div>
      </div>
    );
  }
}
