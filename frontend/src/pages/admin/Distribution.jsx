import { useEffect, useState } from "react";
import { useSearchParams, Link } from "react-router-dom";
import { useRowOpen } from "@/components/admin/useRowOpen";
import api from "@/lib/api";
import { toast } from "sonner";
import { Download, Save, Music, Upload } from "lucide-react";
import { ContactLine } from "@/components/admin/ContactActions";
import { Downloads, TitleCaseFixes, DateRequest, DeadlineView, Field } from "./DistParts";
import { StoresPanel, StoreListEditor, withEarlyConfirm } from "./DistStores";
import { ReleaseDate } from "@/components/dist/ReleaseDate";
import { RecordHistory } from "@/components/admin/RecordHistory";
import { fmtDate, fmtDateTime } from "@/lib/dates";

const STATUSES = ["submitted", "under_review", "approved", "delivered", "live", "needs_fixing"];
const STATUS_CLS = {
  submitted: "bg-slate-100 text-slate-700", under_review: "bg-amber-100 text-amber-800",
  approved: "bg-blue-100 text-blue-700", delivered: "bg-indigo-100 text-indigo-700",
  live: "bg-emerald-100 text-emerald-700", needs_fixing: "bg-red-100 text-red-700",
};
function ReviewQueue({ onDone }) {
  const [rows, setRows] = useState([]);
  const [reason, setReason] = useState({});
  const load = () => api.get("/admin/distribution/requests?status=under_review").then(r => setRows(r.data.filter(x => x.checks?.state === "passed")));
  useEffect(() => { load(); }, []);
  const act = async (r, approve) => {
    const why = (reason[r.id] || "").trim();
    if (!approve && !why) return toast.error("Give the artist a reason");
    try { await api.patch(`/admin/distribution/requests/${r.id}`, approve ? { dist_status: "approved" } : { dist_status: "needs_fixing", fix_reason: why }); toast.success(approve ? "Approved" : "Sent back to the artist"); load(); onDone(); }
    catch (e) { toast.error(e.response?.data?.detail || "Failed"); }
  };
  return (
    <div className="card p-4 mb-6" data-testid="dist-review-queue">
      <div className="font-heading font-bold text-slate-900 mb-1">Distribution Review · {rows.length} waiting</div>
      <div className="text-xs text-slate-500 mb-3">Automated checks passed. Check rights, cover licensing, impersonation and metadata, then approve or send back.</div>
      {rows.map(r => (
        <div key={r.id} className="flex flex-wrap items-center gap-2 py-2 border-t border-slate-100 text-sm" data-testid={`dist-rq-${r.id}`}>
          <span className="flex-1 min-w-[200px]"><b>{r.payload?.song_title}</b> · {r.artist_name} <span className="text-xs text-slate-400">checks passed {fmtDateTime(r.checks?.finished_at)}</span></span>
          <input className="input-field text-xs w-56" placeholder="Reason if rejecting" value={reason[r.id] || ""} onChange={e => setReason({ ...reason, [r.id]: e.target.value })} data-testid={`dist-rq-reason-${r.id}`} />
          <button onClick={() => act(r, true)} className="btn-primary text-xs" data-testid={`dist-rq-approve-${r.id}`}>Approve</button>
          <button onClick={() => act(r, false)} className="btn-outline text-xs" data-testid={`dist-rq-reject-${r.id}`}>Reject</button>
        </div>
      ))}
    </div>
  );
}

const LANGUAGES = ["Punjabi", "Hindi", "Haryanvi", "English", "Bhojpuri", "Other"];

function AudioPlayer({ rid }) {
  const [url, setUrl] = useState(null);
  useEffect(() => {
    let alive = true;
    api.get(`/artist/distribution/requests/${rid}/audio`, { responseType: "blob" })
      .then(res => { if (alive) setUrl(URL.createObjectURL(res.data)); }).catch(() => {});
    return () => { alive = false; };
  }, [rid]);
  if (!url) return <div className="text-xs text-slate-400">No audio uploaded</div>;
  return <audio controls src={url} className="w-full h-10" data-testid={`adm-audio-${rid}`} />;
}

function ArtThumb({ rid }) {
  const [url, setUrl] = useState(null);
  useEffect(() => {
    let alive = true;
    api.get(`/artist/distribution/requests/${rid}/artwork`, { responseType: "blob" })
      .then(res => { if (alive) setUrl(URL.createObjectURL(res.data)); }).catch(() => {});
    return () => { alive = false; };
  }, [rid]);
  if (!url) return <div className="w-24 h-24 rounded-lg bg-slate-100 flex items-center justify-center"><Music className="w-6 h-6 text-slate-300" /></div>;
  return <img src={url} alt="artwork" className="w-24 h-24 rounded-lg object-cover border" data-testid={`adm-art-${rid}`} />;
}

function RequestsTab() {
  const [sp] = useSearchParams();
  const single = sp.get("release");
  const rowOpen = useRowOpen();
  const [rows, setRows] = useState([]);
  const [expanded, setExpanded] = useState(single);
  const [f, setF] = useState({ status: "", language: "", q: "", date_from: "", date_to: "", early_live: "" });
  const [fixReason, setFixReason] = useState({});
  const [report, setReport] = useState({});

  const load = async () => {
    const params = new URLSearchParams();
    Object.entries(f).forEach(([k, v]) => v && params.set(k, v));
    const r = await api.get(`/admin/distribution/requests?${params.toString()}`);
    setRows(r.data);
  };
  useEffect(() => { load(); /* eslint-disable-next-line */ }, [f.status, f.language, f.early_live]);
  useEffect(() => { setExpanded(single); }, [single]);
  const early = rows.filter(r => r.release_info?.early_live);
  const shown = single ? rows.filter(r => r.id === single) : rows;

  const setLiveDate = (rid, live_date) => withEarlyConfirm(c => api.patch(`/admin/distribution/requests/${rid}`, { live_date, confirm_early: c }))
    .then(x => { if (x) toast.success("Went live date saved"); load(); }).catch(err => toast.error(err.response?.data?.detail?.message || err.response?.data?.detail || "Failed"));
  const setStatus = async (rid, status) => {
    const reason = fixReason[rid];
    if (status === "needs_fixing" && !(reason || "").trim()) return toast.error("Fix reason required — the artist will see it");
    try {
      const x = await withEarlyConfirm(c => api.patch(`/admin/distribution/requests/${rid}`, { dist_status: status, fix_reason: reason || undefined, confirm_early: c }));
      if (x) toast.success("Updated");
      load();
    } catch (err) { toast.error(err.response?.data?.detail || "Failed"); }
  };

  const exportCsv = (rid) => {
    const token = localStorage.getItem("cm_token");
    fetch(`${api.defaults.baseURL}/admin/distribution/requests/${rid}/export.csv`, { headers: { Authorization: `Bearer ${token}` } })
      .then(r => r.blob()).then(b => { const a = document.createElement("a"); a.href = URL.createObjectURL(b); a.download = "metadata.csv"; a.click(); });
  };

  const uploadReport = async (rid) => {
    const r = report[rid] || {};
    if (!r.file) return toast.error("Choose a CSV or PDF report file");
    const fd = new FormData();
    fd.append("file", r.file);
    fd.append("period", r.period || "");
    if (r.streams) fd.append("total_streams", r.streams);
    if (r.earnings) fd.append("total_earnings", r.earnings);
    fd.append("payout_status", r.payout_status || "pending");
    fd.append("payout_date", r.payout_date || "");
    if (r.payout_amount) fd.append("payout_amount", r.payout_amount);
    try {
      await api.post(`/admin/distribution/requests/${rid}/royalty-report`, fd, { headers: { "Content-Type": "multipart/form-data" } });
      toast.success("Report uploaded"); setReport({ ...report, [rid]: {} }); load();
    } catch (err) { toast.error(err.response?.data?.detail || "Upload failed"); }
  };

  return (
    <>
      {single ? <Link to="/admin/distribution" className="text-sm text-pink-600 font-semibold mb-4 inline-block" data-testid="dist-back-all">← All releases</Link> : <>
      {early.length > 0 && !f.early_live && (
        <div className="rounded-xl border-2 border-red-300 bg-red-50 p-4 mb-4 text-sm text-red-900" data-testid="dist-early-banner">
          <div className="font-bold">{early.length} release{early.length === 1 ? " is" : "s are"} marked Live before the release date</div>
          {early.map(r => <div key={r.id}>“{r.payload?.song_title}” — release {fmtDate(r.payload?.release_date)}, {r.live_date ? `went live ${fmtDate(r.live_date)}` : "marked Live with no went-live date"}{r.release_info.early_confirmed ? ` · confirmed by ${r.release_info.early_confirmed.by} on ${fmtDate(r.release_info.early_confirmed.at)}` : " · nobody confirmed it"}</div>)}
          <button onClick={() => setF({ ...f, early_live: "true" })} className="mt-2 text-xs font-bold underline" data-testid="dist-early-filter">Show only these</button>
        </div>
      )}
      {f.early_live && <button onClick={() => setF({ ...f, early_live: "" })} className="text-sm text-pink-600 font-semibold mb-3" data-testid="dist-early-clear">← Show all releases</button>}
      <DeadlineView refresh={rows} onOpen={(id) => { setExpanded(id); setTimeout(() => document.querySelector(`[data-testid="dist-adm-${id}"]`)?.scrollIntoView({ behavior: "smooth" }), 300); }} />
      <ReviewQueue onDone={load} />
      <div className="flex flex-wrap gap-2 mb-4 items-end">
        <div><div className="text-[10px] font-bold text-slate-500 uppercase mb-1">Search</div>
          <input className="input-field" placeholder="Artist or song" value={f.q} onChange={e => setF({ ...f, q: e.target.value })} onKeyDown={e => e.key === "Enter" && load()} data-testid="dist-adm-search" /></div>
        <div><div className="text-[10px] font-bold text-slate-500 uppercase mb-1">Status</div>
          <select className="input-field" value={f.status} onChange={e => setF({ ...f, status: e.target.value })} data-testid="dist-adm-status"><option value="">All</option>{STATUSES.map(s => <option key={s} value={s}>{s.replace("_", " ")}</option>)}</select></div>
        <div><div className="text-[10px] font-bold text-slate-500 uppercase mb-1">Language</div>
          <select className="input-field" value={f.language} onChange={e => setF({ ...f, language: e.target.value })} data-testid="dist-adm-lang"><option value="">All</option>{LANGUAGES.map(l => <option key={l}>{l}</option>)}</select></div>
        <div><div className="text-[10px] font-bold text-slate-500 uppercase mb-1">Release from</div><input type="date" className="input-field" value={f.date_from} onChange={e => setF({ ...f, date_from: e.target.value })} /></div>
        <div><div className="text-[10px] font-bold text-slate-500 uppercase mb-1">Release to</div><input type="date" className="input-field" value={f.date_to} onChange={e => setF({ ...f, date_to: e.target.value })} /></div>
        <button onClick={load} className="btn-primary text-xs" data-testid="dist-adm-apply">Apply</button>
      </div>
      </>}

      <div className="space-y-3">
        {shown.map(r => {
          const p = r.payload || {};
          const open = expanded === r.id;
          const rep = report[r.id] || {};
          const row = rowOpen(`/admin/distribution?release=${r.id}`);
          return (
            <div key={r.id} className="card overflow-hidden" data-testid={`dist-adm-${r.id}`}>
              <div {...row} className={`${row.className} p-4 grid grid-cols-1 md:grid-cols-[minmax(0,1fr)_auto] gap-3 items-start`} data-testid={`dist-adm-row-${r.id}`}>
                <div className="flex items-center gap-4 min-w-0">
                  <ReleaseDate date={p.release_date} status={r.dist_status} info={r.release_info} testid={`dist-adm-rd-${r.id}`} />
                  <ArtThumb rid={r.id} />
                  <div className="min-w-0">
                    <div className="font-heading font-bold text-slate-900 truncate">{p.song_title}</div>
                    <div className="text-xs text-slate-500 truncate">{r.artist_name} · {p.release_type} · {p.language}{p.artwork?.width ? ` · cover ${p.artwork.width}×${p.artwork.height}` : ""}</div>
                    <div className="text-xs text-slate-400">submitted {fmtDate(r.created_at)}{r.live_date ? ` · went live ${fmtDate(r.live_date)}` : ""}</div>
                    {r.release_info?.early_live && <div className="text-xs font-bold text-red-700" data-testid={`dist-early-${r.id}`}>Live before release date{r.release_info.early_confirmed ? ` — confirmed by ${r.release_info.early_confirmed.by}, ${fmtDateTime(r.release_info.early_confirmed.at)}` : " — not confirmed by anyone"}</div>}
                    <ContactLine userId={r.artist_id} label="Artist account" />
                  </div>
                </div>
                <div className="flex items-center gap-2 shrink-0 whitespace-nowrap">
                  <span className={`text-xs font-bold px-2 py-1 rounded-full ${STATUS_CLS[r.dist_status] || ""}`}>{(r.dist_status || "").replace("_", " ")}</span>
                  <button onClick={() => exportCsv(r.id)} className="btn-outline text-xs" data-testid={`dist-adm-csv-${r.id}`}><Download className="w-3 h-3" /> Metadata CSV</button>
                  <button onClick={() => setExpanded(open ? null : r.id)} className="text-xs text-pink-600 font-semibold hover:underline" data-testid={`dist-adm-expand-${r.id}`}>{open ? "Hide" : "Manage"}</button>
                </div>
              </div>

              {open && (
                <div className="px-4 pb-4 pt-4 border-t border-slate-100 space-y-4">
                  <Downloads r={r} />
                  <RecordHistory ids={[r.id]} title="Who did what on this release" refresh={r.updated_at} />
                  <DateRequest r={r} onDone={load} />
                  <TitleCaseFixes r={r} onDone={load} />
                  <div className="grid md:grid-cols-2 gap-4">
                    <div>
                      <div className="text-sm font-bold text-slate-500 mb-1">Release details</div>
                      {[
                        ["Song title", p.song_title], ["Release date", fmtDate(p.release_date)],
                        ["Artist", p.primary_artist], ["Featured", (p.featured_artists || []).join(", ")],
                        ["Language", p.language], ["Genre", p.primary_genre ? `${p.primary_genre}${p.secondary_genre ? " / " + p.secondary_genre : ""}` : "—"],
                        ["Explicit", p.explicit ? "Yes" : "No"], ["ISRC", p.isrc || "to be allotted"],
                        ["Previously released", p.previously_released ? `Yes (${fmtDate(p.original_release_date)})` : "No"],
                        ["Singers", (p.singers || []).join(", ")], ["Lyricists", (p.lyricists || []).join(", ")],
                        ["Composers", (p.composers || []).join(", ")], ["Music directors", (p.music_directors || []).join(", ")],
                        ["Producer/Mix-Master", p.producer_engineer], ["Label", p.label_name],
                        ["℗", p.p_line], ["©", p.c_line],
                        ["Instagram", p.instagram], ["Spotify profile", p.spotify_profile],
                        ["Apple profile", p.apple_profile], ["YouTube", p.youtube_channel],
                        ...(p.featured_profiles || []).map(fp => [`Featured: ${fp.name}`, ["spotify_profile", "apple_profile", "instagram", "youtube_channel"].map(k => fp[k]).filter(Boolean).join(" · ") || "no links"]),
                        ["Automated checks", r.checks ? `${r.checks.state}${r.checks.finished_at ? ` · ${fmtDateTime(r.checks.finished_at)}` : ""}` : ""],
                      ].filter(([, v]) => v).map(([k, v]) => <Field key={k} label={k} value={v} testid={`dist-field-${r.id}-${k.toLowerCase().replace(/[^a-z0-9]+/g, "-")}`} />)}
                    </div>
                    <div className="space-y-3">
                      <div>
                        <div className="text-[10px] font-bold uppercase tracking-widest text-slate-500 mb-1">Audio {p.audio?.name ? `· ${p.audio.name}` : ""}</div>
                        <AudioPlayer rid={r.id} />
                      </div>
                      <div>
                        <div className="text-[10px] font-bold uppercase tracking-widest text-slate-500 mb-1">Status</div>
                        <div className="flex gap-2 flex-wrap">
                          <select value={r.dist_status} onChange={e => { if (e.target.value === "needs_fixing") { setExpanded(r.id); } setStatus(r.id, e.target.value); }} className="input-field text-xs w-auto" data-testid={`dist-adm-status-sel-${r.id}`}>
                            {STATUSES.map(s => <option key={s} value={s}>{s.replace("_", " ")}</option>)}
                          </select>
                          {r.dist_status === "live" ? <label className="text-[10px] font-bold uppercase tracking-widest text-slate-500 flex items-center gap-1">Went live on
                            <input type="date" key={r.live_date || "none"} defaultValue={r.live_date || ""} onBlur={e => e.target.value !== (r.live_date || "") && setLiveDate(r.id, e.target.value)} className="input-field text-xs w-auto" data-testid={`dist-adm-live-date-${r.id}`} /></label>
                            : <span className="text-[10px] font-bold uppercase tracking-widest text-slate-400" data-testid={`dist-adm-live-date-empty-${r.id}`}>Went live on: — (set when status is Live)</span>}
                        </div>
                        <input placeholder="Fix reason (shown to artist when Needs Fixing)" className="input-field text-xs mt-2" value={fixReason[r.id] || ""} onChange={e => setFixReason({ ...fixReason, [r.id]: e.target.value })} data-testid={`dist-adm-fixreason-${r.id}`} />
                      </div>
                    </div>
                  </div>

                  <div>
                    <div className="text-sm font-bold text-slate-500 mb-2">Platforms</div>
                    <StoresPanel r={r} onDone={load} />
                  </div>

                  <div>
                    <div className="text-[10px] font-bold uppercase tracking-widest text-slate-500 mb-2">Royalty reports ({(p.reports || []).length})</div>
                    {(p.reports || []).map(rep2 => (
                      <div key={rep2.id} className="text-xs text-slate-600 mb-1">{rep2.period || "Report"} · {rep2.total_streams != null ? `${rep2.total_streams} streams` : ""} · {rep2.payout_status}</div>
                    ))}
                    <div className="grid md:grid-cols-6 gap-2 items-end mt-2">
                      <input className="input-field text-xs" placeholder="Period (e.g. Q1 2026)" value={rep.period || ""} onChange={e => setReport({ ...report, [r.id]: { ...rep, period: e.target.value } })} data-testid={`dist-adm-rep-period-${r.id}`} />
                      <input className="input-field text-xs" placeholder="Streams" type="number" value={rep.streams || ""} onChange={e => setReport({ ...report, [r.id]: { ...rep, streams: e.target.value } })} />
                      <input className="input-field text-xs" placeholder="Earnings ₹" type="number" value={rep.earnings || ""} onChange={e => setReport({ ...report, [r.id]: { ...rep, earnings: e.target.value } })} />
                      <select className="input-field text-xs" value={rep.payout_status || "pending"} onChange={e => setReport({ ...report, [r.id]: { ...rep, payout_status: e.target.value } })}>
                        <option value="pending">Payout pending</option><option value="paid">Paid</option>
                      </select>
                      <input className="input-field text-xs" type="file" accept=".csv,.pdf" onChange={e => setReport({ ...report, [r.id]: { ...rep, file: e.target.files?.[0] } })} data-testid={`dist-adm-rep-file-${r.id}`} />
                      <button onClick={() => uploadReport(r.id)} className="btn-primary text-xs" data-testid={`dist-adm-rep-upload-${r.id}`}><Upload className="w-3 h-3" /> Upload</button>
                    </div>
                  </div>
                </div>
              )}
            </div>
          );
        })}
        {rows.length === 0 && <div className="card p-10 text-center text-slate-400">No distribution requests match.</div>}
      </div>
    </>
  );
}

function PlatformsTab() {
  const [cfg, setCfg] = useState(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { api.get("/admin/distribution/config").then(r => setCfg(r.data)); }, []);
  if (!cfg) return <div className="text-slate-400">Loading…</div>;
  const save = async () => {
    setBusy(true);
    try { const r = await api.put("/admin/distribution/config", cfg); setCfg(r.data); toast.success("Saved"); }
    catch { toast.error("Save failed"); } finally { setBusy(false); }
  };
  return (
    <div className="space-y-5">
    <StoreListEditor />
    <div className="card p-5 space-y-4" data-testid="dist-platforms-cfg">
      <div>
        <div className="text-[10px] font-bold uppercase tracking-widest text-slate-500 mb-1">Logo strip (major platforms — one per line)</div>
        <textarea rows={6} className="input-field font-mono text-xs" value={(cfg.platforms_major || []).join("\n")} onChange={e => setCfg({ ...cfg, platforms_major: e.target.value.split("\n").map(x => x.trim()).filter(Boolean) })} data-testid="dist-cfg-major" />
      </div>
      <div>
        <div className="text-[10px] font-bold uppercase tracking-widest text-slate-500 mb-1">Full list modal (one per line)</div>
        <textarea rows={10} className="input-field font-mono text-xs" value={(cfg.platforms_all || []).join("\n")} onChange={e => setCfg({ ...cfg, platforms_all: e.target.value.split("\n").map(x => x.trim()).filter(Boolean) })} data-testid="dist-cfg-all" />
      </div>
      <div>
        <div className="text-[10px] font-bold uppercase tracking-widest text-slate-500 mb-1">Empty royalty reports message</div>
        <textarea rows={2} className="input-field text-sm" value={cfg.royalty_empty_message || ""} onChange={e => setCfg({ ...cfg, royalty_empty_message: e.target.value })} data-testid="dist-cfg-empty" />
      </div>
      <button onClick={save} disabled={busy} className="btn-primary" data-testid="dist-cfg-save"><Save className="w-4 h-4" /> Save</button>
    </div>
    </div>
  );
}

export default function AdminDistribution() {
  const [tab, setTab] = useState("requests");
  return (
    <div className="p-8">
      <h1 className="text-3xl font-heading font-extrabold mb-6">Distribution Requests</h1>
      <div className="flex gap-2 mb-6 border-b border-slate-200">
        <button onClick={() => setTab("requests")} className={`px-4 py-2 text-sm font-semibold border-b-2 ${tab === "requests" ? "border-pink-600 text-pink-600" : "border-transparent text-slate-500"}`} data-testid="dist-adm-tab-requests">Requests</button>
        <button onClick={() => setTab("platforms")} className={`px-4 py-2 text-sm font-semibold border-b-2 ${tab === "platforms" ? "border-pink-600 text-pink-600" : "border-transparent text-slate-500"}`} data-testid="dist-adm-tab-platforms">Platforms & Content</button>
      </div>
      {tab === "requests" ? <RequestsTab /> : <PlatformsTab />}
    </div>
  );
}
