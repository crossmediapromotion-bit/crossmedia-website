import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { BackLink } from "@/components/nav/BackLink";
import api, { formatErr } from "@/lib/api";
import { fmtK } from "@/lib/counts";
import { useIsOwner } from "@/lib/access";

const inr = (n) => (n ? `₹${Math.round(n).toLocaleString("en-IN")}` : "—");
const day = (s) => (s ? s.slice(0, 10) : "—");

function Advances() {
  const owner = useIsOwner();
  const [items, setItems] = useState([]);
  const load = useCallback(() => api.get("/admin/advances").then(r => setItems(r.data)), []);
  useEffect(() => { load(); }, [load]);
  const run = async (fn, msg) => { try { await fn(); toast.success(msg); load(); } catch (e) { toast.error(formatErr(e.response?.data?.detail)); } };
  return (
    <div className="card divide-y divide-slate-100" data-testid="advances-list">
      {items.length === 0 && <div className="p-6 text-sm text-slate-400">No advance requests.</div>}
      {items.map(a => (
        <div key={a.id} className="p-3 flex flex-wrap justify-between gap-2 text-sm" data-testid={`adm-advance-${a.id}`}>
          <div><b>{a.creator_name}</b> · {a.song} · {inr(a.amount_inr)} · <b>{a.status}</b>
            <div className="text-xs text-slate-500">Requested {day(a.created_at)}{a.paid_at ? ` · paid ${day(a.paid_at)} ref ${a.reference}` : ""}{a.final_available_at ? ` · final ${inr(a.final_inr)} from ${day(a.final_available_at)}` : ""}{a.outstanding_inr ? ` · outstanding ${inr(a.outstanding_inr - (a.recovered_inr || 0))}` : ""}</div></div>
          <div className="flex gap-2">
            {a.status === "requested" && <>
              <button onClick={() => { const ref = window.prompt("Payment reference for this advance"); if (ref) run(() => api.post(`/admin/advances/${a.id}/approve`, { reference: ref }), "Approved and marked paid"); }} className="btn-primary text-xs" data-testid={`adm-advance-approve-${a.id}`}>{owner ? "Approve & pay" : "Send for Owner approval"}</button>
              <button onClick={() => { const reason = window.prompt("Reason the creator will see") || ""; run(() => api.post(`/admin/advances/${a.id}/decline`, { reason }), "Declined"); }} className="btn-outline text-xs" data-testid={`adm-advance-decline-${a.id}`}>Decline</button></>}
            {a.status === "paid" && !a.draft_id && <button onClick={() => window.confirm("Mark this promo as not delivered? The advance becomes outstanding and the creator's advance eligibility switches off.") && run(() => api.post(`/admin/advances/${a.id}/not-delivered`), "Marked not delivered")} className="btn-outline text-xs" data-testid={`adm-advance-nd-${a.id}`}>Not delivered</button>}
          </div>
        </div>
      ))}
    </div>
  );
}

function RateRequests() {
  const owner = useIsOwner();
  const [items, setItems] = useState([]);
  const [kind, setKind] = useState(() => new URLSearchParams(window.location.search).get("kind") || "");
  const load = useCallback(() => api.get("/admin/rate-requests", { params: kind ? { kind } : {} }).then(r => setItems(r.data)), [kind]);
  useEffect(() => { load(); }, [load]);
  const run = async (fn, msg) => { try { await fn(); toast.success(msg); load(); } catch (e) { toast.error(formatErr(e.response?.data?.detail)); } };
  const sym = (c) => ({ INR: "₹", GBP: "£", USD: "$", CAD: "C$", AUD: "A$", NZD: "NZ$", AED: "AED " }[c] || `${c} `);
  const loc = (m, v) => `${sym(m.currency)}${Math.round(v).toLocaleString("en-IN")}`;
  const link = (u) => (u ? (u.startsWith("http") ? u : `https://instagram.com/${u}`) : null);
  return (
    <div className="space-y-3" data-testid="rate-requests-list">
      <div className="flex gap-2">{[["", "All requests"], ["signup", "Pending approval (new signups)"]].map(([k, l]) => <button key={k || "all"} onClick={() => setKind(k)} className={`chip ${kind === k ? "active" : ""}`} data-testid={`rr-kind-${k || "all"}`}>{l}</button>)}</div>
      {items.length === 0 && <div className="card p-6 text-sm text-slate-400">No rate requests.</div>}
      {items.map(q => (
        <div key={q.id} className="card p-4 text-sm" data-testid={`rr-${q.id}`}>
          <div className="flex justify-between gap-2 flex-wrap"><b>{q.creator_name}{q.kind === "signup" && <span className="ml-2 text-xs font-bold text-amber-700">New signup · Pending approval</span>}</b><span className="font-bold" data-testid={`rr-status-${q.id}`}>{q.status.replace("_", " ")}</span></div>
          {q.signup && (
            <div className="flex flex-wrap gap-x-4 gap-y-1 mt-2 text-xs" data-testid={`rr-signup-${q.id}`}>
              {q.signup.instagram && <a href={link(q.signup.instagram)} target="_blank" rel="noopener noreferrer" className="text-pink-600 font-bold hover:underline" data-testid={`rr-ig-${q.id}`}>Instagram @{q.signup.instagram} ↗</a>}
              {["youtube", "facebook"].map(k => q.signup[k] && <a key={k} href={q.signup[k].startsWith("http") ? q.signup[k] : `https://${q.signup[k]}`} target="_blank" rel="noopener noreferrer" className="text-pink-600 hover:underline">{k === "youtube" ? "YouTube" : "Facebook"} ↗</a>)}
              <span>Followers: <b>{q.signup.followers != null ? fmtK(q.signup.followers) : q.signup.follower_range || "—"}</b></span>
              <span>Avg views: <b>{fmtK(q.signup.avg_views)}</b></span>
              <span>Signed up: <b>{day(q.signup.created_at)}</b></span>
            </div>
          )}
          {q.money && (
            <div className="grid md:grid-cols-3 gap-x-6 gap-y-1 mt-2 text-xs bg-slate-50 rounded-xl p-3" data-testid={`rr-money-${q.id}`}>
              <div>Creator's asking rate: <b>{loc(q.money, q.money.requested_local)}</b></div>
              <div>At our rate (1 {q.money.currency} = ₹{q.money.fx_inr_per_unit}): <b>{inr(q.requested_inr)}</b></div>
              <div>Credits shown to artists: <b>{q.money.requested_credits}</b></div>
              {q.counter_inr && <div className="md:col-span-3">Our offer: <b>{loc(q.money, q.counter_local ?? q.counter_inr / q.money.fx_inr_per_unit)}</b> = {inr(q.counter_inr)} = {q.money.counter_credits} credits</div>}
            </div>
          )}
          <div className="grid md:grid-cols-3 gap-x-6 gap-y-1 mt-2 text-xs text-slate-600">
            <div>Current rate: <b>{inr(q.context.current_inr)}</b></div><div>Requested: <b>{inr(q.requested_inr)}</b></div>{q.counter_inr && <div>Counter-offer: <b>{inr(q.counter_inr)}</b></div>}
            <div>Followers: <b>{fmtK(q.context.followers)}</b> (confirmed {day(q.context.followers_updated_at)})</div>
            <div>Content type: <b>{q.context.content_type || "—"}</b></div><div>Location: <b>{q.context.location || "—"}</b></div>
            <div>Completed promos: <b>{q.context.completed_promos}</b></div>
            <div>Rate last changed: <b>{day(q.context.rate_last_changed_at)}</b> by <b>{q.context.rate_last_changed_by || "—"}</b></div>
          </div>
          <div className="text-xs mt-2">Reason: {q.reason}</div>
          {(q.status === "under_review" || (q.kind === "signup" && q.status === "counter_declined")) && (
            <div className="flex gap-2 mt-3">
              <button onClick={() => run(() => api.post(`/admin/rate-requests/${q.id}/accept`), q.kind === "signup" ? "Accepted — creator is live" : "Accepted — new rate applies from now")} className="btn-primary text-xs" data-testid={`rr-accept-${q.id}`}>{owner ? "Accept" : "Send for Owner approval"}</button>
              <button onClick={() => { const reason = window.prompt("Reason the creator will see"); if (reason) run(() => api.post(`/admin/rate-requests/${q.id}/decline`, { reason }), "Declined"); }} className="btn-outline text-xs" data-testid={`rr-decline-${q.id}`}>Decline</button>
              {q.status === "under_review" && <button onClick={() => { const v = window.prompt(`Our offer in ${q.money?.currency || "INR"}`); if (!v) return; const message = window.prompt("Short message the creator sees (leave empty for the standard line)") || ""; run(() => api.post(`/admin/rate-requests/${q.id}/negotiate`, { counter_local: +v, message }), "Offer sent"); }} className="btn-outline text-xs" data-testid={`rr-negotiate-${q.id}`}>Negotiate</button>}
            </div>
          )}
        </div>
      ))}
    </div>
  );
}

export default function CreatorMoney({ initial = "advances" }) {
  const [tab, setTab] = useState(initial);
  return (
    <div className="p-6 md:p-8 max-w-6xl" data-testid="creator-money-page">
      {initial === "rates" && <BackLink to="/admin/advances" label="Advances & Rates" />}
      <h1 className="text-3xl font-heading font-extrabold text-slate-900 mb-4">Advances & Rate Requests</h1>
      <div className="flex gap-2 mb-4">{[["advances", "Advances"], ["rates", "Rate change requests"]].map(([k, l]) => <button key={k} onClick={() => setTab(k)} className={`text-xs px-3 py-1.5 rounded-full font-bold ${tab === k ? "bg-slate-900 text-white" : "bg-white border border-[#EDEDF0] text-slate-600"}`} data-testid={`cm-tab-${k}`}>{l}</button>)}</div>
      {tab === "advances" ? <Advances /> : <RateRequests />}
    </div>
  );
}
