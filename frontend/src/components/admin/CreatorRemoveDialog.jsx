import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { toast } from "sonner";
import { Trash2, Archive, X } from "lucide-react";
import api, { formatErr } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { fmtDate } from "@/lib/dates";

function Item({ x }) {
  return (
    <li className="py-2 border-b border-slate-100 last:border-0" data-testid={`rm-item-${x.key}`}>
      <div className="font-semibold text-slate-900">{x.name || "Unnamed"} {x.handle && <span className="text-slate-500 font-normal">@{x.handle}</span>}</div>
      {x.action === "remove" && <ul className="text-xs text-slate-600 list-disc ml-4 mt-1">{x.deletes.map(d => <li key={d}>{d}</li>)}</ul>}
      {x.why && <div className="text-xs text-slate-600 mt-1">{x.why}</div>}
    </li>
  );
}

export function CreatorRemoveDialog({ keys, mode, onClose, onDone }) {
  const [p, setP] = useState(null);
  const [typed, setTyped] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => { api.post(`/admin/people/creators/removal/plan?mode=${mode}`, { keys }).then(r => setP(r.data)).catch(e => { toast.error(formatErr(e.response?.data?.detail)); onClose(); }); }, []); // eslint-disable-line
  const run = async (m) => {
    setBusy(true);
    try {
      const r = await api.post("/admin/people/creators/removal/apply", { keys, mode: m, confirm: typed });
      const t = [r.data.removed.length && `${r.data.removed.length} removed (in the recycle bin for 7 days)`, r.data.archived.length && `${r.data.archived.length} archived`].filter(Boolean).join(" · ");
      toast.success(`${t}. Email, phone and Instagram are free to sign up again.`);
      onDone(r.data);
    } catch (e) { toast.error(formatErr(e.response?.data?.detail)); }
    finally { setBusy(false); }
  };
  const rm = p?.items.filter(x => x.action === "remove") || [];
  const ar = p?.items.filter(x => x.action === "archive") || [];
  const single = keys.length === 1;
  const canRemove = p && mode === "remove" && rm.length > 0 && p.owner;
  return createPortal(
    <div className="fixed inset-0 z-50 bg-slate-900/50 flex items-center justify-center p-4" onClick={onClose} data-testid="rm-dialog">
      <div className="bg-white rounded-2xl w-full max-w-lg max-h-[90vh] overflow-y-auto p-5" onClick={e => e.stopPropagation()}>
        <div className="flex items-start justify-between mb-3">
          <h2 className="text-xl font-heading font-extrabold text-slate-900">{mode === "remove" ? (single ? "Remove creator" : `Remove ${keys.length} creators`) : (single ? "Archive creator" : `Archive ${keys.length} creators`)}</h2>
          <button onClick={onClose} data-testid="rm-close"><X className="w-5 h-5 text-slate-400" /></button>
        </div>
        {!p && <div className="text-sm text-slate-400">Checking their history…</div>}
        {p && <>
          {rm.length > 0 && <div className="mb-3"><div className="text-xs font-bold uppercase tracking-widest text-red-700">Removed permanently ({rm.length})</div>
            <div className="text-xs text-slate-500 mb-1">No promos, money or campaigns. This is deleted:</div><ul>{rm.map(x => <Item key={x.key} x={x} />)}</ul></div>}
          {ar.length > 0 && <div className="mb-3"><div className="text-xs font-bold uppercase tracking-widest text-amber-700">{mode === "remove" ? `Archived instead (${ar.length})` : `Archived (${ar.length})`}</div>
            <div className="text-xs text-slate-500 mb-1">Hidden from every list and the roster. Promos, payments and earnings stay.</div><ul>{ar.map(x => <Item key={x.key} x={mode === "archive" ? { ...x, why: x.why || "" } : x} />)}</ul></div>}
          <p className="text-xs text-slate-600 mb-3">Either way their email, phone and Instagram handle are released straight away, and any rejected-creator note is cleared, so they can sign up again as a new creator.</p>
          {mode === "remove" && !p.owner && rm.length > 0 && <div className="text-sm text-red-700 font-semibold mb-3" data-testid="rm-owner-only">Only the Owner can remove a creator permanently. You can archive instead.</div>}
          {canRemove && <div className="mb-3"><label className="text-sm text-slate-700">Type <b className="font-mono">{p.confirm_text}</b> to confirm permanent removal.</label>
            <input className="input-field mt-1" value={typed} onChange={e => setTyped(e.target.value)} autoFocus data-testid="rm-confirm-input" />
            <div className="text-xs text-slate-500 mt-1">Kept in a recycle bin for 7 days — can be restored in one click, then gone for good.</div></div>}
          <div className="flex flex-wrap gap-2 justify-end">
            {mode === "remove" && <button disabled={!canRemove || busy || typed.trim().toLowerCase() !== p.confirm_text.toLowerCase()} onClick={() => run("remove")}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-full bg-red-600 text-white text-sm font-bold disabled:opacity-40" data-testid="rm-confirm-remove">
              <Trash2 className="w-4 h-4" />{ar.length && rm.length ? `Remove ${rm.length}, archive ${ar.length}` : "Remove permanently"}</button>}
            {(mode === "archive" || !canRemove) && <button disabled={busy} onClick={() => run("archive")} className="inline-flex items-center gap-1.5 px-4 py-2 rounded-full bg-amber-600 text-white text-sm font-bold disabled:opacity-40" data-testid="rm-confirm-archive">
              <Archive className="w-4 h-4" />{mode === "remove" ? "Archive instead" : `Archive${single ? "" : ` ${keys.length}`}`}</button>}
          </div>
        </>}
      </div>
    </div>,
    document.body
  );
}

export function RecycleBin({ onChanged }) {
  const { user } = useAuth();
  const owner = (user?.admin_role || "owner") === "owner";
  const [rows, setRows] = useState(null);
  const load = () => api.get("/admin/people/creators/removal/bin").then(r => setRows(r.data)).catch(e => toast.error(formatErr(e.response?.data?.detail)));
  useEffect(() => { load(); }, []);
  const restore = (b) => api.post(`/admin/people/creators/removal/bin/${b.id}/restore`).then(() => { toast.success(`${b.name} restored`); load(); onChanged?.(); }).catch(e => toast.error(formatErr(e.response?.data?.detail)));
  if (!rows) return <div className="p-6 text-sm text-slate-400">Loading…</div>;
  if (!rows.length) return <div className="p-6 text-sm text-slate-500" data-testid="bin-empty">Nothing removed in the last 7 days.</div>;
  return (
    <table className="w-full text-sm min-w-[640px]" data-testid="bin-table">
      <thead><tr className="text-left bg-slate-50 text-slate-500 text-xs"><th className="px-4 py-3">Creator</th><th>Removed</th><th>By</th><th>Days left</th><th></th></tr></thead>
      <tbody>{rows.map(b => (
        <tr key={b.id} className="border-t border-slate-100" data-testid={`bin-row-${b.id}`}>
          <td className="px-4 py-3"><div className="font-semibold text-slate-900">{b.name}</div><div className="text-xs text-slate-500">{b.handle ? `@${b.handle}` : ""} {b.email}</div></td>
          <td className="text-xs">{fmtDate(b.removed_at)}</td><td className="text-xs">{b.removed_by}</td>
          <td className="text-xs font-bold" data-testid={`bin-days-${b.id}`}>{b.days_left} day{b.days_left === 1 ? "" : "s"}</td>
          <td className="pr-4 text-right">{owner ? <button onClick={() => restore(b)} className="text-xs font-bold px-3 py-1.5 rounded-full border border-slate-200 hover:bg-slate-50" data-testid={`bin-restore-${b.id}`}>Restore</button> : <span className="text-xs text-slate-400">Owner can restore</span>}</td>
        </tr>))}</tbody>
    </table>
  );
}
