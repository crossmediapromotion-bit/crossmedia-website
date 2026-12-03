import { useCallback, useEffect, useState } from "react";
import { FromDashboardBack } from "@/components/nav/BackLink";
import { toast } from "sonner";
import api, { API, formatErr } from "@/lib/api";
import { fmtMoney } from "@/lib/money";
import { PersonLink } from "@/components/admin/ContactActions";
import { useIsOwner } from "@/lib/access";

const STATUS = [["", "All"], ["pending", "Pending (requested + under review)"], ["requested", "Requested"], ["under_review", "Under review"], ["approved", "Approved"], ["paid", "Paid"], ["rejected", "Rejected"], ["cancelled", "Cancelled"]];
const LABEL = Object.fromEntries(STATUS);
const err = (e) => toast.error(formatErr(e.response?.data?.detail) || "Something went wrong");
const PAY_KEYS = [["upi_id", "UPI ID"], ["account_number", "Account no."], ["ifsc", "IFSC"], ["iban", "IBAN"], ["sort_code", "Sort code"], ["routing_number", "Routing"], ["transit_number", "Transit"], ["institution_number", "Institution"], ["bsb", "BSB"], ["swift", "SWIFT"], ["bank_name", "Bank"], ["account_holder", "Account holder"], ["pan", "PAN"], ["tax_id", "Tax ID"]];

function Detail({ r, reload }) {
  const owner = useIsOwner();
  const [ledger, setLedger] = useState(null);
  useEffect(() => { api.get(`/admin/creator-wallets/${r.creator_id}/ledger`).then(x => setLedger(x.data.slice(0, 15))); }, [r.creator_id]);
  const act = async (path, body) => { try { await api.post(`/admin/payout-requests/${r.id}/${path}`, body); toast.success("Updated"); reload(); } catch (e) { err(e); } };
  const ask = (path, q, key) => { const v = window.prompt(q); if (v && v.trim()) act(path, { [key]: v.trim() }); };
  const markPaid = () => { const ref = window.prompt("Payment reference number"); if (!ref?.trim()) return; const d = window.prompt("Payment date (YYYY-MM-DD)", new Date().toISOString().slice(0, 10)); if (d) act("paid", { reference: ref.trim(), paid_on: d }); };
  const openDoc = async () => { try { const { data } = await api.get(`/admin/payout-requests/${r.id}/doc-link`); window.open(`${API.replace(/\/api$/, "")}${data.url}`, "_blank", "noopener"); } catch (e) { err(e); } };
  const p = r.payout || {};
  return (
    <td colSpan={6} className="px-4 pb-4 bg-white">
      <div className="grid md:grid-cols-3 gap-4 text-xs">
        <div className="space-y-1"><div className="font-bold text-slate-700">Contact</div><div>{r.creator_email}</div><div>{r.creator_phone}</div><div>Country: {r.country}</div></div>
        <div className="space-y-1"><div className="font-bold text-slate-700">Payout ({p.method === "upi" ? "UPI" : "Bank"})</div><div>Name: <b>{p.holder_name}</b></div>
          {PAY_KEYS.filter(([k]) => p[k]).map(([k, l]) => <div key={k}>{l}: <b>{p[k]}</b></div>)}
          <button type="button" onClick={openDoc} className="text-pink-700 font-bold hover:underline" data-testid={`payout-doc-${r.id}`}>View {p.doc_type || "document"} (5-min link)</button></div>
        <div><div className="font-bold text-slate-700 mb-1">Balance history</div>{ledger?.map(l => <div key={l.id} className="text-slate-600">{l.created_at.slice(0, 10)} · {l.wallet} · {l.reason} · {l.amount_local < 0 ? "−" : "+"}{fmtMoney(Math.abs(l.amount_local), l.currency)}</div>)}</div>
      </div>
      {r.hold_note && <p className="mt-2 text-xs text-amber-700">On hold (internal): {r.hold_note}</p>}
      <div className="mt-3 flex flex-wrap gap-2 text-xs font-bold">
        {r.status === "requested" && <button type="button" onClick={() => act("review", {})} className="px-3 py-1.5 rounded-full border border-[#EDEDF0]" data-testid={`pr-review-${r.id}`}>Start review</button>}
        {["requested", "under_review"].includes(r.status) && <button type="button" onClick={() => act("approve", {})} className="px-3 py-1.5 rounded-full bg-emerald-600 text-white" data-testid={`pr-approve-${r.id}`}>{owner ? "Approve" : "Send for Owner approval"}</button>}
        {r.status === "approved" && <button type="button" onClick={markPaid} className="px-3 py-1.5 rounded-full bg-emerald-600 text-white" data-testid={`pr-paid-${r.id}`}>{owner ? "Mark as paid" : "Send paid for Owner approval"}</button>}
        {["requested", "under_review"].includes(r.status) && <button type="button" onClick={() => ask("hold", "Internal note (not shown to the creator)", "reason")} className="px-3 py-1.5 rounded-full border border-[#EDEDF0]" data-testid={`pr-hold-${r.id}`}>Put on hold</button>}
        {["requested", "under_review", "approved"].includes(r.status) && <button type="button" onClick={() => ask("reject", "Reason (the creator will see this)", "reason")} className="px-3 py-1.5 rounded-full border border-red-200 text-red-600" data-testid={`pr-reject-${r.id}`}>Reject</button>}
      </div>
    </td>
  );
}

export default function AdminWithdrawals() {
  const [q, setQ] = useState(() => ({ status: new URLSearchParams(window.location.search).get("status") || "", wallet: "", country: "", date_from: "", date_to: "" }));
  const [d, setD] = useState(null);
  const [open, setOpen] = useState(null);
  const [day, setDay] = useState(new Date().toISOString().slice(0, 10));
  const load = useCallback(() => { api.get("/admin/payout-requests", { params: Object.fromEntries(Object.entries(q).filter(([, v]) => v)) }).then(r => setD(r.data)).catch(err); }, [q]);
  useEffect(() => { load(); }, [load]);
  const exportCsv = async () => {
    try { const { data } = await api.get("/admin/payout-requests/export.csv", { params: { date: day }, responseType: "blob" }); const a = document.createElement("a"); a.href = URL.createObjectURL(data); a.download = `approved-payouts-${day}.csv`; a.click(); URL.revokeObjectURL(a.href); } catch (e) { toast.error("Export failed"); }
  };
  const sel = (k, opts) => <select className="input-field" value={q[k]} onChange={e => setQ({ ...q, [k]: e.target.value })} data-testid={`pr-filter-${k}`}>{opts.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>;
  return (
    <div className="space-y-6" data-testid="admin-withdrawals">
      <div><FromDashboardBack /><h1 className="text-3xl font-heading font-extrabold text-slate-900">Withdrawals</h1></div>
      {d && <div className={`card p-5 ${d.oldest_hours > 48 ? "border-red-300" : ""}`} data-testid="pr-counter"><b data-testid="pr-pending-count">{d.pending}</b> pending · oldest waiting <b className={d.oldest_hours > 48 ? "text-red-600" : ""} data-testid="pr-oldest">{d.oldest_hours} hours</b></div>}
      <div className="card p-5 space-y-4">
        <div className="flex flex-wrap gap-3 items-end">
          {sel("status", STATUS)}{sel("wallet", [["", "Both wallets"], ["earnings", "Earnings"], ["bonus", "Bonus"]])}
          {sel("country", [["", "All countries"], ["IN", "India"], ["AE", "UAE"], ["GB", "UK"], ["US", "USA"], ["CA", "Canada"], ["AU", "Australia"], ["NZ", "New Zealand"]])}
          <input type="date" className="input-field w-auto" value={q.date_from} onChange={e => setQ({ ...q, date_from: e.target.value })} data-testid="pr-filter-from" />
          <input type="date" className="input-field w-auto" value={q.date_to} onChange={e => setQ({ ...q, date_to: e.target.value })} data-testid="pr-filter-to" />
          <div className="flex gap-2 items-end ml-auto"><input type="date" className="input-field w-auto" value={day} onChange={e => setDay(e.target.value)} data-testid="pr-export-date" /><button type="button" onClick={exportCsv} className="btn-primary" data-testid="pr-export">Export approved CSV</button></div>
        </div>
        <div className="overflow-x-auto"><table className="w-full text-sm" data-testid="pr-table">
          <thead><tr className="text-left text-xs uppercase tracking-wider text-slate-500 border-b border-[#EDEDF0]"><th className="px-4 py-2">Date</th><th className="px-4 py-2">Creator</th><th className="px-4 py-2">Wallet</th><th className="px-4 py-2">Amount</th><th className="px-4 py-2">Method</th><th className="px-4 py-2">Status</th></tr></thead>
          <tbody>{d?.requests.map(r => [
            <tr key={r.id} onClick={() => setOpen(open === r.id ? null : r.id)} className="border-b border-[#EDEDF0] cursor-pointer hover:bg-slate-50" data-testid={`pr-row-${r.id}`}>
              <td className="px-4 py-2 whitespace-nowrap">{new Date(r.created_at).toLocaleString()}</td><td className="px-4 py-2 font-semibold">{r.creator_name} <PersonLink id={r.creator_id} label="→" testid={`wd-creator-${r.id}`} /></td><td className="px-4 py-2 capitalize">{r.wallet}</td>
              <td className="px-4 py-2 font-semibold">{fmtMoney(r.amount_local, r.currency)} <span className="text-xs text-slate-400">₹{Math.round(r.amount_inr)}</span></td><td className="px-4 py-2">{r.payout?.method === "upi" ? "UPI" : "Bank"}</td>
              <td className="px-4 py-2"><span className="px-2 py-0.5 rounded-full text-xs font-bold bg-slate-100" data-testid={`pr-status-${r.id}`}>{LABEL[r.status]}{r.on_hold ? " · on hold" : ""}</span>{r.flags?.length > 0 && <div className="text-xs text-amber-700">{r.flags.join(", ")}</div>}</td>
            </tr>,
            open === r.id && <tr key={`${r.id}-d`}><Detail r={r} reload={load} /></tr>,
          ])}</tbody>
        </table>{d && !d.requests.length && <p className="text-center text-sm text-slate-500 py-6" data-testid="pr-empty">No withdrawal requests.</p>}</div>
      </div>
    </div>
  );
}
