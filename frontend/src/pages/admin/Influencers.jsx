import { useEffect, useMemo, useRef, useState } from "react";
import api from "@/lib/api";
import { fmtK, parseK, toKText } from "@/lib/counts";
import { KInput } from "@/components/KInput";
import { CreatorRemoveDialog } from "@/components/admin/CreatorRemoveDialog";
import { toast } from "sonner";
import { Plus, Trash2, Upload, Loader2, CheckCircle2, ImageOff, Images, BarChart3, Pencil, Download, ArrowUp, ArrowDown, AlertTriangle } from "lucide-react";
import { Link } from "react-router-dom";
import { FromDashboardBack } from "@/components/nav/BackLink";
import { CreditsInline } from "@/components/credits/CreditsInline";
import { PhotoUploadButton } from "@/components/creator/PhotoUploadButton";
import { DataGapChips, applyGaps, WeekLine } from "@/components/admin/DataGapChips";

const GAP_ROLES = ["owner", "finance", "manager"];

function RateCell({ i, onSaved }) {
  const [v, setV] = useState(i.cost_inr ?? "");
  const save = async () => {
    if (!(+v > 0)) return toast.error("Enter the rupee cost we pay this creator");
    await api.put(`/admin/influencers/${i.id}`, { cost_inr: +v }); toast.success("Rate confirmed"); onSaved();
  };
  return (
    <div className="flex flex-wrap items-center gap-2" data-testid={`rate-cell-${i.id}`}>
      ₹<input type="number" className="input-field w-24 text-xs py-1" value={v} onChange={e => setV(e.target.value)} data-testid={`rate-input-${i.id}`} />
      <CreditsInline inr={v} testid={`rate-credits-${i.id}`} />
      <button type="button" onClick={save} className="text-xs font-bold text-pink-600" data-testid={`rate-save-${i.id}`}>Save</button>
      {i.rate_unconfirmed && <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-amber-100 text-amber-700" title={`Converted from ${i.original_credit_price} old credits`} data-testid={`rate-unconfirmed-${i.id}`}>Rate not confirmed</span>}
    </div>
  );
}

const rel = (iso) => {
  if (!iso) return "—";
  const d = new Date(iso); if (isNaN(d)) return "—";
  const s = Math.floor((Date.now() - d.getTime()) / 1000);
  if (s < 60) return `${s}s ago`;
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  if (s < 2592000) return `${Math.floor(s / 86400)}d ago`;
  return d.toLocaleDateString();
};

function StatCell({ value, suffix = "", onSave, testid, k = false }) {
  const [editing, setEditing] = useState(false);
  const [val, setVal] = useState(k ? toKText(value) : (value ?? ""));
  useEffect(() => { setVal(k ? toKText(value) : (value ?? "")); }, [value, k]);
  const commit = async () => {
    if (k) {
      const { raw, error } = parseK(val);
      if (error) { toast.error(error); return; }
      setEditing(false);
      if (raw === (value ?? null)) return;
      await onSave(raw === null ? null : String(raw));
      return;
    }
    setEditing(false);
    const trimmed = String(val).trim();
    const cleaned = trimmed === "" ? null : trimmed;
    const original = value == null ? "" : String(value);
    if (cleaned === null && (value == null)) return;
    if (cleaned !== null && cleaned === original) return;
    await onSave(cleaned);
  };
  if (editing) {
    return (
      <input
        autoFocus
        data-testid={testid}
        className="w-20 px-2 py-1 border border-pink-400 rounded text-sm font-mono focus:outline-none focus:ring-2 focus:ring-pink-200"
        value={val}
        onChange={e => setVal(e.target.value)}
        onBlur={commit}
        onKeyDown={e => { if (e.key === "Enter") commit(); if (e.key === "Escape") { setVal(k ? toKText(value) : (value ?? "")); setEditing(false); } }}
      />
    );
  }
  const display = value == null || value === "" ? "—" : k ? fmtK(value) : `${typeof value === "number" ? value.toLocaleString("en-IN") : value}${suffix}`;
  const empty = value == null || value === "";
  return (
    <button
      type="button"
      onClick={() => setEditing(true)}
      data-testid={testid}
      className={`group inline-flex items-center gap-1 px-2 py-1 rounded hover:bg-pink-50 font-mono ${empty ? "text-slate-300" : "text-slate-900"}`}
      title="Click to edit"
    >
      {display}
      <Pencil className="w-3 h-3 opacity-0 group-hover:opacity-60" />
    </button>
  );
}

function SortHeader({ label, active, dir, onClick, testid }) {
  return (
    <th className="cursor-pointer select-none" onClick={onClick} data-testid={testid}>
      <span className={`inline-flex items-center gap-1 ${active ? "text-pink-600" : ""}`}>
        {label}
        {active && (dir === "asc" ? <ArrowUp className="w-3 h-3" /> : <ArrowDown className="w-3 h-3" />)}
      </span>
    </th>
  );
}

export default function AdminInfluencers() {
  const [list, setList] = useState([]);
  const [avF, setAvF] = useState("all");
  const [show, setShow] = useState(false);
  const [f, setF] = useState({ name: "", username: "", platform: "Instagram", profile_image: "", followers: 10000, avg_views: "", gender: "Female", location: "Mumbai", primary_category: "Lifestyle", cost_inr: "", deliverables: ["1 Reel", "1 Story"] });
  const [uploading, setUploading] = useState(false);
  const [importGender, setImportGender] = useState("Male");
  const [replace, setReplace] = useState(false);
  const [job, setJob] = useState(null);
  const [statsUploading, setStatsUploading] = useState(false);
  const [statsSummary, setStatsSummary] = useState(null);
  const [sort, setSort] = useState({ key: "name", dir: "asc" });
  const [staleOnly, setStaleOnly] = useState(() => new URLSearchParams(window.location.search).get("recheck") === "1");
  const [statusF, setStatusF] = useState(() => new URLSearchParams(window.location.search).get("status") || "");
  const pollRef = useRef(null);
  const fileRef = useRef(null);
  const statsRef = useRef(null);

  const [onlyUnconfirmed, setOnlyUnconfirmed] = useState(false);
  const [gaps, setGaps] = useState([]);
  const [adminRole, setAdminRole] = useState(null);
  useEffect(() => { api.get("/admin/me/role").then(r => setAdminRole(r.data.admin_role)).catch(() => {}); }, []);
  const showGaps = GAP_ROLES.includes(adminRole);
  const [recheckDays, setRecheckDays] = useState(180);
  useEffect(() => { api.get("/admin/creator-staleness").then(r => setRecheckDays(r.data.days)); }, []);
  const load = () => api.get(`/admin/influencers${onlyUnconfirmed ? "?unconfirmed=true" : ""}`).then(r => setList(r.data));
  useEffect(() => { load(); }, [onlyUnconfirmed]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => () => pollRef.current && clearInterval(pollRef.current), []);

  const startPoll = (jobId) => {
    if (pollRef.current) clearInterval(pollRef.current);
    pollRef.current = setInterval(async () => {
      try {
        const { data } = await api.get(`/admin/influencers/import/${jobId}`);
        setJob(data);
        if (data.status === "completed") {
          clearInterval(pollRef.current);
          toast.success(`Import done: ${data.with_photo} with photos · ${data.with_placeholder} placeholder`);
          load();
        }
      } catch { clearInterval(pollRef.current); }
    }, 2000);
  };

  const uploadExcel = async (file) => {
    if (!file) return;
    setUploading(true);
    setJob({ total: 0, processed: 0, with_photo: 0, with_placeholder: 0, status: "starting" });
    try {
      const fd = new FormData(); fd.append("file", file);
      const { data } = await api.post(`/admin/influencers/import?gender=${importGender}&replace_existing=${replace}`, fd, { headers: { "Content-Type": "multipart/form-data" } });
      toast.success(`Started import of ${data.total} rows`);
      startPoll(data.job_id);
    } catch (err) {
      toast.error(err.response?.data?.detail || "Import failed");
      setJob(null);
    } finally { setUploading(false); if (fileRef.current) fileRef.current.value = ""; }
  };

  const add = async (e) => { e.preventDefault(); if (!f.followers || Number.isNaN(f.followers)) { toast.error("Enter followers as a number in thousands — 25 for 25K."); return; } await api.post("/admin/influencers", f); toast.success("Added"); setShow(false); load(); };
  const [rmKey, setRmKey] = useState(null);
  const del = (id) => setRmKey(`card:${id}`);

  const saveStat = async (id, field, raw) => {
    try {
      const { data } = await api.patch(`/admin/influencers/${id}/stats`, { [field]: raw });
      setList(prev => prev.map(x => x.id === id ? {
        ...x,
        [field]: raw === null ? null : parseInt(String(raw).replace(/,/g, ""), 10),
        stats_updated_at: data.stats_updated_at,
      } : x));
      toast.success("Saved");
    } catch (err) { toast.error(err.response?.data?.detail || "Update failed"); }
  };

  const uploadStats = async (file) => {
    if (!file) return;
    setStatsUploading(true); setStatsSummary(null);
    try {
      const fd = new FormData(); fd.append("file", file);
      const { data } = await api.post("/admin/influencers/import-stats", fd, { headers: { "Content-Type": "multipart/form-data" } });
      setStatsSummary(data);
      toast.success(`${data.matched} influencers updated · ${data.not_found_count} unmatched`);
      load();
    } catch (err) { toast.error(err.response?.data?.detail || "Stats import failed"); }
    finally { setStatsUploading(false); if (statsRef.current) statsRef.current.value = ""; }
  };

  const downloadTemplate = async () => {
    try {
      const res = await api.get("/admin/influencers/stats-template", { responseType: "blob" });
      const url = URL.createObjectURL(res.data);
      const a = document.createElement("a");
      a.href = url;
      a.download = "influencer-stats-template.xlsx";
      document.body.appendChild(a); a.click(); a.remove();
      URL.revokeObjectURL(url);
      toast.success("Template downloaded");
    } catch (err) { toast.error("Template download failed"); }
  };

  const toggleSort = (key) => {
    setSort(prev => prev.key === key ? { key, dir: prev.dir === "asc" ? "desc" : "asc" } : { key, dir: key === "name" ? "asc" : "desc" });
  };

  const staleCount = useMemo(() => list.filter(i => i.needs_recheck).length, [list]);

  const displayed = useMemo(() => {
    let rows = applyGaps(staleOnly ? list.filter(i => i.needs_recheck) : [...list], showGaps ? gaps : []);
    if (statusF) rows = rows.filter(i => i.status === statusF);
    const getVal = (i) => {
      switch (sort.key) {
        case "name": return (i.name || "").toLowerCase();
        case "followers": return i.followers ?? i.imported_followers ?? -1;
        case "avg_views": return i.avg_views ?? -1;
        case "posts": return i.posts ?? -1;
        case "stats_updated_at": {
          const t = i.stats_updated_at ? new Date(i.stats_updated_at).getTime() : 0;
          return t;
        }
        default: return 0;
      }
    };
    rows.sort((a, b) => {
      const av = getVal(a), bv = getVal(b);
      if (av < bv) return sort.dir === "asc" ? -1 : 1;
      if (av > bv) return sort.dir === "asc" ? 1 : -1;
      return 0;
    });
    return rows;
  }, [list, sort, staleOnly, gaps, showGaps]);

  const pct = job && job.total ? Math.round((job.processed / job.total) * 100) : 0;

  return (
    <div className="p-8">
      {rmKey && <CreatorRemoveDialog keys={[rmKey]} mode="remove" onClose={() => setRmKey(null)} onDone={() => { setRmKey(null); load(); }} />}
      <FromDashboardBack />
      {statusF && <div className="mb-3 text-sm text-slate-600" data-testid="inf-status-filter">Showing <b>{statusF}</b> creators only · <button onClick={() => setStatusF("")} className="text-pink-600 font-semibold" data-testid="inf-status-filter-clear">Show all</button></div>}
      <div className="flex justify-between mb-6 flex-wrap gap-3">
        <h1 className="text-3xl font-heading font-extrabold text-slate-900">Influencer Database ({list.length})</h1>
        <div className="flex gap-2">
          <button onClick={() => setShow(!show)} className="btn-outline" data-testid="admin-add-inf-btn"><Plus className="w-4 h-4" />Add One</button>
        </div>
      </div>

      {/* Excel import card */}
      <div className="card p-5 mb-6" data-testid="admin-import-card">
        <div className="flex items-center gap-3 mb-3">
          <Upload className="w-5 h-5 text-pink-600" />
          <div>
            <div className="font-heading font-bold text-slate-900">Import from Excel</div>
            <div className="text-xs text-slate-500">Columns: Name · Costing · Instagram Handle. Followers / Avg views / Posts stay blank until you fill them in — inline in the table below, or via the Stats bulk update card.</div>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <select className="input-field w-40" value={importGender} onChange={e => setImportGender(e.target.value)} data-testid="admin-import-gender">
            <option>Male</option><option>Female</option><option>Other</option>
          </select>
          <label className="text-xs text-slate-600 flex items-center gap-2">
            <input type="checkbox" checked={replace} onChange={e => setReplace(e.target.checked)} data-testid="admin-import-replace" />
            Replace existing bulk-imported rows for this category
          </label>
          <label className="inline-flex items-center gap-2 btn-primary cursor-pointer text-xs" data-testid="admin-import-upload">
            <Upload className="w-4 h-4" /> {uploading ? "Starting…" : "Upload Excel"}
            <input ref={fileRef} type="file" hidden accept=".xlsx,.xls" onChange={e => uploadExcel(e.target.files[0])} />
          </label>
        </div>
        {job && (
          <div className="mt-4 border-t border-slate-100 pt-4" data-testid="admin-import-progress">
            <div className="flex justify-between text-sm mb-2">
              <div className="flex items-center gap-2">
                {job.status === "completed"
                  ? <CheckCircle2 className="w-4 h-4 text-emerald-500" />
                  : <Loader2 className="w-4 h-4 animate-spin text-pink-600" />}
                <span className="font-semibold">{job.status === "completed" ? "Import complete" : `Importing ${job.processed}/${job.total} profiles…`}</span>
              </div>
              <span className="text-slate-500">{pct}%</span>
            </div>
            <div className="w-full h-2 bg-slate-100 rounded-full overflow-hidden">
              <div className="h-full cm-gradient transition-all duration-500" style={{ width: `${pct}%` }} />
            </div>
            {job.status === "completed" && (
              <div className="mt-3 text-xs flex gap-4">
                <span className="text-emerald-600 font-semibold">✓ {job.with_photo} with photos</span>
                <span className="text-amber-600 font-semibold flex items-center gap-1"><ImageOff className="w-3 h-3" /> {job.with_placeholder} placeholder</span>
              </div>
            )}
          </div>
        )}
      </div>

      {show && (
        <form onSubmit={add} className="card p-6 space-y-2 mb-6">
          <div className="grid grid-cols-2 gap-2">
            <input required placeholder="Name" className="input-field" value={f.name} onChange={e => setF({ ...f, name: e.target.value })} />
            <input required placeholder="@username" className="input-field" value={f.username} onChange={e => setF({ ...f, username: e.target.value })} />
            <div className="flex items-center gap-3 text-sm text-slate-600" data-testid="inf-add-photo"><PhotoUploadButton name={f.name} src={f.profile_image} size={40} uploadPath="/admin/influencer-photo" onUploaded={url => setF(s => ({ ...s, profile_image: url }))} testid="inf-add-photo-btn" />{f.profile_image ? "Photo added" : "Upload photo (JPG, PNG, HEIC, WEBP · 5 MB)"}</div>
            <div><div className="text-xs font-bold text-slate-600 mb-1">Followers (in thousands, K)</div><KInput value={f.followers} onChange={v => setF({ ...f, followers: v })} noun="followers" testid="inf-add-followers" /></div>
            <select className="input-field" value={f.gender} onChange={e => setF({ ...f, gender: e.target.value })}><option>Female</option><option>Male</option></select>
            <input placeholder="Location" className="input-field" value={f.location} onChange={e => setF({ ...f, location: e.target.value })} />
            <input placeholder="Category" className="input-field" value={f.primary_category} onChange={e => setF({ ...f, primary_category: e.target.value })} />
            <div className="flex items-center gap-2"><span className="text-sm">₹</span><input type="number" placeholder="Rupee cost we pay" className="input-field" value={f.cost_inr ?? ""} onChange={e => setF({ ...f, cost_inr: e.target.value })} data-testid="inf-cost-input" /><CreditsInline inr={f.cost_inr} testid="inf-cost-credits" /></div>
          </div>
          <button type="submit" className="btn-primary">Save</button>
        </form>
      )}

      {/* Bulk stats updater */}
      <div className="card p-5 mb-6" data-testid="admin-stats-upload-card">
        <div className="flex items-center gap-3 mb-3">
          <BarChart3 className="w-5 h-5 text-pink-600" />
          <div>
            <div className="font-heading font-bold text-slate-900">Bulk Update Stats (Excel)</div>
            <div className="text-xs text-slate-500">Excel columns: <b>Instagram</b> (handle or URL) + any of <b>Followers</b>, <b>Avg views</b>, <b>Posts</b>. Matches existing rows by handle. Blank cells are skipped.</div>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button onClick={downloadTemplate} className="btn-outline text-xs" data-testid="admin-stats-template-btn">
            <Download className="w-4 h-4" /> Download blank template
          </button>
          <label className="inline-flex items-center gap-2 btn-primary cursor-pointer text-xs" data-testid="admin-stats-upload-btn">
            <Upload className="w-4 h-4" /> {statsUploading ? "Uploading…" : "Upload Stats Excel"}
            <input ref={statsRef} type="file" hidden accept=".xlsx,.xls" onChange={e => uploadStats(e.target.files[0])} />
          </label>
        </div>
        {statsSummary && (
          <div className="mt-4 border-t border-slate-100 pt-4 text-sm space-y-2" data-testid="admin-stats-upload-summary">
            <div className="flex gap-6 flex-wrap">
              <span className="text-emerald-600 font-semibold">✓ {statsSummary.matched} updated</span>
              <span className="text-amber-600 font-semibold flex items-center gap-1"><ImageOff className="w-3 h-3" /> {statsSummary.not_found_count} handle(s) not found</span>
              <span className="text-slate-500">of {statsSummary.total_rows} rows</span>
            </div>
            {statsSummary.not_found?.length > 0 && (
              <details className="text-xs">
                <summary className="cursor-pointer text-slate-500">Show unmatched handles</summary>
                <ul className="mt-2 space-y-0.5 max-h-40 overflow-y-auto">
                  {statsSummary.not_found.map((h, i) => <li key={i} className="text-slate-600">@{h}</li>)}
                </ul>
              </details>
            )}
          </div>
        )}
      </div>

      {/* Bulk photo uploader */}
      <div className="card p-5 mb-6" data-testid="admin-bulk-photos-card">
        <div className="flex items-center gap-3 mb-3">
          <Images className="w-5 h-5 text-pink-600" />
          <div>
            <div className="font-heading font-bold text-slate-900">Bulk Photo Matching</div>
            <div className="text-xs text-slate-500">Upload a folder of photos. Filenames suggest a creator; nothing is saved until the team confirms each row.</div>
          </div>
        </div>
        <Link to="/admin/photo-matching" className="inline-flex items-center gap-2 btn-primary text-xs" data-testid="admin-bulk-photos-btn"><Upload className="w-4 h-4" /> Open photo matching</Link>
      </div>

      {showGaps && <WeekLine list={list} />}
      {showGaps && <DataGapChips list={list} active={gaps} onChange={setGaps} />}
      <div className="flex items-center gap-2 mb-3 flex-wrap text-sm" data-testid="availability-bar">
        <span className="font-semibold text-slate-700" data-testid="availability-count">{list.filter(x => x.availability === "not_taking_work").length} creators are not taking work right now</span>
        {[["all", "All"], ["available", "Available"], ["busy", "Busy"], ["not_taking_work", "Not taking work"]].map(([k, l]) => <button key={k} onClick={() => setAvF(k)} className={`chip ${avF === k ? "active" : ""}`} data-testid={`filter-av-${k}`}>{l}</button>)}
      </div>
      {/* Filter bar for stale stats */}
      <div className="flex items-center justify-between mb-3 flex-wrap gap-3">
        <div className="text-sm text-slate-500">
          Showing <b className="text-slate-800">{displayed.length}</b> of {list.length}
          {staleCount > 0 && (
            <span className="ml-3 inline-flex items-center gap-1 text-amber-600 font-semibold">
              <AlertTriangle className="w-3.5 h-3.5" /> {staleCount} need rechecking ({recheckDays}+ days)
            </span>
          )}
        </div>
        <div className="flex items-center gap-4">
          <label className="text-xs text-slate-600 flex items-center gap-2" data-testid="recheck-days">Recheck after
            <input type="number" className="input-field w-20 py-1 text-xs" value={recheckDays} onChange={e => setRecheckDays(e.target.value)}
              onBlur={() => api.put("/admin/creator-staleness", { days: Number(recheckDays) }).then(() => { toast.success("Saved"); load(); }).catch(e => toast.error(e.response?.data?.detail || "Could not save"))} data-testid="recheck-days-input" /> days</label>
          <label className="text-xs text-slate-600 flex items-center gap-2" data-testid="admin-stale-only-toggle">
            <input type="checkbox" checked={staleOnly} onChange={e => setStaleOnly(e.target.checked)} data-testid="filter-needs-recheck" />
            Needs rechecking only
          </label>
        </div>
      </div>

      <div className="card overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left bg-slate-50 text-slate-500">
              <SortHeader label="Name" active={sort.key === "name"} dir={sort.dir} onClick={() => toggleSort("name")} testid="sort-name" />
              <th>Handle</th>
              <SortHeader label="Followers" active={sort.key === "followers"} dir={sort.dir} onClick={() => toggleSort("followers")} testid="sort-followers" />
              <SortHeader label="Avg views" active={sort.key === "avg_views"} dir={sort.dir} onClick={() => toggleSort("avg_views")} testid="sort-avg-views" />
              <SortHeader label="Posts" active={sort.key === "posts"} dir={sort.dir} onClick={() => toggleSort("posts")} testid="sort-posts" />
              <th>Last updated</th>
              <th>Location</th>
              <th><label className="inline-flex items-center gap-1 font-normal text-xs"><input type="checkbox" checked={onlyUnconfirmed} onChange={e => setOnlyUnconfirmed(e.target.checked)} data-testid="filter-unconfirmed" />Rate not confirmed only</label><div>Cost (₹) → credits</div></th>
              <th>Availability</th>
              <th>Status</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {displayed.filter(i => avF === "all" || (i.availability || "available") === avF).map(i => {
              return (
                <tr key={i.id} className="border-t border-slate-100" data-testid={`admin-inf-row-${i.id}`}>
                  <td className="px-4 py-2 flex items-center gap-2">
                    <PhotoUploadButton name={i.name} src={i.photo_url || i.profile_image} size={32} uploadPath={`/admin/influencers/${i.id}/photo`} onUploaded={load} testid={`admin-inf-photo-${i.id}`} />
                    {i.name}
                  </td>
                  <td>{i.username || `@${i.handle || ""}`}</td>
                  <td><StatCell k value={i.followers ?? i.imported_followers} onSave={(v) => saveStat(i.id, "followers", v)} testid={`stat-followers-${i.id}`} /></td>
                  <td><StatCell k value={i.avg_views} onSave={(v) => saveStat(i.id, "avg_views", v)} testid={`stat-avg-views-${i.id}`} /></td>
                  <td><StatCell value={i.posts} onSave={(v) => saveStat(i.id, "posts", v)} testid={`stat-posts-${i.id}`} /></td>
                  <td className="text-xs whitespace-nowrap" data-testid={`stat-updated-${i.id}`}>
                    <div className={i.followers_stale ? "text-amber-700 font-bold" : "text-slate-500"}>Followers: {i.followers_unconfirmed ? "not confirmed" : rel(i.followers_updated_at || i.created_at)}</div>
                    <div className={i.rate_stale ? "text-amber-700 font-bold" : "text-slate-500"}>Rate: {i.rate_unconfirmed ? "not confirmed" : rel(i.rate_confirmed_at || i.created_at)}</div>
                    {i.needs_recheck && <span className="inline-flex items-center gap-1 mt-1 px-2 py-0.5 rounded-full bg-amber-100 text-amber-700 font-bold" data-testid={`stale-badge-${i.id}`}><AlertTriangle className="w-3 h-3" /> Needs rechecking</span>}
                  </td>
                  <td>{i.location}</td>
                  <td><RateCell key={`${i.id}-${i.cost_inr}`} i={i} onSaved={load} /></td>
                  <td className="text-xs whitespace-nowrap" data-testid={`av-${i.id}`}><span className={`font-bold px-2 py-0.5 rounded-full ${i.availability === "not_taking_work" ? "bg-red-100 text-red-700" : i.availability === "busy" ? "bg-amber-100 text-amber-800" : "bg-emerald-100 text-emerald-700"}`}>{i.availability === "not_taking_work" ? "Not taking work" : i.availability === "busy" ? "Busy" : "Available"}</span>{i.availability_changed_at && <div className="text-slate-400 mt-0.5">since {i.availability_changed_at.slice(0, 10)}</div>}</td>
                  <td><span className={`status-badge ${i.status}`}>{i.status}</span></td>
                  <td><button onClick={() => del(i.id)} data-testid={`admin-del-inf-${i.id}`}><Trash2 className="w-4 h-4 text-slate-400 hover:text-red-500" /></button></td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
