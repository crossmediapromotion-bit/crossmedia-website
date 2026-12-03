import { useEffect, useState } from "react";
import api, { formatErr } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";

export const COUNTRIES = [["IN", "India"], ["GB", "United Kingdom"], ["US", "United States"], ["CA", "Canada"], ["AU", "Australia"], ["NZ", "New Zealand"], ["AE", "United Arab Emirates"]];
const GSTIN_RE = /^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$/;

function Field({ label, req, children }) {
  return <label className="text-sm block"><span className="block text-xs font-semibold text-slate-600 mb-1">{label}{req && <span className="text-pink-600"> *</span>}</span>{children}</label>;
}

export function BillingForm({ initial, onSaved, onCancel, adminSave }) {
  const { user } = useAuth();
  const guessCountry = (user?.country || "").length === 2 ? user.country.toUpperCase() : "IN";
  const [f, setF] = useState({ billing_name: user?.name || "", line1: "", line2: "", city: user?.city || "", state: "", pin: "", country: guessCountry, gstin: "", save: true, ...(initial || {}) });
  const [states, setStates] = useState([]);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => { api.get("/billing/states").then(r => setStates(r.data)); }, []);
  const india = f.country === "IN";
  const business = adminSave ? true : user?.signup_path === "business";
  const set = (k) => (e) => setF({ ...f, [k]: e.target.type === "checkbox" ? e.target.checked : e.target.value });
  const g = (f.gstin || "").toUpperCase();
  const gstHint = g && !GSTIN_RE.test(g) ? "GSTIN should be 15 characters, like 03ABCDE1234F1Z5" : "";

  const submit = async (e) => {
    e.preventDefault(); setBusy(true); setErr("");
    try {
      const body = { ...f, gstin: business && india ? g : "" };
      const { data } = adminSave ? await adminSave(body) : initial?.id ? await api.put(`/billing/addresses/${initial.id}`, body) : await api.post("/billing/addresses", body);
      onSaved(data);
    } catch (e2) { setErr(formatErr(e2.response?.data?.detail)); }
    finally { setBusy(false); }
  };

  return (
    <form onSubmit={submit} className="space-y-3" data-testid="billing-form">
      <div><h3 className="font-heading font-bold text-slate-900">Billing details</h3><p className="text-sm text-slate-500">We need these for your invoice.</p></div>
      <div className="grid sm:grid-cols-2 gap-3">
        <Field label="Billing name" req><input className="input-field" value={f.billing_name} onChange={set("billing_name")} data-testid="billing-name" /></Field>
        <Field label="Country" req><select className="input-field" value={f.country} onChange={set("country")} data-testid="billing-country">{COUNTRIES.map(([c, n]) => <option key={c} value={c}>{n}</option>)}</select></Field>
        <Field label="Address line 1" req><input className="input-field" value={f.line1} onChange={set("line1")} data-testid="billing-line1" /></Field>
        <Field label="Address line 2"><input className="input-field" value={f.line2} onChange={set("line2")} data-testid="billing-line2" /></Field>
        <Field label="City" req><input className="input-field" value={f.city} onChange={set("city")} data-testid="billing-city" /></Field>
        <Field label="State" req={india}>{india
          ? <select className="input-field" value={f.state} onChange={set("state")} data-testid="billing-state"><option value="">Choose state</option>{states.map(s => <option key={s}>{s}</option>)}</select>
          : <input className="input-field" value={f.state} onChange={set("state")} data-testid="billing-state" />}</Field>
        <Field label={india ? "PIN code" : "Postal code"} req><input className="input-field" value={f.pin} onChange={set("pin")} inputMode={india ? "numeric" : "text"} maxLength={india ? 6 : 12} data-testid="billing-pin" /></Field>
        {business && india && <Field label="GSTIN (optional)"><input className="input-field uppercase" value={f.gstin} onChange={set("gstin")} maxLength={15} data-testid="billing-gstin" />{gstHint && <span className="text-xs text-amber-600">{gstHint}</span>}</Field>}
      </div>
      {!adminSave && !initial?.id && <label className="flex items-center gap-2 text-sm text-slate-600"><input type="checkbox" checked={f.save} onChange={set("save")} data-testid="billing-save" />Save for future purchases</label>}
      {err && <p className="text-sm text-red-600" data-testid="billing-error">{err}</p>}
      <div className="flex gap-2">
        <button disabled={busy} className="btn-primary disabled:opacity-50" data-testid="billing-submit">{busy ? "Saving…" : "Save billing details"}</button>
        {onCancel && <button type="button" onClick={onCancel} className="btn-outline" data-testid="billing-cancel">Cancel</button>}
      </div>
    </form>
  );
}

export function AddressSummary({ a }) {
  return <div className="text-sm text-slate-600" data-testid="billing-summary"><b className="text-slate-900">{a.billing_name}</b> · {a.line1}{a.line2 ? `, ${a.line2}` : ""}, {a.city}, {a.state} {a.pin}, {a.country}{a.gstin ? ` · GSTIN ${a.gstin}` : ""}</div>;
}
