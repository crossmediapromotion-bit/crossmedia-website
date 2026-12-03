import { useEffect, useState } from "react";
import api from "@/lib/api";
import { toast } from "sonner";
import { Plus, X, Upload, Pin, Trash2, Send, ChevronUp, ChevronDown } from "lucide-react";
import { NEWS_TYPES } from "../artist/News";

const empty = () => ({ type: "event", title: "", summary: "", description: "", event_date: "", venue: "", city: "", external_url: "", organiser: "", pinned: false, status: "draft", publish_at: "", email_immediately: false, order: 100 });

export default function AdminNews() {
  const [rows, setRows] = useState([]);
  const [showForm, setShowForm] = useState(false);
  const [editing, setEditing] = useState(null);
  const [f, setF] = useState(empty());

  const load = async () => { const { data } = await api.get("/admin/news"); setRows(data); };
  useEffect(() => { load(); }, []);

  const save = async () => {
    if (!f.title || !f.summary) return toast.error("Title and summary required");
    try {
      if (editing) await api.put(`/admin/news/${editing.id}`, f);
      else await api.post("/admin/news", f);
      toast.success(editing ? "Updated" : (f.status === "published" ? "Published" : "Saved as draft"));
      setShowForm(false); setEditing(null); setF(empty()); load();
    } catch (err) { toast.error(err.response?.data?.detail || "Failed"); }
  };
  const patch = async (id, p) => { try { await api.put(`/admin/news/${id}`, p); load(); } catch (e) { toast.error("Failed"); } };
  const del = async (id) => { if (!confirm("Delete?")) return; await api.delete(`/admin/news/${id}`); load(); };
  const uploadImg = async (id, file) => {
    if (!file) return;
    const fd = new FormData(); fd.append("file", file);
    try { await api.post(`/admin/news/${id}/image`, fd, { headers: { "Content-Type": "multipart/form-data" } }); toast.success("Image uploaded"); load(); }
    catch (err) { toast.error(err.response?.data?.detail || "Failed"); }
  };
  const sendDigest = async () => {
    try { const { data } = await api.post("/admin/news/digest"); toast.success(`Digest sent to ${data.sent} artists (${data.skipped_optout} opted out)`); }
    catch (err) { toast.error(err.response?.data?.detail || "Failed"); }
  };

  return (
    <div className="p-8">
      <div className="flex justify-between items-center flex-wrap gap-3 mb-6">
        <h1 className="text-3xl font-heading font-extrabold">News & Events</h1>
        <div className="flex gap-2">
          <button onClick={sendDigest} className="btn-outline text-sm" data-testid="news-digest-btn"><Send className="w-4 h-4" /> Send weekly digest</button>
          <button onClick={() => { setEditing(null); setF(empty()); setShowForm(true); }} className="btn-primary text-sm" data-testid="news-new-btn"><Plus className="w-4 h-4" /> New update</button>
        </div>
      </div>

      <div className="space-y-2">
        {rows.map((r, i) => (
          <div key={r.id} className="card p-4 flex items-center gap-4 flex-wrap" data-testid={`news-row-${r.id}`}>
            {r.image_key && <img src={`/api/news-image?key=${r.image_key}`} className="w-14 h-14 rounded-lg object-cover" alt="" />}
            <div className="flex-1 min-w-[220px]">
              <div className="flex items-center gap-2 flex-wrap">
                <span className={`text-[10px] font-bold uppercase rounded-full px-2 py-0.5 ${NEWS_TYPES[r.type]?.cls}`}>{NEWS_TYPES[r.type]?.label}</span>
                <span className="font-heading font-bold text-slate-900">{r.title}</span>
                {r.pinned && <span className="text-[10px] font-bold cm-gradient text-white rounded-full px-2 py-0.5"><Pin className="w-2.5 h-2.5 inline" /> Pinned</span>}
                <span className={`text-[10px] font-bold rounded-full px-2 py-0.5 ${r.status === "published" ? "bg-emerald-100 text-emerald-700" : "bg-slate-100 text-slate-500"}`}>{r.status}</span>
                {r.is_past && <span className="text-[10px] bg-slate-200 text-slate-500 rounded-full px-2 py-0.5 font-bold">Past</span>}
              </div>
              <div className="text-xs text-slate-500 mt-1">{r.event_date || "—"} · {r.city || "Online"} · order {r.order}</div>
            </div>
            <div className="flex items-center gap-1">
              <button onClick={() => patch(r.id, { order: (r.order || 100) - 1 })} className="p-1 text-slate-400 hover:text-pink-600" title="Move up"><ChevronUp className="w-4 h-4" /></button>
              <button onClick={() => patch(r.id, { order: (r.order || 100) + 1 })} className="p-1 text-slate-400 hover:text-pink-600" title="Move down"><ChevronDown className="w-4 h-4" /></button>
              <label className="p-1 text-slate-400 hover:text-pink-600 cursor-pointer" title="Upload image"><Upload className="w-4 h-4" /><input type="file" accept="image/*" className="hidden" onChange={e => uploadImg(r.id, e.target.files?.[0])} /></label>
              <button onClick={() => patch(r.id, { pinned: !r.pinned })} className={`p-1 ${r.pinned ? "text-pink-600" : "text-slate-400 hover:text-pink-600"}`} title="Pin" data-testid={`news-pin-${r.id}`}><Pin className="w-4 h-4" /></button>
              {r.status === "draft" && <button onClick={() => patch(r.id, { status: "published" })} className="text-xs btn-outline" data-testid={`news-publish-${r.id}`}>Publish</button>}
              {r.status === "published" && <button onClick={() => patch(r.id, { status: "draft" })} className="text-xs btn-outline">Unpublish</button>}
              <button onClick={() => { setEditing(r); setF({ ...r }); setShowForm(true); }} className="text-xs btn-outline" data-testid={`news-edit-${r.id}`}>Edit</button>
              <button onClick={() => del(r.id)} className="p-1 text-red-400 hover:text-red-600"><Trash2 className="w-4 h-4" /></button>
            </div>
          </div>
        ))}
        {rows.length === 0 && <div className="card p-8 text-center text-slate-400">No updates yet.</div>}
      </div>

      {showForm && (
        <div className="fixed inset-0 bg-black/60 z-50 flex items-center justify-center p-4 overflow-y-auto" onClick={() => setShowForm(false)}>
          <div className="bg-white rounded-2xl w-full max-w-2xl max-h-[92vh] overflow-y-auto p-6" onClick={e => e.stopPropagation()} data-testid="news-form-modal">
            <div className="flex justify-between items-center mb-4">
              <div className="text-2xl font-heading font-extrabold">{editing ? "Edit update" : "New update"}</div>
              <button onClick={() => setShowForm(false)}><X className="w-5 h-5 text-slate-400" /></button>
            </div>
            <div className="space-y-3">
              <div className="flex flex-wrap gap-1">
                {Object.entries(NEWS_TYPES).map(([k, v]) => (
                  <button key={k} type="button" onClick={() => setF({ ...f, type: k })} className={`chip text-xs ${f.type === k ? "active" : ""}`} data-testid={`news-type-${k}`}>{v.label}</button>
                ))}
              </div>
              <input className="input-field" placeholder="Title *" value={f.title} onChange={e => setF({ ...f, title: e.target.value })} data-testid="news-f-title" />
              <input className="input-field" placeholder="Short summary *" value={f.summary} onChange={e => setF({ ...f, summary: e.target.value })} />
              <textarea rows={4} className="input-field" placeholder="Full description" value={f.description} onChange={e => setF({ ...f, description: e.target.value })} />
              <div className="grid grid-cols-2 gap-3">
                <div><div className="text-[10px] font-bold text-slate-500 uppercase mb-1">Event date & time</div><input type="datetime-local" className="input-field" value={f.event_date} onChange={e => setF({ ...f, event_date: e.target.value })} /></div>
                <div><div className="text-[10px] font-bold text-slate-500 uppercase mb-1">Schedule publish</div><input type="datetime-local" className="input-field" value={f.publish_at} onChange={e => setF({ ...f, publish_at: e.target.value })} /></div>
                <input className="input-field" placeholder="Venue" value={f.venue} onChange={e => setF({ ...f, venue: e.target.value })} />
                <input className="input-field" placeholder="City (blank = Online)" value={f.city} onChange={e => setF({ ...f, city: e.target.value })} />
                <input className="input-field" placeholder="Registration / ticket link" value={f.external_url} onChange={e => setF({ ...f, external_url: e.target.value })} />
                <input className="input-field" placeholder="Organiser" value={f.organiser} onChange={e => setF({ ...f, organiser: e.target.value })} />
              </div>
              <div className="flex gap-4 flex-wrap">
                <label className="text-xs flex items-center gap-2 cursor-pointer"><input type="checkbox" checked={f.pinned} onChange={e => setF({ ...f, pinned: e.target.checked })} /> Pin to top</label>
                <label className="text-xs flex items-center gap-2 cursor-pointer"><input type="checkbox" checked={f.email_immediately} onChange={e => setF({ ...f, email_immediately: e.target.checked })} /> Send email immediately (important updates only)</label>
              </div>
              <div className="flex gap-2">
                <button onClick={() => { setF({ ...f, status: "draft" }); setTimeout(save, 0); }} className="btn-outline flex-1" data-testid="news-save-draft">Save draft</button>
                <button onClick={() => { setF({ ...f, status: "published" }); setTimeout(save, 0); }} className="btn-primary flex-1" data-testid="news-save-publish">Publish now</button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
