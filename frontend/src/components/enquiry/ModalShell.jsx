import { useEffect, useRef } from "react";
import { X } from "lucide-react";

/**
 * Shared modal shell for home-lead enquiry forms.
 * - Full-screen sheet on mobile (progress pinned top, footer pinned bottom).
 * - Centred dialog on desktop.
 * - Focus trap + Esc with "discard this enquiry?" confirm (when dirty).
 */
export default function ModalShell({
  title, subtitle, step, totalSteps, isDirty, onClose, onBack, onNext, onSubmit, nextDisabled, nextLabel, submitLabel, backDisabled, submitting, children, dataTestId,
}) {
  const dialogRef = useRef(null);
  useEffect(() => {
    const prev = document.activeElement;
    const el = dialogRef.current;
    const focusable = () => Array.from(el?.querySelectorAll(
      'a[href],button:not([disabled]),input:not([disabled]),select:not([disabled]),textarea:not([disabled]),[tabindex]:not([tabindex="-1"])'
    ) || []);
    const first = focusable()[0];
    first?.focus();
    const onKey = (e) => {
      if (e.key === "Escape") {
        e.preventDefault();
        if (isDirty && !window.confirm("Discard this enquiry? Anything you've typed will be lost.")) return;
        onClose?.();
        return;
      }
      if (e.key === "Tab") {
        const items = focusable();
        if (!items.length) return;
        const i = items.indexOf(document.activeElement);
        if (e.shiftKey && i <= 0) { e.preventDefault(); items[items.length - 1].focus(); }
        else if (!e.shiftKey && i === items.length - 1) { e.preventDefault(); items[0].focus(); }
      }
    };
    document.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = "";
      if (prev && typeof prev.focus === "function") try { prev.focus(); } catch (_) {}
    };
  }, [isDirty, onClose]);

  const pct = Math.min(100, Math.round(((step) / totalSteps) * 100));

  return (
    <div className="hlc-modal-overlay" role="presentation" data-testid={dataTestId || "hlc-modal"} onClick={(e) => {
      if (e.target === e.currentTarget) {
        if (isDirty && !window.confirm("Discard this enquiry? Anything you've typed will be lost.")) return;
        onClose?.();
      }
    }}>
      <div className="hlc-modal" role="dialog" aria-modal="true" aria-label={title} ref={dialogRef}>
        <div className="hlc-modal-progress"><div className="hlc-modal-progress-bar" style={{ width: `${pct}%` }} /></div>
        <button type="button" className="hlc-modal-close" onClick={() => {
          if (isDirty && !window.confirm("Discard this enquiry? Anything you've typed will be lost.")) return;
          onClose?.();
        }} aria-label="Close" data-testid="hlc-modal-close">
          <X className="w-5 h-5" />
        </button>
        <div className="hlc-modal-head">
          <div className="hlc-modal-step">Step {step} of {totalSteps}</div>
          <h3 className="hlc-modal-title">{title}</h3>
          {subtitle ? <p className="hlc-modal-sub">{subtitle}</p> : null}
        </div>
        <div className="hlc-modal-body">
          {children}
        </div>
        <div className="hlc-modal-footer">
          <button type="button" onClick={onBack} disabled={backDisabled} className="hlc-btn-outline" data-testid="hlc-btn-back">Back</button>
          {step < totalSteps ? (
            <button type="button" onClick={onNext} disabled={nextDisabled} className="hlc-btn-gradient" data-testid="hlc-btn-next">
              {nextLabel || "Next"}
            </button>
          ) : (
            <button type="button" onClick={onSubmit} disabled={nextDisabled || submitting} className="hlc-btn-gradient" data-testid="hlc-btn-submit">
              {submitting ? "Sending…" : (submitLabel || "Submit")}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
