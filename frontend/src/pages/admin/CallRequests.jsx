import { useEffect, useState } from "react";
import { CallIcons } from "@/components/admin/ContactActions";
import { FromDashboardBack } from "@/components/nav/BackLink";
import { toast } from "sonner";
import api, { formatErr } from "@/lib/api";

const CLS = { New: "bg-pink-100 text-pink-700", Contacted: "bg-amber-100 text-amber-700", Closed: "bg-slate-100 text-slate-600" };

function Detail({ r, team, onSaved }) {
  const [note, setNote] = useState("");
  const patch = async (body) => {
    try { await api.patch(`/admin/call-requests/${r.id}`, body); toast.success("Saved"); setNote(""); onSaved(); }
    catch (e) { toast.error(formatErr(e.response?.data?.detail)); }
  };
  return (
    <div className="card p-5 space-y-3" data-testid={`call-detail-${r.id}`}>
      <div className="font-heading font-bold text-lg text-slate-900">{r.name}</div>
      <div className="text-sm text-slate-600 flex flex-wrap items-center gap-2">{r.phone} · {r.email ? <a href={`mailto:${r.email}`} className="text-pink-600 hover:underline">{r.email}</a> : "no email"}<CallIcons phone={r.phone} testid={`call-${r.id}`} /></div>
      <div className="text-xs text-slate-500" data-testid="call-detail-date">{new Date(r.created_at).toLocaleString()}</div>
      <div className="text-sm"><b>Service:</b> <span data-testid="call-detail-service">{r.service_name}</span></div>
      <div className="text-sm text-slate-600 whitespace-pre-wrap">{r.message || <span className="text-slate-400">No message</span>}</div>
      <div className="text-xs text-slate-500" data-testid="call-detail-account">{r.signed_in ? `Signed in as ${r.user_email} (${r.user_role})` : "Not signed in"}</div>
      <div className="flex flex-wrap gap-2">{["New", "Contacted", "Closed"].map(s => <button key={s} type="button" onClick={() => patch({ call_status: s })} className={`text-xs px-3 py-1.5 rounded-full font-semibold ${r.call_status === s ? "cm-gradient text-white" : "bg-slate-100 text-slate-600"}`} data-testid={`call-status-${s}`}>{s}</button>)}</div>
      <label className="block text-xs font-bold text-slate-500 uppercase">Assigned to
        <select className="input-field mt-1" value={r.assignee || ""} onChange={e => patch({ assignee: e.target.value })} data-testid="call-assignee">
          <option value="">Unassigned</option>{team.map(t => <option key={t.id} value={t.name || t.email}>{t.name || t.email}</option>)}</select></label>
      <div>
        <div className="text-xs font-bold text-slate-500 uppercase mb-1">Internal notes</div>
        <div className="space-y-1 mb-2 max-h-40 overflow-y-auto">{(r.notes || []).map((n, i) => <div key={i} className="text-xs bg-slate-50 rounded p-2"><b>{n.by}</b> · {n.at?.slice(0, 16).replace("T", " ")}: {n.text}</div>)}</div>
        <div className="flex gap-2"><input className="input-field" value={note} onChange={e => setNote(e.target.value)} placeholder="Add a note" data-testid="call-note-input" />
          <button type="button" disabled={!note.trim()} onClick={() => patch({ note })} className="btn-primary text-sm disabled:opacity-40" data-testid="call-note-add">Add</button></div>
      </div>
    </div>
  );
}

export default function CallRequests() {
  const [d, setD] = useState(null);
  const [status, setStatus] = useState(() => new URLSearchParams(window.location.search).get("status") || "");
  const [sel, setSel] = useState(null);
  const [err, setErr] = useState("");
  const load = () => api.get(`/admin/call-requests${status ? `?status=${status}` : ""}`).then(r => setD(r.data)).catch(e => setErr(formatErr(e.response?.data?.detail)));
  useEffect(() => { load(); }, [status]); // eslint-disable-line
  const cur = d?.items.find(x => x.id === sel);
  return (
    <div className="p-6 md:p-8 max-w-7xl" data-testid="call-requests-page">
      <FromDashboardBack />
      <h1 className="text-3xl font-heading font-extrabold text-slate-900">Call Requests</h1>
      <p className="text-sm text-slate-500 mt-1 mb-4">Every "Request a Call" from Our Services and service pages.</p>
      {err && <div className="text-red-600 text-sm" data-testid="call-requests-error">{err}</div>}
      <div className="flex gap-2 mb-4">{["", "New", "Contacted", "Closed"].map(s => <button key={s || "all"} type="button" onClick={() => setStatus(s)} className={`text-xs px-3 py-1.5 rounded-full font-bold ${status === s ? "bg-slate-900 text-white" : "bg-white border border-[#EDEDF0] text-slate-600"}`} data-testid={`call-filter-${s || "all"}`}>{s || "All"}</button>)}</div>
      {d && (
        <div className="grid lg:grid-cols-[1fr_380px] gap-5 items-start">
          <div className="card overflow-x-auto">
            <table className="w-full text-sm">
              <thead><tr className="text-left bg-slate-50 text-slate-500">{["Date", "Name", "Phone", "Service", "Account", "Status", "Assigned"].map(h => <th key={h} className="px-3 py-2">{h}</th>)}</tr></thead>
              <tbody>
                {d.items.length === 0 && <tr><td colSpan={7} className="px-4 py-8 text-center text-slate-400" data-testid="call-requests-empty">No call requests yet.</td></tr>}
                {d.items.map(r => (
                  <tr key={r.id} onClick={() => setSel(r.id)} className={`border-t border-slate-100 cursor-pointer hover:bg-pink-50/40 ${sel === r.id ? "bg-pink-50/60" : ""}`} data-testid={`call-row-${r.id}`}>
                    <td className="px-3 py-2 whitespace-nowrap">{new Date(r.created_at).toLocaleString()}</td><td className="px-3 py-2">{r.name}</td><td className="px-3 py-2 whitespace-nowrap">{r.phone}</td>
                    <td className="px-3 py-2" data-testid={`call-service-${r.id}`}>{r.service_name}</td><td className="px-3 py-2 text-xs">{r.signed_in ? r.user_email : "Guest"}</td>
                    <td className="px-3 py-2"><span className={`text-[10px] font-bold px-2 py-1 rounded-full ${CLS[r.call_status]}`}>{r.call_status}</span></td><td className="px-3 py-2 text-xs">{r.assignee || "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {cur ? <Detail r={cur} team={d.team} onSaved={load} /> : <div className="card p-5 text-sm text-slate-400">Select a request to see details.</div>}
        </div>
      )}
    </div>
  );
}
