import { useState } from "react";
import { createPortal } from "react-dom";
import { toast } from "sonner";
import { X, Users } from "lucide-react";
import api, { formatErr } from "@/lib/api";
import { fmtK } from "@/lib/counts";

function Results({ r }) {
  return (
    <div className="mt-4 space-y-3 text-sm" data-testid="bulkf-results">
      <div className="font-bold text-slate-900" data-testid="bulkf-summary">{r.updated.length} updated · {r.unchanged.length} unchanged · {r.not_found.length} not found · {r.errors.length} not read</div>
      {r.updated.length > 0 && <ul className="divide-y divide-slate-100">{r.updated.map(x => (
        <li key={x.handle} className="py-1.5 flex justify-between gap-2" data-testid={`bulkf-updated-${x.handle}`}>
          <span><b>{x.name}</b> <span className="text-slate-500">@{x.handle}</span>{x.imported && <span className="ml-1 text-xs text-amber-700">(imported, still unconfirmed)</span>}</span>
          <span className="font-mono text-xs text-right">{x.new !== x.old && <div>{fmtK(x.old)} → <b>{fmtK(x.new)}</b></div>}{x.views_new !== x.views_old && <div className="text-slate-600">views {fmtK(x.views_old)} → <b>{fmtK(x.views_new)}</b></div>}</span>
        </li>))}</ul>}
      {r.not_found.length > 0 && <div className="text-red-700" data-testid="bulkf-not-found">Not found: {r.not_found.map(h => `@${h}`).join(", ")}</div>}
      {r.errors.length > 0 && <ul className="text-red-700 text-xs space-y-1" data-testid="bulkf-errors">{r.errors.map((e, i) => <li key={i}><span className="font-mono">{e.line}</span> — {e.reason}</li>)}</ul>}
    </div>
  );
}

export function BulkFollowers({ onDone }) {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [res, setRes] = useState(null);
  const n = text.split("\n").filter(l => l.trim()).length;
  const run = async () => {
    setBusy(true);
    try { const r = await api.post("/admin/people/creators/bulk-followers", { text }); setRes(r.data); toast.success(`${r.data.updated.length} creators updated`); onDone?.(); }
    catch (e) { toast.error(formatErr(e.response?.data?.detail)); }
    finally { setBusy(false); }
  };
  const close = () => { setOpen(false); setRes(null); setText(""); };
  return (
    <>
      <button onClick={() => setOpen(true)} className="inline-flex items-center gap-1.5 px-4 py-2 rounded-full border border-slate-200 text-sm font-bold text-slate-700" data-testid="creators-bulk-followers-btn"><Users className="w-4 h-4" />Update followers &amp; views</button>
      {open && createPortal(
        <div className="fixed inset-0 z-50 bg-slate-900/50 flex items-center justify-center p-4" onClick={close} data-testid="bulkf-dialog">
          <div className="bg-white rounded-2xl w-full max-w-lg max-h-[90vh] overflow-y-auto p-5" onClick={e => e.stopPropagation()}>
            <div className="flex items-start justify-between mb-2">
              <h2 className="text-xl font-heading font-extrabold text-slate-900">Update followers &amp; views</h2>
              <button onClick={close} data-testid="bulkf-close"><X className="w-5 h-5 text-slate-400" /></button>
            </div>
            <p className="text-xs text-slate-600 mb-2">One creator per line: Instagram handle, followers <b>in thousands (K)</b>, then average views in K (optional). <span className="font-mono">pollywoodbyte 25 8</span> means 25,000 followers and 8,000 views. Use <span className="font-mono">-</span> to skip one: <span className="font-mono">pollywoodbyte - 8</span>. Saves straight away.</p>
            <textarea className="input-field font-mono text-sm h-48" placeholder={"pollywoodbyte 25 8\n@hitesh_jain98, 120, 30\ninstagram.com/sahilgoria_ 2.5"} value={text} onChange={e => setText(e.target.value)} data-testid="bulkf-text" />
            <div className="flex items-center justify-between mt-3">
              <span className="text-xs text-slate-500" data-testid="bulkf-count">{n} line{n === 1 ? "" : "s"}</span>
              <button disabled={!n || busy} onClick={run} className="px-4 py-2 rounded-full cm-gradient text-white text-sm font-bold disabled:opacity-40" data-testid="bulkf-submit">{busy ? "Updating…" : `Update ${n || ""}`}</button>
            </div>
            {res && <Results r={res} />}
          </div>
        </div>, document.body)}
    </>
  );
}
