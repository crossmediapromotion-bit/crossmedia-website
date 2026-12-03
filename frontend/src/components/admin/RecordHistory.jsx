import { useEffect, useState } from "react";
import api from "@/lib/api";
import { fmtDateTime } from "@/lib/dates";

const NAMES = { cost_inr: "Rate", catalogue_status: "Catalogue status", dist_status: "Status", live_date: "Went live date", status: "status", live_url: "link", fix_reason: "Fix reason", excluded: "not going here" };
const field = (f) => f.split(".").filter(p => !["payload", "platforms"].includes(p)).map(p => NAMES[p] || p.replace(/_/g, " ")).join(" ");
const val = (v) => (v == null || v === "" ? "empty" : String(v).replace(/^"|"$/g, ""));

// Every admin action on this record, with who did it and the old and new value.
export function RecordHistory({ ids, title = "History", refresh }) {
  const key = (ids || []).filter(Boolean).join(",");
  const [rows, setRows] = useState(null);
  useEffect(() => { if (key) { api.get(`/admin/history?ids=${encodeURIComponent(key)}`).then(r => setRows(r.data)).catch(() => setRows([])); } }, [key, refresh]);
  if (!rows) return null;
  return (
    <div className="rounded-xl border border-slate-200 p-4" data-testid="record-history">
      <div className="text-sm font-bold text-slate-500 mb-2">{title}</div>
      {!rows.length && <div className="text-sm text-slate-400">No admin actions recorded yet.</div>}
      <ul className="space-y-1.5">
        {rows.map(r => (
          <li key={r.id} className="text-sm text-slate-800" data-testid={`history-${r.id}`}>
            {r.changes?.length && r.changes.length <= 3 && r.changes.every(c => c.old != null)
              ? r.changes.map(c => `${field(c.field)} changed from ${val(c.old)} to ${val(c.new)}`).join("; ")
              : r.action}
            {" "}by <b>{r.by_name}</b>{r.raised_by_name ? ` (raised by ${r.raised_by_name})` : ""} <span className="text-slate-500">· {fmtDateTime(r.at)}</span>
            {r.changes?.length > 3 && <span className="text-slate-500"> · {r.changes.slice(0, 4).map(c => field(c.field)).join(", ")}{r.changes.length > 4 ? "…" : ""}</span>}
          </li>
        ))}
      </ul>
    </div>
  );
}
