import { useEffect, useState } from "react";
import api from "@/lib/api";
import { PhoneDisplay } from "@/components/phone/PhoneInput";
import { toast } from "sonner";
import { AlertTriangle, FileText, Trash2, Download, Save, Plus, X } from "lucide-react";

const KINDS = [
  { key: "", label: "All" },
  { key: "promotion", label: "Promotion" },
  { key: "ai_video", label: "AI Video" },
];
const STATUSES = ["New", "Contacted", "Quoted", "Won", "Lost"];
const STATUS_CLS = {
  New: "bg-pink-100 text-pink-700",
  Contacted: "bg-blue-100 text-blue-700",
  Quoted: "bg-amber-100 text-amber-700",
  Won: "bg-emerald-100 text-emerald-700",
  Lost: "bg-slate-200 text-slate-500",
};

function EnquiriesTab() {
  const [items, setItems] = useState([]);
  const [kind, setKind] = useState("");
  const [status, setStatus] = useState("");
  const [rc, setRc] = useState(false);
  const [q, setQ] = useState("");
  const [selected, setSelected] = useState(null);
  const [note, setNote] = useState("");

  const load = async () => {
    const params = new URLSearchParams();
    if (kind) params.append("kind", kind);
    if (status) params.append("status", status);
    if (rc) params.append("rights_check", "true");
    if (q) params.append("q", q);
    const r = await api.get(`/admin/home-enquiries?${params.toString()}`);
    setItems(r.data.items || []);
  };
  useEffect(() => { load(); /* eslint-disable-next-line */ }, [kind, status, rc]);

  const openOne = async (it) => {
    setSelected(it);
    if (it.unread) {
      try { await api.patch(`/admin/home-enquiries/${it.id}`, { mark_read: true }); load(); } catch (_) {}
    }
  };
  const setStatusOne = async (id, s, lost_reason) => {
    try { const r = await api.patch(`/admin/home-enquiries/${id}`, { status: s, lost_reason }); setSelected(r.data); toast.success("Updated"); load(); }
    catch { toast.error("Failed"); }
  };
  const addNote = async () => {
    if (!note.trim() || !selected) return;
    try { const r = await api.patch(`/admin/home-enquiries/${selected.id}`, { admin_note: note }); setSelected(r.data); setNote(""); toast.success("Note added"); }
    catch { toast.error("Failed"); }
  };
  const deleteFiles = async () => {
    if (!selected || !window.confirm("Delete all uploaded files for this enquiry? The enquiry record and answers will stay.")) return;
    try { await api.delete(`/admin/home-enquiries/${selected.id}/files`); const r = await api.get(`/admin/home-enquiries?limit=1`); const found = (r.data.items || []).find(x => x.id === selected.id); setSelected(found || { ...selected, files: [] }); toast.success("Files deleted"); load(); }
    catch { toast.error("Failed"); }
  };
  const openFile = async (eid, key, name) => {
    try {
      const token = localStorage.getItem("cm_token");
      const resp = await fetch(`${api.defaults.baseURL}/admin/home-enquiries/${eid}/file?key=${encodeURIComponent(key)}`, { headers: { Authorization: `Bearer ${token}` } });
      if (!resp.ok) throw new Error("Failed");
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      window.open(url, "_blank", "noopener");
      setTimeout(() => URL.revokeObjectURL(url), 60000);
    } catch { toast.error("Could not open file"); }
  };

  return (
    <div data-testid="home-leads-enquiries-tab">
      <div className="flex flex-wrap gap-2 mb-4 items-center">
        <div className="flex gap-1 bg-white border rounded-full p-1" data-testid="home-leads-kind-toggle">
          {KINDS.map(k => (
            <button key={k.label} onClick={() => setKind(k.key)} className={`px-3 py-1.5 rounded-full text-sm font-semibold ${kind === k.key ? "bg-pink-600 text-white" : "text-slate-600"}`}>{k.label}</button>
          ))}
        </div>
        <select value={status} onChange={(e) => setStatus(e.target.value)} className="border rounded-lg px-2 py-1.5 text-sm" data-testid="home-leads-status-filter">
          <option value="">All statuses</option>
          {STATUSES.map(s => <option key={s} value={s}>{s}</option>)}
        </select>
        <label className="flex items-center gap-2 text-sm font-semibold text-slate-700">
          <input type="checkbox" checked={rc} onChange={(e) => setRc(e.target.checked)} data-testid="home-leads-rc-filter" />
          Needs rights check
        </label>
        <form onSubmit={(e) => { e.preventDefault(); load(); }} className="flex items-center gap-2 ml-auto">
          <input type="text" placeholder="Search name, phone, song…" value={q} onChange={(e) => setQ(e.target.value)} className="border rounded-lg px-3 py-1.5 text-sm" data-testid="home-leads-search" />
        </form>
      </div>

      <div className="bg-white rounded-xl border overflow-hidden" data-testid="home-leads-list">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-slate-500">
            <tr>
              <th className="text-left px-3 py-2">Received</th>
              <th className="text-left px-3 py-2">Kind</th>
              <th className="text-left px-3 py-2">Name / Song</th>
              <th className="text-left px-3 py-2">Phone</th>
              <th className="text-left px-3 py-2">Budget</th>
              <th className="text-left px-3 py-2">Status</th>
              <th className="text-left px-3 py-2">Flags</th>
            </tr>
          </thead>
          <tbody>
            {items.map(it => (
              <tr key={it.id} className="border-t hover:bg-slate-50 cursor-pointer" onClick={() => openOne(it)} data-testid={`home-lead-row-${it.id}`}>
                <td className="px-3 py-2 text-slate-500 text-xs">{(it.created_at || "").slice(0, 16).replace("T", " ")}</td>
                <td className="px-3 py-2"><span className={`px-2 py-0.5 rounded-full text-xs font-semibold ${it.kind === "ai_video" ? "bg-purple-100 text-purple-700" : "bg-pink-100 text-pink-700"}`}>{it.kind === "ai_video" ? "AI Video" : "Promotion"}</span></td>
                <td className="px-3 py-2">
                  <div className="font-semibold text-slate-900">{it.contact?.name}</div>
                  <div className="text-xs text-slate-500">{it.answers?.["Song title"] || it.answers?.["Song / release title"] || "—"}</div>
                </td>
                <td className="px-3 py-2 text-slate-700"><PhoneDisplay value={it.contact?.phone} link={false} /></td>
                <td className="px-3 py-2 text-slate-700">{it.answers?.["Budget range"] || "—"}</td>
                <td className="px-3 py-2"><span className={`px-2 py-0.5 rounded-full text-xs font-semibold ${STATUS_CLS[it.status] || "bg-slate-100"}`}>{it.status}</span></td>
                <td className="px-3 py-2">
                  <div className="flex gap-1">
                    {it.unread ? <span className="w-2 h-2 rounded-full bg-pink-600" title="Unread" /> : null}
                    {it.needs_rights_check ? <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-rose-100 text-rose-700 inline-flex items-center gap-1"><AlertTriangle className="w-3 h-3" />RIGHTS</span> : null}
                  </div>
                </td>
              </tr>
            ))}
            {items.length === 0 ? <tr><td colSpan={7} className="px-3 py-10 text-center text-slate-500">No enquiries yet.</td></tr> : null}
          </tbody>
        </table>
      </div>

      {selected ? (
        <div className="fixed inset-0 z-50 bg-black/40 flex" onClick={(e) => { if (e.target === e.currentTarget) setSelected(null); }}>
          <div className="ml-auto w-full max-w-xl h-full bg-white overflow-y-auto p-6" data-testid="home-lead-drawer">
            <div className="flex items-center justify-between mb-3">
              <div>
                <div className="text-xs font-bold text-pink-600 uppercase tracking-wide">{selected.kind === "ai_video" ? "AI Video Enquiry" : "Promotion Enquiry"}</div>
                <h3 className="text-xl font-heading font-bold">{selected.contact?.name}</h3>
                <div className="text-sm text-slate-500"><PhoneDisplay value={selected.contact?.phone} /> · {selected.contact?.email}</div>
              </div>
              <button onClick={() => setSelected(null)} className="p-2"><X className="w-5 h-5" /></button>
            </div>

            {selected.needs_rights_check && (
              <div className="mb-3 p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-sm font-semibold inline-flex items-center gap-2"><AlertTriangle className="w-4 h-4" /> NEEDS RIGHTS CHECK — review ownership / consent before production</div>
            )}

            <div className="mb-4 flex flex-wrap gap-2">
              {STATUSES.map(s => (
                <button key={s} onClick={() => s === "Lost" ? setStatusOne(selected.id, s, window.prompt("Why Lost?") || "") : setStatusOne(selected.id, s)} className={`px-3 py-1 rounded-full text-xs font-semibold ${selected.status === s ? "bg-pink-600 text-white" : "bg-slate-100 text-slate-600"}`}>{s}</button>
              ))}
            </div>

            <div className="bg-slate-50 rounded-xl p-4 mb-4">
              <div className="font-bold text-slate-800 text-sm mb-2">Answers</div>
              <dl className="text-sm grid gap-2">
                {Object.entries(selected.answers || {}).map(([k, v]) => (
                  <div key={k} className="grid grid-cols-[160px_1fr] gap-3">
                    <dt className="text-slate-500">{k}</dt>
                    <dd className="text-slate-800">{Array.isArray(v) ? v.join(", ") : typeof v === "object" && v ? JSON.stringify(v) : (v || "—")}</dd>
                  </div>
                ))}
              </dl>
            </div>

            {(selected.files && selected.files.length > 0) ? (
              <div className="bg-slate-50 rounded-xl p-4 mb-4">
                <div className="flex items-center justify-between mb-2">
                  <div className="font-bold text-slate-800 text-sm">Uploaded files ({selected.files.length})</div>
                  <button onClick={deleteFiles} className="text-rose-600 inline-flex items-center gap-1 text-xs font-semibold" data-testid="home-lead-delete-files"><Trash2 className="w-3.5 h-3.5" /> Delete uploaded files</button>
                </div>
                <div className="space-y-1">
                  {selected.files.map(f => (
                    <button key={f.key} onClick={() => openFile(selected.id, f.key, f.name)} className="w-full flex items-center gap-2 text-left text-sm px-3 py-2 rounded-lg bg-white border hover:border-pink-400">
                      <FileText className="w-4 h-4 text-slate-400" />
                      <span className="flex-1 truncate">{f.name}</span>
                      <span className="text-xs text-slate-400">{(f.size / 1024).toFixed(0)} KB</span>
                      <Download className="w-3.5 h-3.5 text-slate-400" />
                    </button>
                  ))}
                </div>
              </div>
            ) : null}

            <div className="bg-slate-50 rounded-xl p-4">
              <div className="font-bold text-slate-800 text-sm mb-2">Notes</div>
              <div className="space-y-2 mb-3">
                {(selected.notes || []).map((n, i) => (
                  <div key={i} className="text-sm">
                    <div className="text-xs text-slate-500">{n.by} · {(n.at || "").slice(0, 16).replace("T", " ")}</div>
                    <div className="text-slate-800">{n.text}</div>
                  </div>
                ))}
                {(!selected.notes || selected.notes.length === 0) ? <div className="text-xs text-slate-400">No notes yet.</div> : null}
              </div>
              <div className="flex gap-2">
                <input value={note} onChange={(e) => setNote(e.target.value)} placeholder="Add a note…" className="flex-1 border rounded-lg px-3 py-1.5 text-sm" />
                <button onClick={addNote} className="px-3 py-1.5 rounded-lg bg-slate-800 text-white text-sm font-semibold">Save</button>
              </div>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}

function EditableList({ items, onChange, placeholder }) {
  return (
    <div className="space-y-2">
      {items.map((v, i) => (
        <div key={i} className="flex gap-2">
          <input value={v} onChange={(e) => { const next = [...items]; next[i] = e.target.value; onChange(next); }} className="flex-1 border rounded-lg px-3 py-1.5 text-sm" />
          <button onClick={() => onChange(items.filter((_, j) => j !== i))} className="p-1 text-rose-500"><X className="w-4 h-4" /></button>
          <button onClick={() => { if (i === 0) return; const next = [...items]; [next[i - 1], next[i]] = [next[i], next[i - 1]]; onChange(next); }} className="px-2 text-xs text-slate-500">↑</button>
          <button onClick={() => { if (i === items.length - 1) return; const next = [...items]; [next[i + 1], next[i]] = [next[i], next[i + 1]]; onChange(next); }} className="px-2 text-xs text-slate-500">↓</button>
        </div>
      ))}
      <button onClick={() => onChange([...items, placeholder || "New option"])} className="inline-flex items-center gap-1 text-sm text-pink-600 font-semibold"><Plus className="w-4 h-4" /> Add</button>
    </div>
  );
}

function SettingsTab() {
  const [cfg, setCfg] = useState(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => { api.get("/public/home-lead-config").then(r => setCfg(r.data)); }, []);
  const save = async () => {
    setSaving(true);
    try {
      await api.put("/admin/home-lead-config", cfg);
      toast.success("Saved");
    } catch { toast.error("Save failed"); }
    finally { setSaving(false); }
  };
  if (!cfg) return <div>Loading…</div>;
  const promo = cfg.cards?.promotion || {};
  const video = cfg.cards?.ai_video || {};
  const upd = (patch) => setCfg({ ...cfg, ...patch });
  const updCard = (key, patch) => setCfg({ ...cfg, cards: { ...cfg.cards, [key]: { ...cfg.cards[key], ...patch } } });

  return (
    <div className="space-y-6" data-testid="home-leads-settings-tab">
      <div className="bg-white rounded-xl border p-5">
        <h3 className="font-bold mb-3">Section heading</h3>
        <div className="grid gap-3">
          <label className="block"><div className="text-xs font-semibold text-slate-500 mb-1">Kicker</div><input className="w-full border rounded-lg px-3 py-1.5 text-sm" value={cfg.section?.kicker || ""} onChange={(e) => upd({ section: { ...cfg.section, kicker: e.target.value } })} /></label>
          <label className="block"><div className="text-xs font-semibold text-slate-500 mb-1">Headline (dark)</div><input className="w-full border rounded-lg px-3 py-1.5 text-sm" value={cfg.section?.headline || ""} onChange={(e) => upd({ section: { ...cfg.section, headline: e.target.value } })} /></label>
          <label className="block"><div className="text-xs font-semibold text-slate-500 mb-1">Headline (gradient)</div><input className="w-full border rounded-lg px-3 py-1.5 text-sm" value={cfg.section?.headline_gradient || ""} onChange={(e) => upd({ section: { ...cfg.section, headline_gradient: e.target.value } })} /></label>
          <label className="block"><div className="text-xs font-semibold text-slate-500 mb-1">Sub-line</div><textarea rows={2} className="w-full border rounded-lg px-3 py-1.5 text-sm" value={cfg.section?.subline || ""} onChange={(e) => upd({ section: { ...cfg.section, subline: e.target.value } })} /></label>
        </div>
      </div>

      {[["promotion", "Promotion card", promo], ["ai_video", "AI Video card", video]].map(([key, title, card]) => (
        <div key={key} className="bg-white rounded-xl border p-5">
          <div className="flex items-center justify-between mb-3">
            <h3 className="font-bold">{title}</h3>
            <label className="inline-flex items-center gap-2 text-sm">
              <input type="checkbox" checked={!!card.enabled} onChange={(e) => updCard(key, { enabled: e.target.checked })} data-testid={`home-leads-${key}-enabled`} />
              Enabled
            </label>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <label className="block"><div className="text-xs font-semibold text-slate-500 mb-1">Icon (speaker, play_sparkle, headphones, mic)</div><input className="w-full border rounded-lg px-3 py-1.5 text-sm" value={card.icon || ""} onChange={(e) => updCard(key, { icon: e.target.value })} /></label>
            <label className="block"><div className="text-xs font-semibold text-slate-500 mb-1">Button label</div><input className="w-full border rounded-lg px-3 py-1.5 text-sm" value={card.button || ""} onChange={(e) => updCard(key, { button: e.target.value })} /></label>
            <label className="block col-span-2"><div className="text-xs font-semibold text-slate-500 mb-1">Title</div><input className="w-full border rounded-lg px-3 py-1.5 text-sm" value={card.title || ""} onChange={(e) => updCard(key, { title: e.target.value })} /></label>
            <label className="block col-span-2"><div className="text-xs font-semibold text-slate-500 mb-1">Body</div><textarea rows={2} className="w-full border rounded-lg px-3 py-1.5 text-sm" value={card.body || ""} onChange={(e) => updCard(key, { body: e.target.value })} /></label>
          </div>
          <div className="mt-3">
            <div className="text-xs font-semibold text-slate-500 mb-1">Three reassurance pills</div>
            <EditableList items={card.pills || []} onChange={(arr) => updCard(key, { pills: arr })} placeholder="New pill" />
          </div>
        </div>
      ))}

      <div className="bg-white rounded-xl border p-5">
        <h3 className="font-bold mb-3">Promotion budget ranges</h3>
        <EditableList items={cfg.promotion_budgets || []} onChange={(arr) => upd({ promotion_budgets: arr })} />
      </div>

      <div className="bg-white rounded-xl border p-5">
        <h3 className="font-bold mb-3">AI Video budget ranges</h3>
        <EditableList items={cfg.ai_video_budgets || []} onChange={(arr) => upd({ ai_video_budgets: arr })} />
      </div>

      <div className="bg-white rounded-xl border p-5">
        <h3 className="font-bold mb-3">Promotion channel groups</h3>
        <div className="space-y-4">
          {(cfg.promotion_channels || []).map((c, i) => (
            <div key={c.key} className="border rounded-xl p-3">
              <div className="flex gap-2 mb-2">
                <input className="flex-1 border rounded-lg px-3 py-1.5 text-sm" value={c.title} onChange={(e) => { const next = [...cfg.promotion_channels]; next[i] = { ...c, title: e.target.value }; upd({ promotion_channels: next }); }} />
                <button onClick={() => upd({ promotion_channels: cfg.promotion_channels.filter((_, j) => j !== i) })} className="text-rose-500 p-1"><X className="w-4 h-4" /></button>
              </div>
              <EditableList items={c.options || []} onChange={(opts) => { const next = [...cfg.promotion_channels]; next[i] = { ...c, options: opts }; upd({ promotion_channels: next }); }} />
            </div>
          ))}
          <button onClick={() => upd({ promotion_channels: [...(cfg.promotion_channels || []), { key: `group_${Date.now()}`, title: "New group", options: [] }] })} className="inline-flex items-center gap-1 text-sm text-pink-600 font-semibold"><Plus className="w-4 h-4" /> Add group</button>
        </div>
      </div>

      <div className="bg-white rounded-xl border p-5">
        <h3 className="font-bold mb-3">AI Video — "What do you want made?" options</h3>
        <EditableList items={cfg.ai_video_types || []} onChange={(arr) => upd({ ai_video_types: arr })} />
      </div>

      <div className="sticky bottom-0 bg-white/95 border-t py-3 flex justify-end">
        <button onClick={save} disabled={saving} className="inline-flex items-center gap-2 bg-pink-600 text-white px-5 py-2 rounded-lg font-semibold" data-testid="home-leads-save-btn"><Save className="w-4 h-4" /> {saving ? "Saving…" : "Save"}</button>
      </div>
    </div>
  );
}

export default function AdminHomeLeads() {
  const [tab, setTab] = useState("enquiries");
  return (
    <div className="p-6" data-testid="admin-home-leads">
      <div className="flex items-center justify-between mb-5">
        <h1 className="text-2xl font-heading font-bold">Home Lead Cards</h1>
        <div className="flex gap-1 bg-white border rounded-full p-1">
          <button onClick={() => setTab("enquiries")} className={`px-3 py-1.5 rounded-full text-sm font-semibold ${tab === "enquiries" ? "bg-pink-600 text-white" : "text-slate-600"}`} data-testid="home-leads-tab-enquiries">Enquiries</button>
          <button onClick={() => setTab("settings")} className={`px-3 py-1.5 rounded-full text-sm font-semibold ${tab === "settings" ? "bg-pink-600 text-white" : "text-slate-600"}`} data-testid="home-leads-tab-settings">Section & cards</button>
        </div>
      </div>
      {tab === "enquiries" ? <EnquiriesTab /> : <SettingsTab />}
    </div>
  );
}
