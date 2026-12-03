import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Download, AlertTriangle, Copy } from "lucide-react";
import api, { formatErr } from "@/lib/api";
import { fmtDate } from "@/lib/dates";
import { ReleaseDate } from "@/components/dist/ReleaseDate";

export function Field({ label, value, testid }) {
  const copy = () => navigator.clipboard.writeText(String(value)).then(() => toast.success(`${label} copied`)).catch(() => toast.error("Copy failed"));
  return (
    <div className="group flex items-start gap-3 py-2.5 border-b border-slate-100 last:border-0" data-testid={testid}>
      <span className="text-sm text-slate-500 w-40 shrink-0 pt-0.5">{label}</span>
      <span className="text-base font-medium text-slate-900 break-words flex-1 min-w-0">{value}</span>
      <button onClick={copy} className="opacity-0 group-hover:opacity-100 focus:opacity-100 transition-opacity text-slate-400 hover:text-pink-600 shrink-0 pt-1" aria-label={`Copy ${label}`} data-testid={testid && `${testid}-copy`}><Copy className="w-4 h-4" /></button>
    </div>
  );
}

const SMALL = new Set(["a", "an", "the", "and", "of", "in", "on", "to", "for", "ka", "ki", "ke"]);
export const titleCase = (s) => (s || "").split(/(\s+)/).map((w, i) => (/\s/.test(w) || !w || w !== w.toLowerCase() ? w : i > 0 && SMALL.has(w) ? w : w.charAt(0).toUpperCase() + w.slice(1))).join("");

export function Downloads({ r }) {
  const p = r.payload || {};
  const art = p.artwork || {};
  const go = async (file) => {
    try { const { data } = await api.post(`/admin/distribution/requests/${r.id}/download-link`, { file }); window.location.href = `${api.defaults.baseURL.replace(/\/api$/, "")}${data.url}`; }
    catch (e) { toast.error(formatErr(e.response?.data?.detail)); }
  };
  const ok = art.width >= 3000 && art.width === art.height && (!art.color_mode || ["RGB", "RGBA"].includes(art.color_mode));
  return (
    <div className="flex flex-wrap items-center gap-2" data-testid={`dist-downloads-${r.id}`}>
      <button onClick={() => go("audio")} disabled={!p.audio?.key} className="btn-outline text-xs disabled:opacity-40" data-testid={`dist-dl-audio-${r.id}`}><Download className="w-3 h-3" /> Download audio</button>
      <button onClick={() => go("artwork")} disabled={!art.key} className="btn-outline text-xs disabled:opacity-40" data-testid={`dist-dl-artwork-${r.id}`}><Download className="w-3 h-3" /> Download artwork</button>
      <button onClick={() => go("all")} className="btn-outline text-xs" data-testid={`dist-dl-all-${r.id}`}><Download className="w-3 h-3" /> Download all</button>
      {art.key && <span className={`text-xs font-bold px-2 py-1 rounded-full ${ok ? "bg-emerald-50 text-emerald-700" : "bg-red-50 text-red-700"}`} data-testid={`dist-art-dims-${r.id}`}>
        Cover {art.width || "?"} × {art.height || "?"}{art.color_mode ? ` · ${art.color_mode}` : ""} {ok ? "· ready" : "· not store-ready"}</span>}
    </div>
  );
}

export function TitleCaseFixes({ r, onDone }) {
  const p = r.payload || {};
  const items = [];
  ["song_title", "primary_artist", "label_name", "producer_engineer"].forEach(f => { if (p[f] && titleCase(p[f]) !== p[f]) items.push({ field: f, value: p[f] }); });
  ["featured_artists", "singers", "lyricists", "composers", "music_directors"].forEach(f => (p[f] || []).forEach((v, i) => { if (v && titleCase(v) !== v) items.push({ field: f, index: i, value: v }); }));
  if (!items.length) return null;
  const apply = async (it) => {
    try { await api.post(`/admin/distribution/requests/${r.id}/fix-text`, { field: it.field, index: it.index ?? null, value: titleCase(it.value) }); toast.success("Updated"); onDone(); }
    catch (e) { toast.error(formatErr(e.response?.data?.detail)); }
  };
  return (
    <div className="rounded-xl border border-amber-200 bg-amber-50/60 p-3 text-xs space-y-1" data-testid={`dist-titlecase-${r.id}`}>
      <div className="font-bold text-amber-900">Suggested Title Case (stores may reject or rewrite lowercase). Keep any name that is styled on purpose.</div>
      {items.map((it, k) => (
        <div key={k} className="flex items-center gap-2 flex-wrap"><span className="text-slate-500 w-28">{it.field.replace(/_/g, " ")}</span><span>{it.value}</span><span>→</span><b>{titleCase(it.value)}</b>
          <button onClick={() => apply(it)} className="font-bold text-pink-600 underline" data-testid={`dist-tc-apply-${r.id}-${k}`}>use this</button></div>
      ))}
    </div>
  );
}

export function DateRequest({ r, onDone }) {
  const q = r.date_change_request;
  if (!q || q.status !== "requested") return null;
  const act = async (d) => { try { await api.post(`/admin/distribution/requests/${r.id}/date-request/${d}`); toast.success("Done — artist told"); onDone(); } catch (e) { toast.error(formatErr(e.response?.data?.detail)); } };
  return (
    <div className="rounded-xl border border-indigo-200 bg-indigo-50 p-3 text-xs" data-testid={`dist-date-req-${r.id}`}>
      <b>Date change requested:</b> {fmtDate(r.payload?.release_date)} → <b>{fmtDate(q.release_date)}</b>{q.note ? ` · “${q.note}”` : ""}. Platforms have started, so this means taking it down and rescheduling.
      <div className="flex gap-2 mt-2"><button onClick={() => act("approve")} className="btn-primary text-xs" data-testid={`dist-date-req-approve-${r.id}`}>Approve new date</button>
        <button onClick={() => act("decline")} className="btn-outline text-xs" data-testid={`dist-date-req-decline-${r.id}`}>Keep original date</button></div>
    </div>
  );
}

const BUCKETS = [["this_week", "This week"], ["next_week", "Next week"], ["later", "Later"]];
export function DeadlineView({ onOpen, refresh }) {
  const [d, setD] = useState(null);
  useEffect(() => { api.get("/admin/distribution/deadlines").then(r => setD(r.data)).catch(() => setD({ rows: [] })); }, [refresh]);
  if (!d) return null;
  return (
    <div className="card p-4 mb-5" data-testid="dist-deadlines">
      <div className="flex items-center gap-2 mb-2"><b className="font-heading">Release deadlines</b>{d.at_risk > 0 && <span className="text-xs font-bold px-2 py-0.5 rounded-full bg-red-600 text-white" data-testid="dist-at-risk-count">{d.at_risk} at risk</span>}</div>
      {!d.rows.length && <div className="text-sm text-slate-400">No upcoming releases.</div>}
      {BUCKETS.map(([k, l]) => {
        const rows = d.rows.filter(x => x.bucket === k);
        if (!rows.length) return null;
        return (
          <div key={k} className="mb-3" data-testid={`dist-bucket-${k}`}>
            <div className="text-[10px] font-bold uppercase tracking-widest text-slate-500 mb-1">{l}</div>
            {rows.map(x => (
              <button key={x.id} onClick={() => onOpen(x.id)} className={`w-full text-left flex flex-wrap items-center gap-3 text-sm px-3 py-2 rounded-lg border mb-1 ${x.at_risk ? "border-red-300 bg-red-50 text-red-900" : "border-slate-100"}`} data-testid={`dist-deadline-${x.id}`}>
                <ReleaseDate date={x.release_date} status={x.status} info={x.release_info} testid={`dist-deadline-rd-${x.id}`} />
                <span className="font-semibold flex items-center gap-1 min-w-[160px]">{x.at_risk && <AlertTriangle className="w-4 h-4 text-red-600" />}{x.song}</span>
                <span className="min-w-[120px]">{x.artist}</span>
                <span className="font-semibold">{x.not_started} of {x.total_platforms} stores not started{x.date_change_request ? " · date change asked" : ""}</span>
              </button>
            ))}
          </div>
        );
      })}
    </div>
  );
}
