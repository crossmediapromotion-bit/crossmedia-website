import { useEffect, useRef, useState } from "react";
import api from "@/lib/api";
import { toast } from "sonner";
import { Upload, FileDown, Edit3, Eye, EyeOff, Trash2, Save } from "lucide-react";

const TYPE_LABEL = {
  distribution: "Free Distribution",
  media_pitching: "TV & Radio Pitching",
  legal_consultation: "Legal Consultation (Paid)",
  legal_help: "Legal Consultation (Paid)",
};

const STATUSES = ["new", "in_progress", "completed", "closed"];
const PLATFORM_STATUSES = ["not_started", "in_review", "delivered", "live", "rejected"];
const STATUS_CLS = {
  new: "bg-slate-100 text-slate-700",
  in_progress: "bg-amber-100 text-amber-800",
  completed: "bg-emerald-100 text-emerald-700",
  closed: "bg-slate-200 text-slate-500",
};

function RequestsTab() {
  const [rows, setRows] = useState([]);
  const [counts, setCounts] = useState({ by_type_open: {}, by_status: {}, total: 0 });
  const [typeFilter, setTypeFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [expanded, setExpanded] = useState(null);
  const uploadRef = useRef({});

  const load = async () => {
    const params = new URLSearchParams();
    if (typeFilter) params.set("type", typeFilter);
    if (statusFilter) params.set("status", statusFilter);
    const [r, c] = await Promise.all([
      api.get(`/admin/free-services/requests?${params.toString()}`),
      api.get("/admin/free-services/counts"),
    ]);
    setRows(r.data); setCounts(c.data);
  };
  useEffect(() => { load(); }, [typeFilter, statusFilter]);

  const update = async (rid, patch) => {
    try {
      await api.put(`/admin/free-services/requests/${rid}`, patch);
      toast.success("Updated");
      load();
    } catch (err) { toast.error(err.response?.data?.detail || "Failed"); }
  };

  const upload = async (rid, file) => {
    if (!file) return;
    const fd = new FormData(); fd.append("file", file);
    try {
      await api.post(`/admin/free-services/requests/${rid}/file`, fd, { headers: { "Content-Type": "multipart/form-data" } });
      toast.success("File uploaded"); load();
    } catch (err) { toast.error(err.response?.data?.detail || "Upload failed"); }
  };

  return (
    <>
      <div className="grid grid-cols-2 md:grid-cols-5 gap-2 mb-4">
        {Object.entries(TYPE_LABEL).map(([k, label]) => (
          <div key={k} className="card p-3" data-testid={`fs-count-${k}`}>
            <div className="text-[11px] text-slate-500 uppercase tracking-widest">{label}</div>
            <div className="text-2xl font-mono font-extrabold cm-gradient-text">{counts.by_type_open?.[k] || 0}</div>
            <div className="text-[10px] text-slate-400">open</div>
          </div>
        ))}
      </div>

      <div className="flex flex-wrap gap-2 mb-4 items-center">
        <select className="input-field w-auto text-xs" value={typeFilter} onChange={e => setTypeFilter(e.target.value)} data-testid="fs-filter-type">
          <option value="">All types</option>
          {Object.entries(TYPE_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <div className="flex gap-1">
          <button onClick={() => setStatusFilter("")} data-testid="fs-tab-all" className={`text-xs px-3 py-1 rounded-full font-semibold ${statusFilter === "" ? "cm-gradient text-white" : "bg-slate-100 text-slate-600"}`}>All ({counts.total || 0})</button>
          {STATUSES.map(s => (
            <button key={s} onClick={() => setStatusFilter(s)} data-testid={`fs-tab-${s}`} className={`text-xs px-3 py-1 rounded-full font-semibold ${statusFilter === s ? "cm-gradient text-white" : "bg-slate-100 text-slate-600"}`}>{s.replace("_", " ")} ({counts.by_status?.[s] || 0})</button>
          ))}
        </div>
      </div>

      <div className="space-y-3">
        {rows.map(r => (
          <div key={r.id} className="card p-4" data-testid={`fs-req-${r.id}`}>
            <div className="flex flex-wrap justify-between items-start gap-3">
              <div>
                <div className="font-heading font-bold text-slate-900">{TYPE_LABEL[r.request_type] || r.request_type}</div>
                <div className="text-xs text-slate-500">{r.artist_name} · {r.artist_email} · {new Date(r.created_at).toLocaleString()}</div>
              </div>
              <div className="flex items-center gap-2 flex-wrap">
                <span className={`text-xs font-bold px-2 py-1 rounded-full ${STATUS_CLS[r.status] || ""}`}>{r.status.replace("_", " ")}</span>
                <select value={r.status} onChange={e => update(r.id, { status: e.target.value })} className="input-field w-auto text-xs" data-testid={`fs-status-${r.id}`}>
                  {STATUSES.map(s => <option key={s} value={s}>{s.replace("_", " ")}</option>)}
                </select>
                <button onClick={() => setExpanded(expanded === r.id ? null : r.id)} className="text-xs text-pink-600 font-semibold hover:underline" data-testid={`fs-expand-${r.id}`}>{expanded === r.id ? "Hide" : "Manage"}</button>
              </div>
            </div>
            {expanded === r.id && (
              <div className="mt-4 pt-4 border-t border-slate-100 space-y-3">
                {r.request_type === "distribution" && (r.payload?.platforms || []).length > 0 && (                  <div>
                    <div className="text-[11px] font-bold uppercase tracking-widest text-slate-500 mb-2">Distribution live tracker</div>
                    <div className="space-y-2">
                      {(r.payload.platforms || []).map(p => (
                        <div key={p.key} className="flex flex-wrap items-center gap-2 p-2 rounded border border-slate-100" data-testid={`fs-plat-${r.id}-${p.key}`}>
                          <div className="font-heading font-bold text-sm min-w-[140px]">{p.name}</div>
                          <select
                            defaultValue={p.status || "not_started"}
                            onChange={async e => {
                              try { await api.put(`/admin/free-services/requests/${r.id}/platform`, { key: p.key, status: e.target.value }); toast.success("Updated"); load(); }
                              catch (err) { toast.error(err.response?.data?.detail || "Failed"); }
                            }}
                            className="input-field text-xs w-auto"
                          >
                            {PLATFORM_STATUSES.map(s => <option key={s} value={s}>{s.replace("_", " ")}</option>)}
                          </select>
                          <input
                            defaultValue={p.live_url || ""}
                            placeholder="Live URL"
                            onBlur={async e => {
                              if (e.target.value !== (p.live_url || "")) {
                                try { await api.put(`/admin/free-services/requests/${r.id}/platform`, { key: p.key, live_url: e.target.value }); load(); }
                                catch (err) { toast.error(err.response?.data?.detail || "Failed"); }
                              }
                            }}
                            className="input-field text-xs flex-1 min-w-[220px]"
                          />
                        </div>
                      ))}
                    </div>
                  </div>
                )}
                <div className="grid md:grid-cols-2 gap-3">
                  <div>
                    <div className="text-[11px] font-bold uppercase tracking-widest text-slate-500 mb-1">Payload</div>
                    {(r.request_type === "legal_consultation" || r.request_type === "legal_help") && (
                      <div className="mb-2 p-2 rounded-lg bg-amber-50 border border-amber-200 text-xs" data-testid={`fs-credits-${r.id}`}>
                        Credits paid: <b>{r.credits_paid || 0}</b>{r.refunded ? " · refunded" : ""}
                        {(r.documents || []).length > 0 && (
                          <div className="mt-1 flex flex-wrap gap-1">
                            {r.documents.map((d, i) => <a key={i} href={`/api/free-services/requests/${r.id}/documents/${i}`} target="_blank" rel="noreferrer" className="text-pink-600 underline">{d.name}</a>)}
                          </div>
                        )}
                      </div>
                    )}
                    <pre className="p-3 bg-slate-50 rounded font-mono text-[11px] whitespace-pre-wrap max-h-72 overflow-auto">{JSON.stringify(r.payload || {}, null, 2)}</pre>
                  </div>
                  <div className="space-y-2">
                    <div>
                      <div className="text-[11px] font-bold uppercase tracking-widest text-slate-500 mb-1">Assignee</div>
                      <input defaultValue={r.assignee || ""} onBlur={e => update(r.id, { assignee: e.target.value })} className="input-field text-sm" placeholder="Team member" data-testid={`fs-assignee-${r.id}`} />
                    </div>
                    <div>
                      <div className="text-[11px] font-bold uppercase tracking-widest text-slate-500 mb-1">Internal notes</div>
                      <textarea defaultValue={r.admin_notes || ""} rows={3} onBlur={e => update(r.id, { admin_notes: e.target.value })} className="input-field text-sm" data-testid={`fs-notes-${r.id}`} />
                    </div>
                    <div>
                      <div className="text-[11px] font-bold uppercase tracking-widest text-slate-500 mb-1">Attach a file (audit report, etc.)</div>
                      <div className="flex items-center gap-2">
                        <input ref={el => uploadRef.current[r.id] = el} type="file" accept=".pdf,.docx,.png,.jpg,.jpeg" onChange={e => upload(r.id, e.target.files?.[0])} className="text-xs" data-testid={`fs-file-${r.id}`} />
                        {r.report_key && <a href="#" onClick={e => { e.preventDefault(); toast.info(r.report_file_name || "File uploaded"); }} className="text-xs text-emerald-600 font-bold flex items-center gap-1"><FileDown className="w-3 h-3" />Uploaded</a>}
                      </div>
                    </div>
                    {(r.request_type === "legal_consultation" || r.request_type === "legal_help") && (
                      <>
                        <div>
                          <div className="text-[11px] font-bold uppercase tracking-widest text-slate-500 mb-1">Assigned lawyer (admin-only)</div>
                          <input defaultValue={r.lawyer_name || ""} placeholder="Lawyer name" onBlur={e => e.target.value !== (r.lawyer_name || "") && api.put(`/admin/free-services/requests/${r.id}/lawyer`, { lawyer_name: e.target.value }).then(load).catch(err => toast.error(err.response?.data?.detail || "Failed"))} className="input-field text-sm mb-1" data-testid={`fs-lawyer-name-${r.id}`} />
                          <input defaultValue={r.lawyer_contact || ""} placeholder="Lawyer contact" onBlur={e => e.target.value !== (r.lawyer_contact || "") && api.put(`/admin/free-services/requests/${r.id}/lawyer`, { lawyer_contact: e.target.value }).then(load).catch(err => toast.error(err.response?.data?.detail || "Failed"))} className="input-field text-sm" data-testid={`fs-lawyer-contact-${r.id}`} />
                        </div>
                        {!r.refunded && (r.credits_paid || 0) > 0 && (
                          <div>
                            <div className="text-[11px] font-bold uppercase tracking-widest text-slate-500 mb-1">Refund credits</div>
                            <div className="flex gap-2">
                              <input placeholder="Reason (required)" className="input-field text-xs flex-1" id={`fs-refund-reason-${r.id}`} data-testid={`fs-refund-reason-${r.id}`} />
                              <button onClick={async () => {
                                const el = document.getElementById(`fs-refund-reason-${r.id}`);
                                const reason = el?.value?.trim();
                                if (!reason) return toast.error("Refund reason required");
                                try { await api.post(`/admin/free-services/requests/${r.id}/refund`, { reason }); toast.success("Refunded"); load(); }
                                catch (err) { toast.error(err.response?.data?.detail || "Failed"); }
                              }} className="btn-outline text-xs text-red-600" data-testid={`fs-refund-${r.id}`}>Refund</button>
                            </div>
                          </div>
                        )}
                      </>
                    )}
                  </div>
                </div>
              </div>
            )}
          </div>
        ))}
        {rows.length === 0 && <div className="card p-10 text-center text-slate-400">No requests match.</div>}
      </div>
    </>
  );
}

function TemplatesTab() {
  const [rows, setRows] = useState([]);
  const [form, setForm] = useState({ category: "Collaboration", title: "", description: "", format: "pdf", order: 100 });
  const load = async () => {
    const { data } = await api.get("/admin/free-services/legal-templates");
    setRows(data);
  };
  useEffect(() => { load(); }, []);

  const create = async () => {
    if (!form.title.trim()) return toast.error("Title required");
    try {
      await api.post("/admin/free-services/legal-templates", form);
      toast.success("Created");
      setForm({ ...form, title: "", description: "" });
      load();
    } catch (err) { toast.error(err.response?.data?.detail || "Failed"); }
  };
  const patch = async (tid, updates) => {
    try {
      await api.put(`/admin/free-services/legal-templates/${tid}`, updates);
      load();
    } catch (err) { toast.error(err.response?.data?.detail || "Failed"); }
  };
  const del = async (tid) => {
    if (!confirm("Delete this template?")) return;
    try { await api.delete(`/admin/free-services/legal-templates/${tid}`); load(); }
    catch (err) { toast.error(err.response?.data?.detail || "Failed"); }
  };
  const upload = async (tid, file) => {
    if (!file) return;
    const fd = new FormData(); fd.append("file", file);
    try {
      await api.post(`/admin/free-services/legal-templates/${tid}/upload`, fd, { headers: { "Content-Type": "multipart/form-data" } });
      toast.success("File uploaded"); load();
    } catch (err) { toast.error(err.response?.data?.detail || "Upload failed"); }
  };

  const byCat = rows.reduce((acc, r) => { (acc[r.category] = acc[r.category] || []).push(r); return acc; }, {});

  return (
    <div className="space-y-6">
      <div className="card p-5" data-testid="fs-tpl-create">
        <div className="font-heading font-bold mb-3">Add new template</div>
        <div className="grid md:grid-cols-6 gap-2">
          <input className="input-field md:col-span-1" placeholder="Category" value={form.category} onChange={e => setForm({ ...form, category: e.target.value })} />
          <input className="input-field md:col-span-2" placeholder="Title" value={form.title} onChange={e => setForm({ ...form, title: e.target.value })} data-testid="fs-tpl-title" />
          <input className="input-field md:col-span-2" placeholder="Description" value={form.description} onChange={e => setForm({ ...form, description: e.target.value })} />
          <select className="input-field" value={form.format} onChange={e => setForm({ ...form, format: e.target.value })}>
            <option value="pdf">PDF</option><option value="docx">DOCX</option>
          </select>
          <button onClick={create} className="btn-primary md:col-span-6 md:justify-self-start text-xs" data-testid="fs-tpl-create-btn">Add template</button>
        </div>
      </div>

      {Object.entries(byCat).map(([cat, list]) => (
        <div key={cat}>
          <div className="flex items-center gap-3 mb-2">
            <h3 className="font-heading font-bold text-slate-900">{cat}</h3>
            <div className="h-px flex-1 bg-slate-200" />
          </div>
          <div className="space-y-2">
            {list.map(t => (
              <div key={t.id} className="card p-4" data-testid={`fs-tpl-${t.id}`}>
                <div className="flex flex-wrap items-center gap-3">
                  <input defaultValue={t.title} onBlur={e => e.target.value !== t.title && patch(t.id, { title: e.target.value })} className="input-field text-sm flex-1 min-w-[200px]" />
                  <input defaultValue={t.description || ""} onBlur={e => (e.target.value !== (t.description || "")) && patch(t.id, { description: e.target.value })} className="input-field text-sm flex-1 min-w-[240px]" placeholder="Description" />
                  <input type="number" defaultValue={t.order} onBlur={e => Number(e.target.value) !== t.order && patch(t.id, { order: Number(e.target.value) })} className="input-field text-sm w-16" title="Order" />
                  <select defaultValue={t.format} onChange={e => patch(t.id, { format: e.target.value })} className="input-field text-sm w-24">
                    <option value="pdf">PDF</option><option value="docx">DOCX</option>
                  </select>
                  <label className="text-xs cursor-pointer flex items-center gap-1 bg-slate-100 px-2 py-1 rounded">
                    <Upload className="w-3 h-3" /> Upload
                    <input type="file" accept=".pdf,.docx" className="hidden" onChange={e => upload(t.id, e.target.files?.[0])} data-testid={`fs-tpl-upload-${t.id}`} />
                  </label>
                  {t.storage_key && <span className="text-[10px] text-emerald-600 font-bold">File attached</span>}
                  <button onClick={() => patch(t.id, { hidden: !t.hidden })} className="text-xs text-slate-500 hover:text-pink-600 flex items-center gap-1" title={t.hidden ? "Show" : "Hide"} data-testid={`fs-tpl-hide-${t.id}`}>
                    {t.hidden ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                  </button>
                  <button onClick={() => del(t.id)} className="text-xs text-red-500 hover:text-red-700" data-testid={`fs-tpl-del-${t.id}`}><Trash2 className="w-4 h-4" /></button>
                </div>
              </div>
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}

function ConfigTab() {
  const [cfg, setCfg] = useState({});
  const [draft, setDraft] = useState({});
  const load = async () => {
    const { data } = await api.get("/admin/free-services/config");
    setCfg(data); setDraft(data);
  };
  useEffect(() => { load(); }, []);
  const save = async () => {
    try {
      const { data } = await api.put("/admin/free-services/config", draft);
      setCfg(data); setDraft(data); toast.success("Config saved");
    } catch (err) { toast.error(err.response?.data?.detail || "Failed"); }
  };
  const fields = [
    ["distribution_terms", "Free Distribution — Terms"],
    ["expert_talk_response_time", "Expert Talk — response time note"],
    ["media_pitching_note", "TV & Radio Pitching — disclaimer note"],
    ["legal_disclaimer", "Legal Resources — disclaimer"],
  ];
  return (
    <div className="card p-5 space-y-3" data-testid="fs-config">
      {fields.map(([k, label]) => (
        <div key={k}>
          <div className="text-[11px] font-bold uppercase tracking-widest text-slate-500 mb-1">{label}</div>
          <textarea rows={3} className="input-field text-sm" value={draft[k] || ""} onChange={e => setDraft({ ...draft, [k]: e.target.value })} data-testid={`fs-cfg-${k}`} />
        </div>
      ))}
      <button onClick={save} className="btn-primary text-xs" data-testid="fs-cfg-save"><Save className="w-3 h-3" /> Save</button>
    </div>
  );
}

export default function AdminFreeServices() {
  const [tab, setTab] = useState("requests");
  return (
    <div className="p-8">
      <h1 className="text-3xl font-heading font-extrabold mb-6">Free Service Requests</h1>
      <div className="flex gap-2 mb-6 border-b border-slate-200 overflow-x-auto">
        <button onClick={() => setTab("requests")} className={`px-4 py-2 text-sm font-semibold whitespace-nowrap border-b-2 ${tab === "requests" ? "border-pink-600 text-pink-600" : "border-transparent text-slate-500"}`} data-testid="fs-tab-requests">Requests</button>
        <button onClick={() => setTab("templates")} className={`px-4 py-2 text-sm font-semibold whitespace-nowrap border-b-2 ${tab === "templates" ? "border-pink-600 text-pink-600" : "border-transparent text-slate-500"}`} data-testid="fs-tab-templates">Legal Templates</button>
        <button onClick={() => setTab("config")} className={`px-4 py-2 text-sm font-semibold whitespace-nowrap border-b-2 ${tab === "config" ? "border-pink-600 text-pink-600" : "border-transparent text-slate-500"}`} data-testid="fs-tab-config">Content & Terms</button>
      </div>
      {tab === "requests" && <RequestsTab />}
      {tab === "templates" && <TemplatesTab />}
      {tab === "config" && <ConfigTab />}
    </div>
  );
}
