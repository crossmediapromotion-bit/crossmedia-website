import { useEffect, useState } from "react";
import { toast } from "sonner";
import { FileEdit, Save } from "lucide-react";
import api, { formatErr } from "@/lib/api";

const toForm = (s) => ({ enabled: s.enabled, b1: String(s.bands[0]?.max ?? ""), b2: String(s.bands[1]?.max ?? ""), c: s.bands.map(b => String(b.credits)) });

export function DraftReviewCard({ onSaved }) {
  const [saved, setSaved] = useState(null);
  const [f, setF] = useState(null);
  useEffect(() => { api.get("/admin/draft-review-settings").then(r => { setSaved(r.data); setF(toForm(r.data)); }); }, []);
  if (!f) return null;
  const b1 = +f.b1, b2 = +f.b2;
  const bands = [{ min: 1, max: b1, credits: +f.c[0] }, { min: b1 + 1, max: b2, credits: +f.c[1] }, { min: b2 + 1, max: null, credits: +f.c[2] }];
  const dirty = JSON.stringify(toForm(saved)) !== JSON.stringify(f);
  const setC = (i) => (e) => { const c = [...f.c]; c[i] = e.target.value; setF({ ...f, c }); };
  const save = async () => {
    try { const { data } = await api.put("/admin/draft-review-settings", { enabled: f.enabled, bands }); setSaved(data); setF(toForm(data)); toast.success("Draft review saved"); onSaved?.(); }
    catch (e) { toast.error(formatErr(e.response?.data?.detail)); }
  };
  const row = (label, i) => (
    <div className="flex items-center gap-2 text-sm" key={i}>
      <span className="w-40">{label}</span>
      <input type="number" min="1" className="input-field font-mono !w-24" value={f.c[i]} onChange={setC(i)} data-testid={`draft-band-credits-${i}`} /> credits
    </div>
  );
  return (
    <div className="card p-5 mb-10 max-w-xl" data-testid="draft-review-card">
      <div className="flex items-center gap-2 mb-1"><FileEdit className="w-4 h-4 text-pink-600" /><b className="font-heading">Draft review add-on</b>
        <span className={`text-xs font-bold px-2 py-0.5 rounded-full ${saved.enabled ? "bg-emerald-100 text-emerald-700" : "bg-amber-50 text-amber-700"}`} data-testid="draft-review-live-state">{saved.enabled ? "On — artists can buy it" : "Off — hidden from artists"}</span></div>
      <div className="text-xs text-slate-500 mb-3">One price per campaign, set by the number of creators. Campaigns placed before this add-on keep draft review at no charge.</div>
      <div className="flex items-center gap-2 text-sm mb-2">Band 1 ends at <input type="number" min="1" className="input-field font-mono !w-20" value={f.b1} onChange={e => setF({ ...f, b1: e.target.value })} data-testid="draft-band-end-1" /> creators, band 2 ends at <input type="number" min="2" className="input-field font-mono !w-20" value={f.b2} onChange={e => setF({ ...f, b2: e.target.value })} data-testid="draft-band-end-2" /></div>
      <div className="space-y-2">
        {row(`1 to ${f.b1 || "?"} creators`, 0)}
        {row(`${b1 + 1 || "?"} to ${f.b2 || "?"} creators`, 1)}
        {row(`${b2 + 1 || "?"} or more`, 2)}
      </div>
      <label className="flex items-center gap-2 text-sm mt-3 font-semibold"><input type="checkbox" checked={f.enabled} onChange={e => setF({ ...f, enabled: e.target.checked })} data-testid="draft-review-enabled" />Switch on for artists</label>
      <button onClick={save} disabled={!dirty} className="btn-primary text-xs mt-3 disabled:opacity-40" data-testid="draft-review-save"><Save className="w-3 h-3" /> Save</button>
    </div>
  );
}
