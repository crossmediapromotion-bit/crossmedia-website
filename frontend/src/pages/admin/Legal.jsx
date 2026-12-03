import { useEffect, useState } from "react";
import { toast } from "sonner";
import api, { formatErr } from "@/lib/api";
import { downloadFile } from "@/pages/admin/creator-network/ImportCreators";

const DOCS = [["terms", "Terms & Conditions"], ["privacy", "Privacy Policy"], ["creator-terms", "Creator Agreement"], ["nda", "Pre-Release Confidentiality"]];

function Editor({ slug }) {
  const [d, setD] = useState(null);
  const [body, setBody] = useState("");
  useEffect(() => { api.get(`/legal/${slug}?raw=1`).then(r => { setD(r.data); setBody(r.data.body); }); }, [slug]);
  if (!d) return null;
  const save = async () => {
    const material = window.confirm("Is this a MATERIAL change (payments or creator terms)?\n\nOK = material: users must tick again before their next purchase or withdrawal.\nCancel = minor: users see a one-time 'We've updated our Terms' banner.");
    try { const { data } = await api.put(`/admin/legal/${slug}`, { body, material }); setD(data); toast.success(`Saved as version ${data.version}`); } catch (e) { toast.error(formatErr(e.response?.data?.detail)); }
  };
  return (
    <div className="card p-5 space-y-3" data-testid={`legal-editor-${slug}`}>
      <p className="text-xs font-bold text-amber-700 bg-amber-50 border border-amber-200 rounded-xl px-3 py-2" data-testid="legal-draft-note">Draft — pending legal review.</p>
      <div className="flex justify-between text-sm"><b>{d.title}</b><span className="text-slate-500">Version {d.version} · updated {new Date(d.updated_at).toLocaleDateString()} · <a href={`/${slug}`} target="_blank" rel="noopener noreferrer" className="text-pink-700 underline">View page</a></span></div>
      <textarea className="input-field font-mono text-xs min-h-[420px]" value={body} onChange={e => setBody(e.target.value)} data-testid={`legal-body-${slug}`} />
      <p className="text-xs text-slate-500">Section headings are lines like "3. CREDITS AND PAYMENT". Saving bumps the version and updates "Last updated". Contact details come from Company details below: use {"{{opening}}"}, {"{{party}}"}, {"{{contact_block}}"}, {"{{grievance_section}}"}.</p>
      <button type="button" onClick={save} className="btn-primary" data-testid={`legal-save-${slug}`}>Save new version</button>
    </div>
  );
}

const FIELDS = [["entity_name", "Registered legal name"], ["trading_name", "Trading as"], ["entity_address", "Registered address"], ["email", "Official email"], ["phones", "Phone numbers"], ["gstin", "GSTIN (invoices only — never shown on the website)"], ["grievance_name", "Grievance Officer name"], ["grievance_email", "Grievance Officer email"]];

function CompanyDetails() {
  const [c, setC] = useState(null);
  useEffect(() => { api.get("/admin/site-settings").then(r => setC(r.data.legal || {})); }, []);
  if (!c) return null;
  const save = async () => {
    try { const { data } = await api.put("/admin/site-settings", { legal: c }); setC(data.legal); toast.success("Company details saved"); } catch (e) { toast.error(formatErr(e.response?.data?.detail)); }
  };
  return (
    <div className="card p-5 space-y-3" data-testid="legal-company-details">
      <h2 className="font-heading font-bold">Company details (shown in the contact clause of all four pages)</h2>
      <p className="text-xs text-slate-500">Grievance Officer: fill both name and email to switch Privacy section 8 to name the officer; leave empty to show "Questions and complaints". GSTIN is used only on invoices.</p>
      <div className="grid sm:grid-cols-2 gap-3">{FIELDS.map(([k, l]) => <label key={k} className="text-sm"><span className="block text-xs font-semibold text-slate-600 mb-1">{l}</span><input className="input-field" value={c[k] || ""} onChange={e => setC({ ...c, [k]: e.target.value })} data-testid={`legal-company-${k}`} /></label>)}</div>
      <button type="button" onClick={save} className="btn-primary" data-testid="legal-company-save">Save company details</button>
    </div>
  );
}

export default function AdminLegal() {
  const [slug, setSlug] = useState("terms");
  const [log, setLog] = useState([]);
  useEffect(() => { api.get("/admin/legal-acceptances").then(r => setLog(r.data)); }, []);
  return (
    <div className="space-y-6" data-testid="admin-legal">
      <h1 className="text-3xl font-heading font-extrabold text-slate-900">Legal pages</h1>
      <div className="flex flex-wrap gap-2">{DOCS.map(([k, l]) => <button key={k} type="button" onClick={() => setSlug(k)} className={`px-4 py-2 rounded-full text-sm font-semibold border ${slug === k ? "border-pink-400 text-pink-700" : "border-[#EDEDF0]"}`} data-testid={`legal-tab-${k}`}>{l}</button>)}</div>
      <Editor key={slug} slug={slug} />
      <CompanyDetails />
      <div className="card p-5 space-y-3" data-testid="legal-log">
        <div className="flex justify-between items-center"><h2 className="font-heading font-bold">Acceptance log</h2><button type="button" onClick={() => downloadFile("/admin/legal-acceptances.csv", "legal-acceptances.csv")} className="btn-primary" data-testid="legal-log-export">Export CSV</button></div>
        <div className="overflow-x-auto"><table className="w-full text-xs"><thead><tr className="text-left text-slate-500"><th className="py-1 pr-2">When</th><th className="pr-2">User</th><th className="pr-2">Document</th><th className="pr-2">Version</th><th>Where</th></tr></thead>
          <tbody>{log.map(x => <tr key={x.id} className="border-t border-[#EDEDF0]"><td className="py-1 pr-2">{new Date(x.accepted_at).toLocaleString()}</td><td className="pr-2">{x.name} <span className="text-slate-400">{x.email}</span></td><td className="pr-2">{x.slug}</td><td className="pr-2">{x.version}</td><td>{x.context}</td></tr>)}</tbody></table>
          {!log.length && <p className="text-sm text-slate-500 py-4">No acceptances recorded yet.</p>}</div>
      </div>
    </div>
  );
}
