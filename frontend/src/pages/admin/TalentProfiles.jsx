import { useEffect, useState } from "react";
import { toast } from "sonner";
import api from "@/lib/api";
import { ROLE_LABELS } from "@/components/talent/TalentListingForm";

const API = process.env.REACT_APP_BACKEND_URL;
const TABS = [["submitted", "Submitted"], ["approved", "Approved"], ["declined", "Declined"], ["all", "All"]];

function Row({ d, onDone }) {
  const [reason, setReason] = useState("");
  const act = async (path, body) => {
    try { await api.post(`/admin/talent-listings/${d.id}/${path}`, body); toast.success(path === "approve" ? "Approved — live in Find Talent" : "Declined"); onDone(); }
    catch (e) { toast.error(e.response?.data?.detail || "Failed"); }
  };
  return (
    <div className="card p-5 flex flex-col md:flex-row gap-5" data-testid={`tlq-${d.id}`}>
      {d.photo_key ? <img src={`${API}/api/admin/talent-listings/${d.id}/photo`} alt={d.display_name} className="w-24 h-24 rounded-2xl object-cover" /> : <div className="w-24 h-24 rounded-2xl bg-slate-100 shrink-0" />}
      <div className="flex-1 min-w-0 space-y-1 text-sm">
        <div className="font-heading font-bold text-lg text-slate-900">{d.display_name} <span className="text-xs font-normal text-slate-500">· {d.city}</span></div>
        <div>{d.roles.map(r => ROLE_LABELS[r]).join(", ")}</div>
        <div className="text-slate-500">Languages: {d.languages.join(", ") || "—"}</div>
        <div className="text-slate-700 whitespace-pre-line">{d.about || "—"}</div>
        <div className="flex flex-col">{d.links.map(l => <a key={l} href={l} target="_blank" rel="noreferrer" className="text-pink-600 break-all">{l}</a>)}</div>
        <div className="text-xs text-slate-500">Status: <b>{d.status}</b>{d.reviewed_by && ` · reviewed by ${d.reviewed_by} on ${d.reviewed_at?.slice(0, 10)}`}{d.decline_reason && ` · reason: ${d.decline_reason}`}</div>
      </div>
      {d.status === "submitted" && (
        <div className="w-full md:w-64 space-y-2">
          <button onClick={() => act("approve")} className="btn-primary w-full justify-center" data-testid={`tlq-approve-${d.id}`}>Approve</button>
          <textarea rows={2} className="input-field text-xs" placeholder="Reason the artist will see" value={reason} onChange={e => setReason(e.target.value)} data-testid={`tlq-reason-${d.id}`} />
          <button onClick={() => act("decline", { reason })} disabled={!reason.trim()} className="btn-outline w-full justify-center disabled:opacity-40" data-testid={`tlq-decline-${d.id}`}>Decline</button>
        </div>
      )}
    </div>
  );
}

export default function TalentProfiles() {
  const [tab, setTab] = useState("submitted");
  const [rows, setRows] = useState(null);
  const load = () => api.get(`/admin/talent-listings?status=${tab}`).then(r => setRows(r.data)).catch(() => setRows([]));
  useEffect(() => { load(); }, [tab]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <div className="p-4 md:p-8" data-testid="admin-talent-profiles">
      <h1 className="text-3xl font-heading font-extrabold text-slate-900 mb-1">Talent Profiles</h1>
      <p className="text-sm text-slate-500 mb-5">Listings artists submit from My Talent Profile. Approving publishes them in Find Talent under each selected role.</p>
      <div className="flex gap-2 mb-5">{TABS.map(([k, l]) => <button key={k} onClick={() => setTab(k)} className={`chip ${tab === k ? "active" : ""}`} data-testid={`tlq-tab-${k}`}>{l}</button>)}</div>
      {!rows ? <div className="text-slate-400">Loading…</div> : rows.length === 0 ? <div className="card p-8 text-center text-slate-400">Nothing here.</div> : <div className="space-y-4">{rows.map(d => <Row key={d.id} d={d} onDone={load} />)}</div>}
    </div>
  );
}
