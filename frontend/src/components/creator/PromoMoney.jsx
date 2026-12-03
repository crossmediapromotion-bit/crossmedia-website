import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import api, { formatErr } from "@/lib/api";

const inr = (n) => `₹${Math.round(n || 0).toLocaleString("en-IN")}`;
const day = (iso) => (iso ? new Date(iso).toLocaleDateString("en-IN", { day: "numeric", month: "short" }) : "");

export function usePromoSummary() {
  const [s, setS] = useState(null);
  const load = useCallback(() => { api.get("/creator/promo-summary").then(r => setS(r.data)).catch(() => {}); }, []);
  useEffect(() => { load(); }, [load]);
  return [s, load];
}

export function OutstandingAdvance({ s }) {
  if (!s?.advance_outstanding_inr) return null;
  return (
    <div className="rounded-2xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900" data-testid="advance-outstanding">
      <b>Advance outstanding: {inr(s.advance_outstanding_inr)}</b>. A promo you received an advance for was not delivered, so this amount will be taken from your next earnings.
    </div>
  );
}

function AdvanceRow({ a }) {
  if (a.status === "requested") return <div className="text-sm" data-testid={`advance-${a.id}`}>{a.song}: advance of {inr(a.amount_inr)} requested — our team will review it.</div>;
  if (a.status === "declined") return <div className="text-sm" data-testid={`advance-${a.id}`}>{a.song}: advance declined{a.decline_reason ? ` — ${a.decline_reason}` : ""}.</div>;
  const finalAmt = a.final_inr ?? a.amount_inr;
  return (
    <div className="text-sm space-y-0.5" data-testid={`advance-${a.id}`}>
      <div className="font-bold text-slate-900">{a.song}</div>
      <div className="flex justify-between"><span>Advance paid</span><span className="font-mono">{inr(a.amount_inr)} <span className="text-slate-500">on {day(a.paid_at)}</span></span></div>
      <div className="flex justify-between" data-testid={`advance-final-${a.id}`}><span>Final payment</span><span className="font-mono">{inr(finalAmt)} <span className="text-slate-500">
        {a.final_hold ? "Final payment on hold — our team will contact you." : a.status === "settled" ? "paid" : a.status === "outstanding" || a.status === "recovered" ? "not due — promo not delivered" : a.final_available_at ? `available from ${day(a.final_available_at)}` : "available 15 days after your post goes live"}</span></span></div>
    </div>
  );
}

export function AdvancesPanel({ s, reload }) {
  if (!s || (!s.advance_options.length && !s.advances.length)) return null;
  const ask = async (cid) => {
    try { await api.post("/creator/advances", { campaign_id: cid }); toast.success("Advance requested"); reload(); }
    catch (e) { toast.error(formatErr(e.response?.data?.detail)); }
  };
  return (
    <div className="rounded-2xl border border-[#EDEDF0] bg-white p-5 space-y-3" data-testid="advances-panel">
      <h2 className="font-heading font-bold text-slate-900 text-base md:text-lg">Advances</h2>
      {s.advance_options.filter(o => !o.request).map(o => (
        <div key={o.campaign_id} className="flex items-center justify-between gap-2 text-sm">
          <span>{o.song}: 50% of your fee, {inr(o.amount_inr)}, before you post</span>
          <button onClick={() => ask(o.campaign_id)} className="btn-primary text-xs" data-testid={`advance-request-${o.campaign_id}`}>Request Advance</button>
        </div>
      ))}
      {s.advances.map(a => <AdvanceRow key={a.id} a={a} />)}
    </div>
  );
}
