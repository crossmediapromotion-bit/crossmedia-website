import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import api, { formatErr } from "@/lib/api";
import { ReferralLeaderboard } from "@/pages/admin/ReferralLeaderboard";

const STATUS = [["", "All"], ["signed_up", "Signed up"], ["pending_review", "Pending review"], ["earned", "Earned"], ["rejected", "Rejected"], ["reversed", "Reversed"]];
const LABEL = Object.fromEntries(STATUS);
const err = (e) => toast.error(formatErr(e.response?.data?.detail) || "Something went wrong");
const fmt = (s) => (s ? new Date(s).toLocaleDateString() : "—");

function SettingsCard() {
  const [s, setS] = useState(null);
  useEffect(() => { api.get("/admin/referrals/settings").then(r => setS(r.data)).catch(err); }, []);
  if (!s) return null;
  const save = async () => {
    try { const { data } = await api.put("/admin/referrals/settings", { ...s, new_user_credits: +s.new_user_credits, referrer_credits: +s.referrer_credits, monthly_cap: +s.monthly_cap, blocked_services: String(s.blocked_services_text ?? (s.blocked_services || []).join(", ")).split(",").map(x => x.trim()).filter(Boolean), expiry_days: s.expiry_days === "" || s.expiry_days == null ? null : +s.expiry_days }); setS(data); toast.success("Referral settings saved"); } catch (e) { err(e); }
  };
  const num = (k, label) => (
    <label className="block"><div className="text-xs font-bold text-slate-600 mb-1">{label}</div>
      <input type="number" min="0" className="input-field" value={s[k]} onChange={e => setS({ ...s, [k]: e.target.value })} data-testid={`ref-setting-${k}`} /></label>
  );
  return (
    <div className="card p-5 space-y-4" data-testid="ref-settings">
      <div className="flex items-center justify-between">
        <h2 className="font-heading font-bold text-slate-900">Program settings</h2>
        <label className="flex items-center gap-2 text-sm font-semibold cursor-pointer"><input type="checkbox" checked={s.enabled} onChange={e => setS({ ...s, enabled: e.target.checked })} data-testid="ref-setting-enabled" />Referral program on</label>
      </div>
      <div className="grid sm:grid-cols-3 gap-3">
        {num("new_user_credits", "Credits for the new user")}
        {num("referrer_credits", "Credits for the referrer")}
        {num("monthly_cap", "Max rewarded referrals / account / month")}
      </div>
      <label className="block"><div className="text-xs font-bold text-slate-600 mb-1">Referral credits are blocked on (service keys, comma separated — e.g. influencer_marketing, pages_network, show_bookings, legal_consultation or a service page slug)</div>
        <input className="input-field font-mono text-sm" value={s.blocked_services_text ?? (s.blocked_services || []).join(", ")} onChange={e => setS({ ...s, blocked_services_text: e.target.value })} data-testid="ref-setting-blocked" /></label>
      <div className="flex flex-wrap items-end gap-3">
        <label className="flex items-center gap-2 text-sm font-semibold cursor-pointer"><input type="checkbox" checked={!!s.expiry_enabled} onChange={e => setS({ ...s, expiry_enabled: e.target.checked })} data-testid="ref-setting-expiry-enabled" />Referral credits expire</label>
        <label className="block"><div className="text-xs font-bold text-slate-600 mb-1">After (days)</div>
          <input type="number" min="1" className="input-field w-32" value={s.expiry_days ?? ""} onChange={e => setS({ ...s, expiry_days: e.target.value })} data-testid="ref-setting-expiry-days" /></label>
        <span className="text-xs text-slate-500">Off by default. Referral credits currently never expire.</span>
      </div>
      <p className="text-xs text-slate-500">Changes apply to new referrals only. Credits already earned are never recalculated.</p>
      <button type="button" onClick={save} className="btn-primary" data-testid="ref-settings-save">Save settings</button>
    </div>
  );
}

function AccountCard() {
  const [email, setEmail] = useState("");
  const [d, setD] = useState(null);
  const look = async () => { try { const r = await api.get(`/admin/referrals/account?email=${encodeURIComponent(email.trim())}`); setD(r.data); } catch (e) { setD(null); err(e); } };
  return (
    <div className="card p-5 space-y-3" data-testid="ref-account">
      <h2 className="font-heading font-bold text-slate-900">Account balances</h2>
      <div className="flex gap-2"><input className="input-field" placeholder="Account email" value={email} onChange={e => setEmail(e.target.value)} data-testid="ref-account-email" /><button type="button" onClick={look} className="btn-primary" data-testid="ref-account-lookup">Look up</button></div>
      {d && (
        <div className="space-y-2">
          <div className="text-sm"><b>{d.user.name || d.user.email}</b> — Credits <b className="font-mono" data-testid="ref-account-purchased">{d.purchased_credits}</b> · Referral credits <b className="font-mono" data-testid="ref-account-referral">{d.referral_credits}</b></div>
          <div className="max-h-60 overflow-y-auto text-xs space-y-1" data-testid="ref-account-history">
            {d.history.length === 0 && <div className="text-slate-400">No referral credit movements.</div>}
            {d.history.map((t, i) => <div key={i} className="flex justify-between gap-2 bg-slate-50 rounded p-2"><span>{t.created_at?.slice(0, 10)} · {t.note || t.package_name || t.type}</span><span className="font-mono font-bold">{t.bonus_credits_added > 0 ? "+" : ""}{t.bonus_credits_added}</span></div>)}
          </div>
        </div>
      )}
    </div>
  );
}

function AdjustCard({ onDone }) {
  const [f, setF] = useState({ email: "", amount: "", note: "" });
  const submit = async () => {
    if (!f.note.trim()) return toast.error("A note is required");
    try { const { data } = await api.post("/admin/referrals/adjust", { ...f, amount: parseInt(f.amount, 10) || 0 }); toast.success(`Done. New balance: ${data.balance} credits`); setF({ email: "", amount: "", note: "" }); onDone(); } catch (e) { err(e); }
  };
  return (
    <div className="card p-5 space-y-3" data-testid="ref-adjust">
      <h2 className="font-heading font-bold text-slate-900">Manual credit or reversal</h2>
      <div className="grid sm:grid-cols-[2fr_1fr] gap-3">
        <input className="input-field" placeholder="Account email" value={f.email} onChange={e => setF({ ...f, email: e.target.value })} data-testid="ref-adjust-email" />
        <input className="input-field" type="number" placeholder="Credits (use − to reverse)" value={f.amount} onChange={e => setF({ ...f, amount: e.target.value })} data-testid="ref-adjust-amount" />
      </div>
      <input className="input-field" placeholder="Note (required)" value={f.note} onChange={e => setF({ ...f, note: e.target.value })} data-testid="ref-adjust-note" />
      <button type="button" onClick={submit} className="btn-primary" data-testid="ref-adjust-submit">Apply</button>
    </div>
  );
}

function Row({ r, reload }) {
  const act = async (path, body) => { try { await api.post(`/admin/referrals/${r.id}/${path}`, body); toast.success("Updated"); reload(); } catch (e) { err(e); } };
  const refund = (kind) => { const note = window.prompt(`Note for this ${kind} (required)`); if (note && note.trim()) act("payment-refunded", { note, kind }); };
  return (
    <tr className="border-b border-[#EDEDF0] last:border-0 align-top" data-testid={`ref-row-${r.id}`}>
      <td className="px-4 py-3"><div className="font-semibold text-slate-900">{r.referrer_name || "—"}</div><div className="text-xs text-slate-500">{r.referrer_email} · {r.code}</div></td>
      <td className="px-4 py-3"><div className="font-semibold text-slate-900">{r.referred_name}</div><div className="text-xs text-slate-500">{r.referred_email}</div></td>
      <td className="px-4 py-3 text-slate-600 whitespace-nowrap">{fmt(r.created_at)}</td>
      <td className="px-4 py-3"><span className="px-2 py-0.5 rounded-full text-xs font-bold bg-slate-100 text-slate-700" data-testid={`ref-status-${r.id}`}>{LABEL[r.status]}</span>
        {r.flag_labels.length > 0 && <div className="mt-1 text-xs text-amber-700">{r.flag_labels.join(", ")}</div>}</td>
      <td className="px-4 py-3 text-slate-900 font-semibold">{r.credits_paid}</td>
      <td className="px-4 py-3 whitespace-nowrap space-x-2">
        {r.status === "pending_review" && <>
          <button type="button" onClick={() => act("approve", { note: "" })} className="text-xs font-bold text-emerald-700 hover:underline" data-testid={`ref-approve-${r.id}`}>Approve</button>
          <button type="button" onClick={() => act("reject", { note: "" })} className="text-xs font-bold text-red-600 hover:underline" data-testid={`ref-reject-${r.id}`}>Reject</button>
        </>}
        {r.purchased && !["reversed", "rejected"].includes(r.status) && <>
          <button type="button" onClick={() => refund("refund")} className="text-xs font-bold text-slate-600 hover:underline" data-testid={`ref-refund-${r.id}`}>Mark refunded</button>
          <button type="button" onClick={() => refund("chargeback")} className="text-xs font-bold text-slate-600 hover:underline" data-testid={`ref-chargeback-${r.id}`}>Chargeback</button>
        </>}
      </td>
    </tr>
  );
}

export default function AdminReferrals() {
  const [q, setQ] = useState({ status: "", date_from: "", date_to: "" });
  const [d, setD] = useState(null);
  const load = useCallback(() => {
    const p = Object.fromEntries(Object.entries(q).filter(([, v]) => v));
    api.get("/admin/referrals", { params: p }).then(r => setD(r.data)).catch(err);
  }, [q]);
  useEffect(() => { load(); }, [load]);
  return (
    <div className="space-y-6 p-6 md:p-8" data-testid="admin-referrals">
      <h1 className="text-3xl font-heading font-extrabold text-slate-900">Referrals</h1>
      {d && <div className="grid sm:grid-cols-3 gap-4">
        {[["Referrals this month", d.totals.referrals_this_month, "month"], ["Credits given out this month", d.totals.credits_this_month, "credits"], ["Pending review", d.totals.pending_review, "pending"]].map(([l, v, k]) => (
          <div key={k} className="card p-5" data-testid={`ref-total-${k}`}><div className="text-xs font-bold uppercase tracking-wider text-slate-500">{l}</div><div className="text-3xl font-heading font-extrabold text-slate-900 mt-1">{v}</div></div>
        ))}
      </div>}
      <div className="grid lg:grid-cols-2 gap-4"><SettingsCard /><div className="space-y-4"><AdjustCard onDone={load} /><AccountCard /></div></div>
      <ReferralLeaderboard />
      <div className="card p-5 space-y-4">
        <div className="flex flex-wrap gap-3 items-end">
          <label><div className="text-xs font-bold text-slate-600 mb-1">Status</div><select className="input-field" value={q.status} onChange={e => setQ({ ...q, status: e.target.value })} data-testid="ref-filter-status">{STATUS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></label>
          <label><div className="text-xs font-bold text-slate-600 mb-1">From</div><input type="date" className="input-field" value={q.date_from} onChange={e => setQ({ ...q, date_from: e.target.value })} data-testid="ref-filter-from" /></label>
          <label><div className="text-xs font-bold text-slate-600 mb-1">To</div><input type="date" className="input-field" value={q.date_to} onChange={e => setQ({ ...q, date_to: e.target.value })} data-testid="ref-filter-to" /></label>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm" data-testid="ref-table">
            <thead><tr className="text-left text-xs uppercase tracking-wider text-slate-500 border-b border-[#EDEDF0]"><th className="px-4 py-2">Referrer</th><th className="px-4 py-2">Referred user</th><th className="px-4 py-2">Date</th><th className="px-4 py-2">Status</th><th className="px-4 py-2">Credits paid</th><th className="px-4 py-2">Actions</th></tr></thead>
            <tbody>{d?.referrals.map(r => <Row key={r.id} r={r} reload={load} />)}</tbody>
          </table>
          {d && !d.referrals.length && <p className="text-center text-sm text-slate-500 py-8" data-testid="ref-table-empty">No referrals match these filters.</p>}
        </div>
      </div>
      {d?.log.length > 0 && <div className="card p-5" data-testid="ref-log">
        <h2 className="font-heading font-bold text-slate-900 mb-3">Activity log</h2>
        <ul className="space-y-1.5 text-sm">{d.log.map(l => <li key={l.id} className="text-slate-600"><span className="text-slate-400">{fmt(l.created_at)}</span> · <b className="text-slate-800">{l.action.replace("_", " ")}</b>{l.user_email ? ` · ${l.user_email}` : ""}{l.amount ? ` · ${l.amount > 0 ? "+" : ""}${l.amount} credits` : ""}{l.note ? ` — ${l.note}` : ""}</li>)}</ul>
      </div>}
    </div>
  );
}
