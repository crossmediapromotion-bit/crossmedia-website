import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { toast } from "sonner";
import api, { formatErr } from "@/lib/api";
import { money } from "@/lib/download";

export function GatewayMode() {
  const [m, setM] = useState(null);
  useEffect(() => { api.get("/admin/payments/mode").then(r => setM(r.data)).catch(() => {}); }, []);
  if (!m) return null;
  const cls = m.mode === "live" ? "bg-emerald-50 border-emerald-300 text-emerald-800" : "bg-rose-600 border-rose-700 text-white";
  const label = m.mode === "live" ? "LIVE" : m.mode === "test" ? "TEST — no real money is moving" : "DISABLED — gateway keys missing";
  return <div className={`rounded-xl border-2 px-4 py-3 font-bold text-sm mb-5 ${cls}`} data-testid="gateway-mode">Payment gateway: {label}{m.mode !== "missing" && !m.webhook_secret ? " · webhook secret missing" : ""}</div>;
}

export function TestToggle() {
  const [m, setM] = useState(null);
  const [email, setEmail] = useState("");
  const load = () => api.get("/admin/payments/mode").then(r => setM(r.data));
  useEffect(() => { load(); }, []);
  if (!m) return null;
  const set = async (enabled) => {
    try { setM((await api.put("/admin/payments/test-toggle", { enabled, account_email: email })).data); toast.success(enabled ? "Test purchase switched on" : "Test purchase switched off"); }
    catch (e) { toast.error(formatErr(e.response?.data?.detail)); }
  };
  return (
    <div className="card p-5 space-y-3 max-w-md" data-testid="payment-test-toggle">
      <div className="font-bold text-slate-900">₹10 test purchase (Owner only)</div>
      <p className="text-xs text-slate-500">Runs the normal checkout for ₹10 from one artist account you control. Everyone else keeps the ₹10,000 minimum. You will be reminded if it stays on for 24 hours.</p>
      {m.test?.enabled ? (
        <><div className="text-sm text-rose-700 font-semibold" data-testid="test-toggle-state">ON for {m.test.account_email} since {(m.test.enabled_at || "").slice(0, 16).replace("T", " ")}</div>
          <button onClick={() => set(false)} className="btn-primary" data-testid="test-toggle-off">Switch off</button></>
      ) : (
        <><input className="input-field" placeholder="Artist account email to test from" value={email} onChange={e => setEmail(e.target.value)} data-testid="test-toggle-email" />
          <button onClick={() => set(true)} disabled={!email.trim()} className="btn-outline disabled:opacity-50" data-testid="test-toggle-on">Switch on</button></>
      )}
    </div>
  );
}

export function RefundDialog({ inv, onDone, onClose }) {
  const left = Math.round((inv.total - (inv.credited_total || 0)) * 100) / 100;
  const [amount, setAmount] = useState(String(left));
  const [reason, setReason] = useState("");
  const [p, setP] = useState(null);
  const [override, setOverride] = useState(false);
  const [busy, setBusy] = useState(false);
  const body = { invoice_id: inv.id, amount: Number(amount), reason, owner_override: override };
  const review = async () => { try { setP((await api.post("/admin/finance/refunds/preview", body)).data); } catch (e) { toast.error(formatErr(e.response?.data?.detail)); } };
  const go = async () => {
    setBusy(true);
    try { const { data } = await api.post("/admin/finance/refunds", body); toast.success(`Refunded. Credit note ${data.credit_note} issued.`); onDone(); }
    catch (e) { toast.error(formatErr(e.response?.data?.detail)); setBusy(false); }
  };
  const to = p ? (p.card_last4 ? `card ending ${p.card_last4}` : p.vpa ? `UPI ${p.vpa}` : p.method || "the original payment method") : "";
  return createPortal(
    <div className="fixed inset-0 bg-slate-900/30 z-50 flex items-center justify-center p-4" data-testid="refund-dialog">
      <div className="card p-6 w-full max-w-lg space-y-3 bg-white">
        <h2 className="font-heading font-bold text-lg">Issue refund · {inv.number}</h2>
        {!p ? <>
          <p className="text-sm text-slate-500">Refundable on this invoice: {money(left)} (incl. GST)</p>
          <input className="input-field" inputMode="decimal" value={amount} onChange={e => setAmount(e.target.value)} placeholder="Amount to refund (incl. GST)" data-testid="refund-amount" />
          <textarea className="input-field" placeholder="Reason (required)" value={reason} onChange={e => setReason(e.target.value)} data-testid="refund-reason" />
          <div className="flex gap-2"><button onClick={review} disabled={!amount || !reason.trim()} className="btn-primary disabled:opacity-50" data-testid="refund-review">Review</button><button onClick={onClose} className="btn-outline" data-testid="refund-cancel">Cancel</button></div>
        </> : <>
          <div className="text-sm space-y-1" data-testid="refund-summary">
            <div>Artist: <b>{p.artist_name}</b></div>
            <div>Refund <b>{money(p.amount)}</b> to {to} (original payment method only)</div>
            <div data-testid="refund-credit-line">This artist bought {p.bought.toLocaleString("en-IN")} credits on this invoice; {p.unspent.toLocaleString("en-IN")} purchased credits are unspent, {p.spent.toLocaleString("en-IN")} already spent or committed. Credits to remove: <b>{p.credits.toLocaleString("en-IN")}</b>.</div>
            {p.over_unspent && <div className="rounded-lg bg-rose-50 border border-rose-200 p-2 text-rose-800" data-testid="refund-over-unspent">Refundable without approval: {p.refundable_credits} credits. Refunding more needs the Owner and a written reason.
              <label className="flex gap-2 mt-1"><input type="checkbox" checked={override} onChange={e => setOverride(e.target.checked)} data-testid="refund-override" />Owner approval: refund anyway</label></div>}
            <div className="text-slate-500">The gateway refund runs first. The credit note is issued only if the money actually moved.</div>
          </div>
          <div className="flex gap-2"><button onClick={go} disabled={busy} className="btn-primary disabled:opacity-50" data-testid="refund-confirm">Confirm refund</button><button onClick={() => setP(null)} className="btn-outline" data-testid="refund-back">Back</button></div>
        </>}
      </div>
    </div>, document.body
  );
}

const TREAT = [["inclusive_18", "18% inclusive"], ["zero_rated", "Zero-rated export (LUT)"]];
const NAMES = { IN: "India", AE: "UAE", GB: "United Kingdom", US: "United States", CA: "Canada", AU: "Australia", NZ: "New Zealand" };

export function GstByCountry({ s, setS }) {
  const g = s.gst_by_country || {};
  return (
    <div className="space-y-2" data-testid="gst-by-country">
      <div className="text-xs font-semibold text-slate-600">GST treatment by country</div>
      {Object.keys(NAMES).map(k => (
        <label key={k} className="grid grid-cols-[1fr_14rem] items-center gap-3 text-sm">{NAMES[k]}
          <select className="input-field" value={g[k] || "inclusive_18"} onChange={e => setS({ ...s, gst_by_country: { ...g, [k]: e.target.value } })} data-testid={`gst-${k}`}>
            {TREAT.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></label>
      ))}
      <p className="text-xs text-slate-500">Leave every country on 18% inclusive until your accountant confirms. Zero-rated invoices carry the LUT endorsement and their own number series.</p>
    </div>
  );
}
