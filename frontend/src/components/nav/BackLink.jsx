import { useMemo } from "react";
import { useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import { labelFor, previousPath } from "@/lib/navHistory";

export function BackLink({ to, label, className = "" }) {
  const nav = useNavigate();
  const { pathname, key } = useLocation();
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const prev = useMemo(() => previousPath(), [key]);
  const prevLabel = prev && prev.split("?")[0] !== pathname ? labelFor(prev) : null;
  const go = () => (prevLabel ? nav(-1) : nav(to));
  return (
    <button type="button" onClick={go} className={`inline-flex items-center gap-1.5 text-sm font-semibold text-slate-500 hover:text-pink-600 transition-colors mb-4 ${className}`} data-testid="page-back-link">
      <ArrowLeft className="w-4 h-4" /> Back to {prevLabel || label}
    </button>
  );
}

export function FromDashboardBack() {
  const [sp] = useSearchParams();
  return sp.get("from") === "dashboard" ? <BackLink to="/admin" label="Dashboard" /> : null;
}
