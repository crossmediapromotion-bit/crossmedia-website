import { useEffect, useState } from "react";
import api, { formatErr } from "@/lib/api";
import { FromDashboardBack } from "@/components/nav/BackLink";

const sp = () => new URLSearchParams(window.location.search);
const nowMonth = () => new Date(Date.now() + 5.5 * 3600e3).toISOString().slice(0, 7);
const label = (a) => a.replace(/_/g, " ").replace(/^./, c => c.toUpperCase());
const amount = (r) => (r.unit === "inr" ? `₹${Number(r.amount).toLocaleString("en-IN")}` : `${Number(r.amount).toLocaleString("en-IN")} credits`);

export default function AuditLog() {
  const [action, setAction] = useState(() => sp().get("action") || "");
  const [direction, setDirection] = useState(() => sp().get("direction") || "");
  const [month, setMonth] = useState(() => sp().get("month") ?? nowMonth());
  const [d, setD] = useState(null);
  const [err, setErr] = useState("");
  useEffect(() => {
    const p = Object.fromEntries(Object.entries({ action, direction, month }).filter(([, v]) => v));
    api.get("/admin/audit-log", { params: p }).then(r => { setD(r.data); setErr(""); }).catch(e => setErr(formatErr(e.response?.data?.detail)));
  }, [action, direction, month]);
  const adj = action === "balance_adjustment";
  const credits = (d?.items || []).filter(r => r.unit === "credits" && r.direction === "add").reduce((s, r) => s + r.amount, 0);
  return (
    <div className="p-6 md:p-8 max-w-6xl" data-testid="audit-log-page">
      <FromDashboardBack />
      <h1 className="text-3xl font-heading font-extrabold text-slate-900 mb-4">Audit log</h1>
      <div className="flex flex-wrap gap-3 items-end mb-4">
        <select className="input-field !w-auto" value={action} onChange={e => setAction(e.target.value)} data-testid="audit-filter-action">
          <option value="">All actions</option>
          {[...new Set([...(d?.actions || []), "balance_adjustment"])].sort().map(a => <option key={a} value={a}>{a === "balance_adjustment" ? "Manual balance adjustments" : label(a)}</option>)}
        </select>
        {adj && <select className="input-field !w-auto" value={direction} onChange={e => setDirection(e.target.value)} data-testid="audit-filter-direction">
          <option value="">Added and removed</option><option value="add">Added only</option><option value="remove">Removed only</option></select>}
        <input type="month" className="input-field !w-auto" value={month} onChange={e => setMonth(e.target.value)} data-testid="audit-filter-month" />
        {month && <button onClick={() => setMonth("")} className="text-xs text-slate-500" data-testid="audit-filter-month-clear">All months</button>}
      </div>
      {err && <div className="text-sm text-red-600 mb-3">{err}</div>}
      {adj && d && <div className="text-sm text-slate-700 mb-3" data-testid="audit-adjust-total">{d.items.length} entr{d.items.length === 1 ? "y" : "ies"} · {credits.toLocaleString("en-IN")} credits added</div>}
      <div className="card overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-left text-xs uppercase text-slate-500"><tr><th className="px-3 py-2">When</th><th className="px-3 py-2">Action</th><th className="px-3 py-2">By</th><th className="px-3 py-2">Details</th></tr></thead>
          <tbody>
            {(d?.items || []).map(r => (
              <tr key={r.id} className="border-t border-slate-100" data-testid={`audit-row-${r.id}`}>
                <td className="px-3 py-2 whitespace-nowrap text-xs">{new Date(r.at).toLocaleString("en-IN")}</td>
                <td className="px-3 py-2">{r.action === "balance_adjustment" ? "Manual adjustment" : label(r.action)}</td>
                <td className="px-3 py-2 text-xs">{r.by_email || r.by_name || "—"}</td>
                <td className="px-3 py-2 text-xs">{r.action === "balance_adjustment"
                  ? <>{r.direction === "add" ? "Added" : "Removed"} {amount(r)} · {r.balance} balance · {r.account_name || r.account_id}<div className="text-slate-500">Reason: {r.reason}</div></>
                  : r.target || r.invoice || ""}</td>
              </tr>
            ))}
            {d && d.items.length === 0 && <tr><td colSpan={4} className="px-3 py-10 text-center text-slate-400" data-testid="audit-empty">Nothing matches these filters.</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  );
}
