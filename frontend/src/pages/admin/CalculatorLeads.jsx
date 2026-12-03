import { useEffect, useState } from "react";
import api, { formatErr } from "@/lib/api";

const inr = (n) => `₹${Number(n || 0).toLocaleString("en-IN")}`;

export default function CalculatorLeads() {
  const [rows, setRows] = useState(null);
  const [err, setErr] = useState("");
  useEffect(() => { api.get("/admin/calc/leads").then(r => setRows(r.data)).catch(e => setErr(formatErr(e.response?.data?.detail))); }, []);
  return (
    <div className="p-6 md:p-8 max-w-6xl" data-testid="calculator-leads-page">
      <h1 className="text-3xl font-heading font-extrabold text-slate-900">Calculator Leads</h1>
      <p className="text-sm text-slate-500 mt-1 mb-5">People who emailed themselves a plan, or clicked "Buy these credits" from the calculator.</p>
      {err && <div className="text-red-600 text-sm" data-testid="calc-leads-error">{err}</div>}
      {rows && (
        <div className="card overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr className="text-left bg-slate-50 text-slate-500">{["Date", "Email", "Source", "Budget", "Goal", "Release stage", "Language", "Add-ons"].map(h => <th key={h} className="px-4 py-2">{h}</th>)}</tr></thead>
            <tbody>
              {rows.length === 0 && <tr><td colSpan={8} className="px-4 py-8 text-center text-slate-400" data-testid="calc-leads-empty">No leads yet.</td></tr>}
              {rows.map(l => (
                <tr key={l.id} className="border-t border-slate-100" data-testid={`calc-lead-${l.id}`}>
                  <td className="px-4 py-2 whitespace-nowrap">{new Date(l.created_at).toLocaleString()}</td>
                  <td className="px-4 py-2"><a href={`mailto:${l.email}`} className="text-pink-600">{l.email}</a></td>
                  <td className="px-4 py-2 text-xs" data-testid={`calc-lead-source-${l.id}`}>{l.source === "buy_credits" ? `Clicked Buy credits${l.name ? ` · ${l.name}` : ""}` : "Emailed plan"}</td>
                  <td className="px-4 py-2 font-mono">{inr(l.budget)}{l.talk_to_us ? " · above range" : ""}</td>
                  <td className="px-4 py-2">{l.goal}</td><td className="px-4 py-2">{l.release_stage}</td><td className="px-4 py-2">{l.language}</td>
                  <td className="px-4 py-2">{(l.addons || []).join(", ") || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
