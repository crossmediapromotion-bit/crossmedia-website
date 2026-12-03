import { useEffect, useState } from "react";
import { toast } from "sonner";
import api, { formatErr } from "@/lib/api";

const SYM = { INR: "₹", GBP: "£", USD: "$", CAD: "C$", AUD: "A$", NZD: "NZ$", AED: "AED " };
const LABEL = { under_review: "Under review", accepted: "Accepted", declined: "Declined", countered: "Offer from our team", counter_accepted: "Offer accepted", counter_declined: "Offer declined" };
const APPROVAL = { pending: "Pending approval — artists can't see your profile until we agree your rate", declined: "Not approved", approved: "Live" };

export function RateRequestPanel() {
  const [d, setD] = useState(null);
  const [open, setOpen] = useState(false);
  const [f, setF] = useState({ proposed_local: "", reason: "" });
  const load = () => api.get("/creator/rate-request").then(r => setD(r.data));
  useEffect(() => { load(); }, []);
  if (!d) return null;
  const cur = d.currency || "INR";
  const fx = d.fx_inr_per_unit || 1;
  const money = (inrAmt, local) => {
    const v = local ?? (inrAmt ? inrAmt / fx : null);
    return v ? `${SYM[cur] || cur + " "}${Math.round(v).toLocaleString("en-IN")}` : "Not set yet";
  };
  const run = async (fn, msg) => { try { await fn(); toast.success(msg); setOpen(false); load(); } catch (e) { toast.error(formatErr(e.response?.data?.detail)); } };
  const last = d.last;
  const signup = last?.kind === "signup";
  return (
    <div className="rounded-2xl border border-[#EDEDF0] bg-white p-5 space-y-3" data-testid="rate-panel">
      {d.approval && d.approval !== "approved" && (
        <div className={`rounded-xl p-3 text-sm font-semibold ${d.approval === "declined" ? "bg-red-50 text-red-700" : "bg-amber-50 text-amber-800"}`} data-testid="creator-approval">
          {APPROVAL[d.approval]}{d.approval === "declined" && last?.decline_reason ? ` — ${last.decline_reason}` : ""}
        </div>
      )}
      <div className="flex items-center justify-between gap-2">
        <div><div className="text-xs font-bold uppercase tracking-wider text-slate-500">Your rate per reel</div>
          <div className="text-2xl font-heading font-extrabold text-slate-900" data-testid="rate-current">{money(d.current_inr)}</div></div>
        {!d.blocked_until && !open && d.approval !== "pending" && <button onClick={() => setOpen(true)} className="btn-outline text-sm" data-testid="rate-request-open">Request a rate change</button>}
      </div>
      {last && (
        <div className="text-sm text-slate-600" data-testid="rate-last">
          {signup ? "Your asking rate" : "Your request"} of {money(last.requested_inr, last.requested_local)}: <b data-testid="rate-last-status">{LABEL[last.status]}</b>
          {last.status === "declined" && last.decline_reason && !signup && <> — {last.decline_reason}</>}
          {last.status === "countered" && (
            <div className="mt-2 rounded-xl bg-[#FDEBF1] p-3 flex items-center justify-between gap-2 flex-wrap" data-testid="rate-counter">
              <span data-testid="rate-counter-message">{last.counter_message || <>We can offer <b>{money(last.counter_inr, last.counter_local)}</b> per reel.</>}</span>
              <span className="flex gap-2">
                <button onClick={() => run(() => api.post(`/creator/rate-request/${last.id}/counter`, { accept: true }), signup ? "Offer accepted — your profile is live" : "Offer accepted")} className="btn-primary text-xs" data-testid="rate-counter-accept">Accept</button>
                <button onClick={() => run(() => api.post(`/creator/rate-request/${last.id}/counter`, { accept: false }), "Offer declined")} className="btn-outline text-xs" data-testid="rate-counter-decline">Decline</button>
              </span>
            </div>
          )}
        </div>
      )}
      {d.blocked_until && d.blocked_until !== "open" && <div className="text-xs text-slate-500" data-testid="rate-cooldown">You can send a new request from {new Date(d.blocked_until).toLocaleDateString("en-IN", { day: "numeric", month: "short" })}.</div>}
      {open && (
        <div className="space-y-2" data-testid="rate-form">
          <input type="number" min="1" className="input-field" placeholder={`Proposed rate in ${SYM[cur] || cur}`} value={f.proposed_local} onChange={e => setF({ ...f, proposed_local: e.target.value })} data-testid="rate-proposed" />
          <textarea rows={2} maxLength={600} className="input-field" placeholder="Short reason" value={f.reason} onChange={e => setF({ ...f, reason: e.target.value })} data-testid="rate-reason" />
          <div className="flex gap-2">
            <button disabled={!f.proposed_local || !f.reason.trim()} onClick={() => run(() => api.post("/creator/rate-request", { proposed_local: +f.proposed_local, reason: f.reason }), "Request sent")} className="btn-primary text-sm disabled:opacity-40" data-testid="rate-submit">Send request</button>
            <button onClick={() => setOpen(false)} className="btn-outline text-sm">Cancel</button>
          </div>
        </div>
      )}
    </div>
  );
}
