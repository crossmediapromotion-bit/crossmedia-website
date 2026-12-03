import { useEffect, useRef, useState } from "react";
import { Download, ExternalLink } from "lucide-react";
import api from "@/lib/api";
import { fmtMoney, fmtDate } from "@/lib/money";
import { CARD } from "./DashBlocks";

const CHIP = { requested: "creator", accepted: "creator", changes_requested: "creator", approved: "creator", draft_submitted: "wait", posted: "wait", verified: "good", paid: "good", held: "muted", cancelled: "muted" };
const CHIP_CLS = { creator: "bg-[#E0245E]/10 text-[#E0245E]", wait: "bg-slate-100 text-slate-700", good: "bg-emerald-50 text-emerald-700", muted: "bg-slate-50 text-slate-400" };
const STATUS_OPTS = [["", "All statuses"], ["completed", "Completed (verified or paid)"], ["requested", "Requested"], ["accepted", "Accepted"], ["draft_submitted", "Draft submitted"], ["changes_requested", "Changes requested"], ["approved", "Approved — post now"], ["posted", "Posted — link sent"], ["verified", "Verified"], ["paid", "Paid"], ["held", "Held — post removed early"], ["cancelled", "Cancelled by artist"]];

const span = (ms) => { const h = Math.floor(Math.abs(ms) / 3.6e6); const d = Math.floor(h / 24); return d ? `${d} day${d > 1 ? "s" : ""} ${h % 24} hrs` : `${h} hrs`; };
export function dueText(x) {
  const now = Date.now();
  if (x.status === "requested") return "Waiting for you to accept";
  if (x.status === "approved" && x.approved_at) {
    const left = x.due_at ? new Date(x.due_at) - now : null;
    return `Post now — approved ${span(now - new Date(x.approved_at))} ago${left !== null ? (left > 0 ? ` · live link due in ${span(left)}` : " · live link overdue") : ""}`;
  }
  if (!x.due_at) return "";
  const left = new Date(x.due_at) - now;
  const what = { draft: "Draft", redraft: "Re-draft", live: "Live link" }[x.due_kind] || "Due";
  return left > 0 ? `${what} due in ${span(left)}` : `${what} overdue by ${span(left)}`;
}

const Chip = ({ x }) => <span className={`inline-block text-[11px] font-bold rounded-full px-2.5 py-1 whitespace-nowrap ${CHIP_CLS[CHIP[x.status]]}`} data-testid={`cd-chip-${x.n}`}>{x.status_label}</span>;
const Amount = ({ x }) => <span className="tabular-nums font-semibold">{x.amount !== null ? fmtMoney(x.amount, x.currency) : "—"}</span>;
const LinkOut = ({ x }) => (x.link ? <a href={x.link} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-[#A21CAF] font-semibold" data-testid={`cd-link-${x.n}`}>View <ExternalLink className="w-3 h-3" /></a> : <span className="text-[#6B7280]">—</span>);

export function PendingStrip({ rows }) {
  const [all, setAll] = useState(false);
  if (!rows.length) return <div className={`${CARD} p-4 text-sm text-[#111827] font-semibold`} data-testid="cd-pending-none">Nothing pending. You're all caught up.</div>;
  const shown = all ? rows : rows.slice(0, 5);
  return (
    <div className="space-y-2" data-testid="cd-pending">
      {shown.map(x => (
        <a key={x.key} href="/creator/drafts" className={`flex flex-wrap items-center gap-x-3 gap-y-1 rounded-2xl border-2 ${x.overdue ? "border-red-300 bg-red-50" : "border-[#E0245E]/30 bg-[#E0245E]/5"} p-3`} data-testid={`cd-pending-${x.n}`}>
          <span className="font-heading font-extrabold text-[#111827] tabular-nums">#{x.n}</span>
          <span className="font-semibold text-[#111827]">{x.song}</span><span className="text-sm text-[#6B7280]">{x.artist}</span>
          <span className="ml-auto text-sm font-bold text-[#E0245E]" data-testid={`cd-pending-due-${x.n}`}>{dueText(x)}</span>
        </a>
      ))}
      {rows.length > 5 && <button onClick={() => setAll(v => !v)} className="text-sm font-bold text-[#E0245E]" data-testid="cd-pending-toggle">{all ? "Show fewer" : `Show all ${rows.length}`}</button>}
    </div>
  );
}

function MobileCard({ x }) {
  const due = CHIP[x.status] === "creator" ? dueText(x) : "";
  return (
    <div className={`${CARD} p-4`} data-testid={`cd-row-${x.n}`}>
      <div className="flex items-start justify-between gap-2"><div className="min-w-0"><div className="text-xs text-[#6B7280] tabular-nums">#{x.n} · {fmtDate(x.assigned_at)} · {x.type}</div>
        <div className="font-semibold text-[#111827] truncate">{x.song}</div><div className="text-sm text-[#6B7280] truncate">{x.artist}</div></div><Chip x={x} /></div>
      {due && <div className="text-xs font-bold text-[#E0245E] mt-2">{due}</div>}
      <div className="flex justify-between mt-2 text-sm"><Amount x={x} /><LinkOut x={x} /></div>
    </div>
  );
}

export function PromoList({ preset }) {
  const [st, setSt] = useState("");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [d, setD] = useState(null);
  const ref = useRef(null);
  useEffect(() => {
    if (!preset) return;
    setSt(preset.status); setQ(""); setPage(1);
    ref.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [preset]);
  useEffect(() => { const t = setTimeout(() => api.get("/creator/dashboard/promos", { params: { page, status: st, q } }).then(r => setD(r.data)).catch(() => setD({ rows: [], total: 0 })), 200); return () => clearTimeout(t); }, [page, st, q]);
  const pages = d ? Math.max(1, Math.ceil(d.total / 20)) : 1;
  const csv = async () => { const r = await api.get("/creator/dashboard/promos.csv", { params: { status: st, q }, responseType: "blob" }); const a = document.createElement("a"); a.href = URL.createObjectURL(r.data); a.download = "my-promos.csv"; a.click(); };
  return (
    <section ref={ref} className="scroll-mt-4" data-testid="cd-promos">
      <div className="flex flex-wrap items-center gap-2 mb-3">
        <h2 className="text-lg font-heading font-extrabold text-[#111827] mr-auto">My promos</h2>
        <select className="input-field !w-auto !py-1.5 !text-sm" value={st} onChange={e => { setSt(e.target.value); setPage(1); }} data-testid="cd-filter-status">{STATUS_OPTS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
        <input className="input-field !w-full sm:!w-56 !py-1.5 !text-sm" placeholder="Search song or artist" value={q} onChange={e => { setQ(e.target.value); setPage(1); }} data-testid="cd-search" />
        <button onClick={csv} className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full border border-[#EDEDF0] bg-white text-sm font-bold text-[#111827]" data-testid="cd-csv"><Download className="w-4 h-4" />Download my promos</button>
      </div>
      {d && !d.total && <div className={`${CARD} p-6 text-sm text-[#6B7280]`} data-testid="cd-promos-empty">{st || q ? "No promos match this filter." : "No promos yet — campaigns assigned to you will appear here."}</div>}
      {d && d.total > 0 && <>
        <div className={`${CARD} hidden md:block overflow-hidden`}>
          <table className="w-full text-sm">
            <thead><tr className="text-left text-[11px] uppercase tracking-wider text-[#6B7280] border-b border-[#EDEDF0]"><th className="px-4 py-3">#</th><th>Date</th><th>Song</th><th>Artist</th><th>Type</th><th>Status</th><th className="text-right">Amount</th><th className="px-4">Link</th></tr></thead>
            <tbody>{d.rows.map(x => (
              <tr key={x.key} className={`border-t border-[#EDEDF0] ${CHIP[x.status] === "creator" ? "bg-[#E0245E]/5" : ""}`} data-testid={`cd-row-${x.n}`}>
                <td className="px-4 py-3 font-bold tabular-nums">{x.n}</td><td className="tabular-nums text-[#6B7280]">{fmtDate(x.assigned_at)}</td><td className="font-semibold text-[#111827]">{x.song}</td>
                <td className="text-[#6B7280]">{x.artist}</td><td>{x.type}</td><td><Chip x={x} />{CHIP[x.status] === "creator" && <div className="text-[11px] text-[#E0245E] mt-0.5">{dueText(x)}</div>}</td>
                <td className="text-right"><Amount x={x} /></td><td className="px-4"><LinkOut x={x} /></td>
              </tr>))}</tbody>
          </table>
        </div>
        <div className="md:hidden space-y-2">{d.rows.map(x => <MobileCard key={x.key} x={x} />)}</div>
        {pages > 1 && <div className="flex justify-center items-center gap-3 mt-3 text-sm" data-testid="cd-paging">
          <button disabled={page <= 1} onClick={() => setPage(page - 1)} className="px-3 py-1 rounded-full border border-[#EDEDF0] disabled:opacity-40" data-testid="cd-prev">Previous</button>
          <span className="tabular-nums">Page {page} of {pages}</span>
          <button disabled={page >= pages} onClick={() => setPage(page + 1)} className="px-3 py-1 rounded-full border border-[#EDEDF0] disabled:opacity-40" data-testid="cd-next">Next</button></div>}
      </>}
    </section>
  );
}
