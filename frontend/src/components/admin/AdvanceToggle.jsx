import { useEffect, useState } from "react";
import { toast } from "sonner";
import api, { formatErr } from "@/lib/api";

export function AdvanceToggle({ creatorId }) {
  const [s, setS] = useState(null);
  const [rel, setRel] = useState(null);
  const load = () => {
    api.get(`/admin/creators/${creatorId}/advance-status`).then(r => setS(r.data)).catch(() => {});
    api.get(`/admin/creators/${creatorId}/reliability`).then(r => setRel(r.data)).catch(() => {});
  };
  useEffect(() => { load(); }, [creatorId]); // eslint-disable-line
  if (!s) return null;
  const flip = async () => {
    try { await api.post(`/admin/creators/${creatorId}/advance-eligible`, { on: !s.advance_eligible }); toast.success("Saved"); load(); }
    catch (e) { toast.error(formatErr(e.response?.data?.detail)); }
  };
  return (
    <div className="rounded-xl border border-[#EDEDF0] p-3 flex items-center justify-between gap-3 flex-wrap" data-testid="advance-toggle">
      <div className="text-sm">
        <b>Eligible for advance</b>
        <div className="text-xs text-slate-500">{s.changed_at ? `Last changed by ${s.changed_by} on ${s.changed_at.slice(0, 10)}` : "Off by default"}</div>
        {s.advance_outstanding_inr > 0 && <div className="text-xs font-bold text-red-700" data-testid="advance-outstanding-flag">Advance outstanding: ₹{Math.round(s.advance_outstanding_inr).toLocaleString("en-IN")}</div>}
        {rel && <div className="text-xs text-slate-600 mt-1" data-testid="creator-reliability">Missed deliveries: <b>{rel.missed_deliveries}</b> · Cancellations: <b>{rel.cancellations}</b> <span className="text-slate-400">(internal)</span></div>}
      </div>
      <button type="button" onClick={flip} className={`text-xs font-bold px-4 py-2 rounded-full ${s.advance_eligible ? "cm-gradient text-white" : "bg-slate-100 text-slate-600"}`} data-testid="advance-toggle-btn">{s.advance_eligible ? "On" : "Off"}</button>
    </div>
  );
}
