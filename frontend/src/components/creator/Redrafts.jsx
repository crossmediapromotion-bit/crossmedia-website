import { useEffect, useState } from "react";
import { toast } from "sonner";
import api, { formatErr } from "@/lib/api";

const LABEL = { awaiting_creator: "Waiting for you", accepted: "Accepted — in progress", delivered: "Delivered — awaiting approval", paid: "Paid to Earnings", declined: "Declined", expired: "Expired — refunded", approved_no_account: "Approved" };

function Row({ r, onChange }) {
  const [why, setWhy] = useState("");
  const [asking, setAsking] = useState(false);
  const open = ["awaiting_creator", "accepted"].includes(r.status);
  const act = (path, body = {}) => api.post(`/creator/redrafts/${r.id}/${path}`, body).then(() => { toast.success("Done"); onChange(); }).catch(e => toast.error(formatErr(e.response?.data?.detail)));
  return (
    <div className="card p-5 space-y-3" data-testid={`redraft-${r.id}`}>
      <div className="flex justify-between gap-3 flex-wrap">
        <div><div className="font-heading font-bold text-slate-900">Paid re-draft — {r.campaign_name}</div>
          <div className="text-sm text-slate-600">You earn <b>₹{Number(r.creator_inr || 0).toLocaleString("en-IN")}</b> when the artist approves it.</div>
          {open && <div className="text-xs text-amber-700 mt-1" data-testid={`redraft-deadline-${r.id}`}>Deliver by {new Date(r.deadline).toLocaleString("en-IN")}</div>}
          {r.feedback && <div className="text-xs text-slate-500 mt-1">Artist's note: {r.feedback}</div>}</div>
        <span className="text-xs font-bold px-2.5 py-1 rounded-full bg-slate-100 text-slate-700 h-fit" data-testid={`redraft-status-${r.id}`}>{LABEL[r.status] || r.status}</span>
      </div>
      {open && (
        <div className="flex gap-2 flex-wrap">
          {r.status === "awaiting_creator" && <button onClick={() => act("accept")} className="btn-primary text-sm" data-testid={`redraft-accept-${r.id}`}>Accept and deliver</button>}
          <button onClick={() => window.confirm("Decline this re-draft? The artist is refunded straight away. No penalty.") && act("decline")} className="btn-primary text-sm !bg-slate-800" data-testid={`redraft-decline-${r.id}`}>Decline</button>
          {!r.extended && !r.extension_request && <button onClick={() => setAsking(a => !a)} className="btn-outline text-sm" data-testid={`redraft-more-time-${r.id}`}>Ask for more time</button>}
          {r.extension_request && <span className="text-xs text-slate-500 self-center">More time requested — our team will reply.</span>}
        </div>
      )}
      {asking && <div className="flex gap-2"><input className="input-field" placeholder="Why do you need more time?" value={why} onChange={e => setWhy(e.target.value)} data-testid={`redraft-more-time-reason-${r.id}`} /><button disabled={!why.trim()} onClick={() => act("more-time", { reason: why }).then(() => setAsking(false))} className="btn-outline text-sm disabled:opacity-50" data-testid={`redraft-more-time-send-${r.id}`}>Send</button></div>}
    </div>
  );
}

export function CreatorRedrafts() {
  const [rows, setRows] = useState([]);
  const load = () => api.get("/creator/redrafts").then(r => setRows(r.data)).catch(() => {});
  useEffect(() => { load(); }, []);
  if (!rows.length) return null;
  return <div className="space-y-3 mb-8" data-testid="creator-redrafts"><h2 className="font-heading font-bold text-lg">Re-draft requests</h2>{rows.map(r => <Row key={r.id} r={r} onChange={load} />)}</div>;
}
