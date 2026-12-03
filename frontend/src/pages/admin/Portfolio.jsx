import { useEffect, useRef, useState } from "react";
import api from "@/lib/api";
import { toast } from "sonner";
import { ExternalLink, GripVertical, Pencil, Plus, Star } from "lucide-react";
import PortfolioEditor, { DeleteBtn } from "@/components/admin/PortfolioEditor";

function Row({ p, onEdit, onDelete, drag }) {
  return (
    <div {...drag} className="flex items-center gap-4 bg-white border border-slate-200 rounded-2xl p-3 pr-4 hover:border-pink-200 transition-colors" data-testid={`admin-portfolio-row-${p.slug}`}>
      <div className="cursor-grab active:cursor-grabbing text-slate-400 hover:text-pink-500 p-2 rounded-lg bg-slate-50" title="Drag to reorder" data-testid={`drag-handle-${p.slug}`}><GripVertical className="w-5 h-5" /></div>
      <div className="w-28 aspect-video rounded-lg overflow-hidden bg-gradient-to-br from-fuchsia-900 to-orange-700 shrink-0">{p.thumbnail ? <img src={p.thumbnail} alt="" className="w-full h-full object-cover" /> : null}</div>
      <div className="flex-1 min-w-0">
        <div className="font-heading font-bold text-slate-900 truncate">{p.title}</div>
        <div className="text-xs text-slate-500 truncate">{[p.label, p.client, p.year].filter(Boolean).join(" · ")} · /portfolio/{p.slug}</div>
      </div>
      {p.featured ? <span className="inline-flex items-center gap-1 text-xs font-bold text-pink-600"><Star className="w-3.5 h-3.5 fill-current" />Featured</span> : null}
      <span className={`text-xs font-bold rounded-full px-2.5 py-1 ${p.published ? "bg-emerald-50 text-emerald-700" : "bg-slate-100 text-slate-500"}`} data-testid={`status-${p.slug}`}>{p.published ? "Published" : "Draft"}</span>
      {p.published ? <a href={`/portfolio/${p.slug}`} target="_blank" rel="noreferrer" className="p-2 text-slate-400 hover:text-slate-700" data-testid={`view-${p.slug}`}><ExternalLink className="w-4 h-4" /></a> : <a href={`/portfolio/${p.slug}?preview=1`} target="_blank" rel="noreferrer" className="text-xs font-semibold text-pink-600 px-2" data-testid={`preview-${p.slug}`}>Preview</a>}
      <button type="button" onClick={onEdit} className="p-2 text-slate-400 hover:text-slate-700" data-testid={`edit-${p.slug}`}><Pencil className="w-4 h-4" /></button>
      <DeleteBtn onClick={onDelete} testid={`delete-${p.slug}`} />
    </div>
  );
}

export default function AdminPortfolio() {
  const [list, setList] = useState([]);
  const [editing, setEditing] = useState(null);
  const dragId = useRef(null);
  const load = () => api.get("/admin/portfolio").then(r => setList(r.data));
  useEffect(() => { load(); }, []);

  const del = async (p) => {
    if (!window.confirm(`Delete "${p.title}" permanently?`)) return;
    await api.delete(`/admin/portfolio/${p.id}`); toast.success("Deleted");
    if (editing?.id === p.id) setEditing(null);
    load();
  };
  const onDrop = async (targetId, group) => {
    const from = group.findIndex(x => x.id === dragId.current);
    const to = group.findIndex(x => x.id === targetId);
    dragId.current = null;
    if (from < 0 || to < 0 || from === to) return;
    const next = [...group]; const [m] = next.splice(from, 1); next.splice(to, 0, m);
    const other = list.filter(x => !group.includes(x));
    setList([...next, ...other]);
    await api.post("/admin/portfolio/reorder", { ids: next.map(x => x.id) });
    toast.success("Order saved");
  };
  const groups = [["Case studies", list.filter(p => p.is_case_study), "admin-case-list"], ["Projects", list.filter(p => !p.is_case_study), "admin-portfolio-list"]];

  return (
    <div className="p-8 max-w-5xl" data-testid="admin-portfolio-page">
      <div className="flex justify-between items-start mb-6 gap-4">
        <div>
          <h1 className="text-3xl font-heading font-extrabold text-slate-900">Portfolio</h1>
          <p className="text-sm text-slate-500 mt-1">Drag the handle to set the order on /portfolio — it saves instantly. Drafts are hidden from the site.</p>
        </div>
        <button onClick={() => setEditing({})} className="btn-primary shrink-0" data-testid="add-portfolio-btn"><Plus className="w-4 h-4" />Add Project</button>
      </div>
      {editing ? <PortfolioEditor key={editing.id || "new"} initial={editing} onClose={() => setEditing(null)} onSaved={load} /> : null}
      {groups.map(([title, group, testid]) => (
        <div key={title} className="mb-8">
          <h2 className="text-sm font-bold uppercase tracking-wider text-slate-500 mb-3">{title} ({group.length})</h2>
          <div className="space-y-3" data-testid={testid}>
            {group.map(p => (
              <Row key={p.id} p={p} onEdit={() => { setEditing(p); window.scrollTo({ top: 0, behavior: "smooth" }); }} onDelete={() => del(p)}
                drag={{ draggable: true, onDragStart: () => { dragId.current = p.id; }, onDragOver: (e) => e.preventDefault(), onDrop: () => onDrop(p.id, group) }} />
            ))}
            {group.length === 0 ? <p className="text-slate-500 text-sm">None yet.</p> : null}
          </div>
        </div>
      ))}
    </div>
  );
}
