import { useEffect, useMemo, useState } from "react";
import { useLocation } from "react-router-dom";
import { InstagramLink } from "@/components/InstagramLink";
import { NAV_KEY } from "./CreatorDesk";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { Plus, Upload } from "lucide-react";
import api, { formatErr } from "@/lib/api";
import { CreatorAvatar } from "@/components/creator/CreatorAvatar";
import { fmtK } from "@/lib/counts";
import { fmtDate } from "@/lib/dates";
import { CreatorRemoveDialog, RecycleBin } from "@/components/admin/CreatorRemoveDialog";
import { BulkFollowers } from "@/components/admin/BulkFollowers";
import { Trash2, Archive } from "lucide-react";

export const STATE_STYLE = { live: "bg-emerald-50 text-emerald-700", managed: "bg-sky-50 text-sky-700", pending: "bg-amber-50 text-amber-700", not_taking_work: "bg-slate-100 text-slate-600", declined: "bg-red-50 text-red-700", paused: "bg-slate-200 text-slate-700" };
const CHIPS = [["all", "All"], ["live", "Live"], ["managed", "Managed (no login)"], ["pending", "Pending approval"], ["not_taking_work", "Not taking work"], ["declined", "Declined"], ["paused", "Paused by us"],
  ["duplicate", "Possible duplicate"], ["phone_fix", "Phone needs fixing", "phone"], ["no_photo", "No photo", "photos"], ["rate_unconfirmed", "Rate unconfirmed", "rates"], ["rate_to_review", "Rate to review"], ["pending_changes", "Pending changes", "changes"], ["followers_stale", "Followers 60+ days old"]];
export const recordPath = (x) => `/admin/creators/record?${x.card_id ? `card=${x.card_id}` : `acct=${x.account_id}`}`;

export function DuplicateActions({ me, d, onDone }) {
  const link = async () => {
    try { await api.post("/admin/people/creators/link", { card_id: d.card_id, user_id: d.account_id }); toast.success("Linked — one record now"); onDone(); }
    catch (e) { toast.error(formatErr(e.response?.data?.detail)); }
  };
  const notSame = async () => {
    try { await api.post("/admin/people/creators/not-duplicate", { a: me, b: d.key }); toast.success("Marked not the same person"); onDone(); }
    catch (e) { toast.error(formatErr(e.response?.data?.detail)); }
  };
  return (
    <div className="text-xs bg-amber-50 border border-amber-200 rounded-lg px-2 py-1.5 mt-1 flex flex-wrap items-center gap-2" data-testid={`dup-${d.key}`}>
      <span>Possible duplicate of <b>{d.name}</b> (same {d.on.join(", ")})</span>
      {d.can_link && <button onClick={link} className="font-bold text-pink-600 hover:underline" data-testid={`dup-link-${d.key}`}>Link them</button>}
      <button onClick={notSame} className="font-bold text-slate-600 hover:underline" data-testid={`dup-dismiss-${d.key}`}>Not the same person</button>
    </div>
  );
}

function Row({ x, reload, review, onOpen, hl, sel, onSel }) {
  return (
    <tr className={`border-t border-slate-100 hover:bg-slate-50 cursor-pointer align-top ${hl ? "bg-pink-50 ring-2 ring-inset ring-pink-300" : ""}`} onClick={(e) => { if (e.metaKey || e.ctrlKey) { window.open(recordPath(x), "_blank", "noopener"); return; } onOpen(x); }} tabIndex={0} onKeyDown={e => { if (e.key === "Enter" && e.target === e.currentTarget) onOpen(x); }} data-testid={`creator-row-${x.key}`}>
      <td className="pl-4 py-3 w-8" onClick={e => e.stopPropagation()}><input type="checkbox" checked={sel} onChange={onSel} className="w-4 h-4 accent-pink-600" data-testid={`creator-select-${x.key}`} /></td>
      <td className="px-4 py-3">
        <div className="flex items-center gap-2">
          <CreatorAvatar name={x.name} src={x.photo} size={32} />
          <div className="min-w-0"><div className="font-semibold text-slate-900">{x.name}</div><div className="text-xs text-slate-500">{x.instagram ? <InstagramLink handle={x.instagram} size={16} showHandle testid={`creator-row-ig-${x.key}`} /> : "No Instagram"}</div></div>
        </div>
        {x.duplicates.map(d => <div key={d.key} onClick={e => e.stopPropagation()}><DuplicateActions me={x.key} d={d} onDone={reload} /></div>)}
      </td>
      <td className="py-3"><span className={`text-[10px] font-bold uppercase tracking-wider px-2 py-1 rounded-full ${STATE_STYLE[x.state]}`} data-testid={`creator-state-${x.key}`}>{x.state_label}{x.update ? " · update" : ""}</span></td>
      <td className="py-3 text-xs">{x.phone || "—"}<div className="text-slate-400">{x.email}</div></td>
      <td className="py-3 text-xs font-mono font-bold" data-testid={`creator-followers-${x.key}`}>{fmtK(x.followers)}</td>
      <td className="py-3 text-xs">{x.credits ? `${x.credits} credits` : "—"}</td>
      <td className="py-3 text-[10px] space-x-1">
        {x.phone_fix && <span className="chip">Phone</span>}{x.no_photo && <span className="chip">No photo</span>}
        {x.rate_unconfirmed && <span className="chip">Rate unconfirmed</span>}{x.rate_to_review && <span className="chip">Rate to review</span>}{x.pending_changes && <span className="chip">Changes</span>}
        {x.followers_stale && <span className="chip !bg-amber-50 !text-amber-800 !border-amber-200" title={`Followers last updated ${fmtDate(x.followers_checked_at) || "never"}`} data-testid={`creator-stale-${x.key}`}>Followers old · {fmtDate(x.followers_checked_at) || "never"}</span>}
        {review && <div className="text-xs text-slate-600 mt-1 normal-case" data-testid={`rate-review-info-${x.key}`}>Rate last confirmed {x.rate_confirmed_at ? x.rate_confirmed_at.slice(0, 10) : "never"} · declined for rate {x.rate_decline_count}× · latest {x.rate_decline_last_at?.slice(0, 10) || "—"}</div>}
      </td>
    </tr>
  );
}

export default function CreatorsList() {
  const [data, setData] = useState(null);
  const [sp, setSp] = useSearchParams();
  const saved = useMemo(() => { try { const n = JSON.parse(sessionStorage.getItem(NAV_KEY)); return n?.restore ? n : null; } catch { return null; } }, []);
  const [q, setQ] = useState(saved?.q || "");
  const [hl, setHl] = useState(saved?.key || null);
  const go = useNavigate();
  const loc = useLocation();
  const f = sp.get("f") || "all";
  const [picked, setPicked] = useState([]);
  const [dlg, setDlg] = useState(null);
  const [binN, setBinN] = useState(0);
  const load = () => {
    api.get("/admin/people/creators/removal/bin").then(r => setBinN(r.data.length)).catch(() => {});
    return api.get("/admin/people/creators").then(r => setData(r.data)).catch(e => toast.error(formatErr(e.response?.data?.detail)));
  };
  useEffect(() => { load(); }, []);
  const rows = useMemo(() => {
    const r = (data?.rows || []).filter(x => (f === "all" || x.state === f || (f === "duplicate" ? x.duplicates.length > 0 : x[f] === true))
      && (!q || `${x.name} ${x.instagram} ${x.phone} ${x.email}`.toLowerCase().includes(q.toLowerCase())));
    return f === "rate_to_review" ? [...r].sort((a, b) => b.rate_decline_count - a.rate_decline_count || (b.rate_decline_last_at || "").localeCompare(a.rate_decline_last_at || "")) : r;
  }, [data, f, q]);
  useEffect(() => {
    if (!data || !saved) return;
    sessionStorage.setItem(NAV_KEY, JSON.stringify({ ...saved, restore: false }));
    setTimeout(() => document.querySelector(`[data-testid="creator-row-${saved.key}"]`)?.scrollIntoView({ block: "center" }), 50);
  }, [data]); // eslint-disable-line
  const cost = data?.rate_cost_30d;
  const batch = CHIPS.find(c => c[0] === f)?.[2];
  return (
    <div className="p-4 md:p-8" data-testid="creators-list">
      <div className="flex flex-wrap items-end justify-between gap-3 mb-4">
        <div><h1 className="text-3xl font-heading font-extrabold text-slate-900">Creators</h1>
          <p className="text-sm text-slate-500">One row per person. Only Live creators appear in the catalogue for artists to book.</p></div>
        <div className="flex gap-2">
          <Link to="/admin/creators/new" className="inline-flex items-center gap-1.5 px-4 py-2 rounded-full cm-gradient text-white text-sm font-bold" data-testid="creators-add-btn"><Plus className="w-4 h-4" />Add creator</Link>
          <Link to="/admin/creators?tab=catalogue" className="inline-flex items-center gap-1.5 px-4 py-2 rounded-full border border-slate-200 text-sm font-bold text-slate-700" data-testid="creators-import-btn"><Upload className="w-4 h-4" />Import creators (Excel)</Link>
          <BulkFollowers onDone={load} />
        </div>
      </div>
      <div className="flex gap-2 flex-wrap mb-3">
        {CHIPS.map(([k, l]) => <button key={k} onClick={() => { setPicked([]); setSp(k === "all" ? {} : { f: k }); }} className={`chip ${f === k ? "active" : ""}`} data-testid={`creators-chip-${k}`}>{l} <b className="ml-1">{data?.counts?.[k] ?? 0}</b></button>)}
        <button onClick={() => { setPicked([]); setSp({ f: "removed" }); }} className={`chip ${f === "removed" ? "active" : ""}`} data-testid="creators-chip-removed"><Trash2 className="w-3 h-3 mr-1 inline" />Recently removed <b className="ml-1">{binN}</b></button>
      </div>
      {picked.length > 0 && f !== "removed" && <div className="sticky top-0 z-20 flex flex-wrap items-center gap-2 mb-3 rounded-xl bg-slate-900 text-white px-4 py-2 text-sm" data-testid="creators-selection-bar">
        <b data-testid="creators-selected-count">{picked.length} selected</b>
        <button onClick={() => setDlg("remove")} className="inline-flex items-center gap-1 px-3 py-1 rounded-full bg-red-600 font-bold text-xs" data-testid="creators-bulk-remove"><Trash2 className="w-3.5 h-3.5" />Remove</button>
        <button onClick={() => setDlg("archive")} className="inline-flex items-center gap-1 px-3 py-1 rounded-full bg-amber-600 font-bold text-xs" data-testid="creators-bulk-archive"><Archive className="w-3.5 h-3.5" />Archive</button>
        <button onClick={() => setPicked([])} className="ml-auto text-xs underline" data-testid="creators-clear-selection">Clear</button>
      </div>}
      {dlg && <CreatorRemoveDialog keys={picked} mode={dlg} onClose={() => setDlg(null)} onDone={() => { setDlg(null); setPicked([]); load(); }} />}
      {f === "rate_to_review" && cost && <div className="rounded-xl bg-rose-50 border border-rose-200 p-3 mb-3 text-sm text-rose-900" data-testid="rate-cost-line">Last 30 days: <b>{cost.declines}</b> campaign assignment{cost.declines === 1 ? "" : "s"} declined for "rate too low" — <b>{cost.credits} credits</b> refunded to artists. Flagged after a creator's second decline on price.</div>}
      {batch && <div className="text-xs mb-3">Working through these one by one? <Link className="font-bold text-pink-600" to={`/admin/creators?tab=${batch}`} data-testid="creators-batch-link">Open batch mode →</Link></div>}
      {f !== "removed" && <input className="input-field mb-3 max-w-sm" placeholder="Filter by name, handle, phone, email" value={q} onChange={e => { setQ(e.target.value); setPicked([]); }} data-testid="creators-filter-input" />}
      {f === "removed" ? <div className="card overflow-x-auto"><RecycleBin onChanged={load} /></div> : <div className="card overflow-x-auto">
        <table className="w-full text-sm min-w-[760px]">
          <thead><tr className="text-left bg-slate-50 text-slate-500 text-xs"><th className="pl-4 py-3 w-8"><input type="checkbox" className="w-4 h-4 accent-pink-600" checked={rows.length > 0 && rows.every(y => picked.includes(y.key))} onChange={e => setPicked(e.target.checked ? rows.map(y => y.key) : [])} data-testid="creators-select-all" /></th><th className="px-4 py-3">Creator</th><th>Status</th><th>Contact</th><th>Followers</th><th>Artists see</th><th>Needs</th></tr></thead>
          <tbody>{rows.map(x => <Row key={x.key} x={x} reload={load} review={f === "rate_to_review"} hl={hl === x.key} sel={picked.includes(x.key)} onSel={() => setPicked(p => p.includes(x.key) ? p.filter(k => k !== x.key) : [...p, x.key])} onOpen={(r) => { sessionStorage.setItem(NAV_KEY, JSON.stringify({ paths: rows.map(recordPath), keys: rows.map(y => y.key), back: loc.pathname + loc.search, q, key: r.key })); go(recordPath(r)); }} />)}</tbody>
        </table>
        {data && !rows.length && <div className="p-6 text-sm text-slate-500" data-testid="creators-empty">No creators match this filter.</div>}
        {!data && <div className="p-6 text-sm text-slate-400">Loading…</div>}
      </div>}
    </div>
  );
}
