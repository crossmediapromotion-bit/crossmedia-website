import { Link } from "react-router-dom";
import { BackLink } from "@/components/nav/BackLink";

export function FreeHeader({ title, subtitle, badge = "100% Free" }) {
  return (
    <div className="mb-6">
      <BackLink to="/artist/services" label="More Services" />
      <div className="flex items-center gap-2 flex-wrap mb-1">
        <h1 className="text-2xl md:text-4xl font-heading font-extrabold text-slate-900 break-words">{title}</h1>
        <span className="text-[10px] font-bold uppercase tracking-widest bg-emerald-100 text-emerald-700 rounded-full px-2 py-0.5">{badge}</span>
      </div>
      {subtitle && <p className="text-slate-500 text-sm max-w-2xl">{subtitle}</p>}
    </div>
  );
}

export function AlreadyOpenBanner({ show }) {
  if (!show) return null;
  return (
    <div className="mb-4 p-4 rounded-2xl bg-amber-50 border border-amber-200 text-sm text-amber-900" data-testid="free-already-open">
      <b>Your request is already in progress.</b> Our team will follow up on the contact details you shared. You can track it under <Link to="/artist/free-services" className="underline font-bold">My Requests</Link>.
    </div>
  );
}

export function Field({ label, required, children, hint }) {
  return (
    <div>
      <label className="text-xs font-bold text-slate-500 uppercase mb-1 block">
        {label} {required && <span className="text-pink-600">*</span>}
      </label>
      {children}
      {hint && <div className="text-[11px] text-slate-400 mt-1">{hint}</div>}
    </div>
  );
}
