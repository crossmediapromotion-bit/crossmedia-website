import { useEffect, useState } from "react";
import { CallIcons } from "@/components/admin/ContactActions";
import { FromDashboardBack } from "@/components/nav/BackLink";
import { toast } from "sonner";
import api, { formatErr } from "@/lib/api";

const CLS = { New: "bg-pink-100 text-pink-700", Contacted: "bg-amber-100 text-amber-700", "Proposal Sent": "bg-sky-100 text-sky-700", Closed: "bg-slate-100 text-slate-600" };

function Detail({ r, d, onSaved }) {
  const [note, setNote] = useState("");
  const patch = async (body) => {
    try { await api.patch(`/admin/business-enquiries/${r.id}`, body); toast.success("Saved"); setNote(""); onSaved(); }
    catch (e) { toast.error(formatErr(e.response?.data?.detail)); }
  };
  return (
    <div className="card p-5 space-y-3" data-testid={`be-detail-${r.id}`}>
      <div className="flex items-center justify-between gap-2"><div className="font-heading font-bold text-lg text-slate-900">{r.company_name}</div>
        {r.is_proposal && <span className="text-[10px] font-bold px-2 py-1 rounded-full bg-violet-100 text-violet-700" data-testid="be-detail-proposal-tag">Proposal request</span>}</div>
      <div className="text-sm text-slate-600 flex flex-wrap items-center gap-2">{r.contact_person} · {r.phone} · <a href={`mailto:${r.email}`} className="text-pink-600 hover:underline">{r.email}</a><CallIcons phone={r.phone} testid={`be-${r.id}`} /></div>
      <div className="text-sm"><b>Planning:</b> {r.planning}</div>
      <div className="text-sm"><b>Budget:</b> {r.budget || "—"} · <b>Live by:</b> {r.live_date || "—"}</div>
      <div className="text-sm text-slate-700 whitespace-pre-wrap bg-slate-50 rounded-lg p-3">{r.details}</div>
      <div className="flex flex-wrap gap-2">{d.statuses.map(s => <button key={s} onClick={() => patch({ status: s })} className={`text-xs px-3 py-1.5 rounded-full font-semibold ${r.status === s ? "cm-gradient text-white" : "bg-slate-100 text-slate-600"}`} data-testid={`be-status-${s.replace(" ", "-")}`}>{s}</button>)}</div>
      <label className="block text-xs font-bold text-slate-500 uppercase">Assigned to
        <select className="input-field mt-1" value={r.assignee_id || ""} onChange={e => patch({ assignee_id: e.target.value })} data-testid="be-assignee">
          <option value="">Unassigned</option>{d.team.map(t => <option key={t.id} value={t.id}>{t.name || t.email}</option>)}</select></label>
      <div>
        <div className="text-xs font-bold text-slate-500 uppercase mb-1">Internal notes</div>
        <div className="space-y-1 mb-2 max-h-40 overflow-y-auto">{(r.notes || []).map((n, i) => <div key={i} className="text-xs bg-slate-50 rounded p-2"><b>{n.by}</b> · {n.at?.slice(0, 16).replace("T", " ")}: {n.text}</div>)}</div>
        <div className="flex gap-2"><input className="input-field" value={note} onChange={e => setNote(e.target.value)} placeholder="Add a note" data-testid="be-note-input" />
          <button disabled={!note.trim()} onClick={() => patch({ note })} className="btn-primary text-sm disabled:opacity-40" data-testid="be-note-add">Add</button></div>
      </div>
    </div>
  );
}

export default function BusinessEnquiries() {
  const [d, setD] = useState(null);
  const [status, setStatus] = useState(() => new URLSearchParams(window.location.search).get("status") || "");
  const [kind, setKind] = useState(() => new URLSearchParams(window.location.search).get("kind") || "");
  const [sel, setSel] = useState(null);
  const [err, setErr] = useState("");
  const load = () => api.get(`/admin/business-enquiries?status=${encodeURIComponent(status)}&kind=${kind}`).then(r => setD(r.data)).catch(e => setErr(formatErr(e.response?.data?.detail)));
  useEffect(() => { load(); }, [status, kind]); // eslint-disable-line
  const cur = d?.items.find(x => x.id === sel);
  const chip = (on) => `text-xs px-3 py-1.5 rounded-full font-bold ${on ? "bg-slate-900 text-white" : "bg-white border border-[#EDEDF0] text-slate-600"}`;
  return (
    <div className="p-6 md:p-8 max-w-7xl" data-testid="business-enquiries-page">
      <FromDashboardBack />
      <h1 className="text-3xl font-heading font-extrabold text-slate-900">Business Enquiries</h1>
      <p className="text-sm text-slate-500 mt-1 mb-4">Talk to Us and Custom Proposal requests from business accounts.</p>
      {err && <div className="text-red-600 text-sm">{err}</div>}
      <div className="flex gap-2 mb-2 flex-wrap">{["", ...(d?.statuses || [])].map(s => <button key={s || "all"} onClick={() => setStatus(s)} className={chip(status === s)} data-testid={`be-filter-${(s || "all").replace(" ", "-")}`}>{s || "All"}</button>)}</div>
      <div className="flex gap-2 mb-4">{[["", "Both"], ["talk", "Talk to Us"], ["proposal", "Proposal requests"]].map(([k, l]) => <button key={k || "both"} onClick={() => setKind(k)} className={chip(kind === k)} data-testid={`be-kind-${k || "both"}`}>{l}</button>)}</div>
      {d && (
        <div className="grid lg:grid-cols-[1fr_400px] gap-5 items-start">
          <div className="card overflow-x-auto">
            <table className="w-full text-sm">
              <thead><tr className="text-left bg-slate-50 text-slate-500">{["Date", "Company", "Contact", "Planning", "Type", "Status", "Assigned"].map(h => <th key={h} className="px-3 py-2">{h}</th>)}</tr></thead>
              <tbody>
                {d.items.length === 0 && <tr><td colSpan={7} className="px-4 py-8 text-center text-slate-400" data-testid="be-empty">No enquiries yet.</td></tr>}
                {d.items.map(r => (
                  <tr key={r.id} onClick={() => setSel(r.id)} className={`border-t border-slate-100 cursor-pointer hover:bg-pink-50/40 ${sel === r.id ? "bg-pink-50/60" : ""}`} data-testid={`be-row-${r.id}`}>
                    <td className="px-3 py-2 whitespace-nowrap">{r.created_at.slice(0, 10)}</td><td className="px-3 py-2">{r.company_name}</td>
                    <td className="px-3 py-2">{r.contact_person}<div className="text-xs text-slate-400">{r.phone}</div></td><td className="px-3 py-2">{r.planning}</td>
                    <td className="px-3 py-2 text-xs">{r.is_proposal ? "Proposal" : "Talk to Us"}</td>
                    <td className="px-3 py-2"><span className={`text-[10px] font-bold px-2 py-1 rounded-full ${CLS[r.status]}`}>{r.status}</span></td><td className="px-3 py-2 text-xs">{r.assignee_name || "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {cur ? <Detail r={cur} d={d} onSaved={load} /> : <div className="card p-5 text-sm text-slate-400">Select an enquiry to see details.</div>}
        </div>
      )}
    </div>
  );
}
