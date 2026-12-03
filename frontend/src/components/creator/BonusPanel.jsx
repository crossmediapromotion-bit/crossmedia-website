import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { BackLink } from "@/components/nav/BackLink";
import { Check, X } from "lucide-react";
import api from "@/lib/api";
import { fmtMoney } from "@/lib/money";

const DEPENDS = ["Posting on time", "Delivering in clear HD, 1080p or better", "Following the brief — right audio, hook and tags", "Original concepts, not copies"];
const AGAINST = ["Posting late", "Not delivering in HD", "Deleting a post before the agreed period ends", "Wrong audio or missing tags"];

function Item({ text, good, i }) {
  const Icon = good ? Check : X;
  return (
    <li className="flex items-start gap-2 py-1.5 text-[15px] text-[#111827]" data-testid={`bonus-${good ? "depends" : "against"}-${i}`}>
      <Icon className={`w-4 h-4 mt-1 shrink-0 ${good ? "text-emerald-600" : "text-rose-400"}`} strokeWidth={2.25} />{text}
    </li>
  );
}

export function BonusPanel({ showLinks = true }) {
  const [d, setD] = useState(null);
  useEffect(() => { api.get("/creator/bonus-rules").then(r => setD(r.data)).catch(() => {}); }, []);
  if (!d || !d.enabled) return null;
  const cur = d.currency;
  return (
    <div className="rounded-2xl border border-[#EDEDF0] bg-white p-5 space-y-4" data-testid="bonus-panel">
      <div className="pb-4 border-b border-[#EDEDF0]">
        <div className="rounded-xl bg-[#FDEBF1] px-4 py-3 flex items-center gap-2 text-[15px] text-[#111827]" data-testid="bonus-cap-line">
          <span className="text-[#E0245E]" aria-hidden="true">✦</span>
          {d.cap_reached ? <span>You've reached the maximum bonus. Your earnings are unaffected.</span>
            : <span>You can earn up to <b className="text-[22px] md:text-2xl font-extrabold bg-gradient-to-r from-[#A21CAF] via-[#E0245E] to-[#F26B3A] bg-clip-text text-transparent" data-testid="bonus-cap-amount">{fmtMoney(d.max_bonus, cur)}</b> in bonus</span>}
        </div>
      </div>
      <div>
        <div className="text-xs font-bold uppercase tracking-wider text-slate-500 mb-1">Your bonus depends on</div>
        <ul data-testid="bonus-depends-list">{DEPENDS.map((t, i) => <Item key={t} text={t} good i={i} />)}</ul>
        <div className="text-xs font-bold uppercase tracking-wider text-slate-500 mt-4 mb-1">What works against it</div>
        <ul data-testid="bonus-against-list">{AGAINST.map((t, i) => <Item key={t} text={t} i={i} />)}</ul>
        <p className="text-sm text-[#6B7280] mt-3" data-testid="bonus-review-line">We review your complete work and add your bonus accordingly.</p>
      </div>
      <p className="text-sm text-slate-600 border-t border-[#EDEDF0] pt-3" data-testid="bonus-month-progress">
        {d.month_progress.length ? <>This month: {d.month_progress.map(p => `${p.count} × ${p.label.toLowerCase()}`).join(", ")}</> : d.earned_total > 0 ? "No performance bonus earned this month yet." : "No bonus earned yet. Your first campaign will start it."}
      </p>
      {showLinks && <Link to="/creator/bonus-activity" className="text-sm font-semibold text-pink-600 hover:underline" data-testid="bonus-see-all">See all bonus activity</Link>}
    </div>
  );
}

export default function BonusActivity() {
  const [rows, setRows] = useState(null);
  useEffect(() => { api.get("/creator/ledger?wallet=bonus").then(r => setRows(r.data)); }, []);
  return (
    <div className="p-6 md:p-8 space-y-4" data-testid="bonus-activity-page">
      <BackLink to="/creator/earnings" label="Wallet" className="!mb-0" />
      <h1 className="text-3xl font-heading font-extrabold text-slate-900">Bonus activity</h1>
      <div className="rounded-2xl border border-[#EDEDF0] bg-white p-5 overflow-x-auto">
        <table className="w-full text-sm min-w-[560px]">
          <thead><tr className="text-left text-slate-500 border-b border-slate-100"><th className="py-2">Date</th><th>Campaign</th><th>Reason</th><th>Amount</th><th>Balance</th></tr></thead>
          <tbody>{(rows || []).map(r => (
            <tr key={r.id} className="border-b border-slate-50" data-testid={`bonus-row-${r.id}`}>
              <td className="py-2 text-xs text-slate-500 whitespace-nowrap">{new Date(r.created_at).toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" })}</td>
              <td>{r.campaign_label || "—"}</td><td>{r.reason}{r.note ? <div className="text-xs text-slate-400">{r.note}</div> : null}</td>
              <td className={`font-mono ${r.amount_local > 0 ? "text-emerald-700" : "text-rose-500"}`}>{r.amount_local > 0 ? "+" : "−"}{fmtMoney(Math.abs(r.amount_local), r.currency)}</td>
              <td className="font-mono">{fmtMoney(r.balance_after_local || 0, r.currency)}</td>
            </tr>))}</tbody>
        </table>
        {rows && rows.length === 0 && <p className="text-sm text-slate-400 py-6 text-center">No bonus earned yet. Your first campaign will start it.</p>}
      </div>
    </div>
  );
}
