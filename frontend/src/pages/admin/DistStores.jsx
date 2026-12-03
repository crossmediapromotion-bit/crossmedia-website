import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Rocket, ExternalLink, AlertTriangle, ClipboardPaste, Plus, Save, Trash2 } from "lucide-react";
import api, { formatErr } from "@/lib/api";
import { fmtDate } from "@/lib/dates";

export const STORE_STATUS = [["not_started", "Not started"], ["in_review", "In progress"], ["delivered", "Delivered"], ["live", "Live"], ["rejected", "Rejected"]];
const err = (e) => toast.error(formatErr(e.response?.data?.detail));

// Runs an action; if the server says the release date is still ahead, asks first and re-runs with confirm_early.
export async function withEarlyConfirm(call) {
  try { return await call(false); }
  catch (e) {
    const d = e.response?.data?.detail;
    if (e.response?.status === 409 && d?.code === "confirm_early") { return window.confirm(d.message) ? call(true) : null; }
    throw e;
  }
}

function PasteLinks({ r, onDone }) {
  const [text, setText] = useState("");
  const [res, setRes] = useState(null);
  const go = async () => {
    try { const { data } = await api.post(`/admin/distribution/requests/${r.id}/store-links`, { text }); setRes(data); setText(data.unmatched.join("\n")); toast.success(`${data.matched.length} link${data.matched.length === 1 ? "" : "s"} placed`); onDone(); }
    catch (e) { err(e); }
  };
  return (
    <div className="rounded-xl border border-slate-200 p-3" data-testid={`dist-paste-${r.id}`}>
      <label className="text-sm text-slate-500" htmlFor={`paste-${r.id}`}>Paste all store links here, one per line.</label>
      <textarea id={`paste-${r.id}`} rows={3} className="input-field text-sm font-mono mt-1" value={text} onChange={e => setText(e.target.value)} placeholder={"https://open.spotify.com/track/…\nhttps://music.apple.com/…"} data-testid={`dist-paste-text-${r.id}`} />
      <button onClick={go} disabled={!text.trim()} className="btn-primary text-xs mt-2 disabled:opacity-40" data-testid={`dist-paste-go-${r.id}`}><ClipboardPaste className="w-3 h-3" /> Place links</button>
      {res && <div className="text-sm mt-2 space-y-1" data-testid={`dist-paste-result-${r.id}`}>
        {res.matched.map(m => <div key={m.key} className="text-emerald-700">✓ {m.name}</div>)}
        {res.unmatched.length > 0 && <div className="text-amber-800 font-semibold" data-testid={`dist-paste-unmatched-${r.id}`}>Could not match {res.unmatched.length} link{res.unmatched.length === 1 ? "" : "s"} — left in the box above to place by hand.</div>}
      </div>}
    </div>
  );
}

function StoreRow({ r, pl, onDone }) {
  const put = (body) => api.put(`/admin/free-services/requests/${r.id}/platform`, { key: pl.key, ...body }).then(onDone).catch(err);
  return (
    <div className={`flex flex-wrap items-center gap-2 p-2 rounded-lg border ${pl.slipped ? "border-red-300 bg-red-50" : "border-slate-100"}`} data-testid={`dist-adm-plat-${r.id}-${pl.key}`}>
      <div className="font-heading font-bold text-base text-slate-900 min-w-[160px]">{pl.name}</div>
      <select key={pl.status} value={pl.status || "not_started"} onChange={e => put({ status: e.target.value })} className="input-field text-sm w-auto" data-testid={`dist-plat-status-${r.id}-${pl.key}`}>
        {STORE_STATUS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
      </select>
      <input key={pl.live_url || "none"} defaultValue={pl.live_url || ""} placeholder="Store link" className="input-field text-sm flex-1 min-w-[200px]" data-testid={`dist-plat-url-${r.id}-${pl.key}`}
        onBlur={e => e.target.value !== (pl.live_url || "") && put({ live_url: e.target.value })} />
      {pl.live_url && <a href={pl.live_url} target="_blank" rel="noreferrer" className="text-pink-600" aria-label={`Open ${pl.name}`}><ExternalLink className="w-4 h-4" /></a>}
      <button onClick={() => api.put(`/admin/distribution/requests/${r.id}/stores/${pl.key}/include`, { included: false }).then(onDone).catch(err)} className="text-xs text-slate-500 hover:text-red-600" data-testid={`dist-plat-exclude-${r.id}-${pl.key}`}>Not going here</button>
    </div>
  );
}

export function StoresPanel({ r, onDone }) {
  const p = r.payload || {};
  const [stores, setStores] = useState([]);
  useEffect(() => { api.get("/admin/distribution/stores").then(x => setStores(x.data.stores)).catch(() => {}); }, []);
  const rows = (p.platforms || []).filter(x => !x.excluded);
  const off = [...(p.platforms || []).filter(x => x.excluded), ...stores.filter(s => !(p.platforms || []).some(x => x.key === s.key))];
  const slipped = rows.filter(x => x.slipped);
  const bulk = (status) => status && api.post(`/admin/distribution/requests/${r.id}/stores/bulk`, { status }).then(() => { toast.success("Every store updated"); onDone(); }).catch(err);
  const markLive = () => withEarlyConfirm(c => api.post(`/admin/distribution/requests/${r.id}/mark-live`, { confirm_early: c }))
    .then(x => { if (x) { toast.success("Release marked live — artist emailed"); onDone(); } }).catch(err);
  return (
    <div className="space-y-3" data-testid={`dist-stores-${r.id}`}>
      <div className="flex flex-wrap items-center gap-3 p-3 rounded-xl bg-slate-50 border border-slate-200">
        <span className="text-sm font-bold text-slate-700">SET ALL STORES TO:</span>
        <select value="" onChange={e => bulk(e.target.value)} className="input-field text-sm w-auto" data-testid={`dist-bulk-${r.id}`}>
          <option value="">Choose…</option>{STORE_STATUS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
        </select>
        <button onClick={markLive} className="btn-primary text-sm ml-auto" data-testid={`dist-mark-live-${r.id}`}><Rocket className="w-4 h-4" /> Mark release live</button>
      </div>
      {slipped.length > 0 && <div className="rounded-xl border-2 border-red-300 bg-red-50 p-3 text-sm text-red-900" data-testid={`dist-slipped-${r.id}`}>
        <div className="font-bold flex items-center gap-1"><AlertTriangle className="w-4 h-4" />A store slipped after the release was marked live</div>
        {slipped.map(x => <div key={x.key}>{x.name}: Live → {(STORE_STATUS.find(s => s[0] === x.slipped.to) || [])[1]} on {fmtDate(x.slipped.at)}{x.slipped.by ? ` by ${x.slipped.by}` : ""}</div>)}
      </div>}
      <PasteLinks r={r} onDone={onDone} />
      <div className="space-y-2">{rows.map(pl => <StoreRow key={pl.key} r={r} pl={pl} onDone={onDone} />)}</div>
      {off.length > 0 && <div className="flex flex-wrap items-center gap-2 text-sm text-slate-500" data-testid={`dist-stores-off-${r.id}`}>Not on this release:
        {off.map(s => <button key={s.key} onClick={() => api.put(`/admin/distribution/requests/${r.id}/stores/${s.key}/include`, { included: true }).then(onDone).catch(err)} className="px-2 py-1 rounded-full border border-slate-200 hover:border-pink-300" data-testid={`dist-plat-include-${r.id}-${s.key}`}><Plus className="w-3 h-3 inline" /> {s.name}</button>)}
      </div>}
    </div>
  );
}

export function StoreListEditor() {
  const [list, setList] = useState(null);
  useEffect(() => { api.get("/admin/distribution/stores").then(x => setList(x.data.stores)); }, []);
  if (!list) return null;
  const set = (i, k, v) => setList(list.map((s, j) => (j === i ? { ...s, [k]: v } : s)));
  const save = () => api.put("/admin/distribution/stores", { stores: list }).then(x => { setList(x.data.stores); toast.success("Store list saved — new releases use it"); }).catch(err);
  return (
    <div className="card p-5 space-y-2" data-testid="dist-store-list">
      <div className="font-heading font-bold text-slate-900">Stores on every new release</div>
      <div className="text-sm text-slate-500">The domain is used to match pasted links. Separate several domains with commas.</div>
      {list.map((s, i) => (
        <div key={i} className="flex gap-2 items-center" data-testid={`dist-store-row-${i}`}>
          <input className="input-field text-sm" value={s.name} onChange={e => set(i, "name", e.target.value)} placeholder="Store name" data-testid={`dist-store-name-${i}`} />
          <input className="input-field text-sm font-mono" value={s.domain} onChange={e => set(i, "domain", e.target.value)} placeholder="e.g. store-domain.com" data-testid={`dist-store-domain-${i}`} />
          <button onClick={() => setList(list.filter((_, j) => j !== i))} className="text-slate-400 hover:text-red-600" aria-label="Remove store"><Trash2 className="w-4 h-4" /></button>
        </div>
      ))}
      <div className="flex gap-2">
        <button onClick={() => setList([...list, { name: "", domain: "" }])} className="btn-outline text-xs" data-testid="dist-store-add"><Plus className="w-3 h-3" /> Add store</button>
        <button onClick={save} className="btn-primary text-xs" data-testid="dist-store-save"><Save className="w-3 h-3" /> Save list</button>
      </div>
    </div>
  );
}
