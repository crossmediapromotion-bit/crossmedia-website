import { useEffect, useRef, useState } from "react";
import api, { formatErr } from "@/lib/api";
import { toast } from "sonner";
import { GripVertical, Pencil, Plus, Trash2, X } from "lucide-react";

const blank = { headline: "", link: "", source: "", show_from: "", show_until: "", published: true };

function Settings({ initial, onSaved }) {
  const [s, setS] = useState(initial);
  const save = async () => {
    try { await api.put("/admin/whats-on-settings", { ...s, speed: +s.speed }); toast.success("Strip settings saved"); onSaved(); }
    catch (e) { toast.error(formatErr(e?.response?.data?.detail)); }
  };
  return (
    <div className="card p-5 mb-6 grid md:grid-cols-[auto_1fr_150px_170px_auto] gap-4 items-end" data-testid="whats-on-settings">
      <label className="flex items-center gap-2 text-sm font-semibold pb-2">
        <input type="checkbox" checked={s.enabled} onChange={e => setS({ ...s, enabled: e.target.checked })} data-testid="whats-on-enabled" /> Strip on
      </label>
      <label className="block"><span className="text-xs font-bold uppercase tracking-wider text-slate-500">Label text</span>
        <input className="input-field" maxLength={30} value={s.label} onChange={e => setS({ ...s, label: e.target.value })} data-testid="whats-on-label-input" /></label>
      <label className="block"><span className="text-xs font-bold uppercase tracking-wider text-slate-500">Speed (px/sec)</span>
        <input type="number" min={20} max={200} className="input-field" value={s.speed} onChange={e => setS({ ...s, speed: e.target.value })} data-testid="whats-on-speed" /></label>
      <label className="block"><span className="text-xs font-bold uppercase tracking-wider text-slate-500">Show on</span>
        <select className="input-field" value={s.pages || "all"} onChange={e => setS({ ...s, pages: e.target.value })} data-testid="whats-on-pages">
          <option value="all">All pages</option><option value="home">Homepage only</option>
        </select></label>
      <button className="btn-primary" onClick={save} data-testid="whats-on-settings-save">Save settings</button>
    </div>
  );
}

function Editor({ initial, onClose, onSaved }) {
  const [f, setF] = useState({ ...blank, ...initial, show_from: initial.show_from || "", show_until: initial.show_until || "" });
  const len = f.headline.length;
  const save = async () => {
    try {
      const body = { ...f, show_from: f.show_from || null, show_until: f.show_until || null };
      if (initial.id) await api.put(`/admin/whats-on/${initial.id}`, body); else await api.post("/admin/whats-on", body);
      toast.success("Saved"); onSaved(); onClose();
    } catch (e) { toast.error(formatErr(e?.response?.data?.detail)); }
  };
  return (
    <div className="card p-5 mb-6 space-y-4" data-testid="whats-on-editor">
      <div className="flex justify-between"><h2 className="font-heading font-extrabold text-lg">{initial.id ? "Edit headline" : "New headline"}</h2><button onClick={onClose} data-testid="whats-on-editor-close"><X className="w-5 h-5 text-slate-400" /></button></div>
      <label className="block">
        <span className="text-xs font-bold uppercase tracking-wider text-slate-500">Headline *</span>
        <input className="input-field" maxLength={110} value={f.headline} onChange={e => setF({ ...f, headline: e.target.value })} data-testid="whats-on-headline-input" />
        <span className={`block text-xs mt-1 font-semibold ${len > 90 ? "text-amber-600" : "text-slate-400"}`} data-testid="whats-on-char-count">{len}/110{len > 90 ? " — long headlines are hard to read while scrolling" : ""}</span>
      </label>
      <div className="grid md:grid-cols-2 gap-4">
        <label className="block"><span className="text-xs font-bold uppercase tracking-wider text-slate-500">Link (optional)</span><input className="input-field" placeholder="https://…" value={f.link} onChange={e => setF({ ...f, link: e.target.value })} data-testid="whats-on-link-input" /></label>
        <label className="block"><span className="text-xs font-bold uppercase tracking-wider text-slate-500">Source name (internal)</span><input className="input-field" value={f.source} onChange={e => setF({ ...f, source: e.target.value })} data-testid="whats-on-source-input" /></label>
        <label className="block"><span className="text-xs font-bold uppercase tracking-wider text-slate-500">Show from</span><input type="date" className="input-field" value={f.show_from} onChange={e => setF({ ...f, show_from: e.target.value })} data-testid="whats-on-from-input" /></label>
        <label className="block"><span className="text-xs font-bold uppercase tracking-wider text-slate-500">Show until</span><input type="date" className="input-field" value={f.show_until} onChange={e => setF({ ...f, show_until: e.target.value })} data-testid="whats-on-until-input" /></label>
      </div>
      <label className="flex items-center gap-2 text-sm font-semibold"><input type="checkbox" checked={f.published} onChange={e => setF({ ...f, published: e.target.checked })} data-testid="whats-on-published-input" /> Published</label>
      <button className="btn-primary" disabled={!f.headline.trim()} onClick={save} data-testid="whats-on-save">Save headline</button>
    </div>
  );
}

function Row({ it, drag, onEdit, onDelete }) {
  const status = it.expired ? "Expired" : !it.published ? "Draft" : it.scheduled ? "Scheduled" : "Live";
  const tone = { Expired: "bg-slate-100 text-slate-500", Draft: "bg-slate-100 text-slate-500", Scheduled: "bg-amber-50 text-amber-700", Live: "bg-emerald-50 text-emerald-700" }[status];
  return (
    <div {...drag} className={`flex items-center gap-3 bg-white border border-slate-200 rounded-2xl p-3 pr-4 ${it.expired ? "opacity-50" : ""}`} data-testid={`whats-on-row-${it.id}`}>
      <div className="cursor-grab text-slate-400 hover:text-pink-500 p-2 rounded-lg bg-slate-50" title="Drag to reorder"><GripVertical className="w-5 h-5" /></div>
      <div className="flex-1 min-w-0">
        <div className="font-semibold text-slate-900 truncate">{it.headline}</div>
        <div className="text-xs text-slate-500 truncate">{[it.source, it.link, (it.show_from || it.show_until) ? `${it.show_from || "…"} → ${it.show_until || "…"}` : null].filter(Boolean).join(" · ") || "No link"}</div>
      </div>
      <span className={`text-xs font-bold rounded-full px-2.5 py-1 ${tone}`} data-testid={`whats-on-status-${it.id}`}>{status}</span>
      <button onClick={onEdit} className="p-2 text-slate-400 hover:text-slate-700" data-testid={`whats-on-edit-${it.id}`}><Pencil className="w-4 h-4" /></button>
      <button onClick={onDelete} className="p-2 text-slate-400 hover:text-red-500" data-testid={`whats-on-delete-${it.id}`}><Trash2 className="w-4 h-4" /></button>
    </div>
  );
}

export default function AdminWhatsOn() {
  const [data, setData] = useState(null);
  const [editing, setEditing] = useState(null);
  const dragId = useRef(null);
  const load = () => api.get("/admin/whats-on").then(r => setData(r.data));
  useEffect(() => { load(); }, []);
  if (!data) return null;
  const list = data.items;
  const onDrop = async (target) => {
    const from = list.findIndex(x => x.id === dragId.current), to = list.findIndex(x => x.id === target);
    dragId.current = null;
    if (from < 0 || to < 0 || from === to) return;
    const next = [...list]; const [m] = next.splice(from, 1); next.splice(to, 0, m);
    setData({ ...data, items: next });
    await api.post("/admin/whats-on/reorder", { ids: next.map(x => x.id) }); toast.success("Order saved");
  };
  const del = async (it) => { if (!window.confirm("Delete this headline?")) return; await api.delete(`/admin/whats-on/${it.id}`); load(); };
  return (
    <div className="p-8 max-w-5xl" data-testid="admin-whats-on-page">
      <div className="flex justify-between items-start mb-6 gap-4">
        <div>
          <h1 className="text-3xl font-heading font-extrabold text-slate-900">What's On</h1>
          <p className="text-sm text-slate-500 mt-1">Headlines in the band under the top navigation. Keep them under 90 characters. Expired items stay here so you can re-date them.</p>
        </div>
        <button className="btn-primary shrink-0" onClick={() => setEditing({})} data-testid="whats-on-add-btn"><Plus className="w-4 h-4" />Add headline</button>
      </div>
      <Settings initial={data.settings} onSaved={load} />
      {editing ? <Editor key={editing.id || "new"} initial={editing} onClose={() => setEditing(null)} onSaved={load} /> : null}
      <div className="space-y-3">
        {list.map(it => <Row key={it.id} it={it} onEdit={() => setEditing(it)} onDelete={() => del(it)}
          drag={{ draggable: true, onDragStart: () => { dragId.current = it.id; }, onDragOver: e => e.preventDefault(), onDrop: () => onDrop(it.id) }} />)}
        {!list.length ? <p className="text-sm text-slate-500">No headlines yet — the strip is hidden on the site.</p> : null}
      </div>
    </div>
  );
}
