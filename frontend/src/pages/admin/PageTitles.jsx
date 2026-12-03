import { useEffect, useState } from "react";
import { toast } from "sonner";
import api, { formatErr } from "@/lib/api";

const LABELS = { home: "Homepage", pricing: "Pricing", services: "Our Services", portfolio: "Our Portfolio", about: "About Us", contact: "Contact Us" };

function Row({ page, value, onSaved }) {
  const [v, setV] = useState(value);
  const n = v.length;
  const save = async () => {
    try { await api.put(`/admin/page-titles/${page}`, { title: v }); toast.success("Saved — live now"); onSaved(); }
    catch (e) { toast.error(formatErr(e.response?.data?.detail)); }
  };
  return (
    <div className="card p-5 space-y-2" data-testid={`title-row-${page}`}>
      <div className="flex items-center justify-between"><span className="font-bold text-slate-900">{LABELS[page]}</span>
        <span className={`text-xs font-mono ${n > 60 ? "text-rose-600 font-bold" : "text-slate-400"}`} data-testid={`title-count-${page}`}>{n} / 60</span></div>
      <input className="input-field" value={v} onChange={e => setV(e.target.value)} data-testid={`title-input-${page}`} />
      {n > 60 && <div className="text-xs text-rose-600" data-testid={`title-warn-${page}`}>Over 60 characters. Search engines cut the title off around here.</div>}
      <div className="inline-flex max-w-full items-center gap-2 rounded-t-lg bg-slate-100 px-3 py-1.5" data-testid={`title-preview-${page}`}>
        <img src="/favicon-16x16.png" alt="" width={16} height={16} />
        <span className="truncate text-xs text-slate-700 max-w-[16rem]">{v || "(default title)"}</span>
      </div>
      <div><button onClick={save} disabled={v === value} className="btn-primary text-xs disabled:opacity-50" data-testid={`title-save-${page}`}>Save</button></div>
    </div>
  );
}

export default function PageTitles() {
  const [d, setD] = useState(null);
  const load = () => api.get("/admin/page-titles").then(r => setD(r.data));
  useEffect(() => { load(); }, []);
  return (
    <div className="p-8 space-y-5 max-w-3xl" data-testid="page-titles-page">
      <h1 className="text-3xl font-heading font-extrabold text-slate-900">Page Titles</h1>
      <p className="text-sm text-slate-500">The title shown in the browser tab for each page. Changes apply immediately, with no rebuild. Leave a field empty to use the default.</p>
      {d && Object.keys(LABELS).map(k => <Row key={`${k}-${d.titles[k]}`} page={k} value={d.titles[k]} onSaved={load} />)}
    </div>
  );
}
