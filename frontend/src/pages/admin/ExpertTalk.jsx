import { useEffect, useState } from "react";
import api from "@/lib/api";
import { toast } from "sonner";
import { Download, Save } from "lucide-react";
import { CallIcons, PersonLink } from "@/components/admin/ContactActions";

const STATUSES = ["new", "scheduled", "closed"];
const STATUS_LABEL = { new: "New", scheduled: "Scheduled", closed: "Closed" };
const OUTCOMES = [["spoke", "Spoke to the artist"], ["not_reached", "Could not reach them"]];
const STATUS_CLS = { new: "bg-pink-100 text-pink-700", scheduled: "bg-blue-100 text-blue-700", closed: "bg-slate-200 text-slate-600" };
const Lbl = ({ children }) => <div className="text-[10px] font-bold uppercase tracking-widest text-slate-500 mb-1">{children}</div>;

function RequestsTab() {
  const [rows, setRows] = useState([]);
  const [stats, setStats] = useState(null);
  const [cfg, setCfg] = useState(null);
  const [f, setF] = useState({ topic: "", status: "", day: "", date_from: "", date_to: "", q: "" });
  const [expanded, setExpanded] = useState(null);
  const [edit, setEdit] = useState({});

  const load = async () => {
    const params = new URLSearchParams();
    Object.entries(f).forEach(([k, v]) => v && params.set(k, v));
    const [r, s, c] = await Promise.all([
      api.get(`/admin/expert-talk/requests?${params.toString()}`),
      api.get("/admin/expert-talk/stats"),
      api.get("/admin/expert-talk/config"),
    ]);
    setRows(r.data); setStats(s.data); setCfg(c.data);
  };
  useEffect(() => { load(); /* eslint-disable-next-line */ }, [f.topic, f.status, f.day]);

  const patch = async (rid) => {
    const e = edit[rid] || {};
    if (!Object.keys(e).length) return;
    try { await api.patch(`/admin/expert-talk/requests/${rid}`, e); toast.success("Saved"); setEdit({ ...edit, [rid]: {} }); load(); }
    catch (err) { toast.error(err.response?.data?.detail || "Failed"); }
  };

  const exportCsv = () => {
    const token = localStorage.getItem("cm_token");
    fetch(`${api.defaults.baseURL}/admin/expert-talk/requests.csv`, { headers: { Authorization: `Bearer ${token}` } })
      .then(r => r.blob()).then(b => { const a = document.createElement("a"); a.href = URL.createObjectURL(b); a.download = "expert-talk.csv"; a.click(); });
  };

  const flatTopics = (cfg?.topics || []).flatMap(g => g.items);

  return (
    <>
      {stats && (
        <div className="card p-4 mb-4" data-testid="et-topic-counts">
          <div className="text-[10px] font-bold uppercase tracking-widest text-slate-500 mb-2">Requests per topic · {stats.total} total</div>
          <div className="flex flex-wrap gap-2">
            {stats.by_topic.slice(0, 10).map(t => (
              <span key={t.topic} className="text-xs bg-slate-100 rounded-full px-3 py-1"><b className="cm-gradient-text">{t.count}</b> · {t.topic}</span>
            ))}
          </div>
        </div>
      )}

      <div className="flex flex-wrap gap-2 mb-4 items-end">
        <div><div className="text-[10px] font-bold text-slate-500 uppercase mb-1">Search</div>
          <input className="input-field" placeholder="Artist name or phone" value={f.q} onChange={e => setF({ ...f, q: e.target.value })} onKeyDown={e => e.key === "Enter" && load()} data-testid="et-adm-search" /></div>
        <div><div className="text-[10px] font-bold text-slate-500 uppercase mb-1">Topic</div>
          <select className="input-field" value={f.topic} onChange={e => setF({ ...f, topic: e.target.value })} data-testid="et-adm-topic"><option value="">All</option>{flatTopics.map(t => <option key={t}>{t}</option>)}</select></div>
        <div><div className="text-[10px] font-bold text-slate-500 uppercase mb-1">Status</div>
          <select className="input-field" value={f.status} onChange={e => setF({ ...f, status: e.target.value })} data-testid="et-adm-status"><option value="">All</option>{STATUSES.map(s => <option key={s} value={s}>{STATUS_LABEL[s]}</option>)}</select></div>
        <div><div className="text-[10px] font-bold text-slate-500 uppercase mb-1">Day</div>
          <select className="input-field" value={f.day} onChange={e => setF({ ...f, day: e.target.value })} data-testid="et-adm-day"><option value="">All</option>{(cfg?.days || []).map(d => <option key={d}>{d}</option>)}</select></div>
        <div><div className="text-[10px] font-bold text-slate-500 uppercase mb-1">From</div><input type="date" className="input-field" value={f.date_from} onChange={e => setF({ ...f, date_from: e.target.value })} /></div>
        <div><div className="text-[10px] font-bold text-slate-500 uppercase mb-1">To</div><input type="date" className="input-field" value={f.date_to} onChange={e => setF({ ...f, date_to: e.target.value })} /></div>
        <button onClick={load} className="btn-primary text-xs" data-testid="et-adm-apply">Apply</button>
        <button onClick={exportCsv} className="btn-outline text-xs" data-testid="et-adm-csv"><Download className="w-3 h-3" /> CSV</button>
      </div>

      <div className="space-y-3">
        {rows.map(r => {
          const p = r.payload || {};
          const e = edit[r.id] || {};
          const open = expanded === r.id;
          return (
            <div key={r.id} className="card p-4" data-testid={`et-adm-${r.id}`}>
              <div className="flex flex-wrap justify-between items-start gap-3">
                <div>
                  <div className="font-heading font-bold text-slate-900">{r.artist_name}</div><PersonLink id={r.artist_id} label="Artist record →" testid={`et-artist-${r.id}`} />
                  <div className="text-xs text-slate-500">{r.artist_phone} · {(r.created_at || "").slice(0, 10)}</div>
                  <div className="text-sm mt-1"><b>{p.topic}</b>{(p.extra_topics || []).length > 0 && <span className="text-xs text-slate-500"> · also: {p.extra_topics.join(", ")}</span>}</div>
                  <div className="text-xs text-slate-500">Asked for: {(p.days || []).join(", ") || "Any day"} · {(p.slots || []).join(", ") || "Any time"}</div>
                </div>
                <div className="flex items-center gap-2">
                  <span className={`text-xs font-bold px-2 py-1 rounded-full ${STATUS_CLS[r.et_status] || STATUS_CLS.new}`} data-testid={`et-adm-badge-${r.id}`}>{STATUS_LABEL[r.et_status] || "New"}{r.et_status === "closed" && r.close_outcome ? ` · ${OUTCOMES.find(o => o[0] === r.close_outcome)?.[1]}` : ""}</span>
                  <CallIcons phone={r.artist_phone} testid={`et-${r.id}`} />
                  <button onClick={() => setExpanded(open ? null : r.id)} className="text-xs text-pink-600 font-semibold hover:underline" data-testid={`et-adm-expand-${r.id}`}>{open ? "Hide" : "Manage"}</button>
                </div>
              </div>

              {open && (
                <div className="mt-4 pt-4 border-t border-slate-100 space-y-3">
                  <div className="p-3 rounded-xl bg-slate-50 text-sm text-slate-700 whitespace-pre-line" data-testid={`et-adm-message-${r.id}`}>{p.message}</div>
                  {r.et_status === "closed" ? (
                    <div className="text-xs text-slate-600">Scheduled: <b>{r.scheduled_at || "—"}</b> · Closed</div>
                  ) : (
                    <div className="grid md:grid-cols-2 gap-3">
                      <div>
                        <Lbl>Status</Lbl>
                        <select className="input-field text-xs" value={e.status ?? r.et_status ?? "new"} onChange={ev => setEdit({ ...edit, [r.id]: { ...e, status: ev.target.value } })} data-testid={`et-adm-status-${r.id}`}>
                          {STATUSES.map(s => <option key={s} value={s}>{STATUS_LABEL[s]}</option>)}
                        </select>
                      </div>
                      <div>
                        <Lbl>Scheduled date & time (artist sees this)</Lbl>
                        <input className="input-field text-xs" placeholder="e.g. Tue 14 Jan, 3:00 PM" value={e.scheduled_at ?? r.scheduled_at ?? ""} onChange={ev => setEdit({ ...edit, [r.id]: { ...e, scheduled_at: ev.target.value } })} data-testid={`et-adm-sched-${r.id}`} />
                      </div>
                      {(e.status ?? r.et_status) === "closed" && (
                        <div>
                          <Lbl>Outcome</Lbl>
                          <select className="input-field text-xs" value={e.close_outcome || ""} onChange={ev => setEdit({ ...edit, [r.id]: { ...e, close_outcome: ev.target.value } })} data-testid={`et-adm-outcome-${r.id}`}>
                            <option value="">Choose…</option>{OUTCOMES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
                          </select>
                        </div>
                      )}
                    </div>
                  )}
                  <div>
                    <Lbl>What the artist needs (internal — the artist never sees this)</Lbl>
                    <textarea rows={3} className="input-field text-xs" value={e.needs_note ?? r.needs_note ?? ""} onChange={ev => setEdit({ ...edit, [r.id]: { ...e, needs_note: ev.target.value } })} data-testid={`et-adm-needs-${r.id}`} />
                  </div>
                  <button onClick={() => patch(r.id)} className="btn-primary text-xs" data-testid={`et-adm-save-${r.id}`}><Save className="w-3 h-3" /> Save</button>
                </div>
              )}
            </div>
          );
        })}
        {rows.length === 0 && <div className="card p-10 text-center text-slate-400">No Expert Talk requests match.</div>}
      </div>
    </>
  );
}

function ConfigTab() {
  const [cfg, setCfg] = useState(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { api.get("/admin/expert-talk/config").then(r => setCfg(r.data)); }, []);
  if (!cfg) return <div className="text-slate-400">Loading…</div>;
  const save = async () => {
    setBusy(true);
    try {
      // topics JSON edit
      const parsed = typeof cfg.topics === "string" ? JSON.parse(cfg.topics) : cfg.topics;
      const r = await api.put("/admin/expert-talk/config", { ...cfg, topics: parsed });
      setCfg(r.data); toast.success("Saved");
    } catch (e) { toast.error(e.response?.data?.detail || "Invalid JSON in topics"); }
    finally { setBusy(false); }
  };
  return (
    <div className="card p-5 space-y-4" data-testid="et-cfg">
      <div>
        <div className="text-[10px] font-bold uppercase tracking-widest text-slate-500 mb-1">Response time text</div>
        <input className="input-field" value={cfg.response_time_text || ""} onChange={e => setCfg({ ...cfg, response_time_text: e.target.value })} data-testid="et-cfg-response" />
      </div>
      <div>
        <div className="text-[10px] font-bold uppercase tracking-widest text-slate-500 mb-1">Topics (JSON: [{`{"group": "...", "items": [...]}`}])</div>
        <textarea rows={12} className="input-field font-mono text-xs" value={typeof cfg.topics === "string" ? cfg.topics : JSON.stringify(cfg.topics, null, 2)} onChange={e => setCfg({ ...cfg, topics: e.target.value })} data-testid="et-cfg-topics" />
      </div>
      <div>
        <div className="text-[10px] font-bold uppercase tracking-widest text-slate-500 mb-1">Working days (one per line)</div>
        <textarea rows={4} className="input-field font-mono text-xs" value={(cfg.days || []).join("\n")} onChange={e => setCfg({ ...cfg, days: e.target.value.split("\n").map(x => x.trim()).filter(Boolean) })} data-testid="et-cfg-days" />
      </div>
      <div>
        <div className="text-[10px] font-bold uppercase tracking-widest text-slate-500 mb-1">Closed days (one per line)</div>
        <textarea rows={2} className="input-field font-mono text-xs" value={(cfg.closed_days || []).join("\n")} onChange={e => setCfg({ ...cfg, closed_days: e.target.value.split("\n").map(x => x.trim()).filter(Boolean) })} data-testid="et-cfg-closed" />
      </div>
      <div>
        <div className="text-[10px] font-bold uppercase tracking-widest text-slate-500 mb-1">Time slots (one per line)</div>
        <textarea rows={6} className="input-field font-mono text-xs" value={(cfg.time_slots || []).join("\n")} onChange={e => setCfg({ ...cfg, time_slots: e.target.value.split("\n").map(x => x.trim()).filter(Boolean) })} data-testid="et-cfg-slots" />
      </div>
      <div>
        <div className="text-[10px] font-bold uppercase tracking-widest text-slate-500 mb-1">Message placeholder</div>
        <input className="input-field" value={cfg.message_placeholder || ""} onChange={e => setCfg({ ...cfg, message_placeholder: e.target.value })} data-testid="et-cfg-placeholder" />
      </div>
      <button onClick={save} disabled={busy} className="btn-primary" data-testid="et-cfg-save"><Save className="w-4 h-4" /> Save</button>
    </div>
  );
}

export default function AdminExpertTalk() {
  const [tab, setTab] = useState("requests");
  return (
    <div className="p-8">
      <h1 className="text-3xl font-heading font-extrabold mb-6">Expert Talk Requests</h1>
      <div className="flex gap-2 mb-6 border-b border-slate-200">
        <button onClick={() => setTab("requests")} className={`px-4 py-2 text-sm font-semibold border-b-2 ${tab === "requests" ? "border-pink-600 text-pink-600" : "border-transparent text-slate-500"}`} data-testid="et-adm-tab-requests">Requests</button>
        <button onClick={() => setTab("config")} className={`px-4 py-2 text-sm font-semibold border-b-2 ${tab === "config" ? "border-pink-600 text-pink-600" : "border-transparent text-slate-500"}`} data-testid="et-adm-tab-config">Topics & Hours</button>
      </div>
      {tab === "requests" ? <RequestsTab /> : <ConfigTab />}
    </div>
  );
}
