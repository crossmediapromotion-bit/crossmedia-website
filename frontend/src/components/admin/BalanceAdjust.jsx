import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { X } from "lucide-react";
import api from "@/lib/api";

const fmtAmt = (n, unit) => unit === "inr" ? `₹${Number(n || 0).toLocaleString("en-IN", { maximumFractionDigits: 2 })}` : `${Number(n || 0).toLocaleString("en-IN")} credits`;
const newKey = () => (window.crypto?.randomUUID ? window.crypto.randomUUID() : `${Date.now()}-${Math.random()}`);
const err = (e) => toast.error(e.response?.data?.detail || "Something went wrong");

function History({ rows, unit }) {
  if (!rows.length) return <div className="text-xs text-slate-400">No transactions yet.</div>;
  return (
    <table className="w-full text-xs" data-testid="adjust-history">
      <thead><tr className="text-left text-slate-500"><th className="py-1">Date</th><th>Type</th><th>Details</th><th>Change</th><th>Amount</th><th>Status</th></tr></thead>
      <tbody>{rows.map(r => (
        <tr key={r.id} className="border-t border-slate-100" data-testid={`adjust-history-row-${r.id}`}>
          <td className="py-1 whitespace-nowrap">{r.at ? new Date(r.at).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : "—"}</td>
          <td className={r.type === "ADJUSTMENT" ? "font-bold text-amber-700" : ""}>{r.type}</td>
          <td className="max-w-xs break-words">{r.details}</td>
          <td className="font-mono">{r.change > 0 ? "+" : ""}{unit === "inr" ? Number(r.change || 0).toLocaleString("en-IN") : r.change}</td>
          <td className="font-mono">{r.amount_inr ? `₹${Number(r.amount_inr).toLocaleString("en-IN")}` : "—"}</td>
          <td>{r.status || "—"}</td>
        </tr>
      ))}</tbody>
    </table>
  );
}

function AdjustModal({ data, onClose, onDone }) {
  const [f, setF] = useState({ balance: "", direction: "add", amount: "", reason: "" });
  const [preview, setPreview] = useState(null);
  const [busy, setBusy] = useState(false);
  const key = useRef(newKey());
  const busyRef = useRef(false);
  const body = { ...f, amount: Number(f.amount) };
  const review = async () => {
    if (!f.balance) return toast.error("Choose which balance to adjust");
    if (!(Number(f.amount) > 0)) return toast.error("Enter an amount above zero");
    if (!f.reason.trim()) return toast.error("Type a reason for this adjustment");
    try { setPreview((await api.post(`/admin/accounts/${data.account.id}/adjust`, { ...body, confirm: false })).data); } catch (e) { err(e); }
  };
  const confirm = async () => {
    if (busyRef.current) return;
    busyRef.current = true; setBusy(true);
    try {
      await api.post(`/admin/accounts/${data.account.id}/adjust`, { ...body, confirm: true, idem_key: key.current });
      toast.success("Balance adjusted"); onDone();
    } catch (e) { err(e); busyRef.current = false; setBusy(false); key.current = newKey(); }
  };
  return (
    <div className="fixed inset-0 bg-black/60 z-[60] flex items-start md:items-center justify-center p-4 overflow-y-auto" onClick={onClose}>
      <div className="bg-white rounded-2xl w-full max-w-md p-6 my-6" onClick={e => e.stopPropagation()} data-testid="adjust-modal">
        <div className="flex justify-between items-start mb-4"><div className="text-xl font-heading font-extrabold text-slate-900">Adjust balance</div>
          <button onClick={onClose} aria-label="Close" data-testid="adjust-close"><X className="w-5 h-5 text-slate-400" /></button></div>
        {!preview ? <AdjustForm data={data} f={f} setF={setF} onReview={review} /> : <AdjustConfirm p={preview} busy={busy} onBack={() => setPreview(null)} onConfirm={confirm} />}
      </div>
    </div>
  );
}

function AdjustForm({ data, f, setF, onReview }) {
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  return (
    <div className="space-y-3 text-sm">
      <div><div className="text-xs font-bold text-slate-500 uppercase mb-1">Which balance</div>
        {Object.entries(data.labels).map(([k, l]) => (
          <label key={k} className="flex items-center gap-2 py-1"><input type="radio" name="balance" checked={f.balance === k} onChange={() => setF({ ...f, balance: k })} data-testid={`adjust-balance-${k}`} />{l} <span className="text-slate-400">({fmtAmt(data.balances[k], data.unit)})</span></label>
        ))}</div>
      <div className="flex gap-2">{[["add", "Add"], ["deduct", "Deduct"]].map(([v, l]) => <button key={v} type="button" onClick={() => setF({ ...f, direction: v })} className={`chip ${f.direction === v ? "active" : ""}`} data-testid={`adjust-direction-${v}`}>{l}</button>)}</div>
      <div><div className="text-xs font-bold text-slate-500 uppercase mb-1">Amount {data.unit === "inr" ? "(₹)" : "(credits)"}</div><input type="number" min="0" step={data.unit === "inr" ? "0.01" : "1"} className="input-field" value={f.amount} onChange={set("amount")} data-testid="adjust-amount" /></div>
      <div><div className="text-xs font-bold text-slate-500 uppercase mb-1">Reason <span className="text-pink-600">*</span></div><textarea rows={3} maxLength={500} className="input-field" value={f.reason} onChange={set("reason")} data-testid="adjust-reason" /></div>
      <button onClick={onReview} disabled={!f.balance || !(Number(f.amount) > 0) || !f.reason.trim()} className="btn-primary w-full justify-center disabled:opacity-40" data-testid="adjust-review">Review</button>
    </div>
  );
}

function AdjustConfirm({ p, busy, onBack, onConfirm }) {
  const rows = [["Account", `${p.account_name} (${p.account_email})`], ["Balance", p.balance_label], ["Balance before", fmtAmt(p.before, p.unit)],
    ["Amount", `${p.direction === "add" ? "+" : "−"}${fmtAmt(p.amount, p.unit)}`], ["Balance after", fmtAmt(p.after, p.unit)], ["Reason", p.reason]];
  return (
    <div className="space-y-4 text-sm" data-testid="adjust-confirm">
      <dl className="grid grid-cols-[120px_1fr] gap-y-2">{rows.map(([k, v]) => <div key={k} className="contents"><dt className="text-slate-500">{k}</dt><dd className="font-semibold text-slate-900 break-words" data-testid={`adjust-confirm-${k.toLowerCase().replace(/ /g, "-")}`}>{v}</dd></div>)}</dl>
      <p className="text-xs text-slate-600">No invoice is created. This shows as an ADJUSTMENT on the account's statement and cannot be edited or deleted.</p>
      <div className="flex gap-2"><button onClick={onBack} className="btn-outline flex-1 justify-center" data-testid="adjust-back">Back</button>
        <button onClick={onConfirm} disabled={busy} className="btn-primary flex-1 justify-center disabled:opacity-40" data-testid="adjust-confirm-btn">{busy ? "Saving…" : "Confirm"}</button></div>
    </div>
  );
}

export function AccountBalances({ u }) {
  const [data, setData] = useState(null);
  const [open, setOpen] = useState(false);
  const load = () => api.get(`/admin/accounts/${u.id}/balances`).then(r => setData(r.data)).catch(() => {});
  useEffect(() => { load(); }, [u.id]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!data) return null;
  return (
    <div className="mt-4 border-t border-slate-200 pt-3 space-y-3" data-testid={`account-balances-${u.id}`}>
      <div className="flex flex-wrap items-center gap-4">
        {Object.entries(data.labels).map(([k, l]) => <div key={k} className="text-xs"><span className="text-slate-500">{l}: </span><b className="font-mono" data-testid={`account-balance-${k}`}>{fmtAmt(data.balances[k], data.unit)}</b></div>)}
        <button onClick={() => setOpen(true)} className="btn-outline text-xs" data-testid="adjust-open">Adjust balance</button>
      </div>
      <History rows={data.history} unit={data.unit} />
      {open && <AdjustModal data={data} onClose={() => setOpen(false)} onDone={() => { setOpen(false); load(); }} />}
    </div>
  );
}

export function AdjustmentSummary() {
  const [s, setS] = useState(null);
  useEffect(() => { api.get("/admin/adjustments/summary").then(r => setS(r.data)).catch(() => {}); }, []);
  if (!s) return null;
  return (
    <div className="card p-4 mb-6 text-sm text-slate-800" data-testid="adjustment-summary">
      Credits added manually this month: <b data-testid="adjustment-summary-credits">{s.credits.toLocaleString("en-IN")}</b> across <b data-testid="adjustment-summary-accounts">{s.credit_accounts}</b> account{s.credit_accounts === 1 ? "" : "s"}.
      {s.creator_accounts > 0 && <span className="ml-1">Creator balances added manually: <b>₹{s.creator_inr.toLocaleString("en-IN")}</b> across <b>{s.creator_accounts}</b> account{s.creator_accounts === 1 ? "" : "s"}.</span>}
    </div>
  );
}
