import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import api, { formatErr } from "@/lib/api";
import { fmtK } from "@/lib/counts";

const err = (e) => toast.error(formatErr(e.response?.data?.detail));

function Reviews() {
  const [rows, setRows] = useState([]);
  const load = useCallback(() => api.get("/admin/follower-reviews").then(r => setRows(r.data)), []);
  useEffect(() => { load(); }, [load]);
  const act = async (x, approve) => { try { await api.post(`/admin/follower-reviews/${x.creator_id}/${x.channel_id}`, { approve }); toast.success(approve ? "Approved — live now" : "Rejected"); load(); } catch (e) { err(e); } };
  return (
    <div className="card divide-y divide-slate-100" data-testid="follower-reviews">
      {rows.length === 0 && <div className="p-6 text-sm text-slate-400">No follower changes waiting.</div>}
      {rows.map(x => (
        <div key={x.creator_id + x.channel_id} className="p-3 flex justify-between items-center gap-2 flex-wrap text-sm" data-testid={`fr-${x.channel_id}`}>
          <span><b>{x.creator}</b> · {x.platform} @{x.handle} · {x.current?.toLocaleString("en-IN") || "none"} → <b>{x.requested.toLocaleString("en-IN")}</b> <span className="text-xs text-slate-400">{x.requested_at?.slice(0, 10)}</span></span>
          <span className="flex gap-2"><button onClick={() => act(x, true)} className="btn-primary text-xs" data-testid={`fr-approve-${x.channel_id}`}>Approve</button><button onClick={() => act(x, false)} className="btn-outline text-xs" data-testid={`fr-reject-${x.channel_id}`}>Reject</button></span>
        </div>
      ))}
    </div>
  );
}

function AvgReviews() {
  const [rows, setRows] = useState([]);
  const load = useCallback(() => api.get("/admin/avg-views-reviews").then(r => setRows(r.data)), []);
  useEffect(() => { load(); }, [load]);
  const act = async (x, approve) => { try { await api.post(`/admin/avg-views-reviews/${x.id}`, { approve }); toast.success(approve ? "Approved — live now" : "Rejected"); load(); } catch (e) { err(e); } };
  return (
    <div className="card divide-y divide-slate-100 mt-4" data-testid="avg-views-reviews">
      <div className="p-3 font-heading font-bold text-slate-900">Average views waiting for review</div>
      {rows.length === 0 && <div className="p-6 text-sm text-slate-400">No average-views changes waiting.</div>}
      {rows.map(x => (
        <div key={x.id} className="p-3 flex justify-between items-center gap-2 flex-wrap text-sm" data-testid={`avr-${x.id}`}>
          <span><b>{x.name}</b> @{x.handle} · {x.avg_views ? fmtK(x.avg_views) : "none"} → <b>{fmtK(x.avg_views_pending)}</b> <span className="text-xs text-slate-400">{x.avg_views_pending_at?.slice(0, 10)}</span></span>
          <span className="flex gap-2"><button onClick={() => act(x, true)} className="btn-primary text-xs" data-testid={`avr-approve-${x.id}`}>Approve</button><button onClick={() => act(x, false)} className="btn-outline text-xs" data-testid={`avr-reject-${x.id}`}>Reject</button></span>
        </div>
      ))}
    </div>
  );
}

function CreatorPanel({ cid }) {
  const [p, setP] = useState(null);
  const [av, setAv] = useState({ status: "available", reason: "", until: "" });
  const load = useCallback(() => api.get(`/admin/creators/${cid}/profile`).then(r => setP(r.data)), [cid]);
  useEffect(() => { load(); }, [load]);
  if (!p) return null;
  const ch = async (c, body) => { try { await api.put(`/admin/creators/${cid}/channels/${c.id}`, body); toast.success("Saved"); load(); } catch (e) { err(e); } };
  const override = async () => { try { await api.post(`/admin/creators/${cid}/availability`, { ...av, until: av.until || null }); toast.success("Status changed and logged"); load(); } catch (e) { err(e); } };
  return (
    <div className="card p-5 space-y-4" data-testid="admin-creator-panel">
      <div className="font-heading font-bold text-lg">{p.name}</div>
      <div className="space-y-2">{p.channels.map(c => (
        <div key={c.id} className="flex items-center gap-2 flex-wrap text-sm" data-testid={`acp-ch-${c.id}`}>
          <b>{c.platform}</b> @{c.handle} · {fmtK(c.followers)}
          {(c.handle_history || []).length > 0 && <span className="text-xs text-slate-400">was {c.handle_history.map(h => "@" + h.handle).join(", ")}</span>}
          <input type="number" placeholder="Rate ₹" defaultValue={c.rate_inr || ""} className="input-field !w-28 text-xs" onBlur={e => e.target.value && ch(c, { rate_inr: +e.target.value })} data-testid={`acp-rate-${c.id}`} />
          <button onClick={() => ch(c, { bookable: !c.bookable })} className={`text-xs font-bold px-3 py-1 rounded-full ${c.bookable ? "cm-gradient text-white" : "bg-slate-100 text-slate-600"}`} data-testid={`acp-bookable-${c.id}`}>{c.bookable ? "Bookable" : "Not bookable"}</button>
        </div>))}</div>
      <div className="flex gap-2 flex-wrap items-end text-sm">
        <span>Availability: <b data-testid="acp-av">{p.availability.status}</b></span>
        <select className="input-field !w-40" value={av.status} onChange={e => setAv({ ...av, status: e.target.value })} data-testid="acp-av-status"><option value="available">Available</option><option value="busy">Busy</option><option value="not_taking_work">Not taking work</option></select>
        <input className="input-field !w-56" placeholder="Why (required)" value={av.reason} onChange={e => setAv({ ...av, reason: e.target.value })} data-testid="acp-av-reason" />
        <button onClick={override} disabled={!av.reason.trim()} className="btn-primary text-xs disabled:opacity-40" data-testid="acp-av-save">Override</button>
      </div>
      <div><div className="text-xs font-bold text-slate-500 uppercase mb-1">Change log</div>
        <div className="max-h-64 overflow-y-auto text-xs space-y-1" data-testid="acp-log">{p.log.map(l => <div key={l.id} className="bg-slate-50 rounded p-1.5">{l.at.slice(0, 16).replace("T", " ")} · <b>{l.field}</b>: {JSON.stringify(l.old)} → {JSON.stringify(l.new)} · {l.by}</div>)}</div></div>
    </div>
  );
}

export default function CreatorProfiles() {
  const [tab, setTab] = useState("reviews");
  const [d, setD] = useState(null);
  const [sel, setSel] = useState("");
  useEffect(() => { api.get("/admin/creator-availability").then(r => setD(r.data)); }, []);
  return (
    <div className="p-6 md:p-8 max-w-6xl" data-testid="creator-profiles-page">
      <h1 className="text-3xl font-heading font-extrabold text-slate-900 mb-1">Creator Profiles</h1>
      {d && <p className="text-sm text-slate-600 mb-4" data-testid="cp-not-taking">{d.not_taking_work} creators are not taking work right now · {d.busy} busy</p>}
      <div className="flex gap-2 mb-4">{[["reviews", "Follower changes to review"], ["creator", "Creator record"]].map(([k, l]) => <button key={k} onClick={() => setTab(k)} className={`text-xs px-3 py-1.5 rounded-full font-bold ${tab === k ? "bg-slate-900 text-white" : "bg-white border border-[#EDEDF0] text-slate-600"}`} data-testid={`cp-tab-${k}`}>{l}</button>)}</div>
      {tab === "reviews" ? <><Reviews /><AvgReviews /></> : (
        <div className="space-y-4">
          <select className="input-field max-w-sm" value={sel} onChange={e => setSel(e.target.value)} data-testid="cp-pick"><option value="">Pick a creator</option>{(d?.rows || []).map(x => <option key={x.id} value={x.id}>{x.name} — {x.status.replace(/_/g, " ")}</option>)}</select>
          {sel && <CreatorPanel key={sel} cid={sel} />}
        </div>
      )}
    </div>
  );
}
