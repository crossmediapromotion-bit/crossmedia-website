import { useEffect, useState } from "react";
import { FromDashboardBack } from "@/components/nav/BackLink";
import api from "@/lib/api";
import { toast } from "sonner";
import { PhoneDisplay } from "@/components/phone/PhoneInput";
import { CallIcons } from "@/components/admin/ContactActions";
import { Paperclip, Phone, Mail, MessageCircle } from "lucide-react";

const STATUS = [["new", "New"], ["contacted", "Contacted"], ["closed", "Closed"]];
const TONE = { new: "bg-pink-100 text-pink-700", contacted: "bg-amber-100 text-amber-800", closed: "bg-slate-100 text-slate-600" };
const METHOD_ICON = { "Phone call": Phone, WhatsApp: MessageCircle, Email: Mail };

const openFile = async (qid, i) => {
  try {
    const res = await api.get(`/admin/support-queries/${qid}/files/${i}`, { responseType: "blob" });
    window.open(URL.createObjectURL(res.data), "_blank");
  } catch { toast.error("Could not open file"); }
};

function QueryRow({ q, onStatus }) {
  const Icon = METHOD_ICON[q.contact_method] || Phone;
  return (
    <div className="card p-5" data-testid={`admin-query-${q.id}`}>
      <div className="flex flex-wrap justify-between gap-3 mb-3">
        <div>
          <div className="font-heading font-bold text-slate-900">{q.topic}{q.campaign_name && <span className="text-slate-500 font-normal"> · {q.campaign_name}</span>}</div>
          <div className="text-xs text-slate-500">{new Date(q.created_at).toLocaleString("en-IN")}</div>
        </div>
        <div className="flex items-center gap-2">
          <span className={`text-[10px] font-bold uppercase tracking-widest px-2 py-1 rounded-full ${TONE[q.status]}`}>{q.status}</span>
          <select value={q.status} onChange={e => onStatus(q.id, e.target.value)} className="input-field w-auto text-xs" data-testid={`admin-query-status-${q.id}`}>
            {STATUS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
          </select>
        </div>
      </div>
      <div className="grid md:grid-cols-4 gap-2 text-sm mb-3">
        <div><div className="text-[10px] uppercase text-slate-400 font-bold">Name</div>{q.user_name}</div>
        <div><div className="text-[10px] uppercase text-slate-400 font-bold">Phone</div>{q.user_phone ? <span className="inline-flex items-center gap-2"><PhoneDisplay value={q.user_phone} className="text-pink-600" /><CallIcons phone={q.user_phone} testid={`q-${q.id}`} /></span> : "—"}</div>
        <div className="min-w-0"><div className="text-[10px] uppercase text-slate-400 font-bold">Email</div><a href={`mailto:${q.user_email}`} className="text-pink-600 break-all">{q.user_email}</a></div>
        <div><div className="text-[10px] uppercase text-slate-400 font-bold">Prefers</div><span className="inline-flex items-center gap-1"><Icon className="w-3.5 h-3.5 text-pink-600" />{q.contact_method}</span></div>
      </div>
      <p className="text-sm text-slate-700 whitespace-pre-wrap border-l-2 border-pink-200 pl-3">{q.message}</p>
      {q.attachments?.length > 0 && (
        <div className="flex flex-wrap gap-2 mt-3">
          {q.attachments.map((a, i) => (
            <button key={i} onClick={() => openFile(q.id, i)} className="text-xs inline-flex items-center gap-1 rounded-full border border-slate-200 px-3 py-1 hover:border-pink-300" data-testid={`admin-query-file-${q.id}-${i}`}><Paperclip className="w-3 h-3" />{a.name}</button>
          ))}
        </div>
      )}
    </div>
  );
}

export default function AdminSupportQueries() {
  const [rows, setRows] = useState([]);
  const [filter, setFilter] = useState(() => new URLSearchParams(window.location.search).get("status") || "");
  const load = () => api.get(`/admin/support-queries${filter ? `?status=${filter}` : ""}`).then(r => setRows(r.data));
  useEffect(() => { load(); }, [filter]);
  const setStatus = async (id, status) => {
    try { await api.patch(`/admin/support-queries/${id}`, { status }); toast.success("Updated"); load(); }
    catch (err) { toast.error(err.response?.data?.detail || "Failed"); }
  };
  return (
    <div className="p-8 max-w-6xl">
      <FromDashboardBack />
      <h1 className="text-3xl font-heading font-extrabold mb-2">Queries</h1>
      <p className="text-slate-500 text-sm mb-6">Queries raised from the dashboard. Status is internal only — users never see it.</p>
      <div className="flex gap-1 mb-5">
        {[["", "All"], ["open", "Open"], ...STATUS].map(([k, l]) => (
          <button key={k} onClick={() => setFilter(k)} className={`text-xs px-3 py-1 rounded-full font-semibold ${filter === k ? "cm-gradient text-white" : "bg-slate-100 text-slate-600"}`} data-testid={`admin-queries-filter-${k || "all"}`}>{l}</button>
        ))}
      </div>
      <div className="space-y-3">
        {rows.map(q => <QueryRow key={q.id} q={q} onStatus={setStatus} />)}
        {rows.length === 0 && <div className="card p-10 text-center text-slate-400">No queries.</div>}
      </div>
    </div>
  );
}
