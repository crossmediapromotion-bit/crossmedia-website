import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useRowOpen } from "@/components/admin/useRowOpen";
import api from "@/lib/api";
import { toast } from "sonner";
import { FromDashboardBack } from "@/components/nav/BackLink";
import { ContactLine } from "@/components/admin/ContactActions";
const STATUSES = ["pending_review", "approved", "in_progress", "completed", "cancelled"];
const LABEL = { "": "All", pending_review: "Pending", approved: "Approved", in_progress: "In progress", completed: "Completed", cancelled: "Cancelled" };
export default function AdminCampaigns() {
  const rowOpen = useRowOpen();
  const [list, setList] = useState([]);
  const [status, setStatusF] = useState(() => new URLSearchParams(window.location.search).get("status") || "");
  const load = () => api.get("/campaigns").then(r => setList(r.data));
  useEffect(() => { load(); }, []);
  const setStatus = async (id, s) => { await api.post(`/admin/campaigns/${id}/status`, { status: s }); toast.success("Updated"); load(); };
  const shown = status ? list.filter(c => c.status === status) : list;
  return (
    <div className="p-8">
      <FromDashboardBack />
      <h1 className="text-3xl font-heading font-extrabold text-slate-900 mb-4">All Campaigns</h1>
      <div className="flex gap-2 mb-5 flex-wrap">
        {["", ...STATUSES].map(s => <button key={s || "all"} onClick={() => setStatusF(s)} className={`chip ${status === s ? "active" : ""}`} data-testid={`camp-filter-${s || "all"}`}>{LABEL[s]}</button>)}
      </div>
      <div className="space-y-3" data-testid="admin-camp-list">
        {shown.map(c => { const row = rowOpen(`/admin/campaigns/${c.id}`); return (
          <div key={c.id} {...row} className={`card p-5 ${row.className}`} data-testid={`admin-camp-${c.id}`}>
            <div className="flex justify-between items-start mb-2 gap-3">
              <div className="flex-1 min-w-0"><div className="font-heading font-bold">{c.brief?.song_name}</div><div className="text-xs text-slate-500">{c.artist_name} • {new Date(c.created_at).toLocaleDateString()}</div></div>
              <select value={c.status} onChange={e => setStatus(c.id, e.target.value)} className="input-field text-xs py-1 w-auto" data-testid={`admin-camp-status-${c.id}`}>
                {STATUSES.map(s => <option key={s}>{s}</option>)}
              </select>
            </div>
            <ContactLine userId={c.artist_id} label="Artist account" />
            <div className="text-xs text-slate-500">{c.deliveries?.length} deliveries • {c.drafts?.length || 0} drafts • {c.total_credits} credits • Add-ons: {c.addons?.length || 0}</div>
            <Link to={`/admin/campaigns/${c.id}`} className="text-xs text-pink-600 font-semibold mt-2 inline-block" data-testid={`admin-camp-manage-${c.id}`}>Manage drafts & deliveries →</Link>
          </div>
        ); })}
        {shown.length === 0 && <div className="card p-10 text-center text-slate-400" data-testid="admin-camp-empty">{status ? `No ${LABEL[status].toLowerCase()} campaigns` : "No campaigns yet"}</div>}
      </div>
    </div>
  );
}
