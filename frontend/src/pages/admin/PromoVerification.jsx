import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { ExternalLink } from "lucide-react";
import api, { formatErr } from "@/lib/api";
import { ContactLine, PersonLink } from "@/components/admin/ContactActions";
import { useRowOpen } from "@/components/admin/useRowOpen";
import { fmtDateTime } from "@/lib/dates";

const dt = (s) => (s ? fmtDateTime(s) : "—");

function Queue() {
  const rowOpen = useRowOpen();
  const [d, setD] = useState(null);
  const [sel, setSel] = useState(new Set());
  const [cur, setCur] = useState(0);
  const [rej, setRej] = useState(null);
  const load = useCallback(() => api.get("/admin/promo-verification").then(r => setD(r.data)), []);
  useEffect(() => { load(); }, [load]);
  const verify = async (ids) => {
    try { const { data } = await api.post("/admin/promo-verification/verify", { ids }); toast.success(`${data.verified.length} verified`); setSel(new Set()); load(); }
    catch (e) { toast.error(formatErr(e.response?.data?.detail)); }
  };
  useEffect(() => {
    const onKey = (e) => {
      if (!d?.items.length || rej || ["INPUT", "TEXTAREA", "SELECT"].includes(e.target.tagName)) return;
      if (e.key === "j" || e.key === "ArrowDown") { e.preventDefault(); setCur(c => Math.min(c + 1, d.items.length - 1)); }
      if (e.key === "k" || e.key === "ArrowUp") { e.preventDefault(); setCur(c => Math.max(c - 1, 0)); }
      if (e.key === "o") window.open(d.items[cur]?.live?.url, "_blank");
      if (e.key === "a") verify([d.items[cur].id]);
      if (e.key === "x") setSel(s => { const n = new Set(s); const id = d.items[cur].id; n.has(id) ? n.delete(id) : n.add(id); return n; });
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [d, cur, rej]); // eslint-disable-line
  const reject = async () => {
    try { await api.post(`/admin/promo-verification/${rej.id}/reject`, { reason: rej.reason, note: rej.note || "" }); toast.success("Rejected — sent back to the creator"); setRej(null); load(); }
    catch (e) { toast.error(formatErr(e.response?.data?.detail)); }
  };
  if (!d) return null;
  return (
    <div>
      <div className="flex items-center gap-3 mb-3 flex-wrap">
        <span className="text-sm text-slate-500" data-testid="pv-count">{d.items.length} waiting · oldest first · keys: j/k move, o open, x select, a approve</span>
        <button disabled={!sel.size} onClick={() => verify([...sel])} className="btn-primary text-xs disabled:opacity-40" data-testid="pv-bulk-verify">Verified & Approved ({sel.size})</button>
      </div>
      <div className="card divide-y divide-slate-100">
        {d.items.length === 0 && <div className="p-6 text-sm text-slate-400" data-testid="pv-empty">Nothing waiting.</div>}
        {d.items.map((r, i) => { const row = rowOpen(`/admin/campaigns/${r.campaign_id}`); return (
          <div key={r.id} {...row} onFocus={() => setCur(i)} className={`${row.className} p-3 grid md:grid-cols-[24px_1.3fr_1fr_1fr_auto] gap-3 items-center text-sm ${i === cur ? "bg-pink-50/60" : ""}`} data-testid={`pv-row-${r.id}`}>
            <input type="checkbox" checked={sel.has(r.id)} onChange={() => setSel(s => { const n = new Set(s); n.has(r.id) ? n.delete(r.id) : n.add(r.id); return n; })} data-testid={`pv-select-${r.id}`} />
            <div><b>{r.creator}</b> · {r.song}<div className="text-xs text-slate-500">{r.artist} · posted {dt(r.live?.posted_at)}{r.auto_approved ? " · Auto-approved — no artist response" : ""}</div>
              {r.verify_overdue && <div className="text-xs font-bold text-red-700" data-testid={`pv-overdue-${r.id}`}>Over 2 working days</div>}
              <div onClick={e => e.stopPropagation()} data-row-stop><ContactLine userId={r.creator_user_id} label="Creator" />{!r.creator_user_id && <PersonLink id={r.influencer_id} label="Creator record →" testid={`pv-creator-${r.id}`} />}</div></div>
            <a href={r.live?.url} target="_blank" rel="noreferrer" className="text-pink-600 font-bold inline-flex items-center gap-1 truncate" data-testid={`pv-live-${r.id}`}>Live post <ExternalLink className="w-3 h-3" /></a>
            <a href={r.draft_media_url} target="_blank" rel="noreferrer" className="text-slate-600 inline-flex items-center gap-1" data-testid={`pv-draft-${r.id}`}>Approved draft <ExternalLink className="w-3 h-3" /></a>
            <div className="flex gap-2">
              <button onClick={() => verify([r.id])} className="btn-primary text-xs" data-testid={`pv-verify-${r.id}`}>Verified & Approved</button>
              <button onClick={() => setRej({ id: r.id, reason: d.reasons[0] })} className="btn-outline text-xs" data-testid={`pv-reject-${r.id}`}>Reject</button>
            </div>
          </div>
        ); })}
      </div>
      {rej && (
        <div className="fixed inset-0 bg-black/50 z-50 flex items-center justify-center p-4" onClick={() => setRej(null)}>
          <div className="bg-white rounded-2xl p-5 w-full max-w-md space-y-3" onClick={e => e.stopPropagation()} data-testid="pv-reject-modal">
            <div className="font-heading font-bold">Reject with reason</div>
            <select className="input-field" value={rej.reason} onChange={e => setRej({ ...rej, reason: e.target.value })} data-testid="pv-reject-reason">{d.reasons.map(x => <option key={x}>{x}</option>)}</select>
            <input className="input-field" placeholder={rej.reason === "Other" ? "Note (required)" : "Note (optional)"} value={rej.note || ""} onChange={e => setRej({ ...rej, note: e.target.value })} data-testid="pv-reject-note" />
            <button onClick={reject} className="btn-primary text-sm" data-testid="pv-reject-confirm">Reject</button>
          </div>
        </div>
      )}
    </div>
  );
}

function AllPromos({ claims }) {
  const [items, setItems] = useState([]);
  const load = useCallback(() => api.get(claims ? "/admin/promo-claims" : "/admin/promos").then(r => setItems(r.data.items)), [claims]);
  useEffect(() => { load(); }, [load]);
  const run = async (fn, msg) => { try { await fn(); toast.success(msg); load(); } catch (e) { toast.error(formatErr(e.response?.data?.detail)); } };
  return (
    <div className="card divide-y divide-slate-100">
      {items.length === 0 && <div className="p-6 text-sm text-slate-400">Nothing here.</div>}
      {items.map(r => (
        <div key={r.id} className="p-3 flex flex-wrap items-center justify-between gap-2 text-sm" data-testid={`promo-row-${r.id}`}>
          <div><b>{r.creator}</b> · {r.song} · {r.artist}
            <div className="text-xs text-slate-500">Live: {r.live?.status || "—"} {r.live?.verified_by_name ? `· verified by ${r.live.verified_by_name} ${dt(r.live.verified_at)}` : ""} {r.final_status ? `· final payment ${r.final_status}` : ""} {r.final_hold ? "· ON HOLD" : ""} {r.taken_down_at ? `· taken down${r.takedown_authorised ? " (authorised)" : ""}` : ""}</div>
            {r.claim && <div className="text-xs">Claim ({r.claim.status}): {r.claim.reason}</div>}</div>
          <div className="flex gap-2 flex-wrap">
            {claims && r.claim?.status === "open" && <>
              <button onClick={() => run(() => api.post(`/admin/promo-claims/${r.id}`, { upheld: true }), "Claim upheld — creator asked to redo")} className="btn-primary text-xs" data-testid={`claim-uphold-${r.id}`}>Uphold</button>
              <button onClick={() => run(() => api.post(`/admin/promo-claims/${r.id}`, { upheld: false }), "Claim dismissed")} className="btn-outline text-xs" data-testid={`claim-dismiss-${r.id}`}>Dismiss</button></>}
            {!claims && r.live?.url && !r.taken_down_at && <button onClick={() => window.confirm("Mark this post as taken down?") && run(() => api.post(`/admin/promos/${r.id}/takedown`), "Marked taken down")} className="btn-outline text-xs" data-testid={`promo-takedown-${r.id}`}>Taken down</button>}
            {!claims && r.final_hold && <>
              <button onClick={() => run(() => api.post(`/admin/promos/${r.id}/final-hold`, { on: true }), "Final payment released")} className="btn-primary text-xs" data-testid={`promo-release-${r.id}`}>Release final payment</button>
              <button onClick={() => run(() => api.post(`/admin/promos/${r.id}/final-hold`, { on: false }), "Final payment withheld")} className="btn-outline text-xs" data-testid={`promo-withhold-${r.id}`}>Withhold</button></>}
          </div>
        </div>
      ))}
    </div>
  );
}

function Rules() {
  const [s, setS] = useState(null);
  useEffect(() => { api.get("/admin/promo-rules").then(r => setS(r.data)); }, []);
  if (!s) return null;
  const F = [["draft_deadline_hours", "Creator draft deadline after accepting (hours)"], ["redraft_hours", "Creator re-draft deadline after request (hours)"],
    ["review_hours", "Artist review window (hours)"], ["live_url_hours", "Creator must submit live link within (hours of approval)"], ["verify_working_days", "Team verifies within (working days)"],
    ["claim_hours", "Brief-violation claim window (hours)"], ["withdraw_promos", "Completed promos to unlock withdrawal"],
    ["withdraw_inactive_days", "Unlock withdrawal after no new promo for (days)"], ["advance_threshold_inr", "Advance only above (₹)"], ["advance_pct", "Advance (%)"],
    ["advance_final_days", "Final payment after (days live)"], ["rate_cooldown_days", "Rate request cooldown (days)"],
    ["cancel_after_days", "Artist can cancel a non-delivering creator after (days)"], ["draft_reminder_hour_ist", "Daily draft reminder hour (IST, 0–23)"]];
  const LISTS = [["draft_deadline_reminders", "Draft reminders at hours left"], ["redraft_reminders", "Re-draft reminders at hours left"],
    ["reminder_hours", "Artist review reminders at hours left"], ["live_url_reminders", "Live link reminders at hours left"]];
  const save = async () => {
    const lists = Object.fromEntries(LISTS.map(([k]) => [k, String(s[k]).split(",").map(Number).filter(Boolean)]));
    try { const { data } = await api.put("/admin/promo-rules", { ...s, ...lists }); setS(data); toast.success("Saved"); }
    catch (e) { toast.error(formatErr(e.response?.data?.detail)); }
  };
  return (
    <div className="card p-5 grid md:grid-cols-2 gap-3 max-w-3xl" data-testid="promo-rules">
      {F.map(([k, l]) => <label key={k} className="text-xs font-bold text-slate-600">{l}<input type="number" className="input-field mt-1" value={s[k]} onChange={e => setS({ ...s, [k]: e.target.value })} data-testid={`rule-${k}`} /></label>)}
      {LISTS.map(([k, l]) => <label key={k} className="text-xs font-bold text-slate-600">{l} (comma separated)<input className="input-field mt-1" value={s[k]} onChange={e => setS({ ...s, [k]: e.target.value })} data-testid={`rule-${k}`} /></label>)}
      <div className="md:col-span-2"><button onClick={save} className="btn-primary" data-testid="rules-save">Save settings</button></div>
    </div>
  );
}

export default function PromoVerification() {
  const [tab, setTab] = useState("queue");
  const T = [["queue", "Awaiting verification"], ["all", "All promos"], ["claims", "Brief-violation claims"], ["rules", "Settings"]];
  return (
    <div className="p-6 md:p-8 max-w-7xl" data-testid="promo-verification-page">
      <h1 className="text-3xl font-heading font-extrabold text-slate-900 mb-4">Promo Verification</h1>
      <div className="flex gap-2 mb-4 flex-wrap">{T.map(([k, l]) => <button key={k} onClick={() => setTab(k)} className={`text-xs px-3 py-1.5 rounded-full font-bold ${tab === k ? "bg-slate-900 text-white" : "bg-white border border-[#EDEDF0] text-slate-600"}`} data-testid={`pv-tab-${k}`}>{l}</button>)}</div>
      {tab === "queue" && <Queue />}{tab === "all" && <AllPromos />}{tab === "claims" && <AllPromos claims />}{tab === "rules" && <Rules />}
    </div>
  );
}
