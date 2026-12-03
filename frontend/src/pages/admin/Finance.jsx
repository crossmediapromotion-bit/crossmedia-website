import { useEffect, useState } from "react";
import { FromDashboardBack } from "@/components/nav/BackLink";
import { createPortal } from "react-dom";
import { toast } from "sonner";
import api, { formatErr } from "@/lib/api";
import { docFile, downloadFile, money } from "@/lib/download";
import { AddressSummary, BillingForm } from "@/components/billing/BillingForm";
import { GatewayMode, TestToggle, RefundDialog, GstByCountry } from "@/components/admin/PaymentsAdmin";
import { useAuth } from "@/context/AuthContext";

const TABS = [["invoices", "Invoices"], ["credit", "Credit notes"], ["addresses", "Billing addresses"], ["settings", "Settings"], ["payments", "Payments"]];

function CreditNoteDialog({ inv, onDone, onClose }) {
  const [amount, setAmount] = useState("");
  const [reason, setReason] = useState("");
  const [preview, setPreview] = useState(null);
  const [busy, setBusy] = useState(false);
  const body = { invoice_id: inv.id, amount: Number(amount), reason };
  const review = async () => {
    try { setPreview((await api.post("/admin/finance/credit-notes/preview", body)).data); } catch (e) { toast.error(formatErr(e.response?.data?.detail)); }
  };
  const issue = async () => {
    setBusy(true);
    try { const { data } = await api.post("/admin/finance/credit-notes", body); toast.success(`Credit note ${data.number} issued`); onDone(); }
    catch (e) { toast.error(formatErr(e.response?.data?.detail)); setBusy(false); }
  };
  return createPortal(
    <div className="fixed inset-0 bg-slate-900/30 z-50 flex items-center justify-center p-4" data-testid="cn-dialog">
      <div className="card p-6 w-full max-w-lg space-y-3 bg-white">
        <h2 className="font-heading font-bold text-lg">Issue credit note · {inv.number}</h2>
        {!preview ? <>
          <p className="text-sm text-slate-500">Uncredited taxable value: {money(inv.taxable - (inv.credited_taxable || 0))}</p>
          <input className="input-field" placeholder="Taxable amount to credit" inputMode="decimal" value={amount} onChange={e => setAmount(e.target.value)} data-testid="cn-amount" />
          <textarea className="input-field" placeholder="Reason (required)" value={reason} onChange={e => setReason(e.target.value)} data-testid="cn-reason" />
          <div className="flex gap-2"><button onClick={review} disabled={!amount || !reason.trim()} className="btn-primary disabled:opacity-50" data-testid="cn-review">Review</button><button onClick={onClose} className="btn-outline" data-testid="cn-cancel">Cancel</button></div>
        </> : <>
          <div className="text-sm space-y-1" data-testid="cn-summary">
            <div>Original invoice: <b>{preview.invoice_number}</b> ({preview.invoice_date}) · total {money(preview.invoice_total)}</div>
            <div>Buyer: {preview.buyer}</div>
            <div>Taxable credited: {money(preview.taxable)}</div>
            {preview.treatment === "intra" ? <div>CGST {preview.rate / 2}%: {money(preview.cgst)} · SGST {preview.rate / 2}%: {money(preview.sgst)}</div> : <div>IGST {preview.rate}%: {money(preview.igst)}</div>}
            <div className="font-bold">Total credited: {money(preview.total)}</div>
            <div className="text-slate-500">Reason: {reason}</div>
          </div>
          <div className="flex gap-2"><button onClick={issue} disabled={busy} className="btn-primary disabled:opacity-50" data-testid="cn-confirm">Confirm and issue</button><button onClick={() => setPreview(null)} className="btn-outline" data-testid="cn-back">Back</button></div>
        </>}
      </div>
    </div>, document.body
  );
}

function Invoices() {
  const [fy, setFy] = useState("");
  const [d, setD] = useState({ invoices: [], years: [] });
  const [cn, setCn] = useState(null);
  const [rf, setRf] = useState(null);
  const { user } = useAuth();
  const isOwner = (user?.admin_role || "owner") === "owner";
  const load = () => api.get(`/admin/finance/invoices${fy ? `?fy=${fy}` : ""}`).then(r => setD(r.data));
  useEffect(() => { load(); }, [fy]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <div className="card p-5 overflow-x-auto">
      <select className="input-field w-auto mb-3" value={fy} onChange={e => setFy(e.target.value)} data-testid="fin-year-filter"><option value="">All years</option>{d.years.map(y => <option key={y} value={y}>FY {y}</option>)}</select>
      <table className="w-full text-sm">
        <thead><tr className="text-left text-slate-500 border-b border-slate-100"><th className="py-2">Date</th><th>Number</th><th>Buyer</th><th>Taxable</th><th>Tax</th><th>Total</th><th>Status</th><th></th></tr></thead>
        <tbody>{d.invoices.map(i => (
          <tr key={i.id} className="border-b border-slate-50" data-testid={`fin-inv-${i.id}`}>
            <td className="py-2 text-xs">{i.date}</td><td className="font-mono">{i.number || "—"}</td><td>{i.buyer?.billing_name}<div className="text-xs text-slate-400">{i.buyer_email}</div></td>
            <td className="font-mono">{money(i.taxable)}</td><td className="font-mono">{money(i.tax)}</td><td className="font-mono font-bold">{money(i.total)}</td>
            <td>{i.status === "export_pending" ? <span className="text-xs font-bold text-amber-700 bg-amber-50 px-2 py-0.5 rounded-full" data-testid={`fin-export-${i.id}`}>Export — tax treatment pending</span> : <span className="text-xs">{i.status.replace(/_/g, " ")}</span>}</td>
            <td className="whitespace-nowrap space-x-2">{i.number && <>
              <button onClick={() => downloadFile(`/admin/finance/invoices/${i.id}/pdf`, docFile(i.number))} className="text-pink-600 text-xs underline" data-testid={`fin-inv-pdf-${i.id}`}>PDF</button>
              {i.status !== "refunded" && <button onClick={() => setRf(i)} className="text-xs underline" data-testid={`fin-inv-refund-${i.id}`}>Issue refund</button>}
              {i.status !== "refunded" && isOwner && <button onClick={() => setCn(i)} className="text-xs underline text-slate-400" data-testid={`fin-inv-cn-${i.id}`}>Manual credit note</button>}</>}</td>
          </tr>))}</tbody>
      </table>
      {d.invoices.length === 0 && <p className="text-sm text-slate-400 py-6 text-center">No invoices yet.</p>}
      {cn && <CreditNoteDialog inv={cn} onClose={() => setCn(null)} onDone={() => { setCn(null); load(); }} />}
      {rf && <RefundDialog inv={rf} onClose={() => setRf(null)} onDone={() => { setRf(null); load(); }} />}
    </div>
  );
}

function CreditNotes() {
  const [rows, setRows] = useState([]);
  useEffect(() => { api.get("/admin/finance/credit-notes").then(r => setRows(r.data)); }, []);
  return (
    <div className="card p-5 overflow-x-auto">
      <table className="w-full text-sm">
        <thead><tr className="text-left text-slate-500 border-b border-slate-100"><th className="py-2">Date</th><th>Number</th><th>Buyer</th><th>Reason</th><th>Total</th><th></th></tr></thead>
        <tbody>{rows.map(c => <tr key={c.id} className="border-b border-slate-50" data-testid={`fin-cn-${c.id}`}><td className="py-2 text-xs">{c.date}</td><td className="font-mono">{c.number}</td><td>{c.buyer?.billing_name}</td><td>{c.reason}</td><td className="font-mono">{money(c.total)}</td>
          <td><button onClick={() => downloadFile(`/admin/finance/credit-notes/${c.id}/pdf`, docFile(c.number))} className="text-pink-600 text-xs underline" data-testid={`fin-cn-pdf-${c.id}`}>PDF</button></td></tr>)}</tbody>
      </table>
      {rows.length === 0 && <p className="text-sm text-slate-400 py-6 text-center">No credit notes yet.</p>}
    </div>
  );
}

function Addresses() {
  const [rows, setRows] = useState([]);
  const [edit, setEdit] = useState(null);
  const load = () => api.get("/admin/finance/billing-addresses").then(r => setRows(r.data));
  useEffect(() => { load(); }, []);
  return (
    <div className="space-y-3">
      {edit && <div className="card p-5"><BillingForm initial={edit} adminSave={(b) => api.put(`/admin/finance/billing-addresses/${edit.id}`, b)} onCancel={() => setEdit(null)} onSaved={() => { setEdit(null); load(); toast.success("Corrected"); }} /></div>}
      {rows.map(a => <div key={a.id} className="card p-4 flex justify-between gap-3" data-testid={`fin-addr-${a.id}`}><div><div className="text-xs text-slate-400">{a.user_email}</div><AddressSummary a={a} /></div><button onClick={() => setEdit(a)} className="text-pink-600 text-sm underline" data-testid={`fin-addr-edit-${a.id}`}>Correct</button></div>)}
      {rows.length === 0 && <p className="text-sm text-slate-400">No billing addresses yet.</p>}
    </div>
  );
}

function Settings() {
  const [s, setS] = useState(null);
  useEffect(() => { api.get("/admin/finance/settings").then(r => setS(r.data)); }, []);
  if (!s) return null;
  const save = async () => { try { setS((await api.put("/admin/finance/settings", s)).data); toast.success("Saved"); } catch (e) { toast.error(formatErr(e.response?.data?.detail)); } };
  return (
    <div className="card p-5 space-y-3 max-w-md">
      <label className="text-sm block"><span className="block text-xs font-semibold text-slate-600 mb-1">Invoice prefix</span><input className="input-field" value={s.invoice_prefix} onChange={e => setS({ ...s, invoice_prefix: e.target.value })} data-testid="fin-prefix" /></label>
      <label className="text-sm block"><span className="block text-xs font-semibold text-slate-600 mb-1">GST rate (%)</span><input className="input-field" inputMode="decimal" value={s.gst_rate} onChange={e => setS({ ...s, gst_rate: e.target.value })} data-testid="fin-rate" /></label>
      <GstByCountry s={s} setS={setS} />
      <p className="text-xs text-slate-500">Changes apply to new invoices only. Issued invoices keep their number and rate.</p>
      <button onClick={save} className="btn-primary" data-testid="fin-settings-save">Save</button>
    </div>
  );
}

export default function AdminFinance() {
  const [tab, setTab] = useState(() => new URLSearchParams(window.location.search).get("tab") || "invoices");
  const { user } = useAuth();
  const tabs = TABS.filter(([k]) => k !== "payments" || (user?.admin_role || "owner") === "owner");
  const View = { invoices: Invoices, credit: CreditNotes, addresses: Addresses, settings: Settings, payments: TestToggle }[tabs.some(([k]) => k === tab) ? tab : "invoices"];
  return (
    <div className="p-8 space-y-5" data-testid="admin-finance-page">
      <div><FromDashboardBack /><h1 className="text-3xl font-heading font-extrabold text-slate-900">Finance</h1></div>
      <GatewayMode />
      <div className="flex gap-2 flex-wrap">{tabs.map(([k, l]) => <button key={k} onClick={() => setTab(k)} className={`chip ${tab === k ? "active" : ""}`} data-testid={`fin-tab-${k}`}>{l}</button>)}</div>
      <View />
    </div>
  );
}
