import { useEffect, useState } from "react";
import { toast } from "sonner";
import { CheckCircle2 } from "lucide-react";
import api, { formatErr } from "@/lib/api";

const Lbl = ({ children, req }) => <div className="text-xs font-bold text-slate-600 mb-1">{children}{req && <span className="text-pink-600"> *</span>}</div>;
const norm = (v) => (v || "").replace(/\s+/g, "").toUpperCase();

function DocUpload({ label, hasDoc, file, setFile }) {
  return (
    <div data-testid="payout-doc">
      <Lbl req>{label}</Lbl>
      {(hasDoc || file) && <div className="text-sm font-semibold text-emerald-700 flex items-center gap-1.5 mb-1" data-testid="payout-doc-uploaded"><CheckCircle2 className="w-4 h-4" />{file ? `${file.name} — ready to upload` : "Uploaded ✓"}</div>}
      <label className="inline-block text-xs font-bold text-pink-700 cursor-pointer hover:underline">
        {hasDoc || file ? "Replace file" : "Choose file"}
        <input type="file" accept=".jpg,.jpeg,.png,.pdf" className="hidden" onChange={e => { const f = e.target.files?.[0]; if (f && f.size > 10 * 1024 * 1024) { toast.error("File must be 10 MB or smaller"); return; } setFile(f || null); }} data-testid="payout-doc-input" />
      </label>
      <p className="text-xs text-slate-500 mt-1">Used only to verify your payout and meet tax rules. Never shared. JPG, PNG or PDF, up to 10 MB.</p>
    </div>
  );
}

export function PayoutDetailsForm({ existing, onSaved }) {
  const [cfg, setCfg] = useState(null);
  const [v, setV] = useState({ holder_name: existing?.holder_name || "", name_confirmed: false, method: existing?.method || "upi", pan: "", tax_id: existing?.tax_id || "" });
  const [file, setFile] = useState(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { api.get("/creator/payout-config").then(r => { setCfg(r.data); if (r.data.country !== "IN") setV(p => ({ ...p, method: "bank" })); }); }, []);
  if (!cfg) return <div className="text-slate-400 text-sm">Loading…</div>;
  const india = cfg.country === "IN";
  const fields = cfg.fields[india ? v.method : "bank"];
  const set = (k, val) => setV(p => ({ ...p, [k]: val }));
  const lookupIfsc = async () => {
    if (norm(v.ifsc).length !== 11) return;
    try { const { data } = await api.get(`/creator/ifsc/${norm(v.ifsc)}`); set("bank_name", data.bank_name); } catch (e) { toast.error(formatErr(e.response?.data?.detail) || "IFSC not found"); }
  };
  const submit = async (e) => {
    e.preventDefault();
    if (!v.holder_name.trim()) return toast.error("Full name as it appears on the bank account is required");
    if (!v.name_confirmed) return toast.error("Confirm the name matches the account");
    for (const f of fields) {
      if (f.required && !(v[f.key] || "").trim()) return toast.error(`${f.label} is required`);
      if (f.confirm && norm(v[f.key]) !== norm(v[`${f.key}_confirm`])) return toast.error(`The two ${f.label} entries don't match`);
    }
    if (india && !v.pan.trim()) return toast.error("PAN number is required");
    if (!existing?.has_doc && !file) return toast.error(`${cfg.doc_label} is required`);
    setBusy(true);
    try {
      if (file) { const fd = new FormData(); fd.append("file", file); await api.post("/creator/payout-details/document", fd); }
      const { data } = await api.put("/creator/payout-details", v);
      toast.success("Payout details saved");
      onSaved(data);
    } catch (err) { toast.error(formatErr(err.response?.data?.detail) || "Could not save"); } finally { setBusy(false); }
  };
  const inp = (k, ph = "", extra = {}) => <input className="input-field" placeholder={ph} value={v[k] || ""} onChange={e => set(k, e.target.value)} data-testid={`payout-${k}`} autoComplete="off" {...extra} />;
  return (
    <form onSubmit={submit} className="space-y-3" noValidate data-testid="payout-form">
      {existing?.exists && <p className="text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded-xl px-3 py-2">Changing your payout details pauses withdrawals for 24 hours and we'll email you about the change.</p>}
      <div><Lbl req>Full name as it appears on the bank account</Lbl>{inp("holder_name")}</div>
      <label className="flex items-center gap-2 text-sm cursor-pointer"><input type="checkbox" checked={v.name_confirmed} onChange={e => set("name_confirmed", e.target.checked)} data-testid="payout-name_confirmed" />I confirm this name matches the account<span className="text-pink-600">*</span></label>
      {india && (
        <div><Lbl req>Payout method</Lbl>
          <div className="flex gap-4 text-sm">{[["upi", "UPI"], ["bank", "Bank transfer"]].map(([k, l]) => <label key={k} className="flex items-center gap-1.5 cursor-pointer"><input type="radio" name="method" checked={v.method === k} onChange={() => set("method", k)} data-testid={`payout-method-${k}`} />{l}</label>)}</div>
        </div>
      )}
      {fields.map(f => (
        <div key={f.key} className={f.confirm ? "grid sm:grid-cols-2 gap-3" : ""}>
          <div><Lbl req={f.required}>{f.label}</Lbl>{inp(f.key, "", f.key === "ifsc" ? { onBlur: lookupIfsc } : {})}</div>
          {f.confirm && <div><Lbl req>Re-enter {f.label}</Lbl>{inp(`${f.key}_confirm`, "", { onPaste: e => e.preventDefault() })}{v[`${f.key}_confirm`] && norm(v[f.key]) !== norm(v[`${f.key}_confirm`]) && <p className="text-xs text-red-600 mt-1" data-testid={`payout-${f.key}-mismatch`}>Doesn't match</p>}</div>}
        </div>
      ))}
      {india ? <div><Lbl req>PAN number</Lbl>{inp("pan", "ABCDE1234F")}</div> : <div><Lbl>Tax ID (optional)</Lbl>{inp("tax_id")}</div>}
      <DocUpload label={cfg.doc_label} hasDoc={existing?.has_doc} file={file} setFile={setFile} />
      <button disabled={busy} className="btn-primary w-full justify-center disabled:opacity-60" data-testid="payout-save">{busy ? "Saving…" : "Save payout details"}</button>
    </form>
  );
}

export function PayoutSummary({ d }) {
  if (!d?.exists) return null;
  return (
    <div className="rounded-xl border border-[#EDEDF0] bg-white p-4 text-sm space-y-1" data-testid="payout-summary">
      <div><span className="text-slate-500">Name on account:</span> <b>{d.holder_name}</b></div>
      {d.method && d.country === "IN" && <div><span className="text-slate-500">Method:</span> <b>{d.method === "upi" ? "UPI" : "Bank transfer"}</b></div>}
      {d.fields.map(f => <div key={f.label}><span className="text-slate-500">{f.label}:</span> <b>{f.value}</b></div>)}
      {d.pan && <div><span className="text-slate-500">PAN:</span> <b>{d.pan}</b></div>}
      <div><span className="text-slate-500">{d.doc_type || "Document"}:</span> <b className="text-emerald-700">{d.has_doc ? "Uploaded ✓" : "Missing"}</b></div>
    </div>
  );
}
