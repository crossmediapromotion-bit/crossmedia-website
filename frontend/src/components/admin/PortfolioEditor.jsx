import { useState } from "react";
import api, { formatErr } from "@/lib/api";
import { toast } from "sonner";
import { Trash2, Upload, X } from "lucide-react";
import CaseStudyFields, { normalizeCs } from "@/components/admin/CaseStudyFields";

const slugify = (s) => (s || "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 80);
const pad = (arr, n) => [...(arr || []), ...Array(n).fill(null).map(() => ({ number: "", label: "" }))].slice(0, n);

export const blankProject = () => ({
  title: "", slug: "", client: "", month: "", year: "", label: "", video_url: "", short_description: "",
  brief: "", what_we_did: "", result_text: "", results: [], chips: [], credits: "", published: false, featured: false, is_case_study: false, cs: {},
});

const L = ({ label, hint, children }) => (
  <label className="block">
    <span className="text-xs font-bold uppercase tracking-wider text-slate-500">{label}</span>
    {children}
    {hint ? <span className="block text-xs text-slate-400 mt-1">{hint}</span> : null}
  </label>
);

function FigureRows({ rows, setRows, prefix }) {
  return (
    <div className="space-y-2">
      {rows.map((r, i) => (
        <div key={i} className="grid grid-cols-[140px_1fr] gap-2">
          <input className="input-field" placeholder="Number e.g. 12M" value={r.number} onChange={e => setRows(rows.map((x, j) => j === i ? { ...x, number: e.target.value } : x))} data-testid={`${prefix}-number-${i}`} />
          <input className="input-field" placeholder="Label e.g. views" value={r.label} onChange={e => setRows(rows.map((x, j) => j === i ? { ...x, label: e.target.value } : x))} data-testid={`${prefix}-label-${i}`} />
        </div>
      ))}
    </div>
  );
}

function Toggle({ on, onChange, label, testid }) {
  return (
    <button type="button" onClick={() => onChange(!on)} className={`inline-flex items-center gap-2 rounded-full px-4 py-2 text-sm font-semibold border transition-colors ${on ? "bg-pink-50 border-pink-300 text-pink-700" : "bg-white border-slate-200 text-slate-500"}`} data-testid={testid}>
      <span className={`w-2.5 h-2.5 rounded-full ${on ? "bg-pink-500" : "bg-slate-300"}`} />{label}
    </button>
  );
}

function Media({ saved, setSaved }) {
  const [busy, setBusy] = useState(false);
  const up = async (path, file) => {
    if (!file) return;
    const fd = new FormData(); fd.append("file", file);
    setBusy(true);
    try { const r = await api.post(path, fd); setSaved(r.data); toast.success("Uploaded"); }
    catch (e) { toast.error(formatErr(e?.response?.data?.detail)); }
    finally { setBusy(false); }
  };
  const del = async (path) => { const r = await api.delete(path); setSaved(r.data); };
  if (!saved?.id) return <p className="text-sm text-slate-500 bg-slate-50 rounded-xl p-4">Save the project once to add a thumbnail and gallery images.</p>;
  return (
    <div className="space-y-5">
      <div>
        <div className="text-xs font-bold uppercase tracking-wider text-slate-500 mb-2">Thumbnail</div>
        <div className="flex items-center gap-4">
          <div className="w-48 aspect-video rounded-xl overflow-hidden bg-gradient-to-br from-fuchsia-900 to-orange-700">
            {saved.thumbnail ? <img src={saved.thumbnail} alt="" className="w-full h-full object-cover" data-testid="admin-thumb-preview" /> : null}
          </div>
          <div className="space-y-2">
            <label className="btn-outline cursor-pointer inline-flex items-center gap-2"><Upload className="w-4 h-4" />{busy ? "Uploading…" : "Upload image"}
              <input type="file" accept="image/jpeg,image/png,image/webp" className="hidden" onChange={e => up(`/admin/portfolio/${saved.id}/thumbnail`, e.target.files[0])} data-testid="admin-thumb-input" />
            </label>
            {saved.has_custom_thumbnail ? <button type="button" className="block text-xs text-red-500" onClick={() => del(`/admin/portfolio/${saved.id}/thumbnail`)} data-testid="admin-thumb-remove">Remove uploaded thumbnail</button> : null}
            <p className="text-xs text-slate-400 max-w-xs">No upload? YouTube's own thumbnail is used automatically.</p>
          </div>
        </div>
      </div>
      <div>
        <div className="text-xs font-bold uppercase tracking-wider text-slate-500 mb-2">Gallery ({saved.gallery.length}/8)</div>
        <div className="flex flex-wrap gap-3">
          {saved.gallery.map(g => (
            <div key={g.id} className="relative w-24 h-24 rounded-xl overflow-hidden">
              <img src={g.url} alt="" className="w-full h-full object-cover" />
              <button type="button" onClick={() => del(`/admin/portfolio/${saved.id}/gallery/${g.id}`)} className="absolute top-1 right-1 w-6 h-6 rounded-full bg-white/90 flex items-center justify-center" data-testid={`admin-gallery-remove-${g.id}`}><X className="w-3.5 h-3.5" /></button>
            </div>
          ))}
          {saved.gallery.length < 8 ? (
            <label className="w-24 h-24 rounded-xl border-2 border-dashed border-slate-300 flex items-center justify-center cursor-pointer text-slate-400 hover:border-pink-400">
              <Upload className="w-5 h-5" />
              <input type="file" accept="image/jpeg,image/png,image/webp" className="hidden" onChange={e => up(`/admin/portfolio/${saved.id}/gallery`, e.target.files[0])} data-testid="admin-gallery-input" />
            </label>
          ) : null}
        </div>
      </div>
    </div>
  );
}

export default function PortfolioEditor({ initial, onClose, onSaved }) {
  const [saved, setSaved] = useState(initial?.id ? initial : null);
  const [f, setF] = useState(() => ({ ...blankProject(), ...(initial || {}), month: initial?.month || "", year: initial?.year || "", cs: normalizeCs(initial?.cs) }));
  const [slugTouched, setSlugTouched] = useState(!!initial?.id);
  const [saving, setSaving] = useState(false);
  const set = (patch) => setF({ ...f, ...patch });
  const results = pad(f.results, 6);
  const chips = pad(f.chips, 3);
  const slugLocked = saved?.ever_published && f.slug !== saved.slug;

  const save = async (confirm = false) => {
    const body = { ...f, month: f.month ? +f.month : null, year: f.year ? +f.year : null, slug: f.slug || slugify(f.title), confirm_slug_change: confirm };
    setSaving(true);
    try {
      const r = saved?.id ? await api.put(`/admin/portfolio/${saved.id}`, body) : await api.post("/admin/portfolio", body);
      setSaved(r.data); setF({ ...f, slug: r.data.slug, cs: normalizeCs(r.data.cs) }); setSlugTouched(true);
      toast.success("Project saved"); onSaved();
    } catch (e) {
      const d = e?.response?.data?.detail;
      if (d === "SLUG_CHANGE_CONFIRM") {
        if (window.confirm("This project is already published. Changing its slug will break every link that has already been shared. Change it anyway?")) { setSaving(false); return save(true); }
      } else toast.error(formatErr(d));
    } finally { setSaving(false); }
  };

  return (
    <div className="card p-6 mb-8 space-y-6" data-testid="portfolio-editor">
      <div className="flex justify-between items-center">
        <h2 className="text-xl font-heading font-extrabold">{saved?.id ? `Edit: ${saved.title}` : "New project"}</h2>
        <button type="button" onClick={onClose} className="text-slate-400 hover:text-slate-700" data-testid="editor-close"><X className="w-5 h-5" /></button>
      </div>
      <div className="flex gap-3 flex-wrap">
        <Toggle on={f.published} onChange={v => set({ published: v })} label={f.published ? "Published" : "Draft"} testid="editor-published-toggle" />
        <Toggle on={f.is_case_study} onChange={v => set({ is_case_study: v, ...(v ? { featured: false } : {}) })} label="Case study" testid="editor-case-study-toggle" />
        {f.featured && !f.is_case_study ? <span className="text-xs text-slate-500 self-center">Only one project can be featured — saving un-marks the previous one.</span> : null}
      </div>
      <div className="grid md:grid-cols-2 gap-4">
        <L label="Title *"><input className="input-field" value={f.title} onChange={e => set({ title: e.target.value, ...(slugTouched ? {} : { slug: slugify(e.target.value) }) })} data-testid="editor-title" /></L>
        <L label="Slug" hint={`/portfolio/${f.slug || slugify(f.title) || "…"}`}>
          <input className="input-field" value={f.slug} onChange={e => { setSlugTouched(true); set({ slug: slugify(e.target.value) }); }} data-testid="editor-slug" />
          {slugLocked ? <span className="block text-xs font-semibold text-amber-600 mt-1" data-testid="editor-slug-warning">This project is published — changing the slug breaks links that were already shared.</span> : null}
        </L>
        <L label="Client or artist"><input className="input-field" value={f.client} onChange={e => set({ client: e.target.value })} data-testid="editor-client" /></L>
        <div className="grid grid-cols-2 gap-3">
          <L label="Month"><select className="input-field" value={f.month} onChange={e => set({ month: e.target.value })} data-testid="editor-month"><option value="">—</option>{["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"].map((m, i) => <option key={m} value={i + 1}>{m}</option>)}</select></L>
          <L label="Year"><input type="number" className="input-field" value={f.year} onChange={e => set({ year: e.target.value })} data-testid="editor-year" /></L>
        </div>
        <L label="Label" hint="Free text shown on the thumbnail, e.g. SONG PROMOTION"><input className="input-field" value={f.label} onChange={e => set({ label: e.target.value })} data-testid="editor-label" /></L>
        <L label="Video URL" hint="YouTube or Vimeo link — paste the plain watch?v= link, without &list= or &start_radio"><input className="input-field" value={f.video_url} onChange={e => set({ video_url: e.target.value })} data-testid="editor-video-url" /></L>
      </div>
      <L label="Short description (card & featured)"><textarea rows={2} className="input-field" value={f.short_description} onChange={e => set({ short_description: e.target.value })} data-testid="editor-short-desc" /></L>
      <L label="The brief — what the client wanted"><textarea rows={4} className="input-field" value={f.brief} onChange={e => set({ brief: e.target.value })} data-testid="editor-brief" /></L>
      <L label="What we did — how it was run"><textarea rows={4} className="input-field" value={f.what_we_did} onChange={e => set({ what_we_did: e.target.value })} data-testid="editor-what-we-did" /></L>
      <div className="rounded-2xl border border-amber-200 bg-amber-50/60 p-4 space-y-4">
        <p className="text-sm font-bold text-amber-800" data-testid="editor-figures-note">Only enter figures you can show in a report.</p>
        <div className="grid md:grid-cols-2 gap-6">
          <div><div className="text-xs font-bold uppercase tracking-wider text-slate-500 mb-2">Result figures (up to 6)</div><FigureRows rows={results} setRows={r => set({ results: r })} prefix="editor-result" /></div>
          <div><div className="text-xs font-bold uppercase tracking-wider text-slate-500 mb-2">Card chips (up to 3)</div><FigureRows rows={chips} setRows={r => set({ chips: r })} prefix="editor-chip" /></div>
        </div>
        <L label="The result — short paragraph"><textarea rows={3} className="input-field" value={f.result_text} onChange={e => set({ result_text: e.target.value })} data-testid="editor-result-text" /></L>
      </div>
      <L label="Credits — who worked on it"><input className="input-field" value={f.credits} onChange={e => set({ credits: e.target.value })} data-testid="editor-credits" /></L>
      {f.is_case_study ? <CaseStudyFields cs={f.cs} setCs={cs => set({ cs })} saved={saved} setSaved={(d) => { setSaved(d); onSaved(); }} /> : null}
      <Media saved={saved} setSaved={(d) => { setSaved(d); onSaved(); }} />
      <div className="flex gap-3">
        <button type="button" className="btn-primary" disabled={saving || !f.title.trim()} onClick={() => save(false)} data-testid="editor-save">{saving ? "Saving…" : "Save project"}</button>
        <button type="button" className="btn-outline" onClick={onClose}>Close</button>
      </div>
    </div>
  );
}

export const DeleteBtn = ({ onClick, testid }) => <button type="button" onClick={onClick} className="p-2 text-slate-400 hover:text-red-500" data-testid={testid}><Trash2 className="w-4 h-4" /></button>;
