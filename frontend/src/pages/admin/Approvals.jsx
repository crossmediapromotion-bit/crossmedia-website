import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Check, X } from "lucide-react";
import api, { formatErr } from "@/lib/api";
import { fmtDateTime } from "@/lib/dates";
import { loadAccess } from "@/lib/access";

const KIND = { withdrawals: ["withdrawal", "withdrawals"], advances: ["50% advance", "50% advances"], refunds: ["refund", "refunds"], adjustments: ["credit adjustment", "credit adjustments"], rates: ["creator rate", "creator rates"], bonuses: ["bonus", "bonuses"] };

function Item({ a, onDone }) {
  const [reason, setReason] = useState("");
  const go = (approve) => api.post(`/admin/approvals/${a.id}/decide`, { approve, reason }).then(() => { toast.success(approve ? "Approved and carried out" : "Declined"); onDone(); }).catch(e => toast.error(formatErr(e.response?.data?.detail)));
  return (
    <div className="flex flex-wrap items-center gap-2 py-3 border-t border-slate-100" data-testid={`approval-${a.id}`}>
      <div className="flex-1 min-w-[260px]"><div className="text-base font-medium text-slate-900">{a.summary}</div><div className="text-sm text-slate-500">Raised by {a.requested_by_name} · {fmtDateTime(a.created_at)}</div></div>
      <input className="input-field text-sm w-64" placeholder="Reason (needed to decline)" value={reason} onChange={e => setReason(e.target.value)} data-testid={`approval-reason-${a.id}`} />
      <button onClick={() => go(true)} className="btn-primary text-xs" data-testid={`approval-approve-${a.id}`}><Check className="w-3 h-3" /> Approve</button>
      <button onClick={() => go(false)} className="btn-outline text-xs" data-testid={`approval-decline-${a.id}`}><X className="w-3 h-3" /> Decline</button>
    </div>
  );
}

export default function Approvals() {
  const [d, setD] = useState(null);
  const load = () => { api.get("/admin/approvals").then(r => setD(r.data)); loadAccess(true).catch(() => {}); };
  useEffect(() => { load(); }, []);
  if (!d) return <div className="p-8 text-slate-400">Loading…</div>;
  const groups = {};
  d.pending.forEach(a => { const k = `${a.requested_by}|${a.kind}`; (groups[k] = groups[k] || []).push(a); });
  return (
    <div className="p-8 max-w-5xl space-y-5" data-testid="approvals-page">
      <h1 className="text-3xl font-heading font-extrabold text-slate-900">Approvals</h1>
      {!d.pending.length && <div className="card p-8 text-center text-slate-500" data-testid="approvals-empty">Nothing waiting for you.</div>}
      {Object.entries(groups).map(([k, list]) => {
        const [one, many] = KIND[list[0].kind] || [list[0].kind, list[0].kind];
        return (
          <div key={k} className="card p-5" data-testid={`approval-group-${k}`}>
            <div className="font-heading font-bold text-lg text-slate-900">{list[0].requested_by_name} {list[0].kind === "rates" ? `has ${list.length} ${list.length === 1 ? one : many} waiting` : `marked ${list.length} ${list.length === 1 ? one : many} ready for your approval`}</div>
            {list.map(a => <Item key={a.id} a={a} onDone={load} />)}
          </div>
        );
      })}
      {d.recent.length > 0 && <div className="card p-5"><div className="font-heading font-bold text-slate-900 mb-2">Recently decided</div>
        {d.recent.map(a => <div key={a.id} className="text-sm py-1.5 border-b border-slate-100 last:border-0"><b className={a.status === "approved" ? "text-emerald-700" : "text-red-700"}>{a.status}</b> · {a.summary} · raised by {a.requested_by_name} · {a.decided_by} {fmtDateTime(a.decided_at)}{a.reason ? ` · “${a.reason}”` : ""}</div>)}</div>}
    </div>
  );
}

export function MyApprovals() {
  const [rows, setRows] = useState([]);
  useEffect(() => { api.get("/admin/approvals/mine").then(r => setRows(r.data)); }, []);
  return (
    <div className="p-8 max-w-4xl" data-testid="my-approvals-page">
      <h1 className="text-3xl font-heading font-extrabold text-slate-900 mb-4">My approval requests</h1>
      {!rows.length && <div className="card p-8 text-center text-slate-500">You have not sent anything to the Owner.</div>}
      {rows.map(a => <div key={a.id} className="card p-4 mb-2 text-sm" data-testid={`my-approval-${a.id}`}><div className="text-base font-medium text-slate-900">{a.summary}</div>
        <div className={a.status === "pending" ? "text-amber-700" : a.status === "approved" ? "text-emerald-700" : "text-red-700"}>{a.status === "pending" ? "Waiting for the Owner" : `${a.status} by ${a.decided_by} · ${fmtDateTime(a.decided_at)}`}{a.reason ? ` · “${a.reason}”` : ""}</div></div>)}
    </div>
  );
}
