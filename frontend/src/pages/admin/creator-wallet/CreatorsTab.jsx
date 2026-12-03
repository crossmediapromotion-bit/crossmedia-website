import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import api, { formatErr } from "@/lib/api";
import { fmtMoney, fmtDate } from "@/lib/money";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { photoUrl } from "@/components/creator/ProfilePhotoField";

const err = (e) => toast.error(formatErr(e.response?.data?.detail) || "Something went wrong");

function AwardForm({ c, rules, onDone }) {
  const [f, setF] = useState({ rule_key: rules[0]?.key || "", amount_inr: Math.abs(rules[0]?.amount_inr || 0), campaign_label: "", note: "" });
  const pick = (k) => { const r = rules.find(x => x.key === k); setF({ ...f, rule_key: k, amount_inr: r ? Math.abs(r.amount_inr) : "" }); };
  const submit = async () => { try { await api.post(`/admin/creator-wallets/${c.id}/bonus`, { ...f, amount_inr: Number(f.amount_inr) }); toast.success("Bonus updated"); onDone(); } catch (e) { err(e); } };
  return (
    <div className="space-y-3" data-testid="award-form">
      <select className="input-field" value={f.rule_key} onChange={e => pick(e.target.value)} data-testid="award-rule">
        {rules.map(r => <option key={r.key} value={r.key}>{r.amount_inr < 0 ? "Deduct" : "Award"} — {r.label}</option>)}
        <option value="other_award">Award — other (describe in note)</option><option value="other_deduct">Deduct — other (describe in note)</option>
      </select>
      <input type="number" className="input-field" value={f.amount_inr} onChange={e => setF({ ...f, amount_inr: e.target.value })} placeholder="Amount in ₹" data-testid="award-amount" />
      <input className="input-field" value={f.campaign_label} onChange={e => setF({ ...f, campaign_label: e.target.value })} placeholder="Campaign" data-testid="award-campaign" />
      <input className="input-field" value={f.note} onChange={e => setF({ ...f, note: e.target.value })} placeholder="Note" data-testid="award-note" />
      <p className="text-xs text-slate-500">Amounts are in INR and converted to the creator's currency at today's rate, then locked.</p>
      <button type="button" onClick={submit} className="btn-primary w-full justify-center" data-testid="award-submit">Save</button>
    </div>
  );
}

function EarningForm({ c, onDone }) {
  const [f, setF] = useState({ amount_inr: "", campaign_label: "", earned_on: new Date().toISOString().slice(0, 10), note: "" });
  const submit = async () => { try { await api.post(`/admin/creator-wallets/${c.id}/earnings`, { ...f, amount_inr: Number(f.amount_inr) }); toast.success("Earnings added"); onDone(); } catch (e) { err(e); } };
  return (
    <div className="space-y-3" data-testid="earning-form">
      <input className="input-field" value={f.campaign_label} onChange={e => setF({ ...f, campaign_label: e.target.value })} placeholder="Campaign" data-testid="earning-campaign" />
      <input type="number" className="input-field" value={f.amount_inr} onChange={e => setF({ ...f, amount_inr: e.target.value })} placeholder="Amount in ₹" data-testid="earning-amount" />
      <input type="date" className="input-field" value={f.earned_on} onChange={e => setF({ ...f, earned_on: e.target.value })} data-testid="earning-date" />
      <input className="input-field" value={f.note} onChange={e => setF({ ...f, note: e.target.value })} placeholder="Note (required)" data-testid="earning-note" />
      <button type="button" onClick={submit} className="btn-primary w-full justify-center" data-testid="earning-submit">Add earnings</button>
    </div>
  );
}

function HistoryTable({ cid }) {
  const [rows, setRows] = useState(null);
  useEffect(() => { api.get(`/admin/creator-wallets/${cid}/ledger`).then(r => setRows(r.data)).catch(err); }, [cid]);
  if (!rows) return <p className="text-sm text-slate-400">Loading…</p>;
  if (!rows.length) return <p className="text-sm text-slate-500" data-testid="history-empty">No balance changes yet.</p>;
  return (
    <div className="overflow-x-auto"><table className="w-full text-xs" data-testid="history-table">
      <thead><tr className="text-left text-slate-500 border-b border-[#EDEDF0]"><th className="py-1 pr-2">Date</th><th className="pr-2">Wallet</th><th className="pr-2">Campaign</th><th className="pr-2">Reason</th><th className="pr-2">Amount</th><th className="pr-2">INR</th><th>By</th></tr></thead>
      <tbody>{rows.map(r => (
        <tr key={r.id} className="border-b border-[#EDEDF0] last:border-0"><td className="py-1 pr-2 whitespace-nowrap">{fmtDate(r.created_at)}</td><td className="pr-2">{r.wallet}</td><td className="pr-2">{r.campaign_label || "—"}</td>
          <td className="pr-2">{r.reason}</td><td className="pr-2 whitespace-nowrap">{r.amount_local < 0 ? "−" : ""}{fmtMoney(Math.abs(r.amount_local), r.currency)}</td><td className="pr-2">{Math.round(r.amount_inr)}</td><td>{r.by_name || r.source}</td></tr>
      ))}</tbody>
    </table></div>
  );
}

export function CreatorsTab({ rules }) {
  const [crossed, setCrossed] = useState(false);
  const [q, setQ] = useState("");
  const [rows, setRows] = useState(null);
  const [modal, setModal] = useState(null);
  const load = useCallback(() => { api.get("/admin/creator-wallets", { params: { crossed, q } }).then(r => setRows(r.data)).catch(err); }, [crossed, q]);
  useEffect(() => { load(); }, [load]);
  const done = () => { setModal(null); load(); };
  const removePhoto = async (c) => {
    const reason = window.prompt("Why is this photo unsuitable? (the creator will be emailed)");
    if (!reason?.trim()) return;
    try { await api.post(`/admin/creators/${c.id}/remove-photo`, { reason: reason.trim() }); toast.success("Photo removed"); load(); } catch (e) { err(e); }
  };
  return (
    <div className="card p-5 space-y-4" data-testid="creators-tab">
      <div className="flex flex-wrap gap-3 items-center">
        <input className="input-field max-w-xs" placeholder="Search name or email" value={q} onChange={e => setQ(e.target.value)} data-testid="creators-search" />
        <label className="flex items-center gap-2 text-sm font-semibold cursor-pointer"><input type="checkbox" checked={crossed} onChange={e => setCrossed(e.target.checked)} data-testid="creators-crossed" />Crossed the bonus threshold</label>
      </div>
      <div className="overflow-x-auto"><table className="w-full text-sm" data-testid="creators-table">
        <thead><tr className="text-left text-xs uppercase tracking-wider text-slate-500 border-b border-[#EDEDF0]"><th className="px-3 py-2">Creator</th><th className="px-3 py-2">Earnings</th><th className="px-3 py-2">Bonus</th><th className="px-3 py-2">Actions</th></tr></thead>
        <tbody>{rows?.map(c => (
          <tr key={c.id} className="border-b border-[#EDEDF0] last:border-0" data-testid={`creator-row-${c.id}`}>
            <td className="px-3 py-2"><div className="flex items-center gap-3">
              {c.profile_photo ? <img src={photoUrl(c.profile_photo)} alt="" className="w-10 h-10 rounded-full object-cover" data-testid={`creator-photo-${c.id}`} /> : <div className="w-10 h-10 rounded-full bg-slate-100 text-[9px] text-slate-400 flex items-center justify-center text-center leading-tight">{c.photo_status === "removed" ? "Removed" : "No photo"}</div>}
              <div><div className="font-semibold text-slate-900">{c.name}</div><div className="text-xs text-slate-500">{c.email} · {c.currency}</div></div></div></td>
            <td className="px-3 py-2">{fmtMoney(c.earnings, c.currency)}{c.earnings_processing > 0 && <div className="text-xs text-slate-500">+{fmtMoney(c.earnings_processing, c.currency)} processing</div>}</td>
            <td className="px-3 py-2">{fmtMoney(c.bonus, c.currency)} <span className="text-xs text-slate-500">/ {fmtMoney(c.threshold, c.currency)}</span>{c.crossed && <span className="ml-2 px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 text-xs font-bold">Crossed</span>}</td>
            <td className="px-3 py-2 whitespace-nowrap space-x-3 text-xs font-bold">
              <button type="button" onClick={() => setModal({ c, type: "award" })} className="text-pink-700 hover:underline" data-testid={`creator-award-${c.id}`}>Award / deduct</button>
              <button type="button" onClick={() => setModal({ c, type: "earning" })} className="text-slate-700 hover:underline" data-testid={`creator-earning-${c.id}`}>Add earnings</button>
              <button type="button" onClick={() => setModal({ c, type: "history" })} className="text-slate-500 hover:underline" data-testid={`creator-history-${c.id}`}>History</button>
              {c.profile_photo && <button type="button" onClick={() => removePhoto(c)} className="text-red-600 hover:underline" data-testid={`creator-remove-photo-${c.id}`}>Remove photo</button>}
            </td>
          </tr>
        ))}</tbody>
      </table>{rows && !rows.length && <p className="text-center text-sm text-slate-500 py-6">No creators match.</p>}</div>
      <Dialog open={!!modal} onOpenChange={o => { if (!o) setModal(null); }}>
        <DialogContent className={`bg-white ${modal?.type === "history" ? "max-w-3xl" : "max-w-md"} max-h-[90vh] overflow-y-auto`}>
          <DialogHeader><DialogTitle>{modal?.c.name} — {modal?.type === "award" ? "Award or deduct bonus" : modal?.type === "earning" ? "Add campaign earnings" : "Balance history"}</DialogTitle></DialogHeader>
          {modal?.type === "award" && <AwardForm c={modal.c} rules={rules} onDone={done} />}
          {modal?.type === "earning" && <EarningForm c={modal.c} onDone={done} />}
          {modal?.type === "history" && <HistoryTable cid={modal.c.id} />}
        </DialogContent>
      </Dialog>
    </div>
  );
}
