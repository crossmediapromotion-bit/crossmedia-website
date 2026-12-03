import { useEffect, useState } from "react";
import { CallIcons } from "@/components/admin/ContactActions";
import { toast } from "sonner";
import { AlertTriangle, FileDown } from "lucide-react";
import api, { formatErr } from "@/lib/api";
import { CONSULT_STATUS } from "@/components/lawyer/MyLegalConsults";
import { PersonLink } from "@/components/admin/ContactActions";

const Row = ({ k, children }) => <div className="text-sm"><b className="text-slate-500 font-semibold">{k}:</b> {children}</div>;

function Detail({ r, d, onSaved }) {
  const [note, setNote] = useState("");
  const [slot, setSlot] = useState({ date: r.confirmed_date || r.preferred_date, time: r.confirmed_time || "" });
  const [reason, setReason] = useState("");
  const run = async (fn, msg) => {
    try { await fn(); toast.success(msg); setNote(""); setReason(""); onSaved(); }
    catch (e) { toast.error(formatErr(e.response?.data?.detail)); }
  };
  const canDoc = d.my_role === "owner" || r.assignee_id === d.me;
  const openDoc = () => run(async () => {
    const res = await api.get(`/admin/legal-consults/${r.id}/document`, { responseType: "blob" });
    const a = document.createElement("a"); a.href = URL.createObjectURL(res.data); a.download = r.document.name; a.click();
  }, "Document downloaded");
  const open = r.status === "requested" || r.status === "confirmed";
  return (
    <div className="card p-5 space-y-3" data-testid={`lc-detail-${r.id}`}>
      <div className="flex items-center justify-between gap-2"><div className="font-heading font-bold text-lg text-slate-900">{r.artist_name} <PersonLink id={r.artist_id} label="Artist record →" testid={`lc-artist-${r.id}`} /></div>
        <span className={`text-[10px] font-bold px-2 py-1 rounded-full ${CONSULT_STATUS[r.status]?.cls}`} data-testid="lc-detail-status">{CONSULT_STATUS[r.status]?.label}</span></div>
      <Row k="Phone"><span className="inline-flex items-center gap-2">{r.phone}<CallIcons phone={r.phone} testid={`lc-${r.id}`} /></span></Row><Row k="Email"><a href={`mailto:${r.artist_email}`} className="text-pink-600 hover:underline">{r.artist_email}</a></Row><Row k="Language">{r.language}</Row>
      <Row k="Topic">{r.topic}</Row>
      <div className="text-sm text-slate-700 whitespace-pre-wrap bg-slate-50 rounded-lg p-3" data-testid="lc-detail-description">{r.description}</div>
      <Row k="Preferred">{r.preferred_date} · {r.preferred_time}</Row><Row k="Alternate">{r.alternate_date || "—"}</Row>
      <Row k="Credits charged">{r.credits_charged}</Row>
      <div className="text-sm"><b className="text-slate-500 font-semibold">Document:</b>{" "}
        {!r.document ? <span className="text-slate-400">None attached{r.upload_failed ? " (upload failed — ask the artist)" : ""}</span>
          : r.document.deleted_at ? <span className="text-slate-400">Deleted {r.document.deleted_at.slice(0, 10)} (90-day rule)</span>
          : canDoc ? <button onClick={openDoc} className="text-pink-600 font-semibold inline-flex items-center gap-1 hover:underline" data-testid="lc-doc-download"><FileDown className="w-3 h-3" />{r.document.name}</button>
          : <span className="text-slate-500" data-testid="lc-doc-locked">{r.document.name} — only the Owner and the assigned team member can open it</span>}
      </div>
      <label className="block text-xs font-bold text-slate-500 uppercase">Assigned to
        <select className="input-field mt-1" value={r.assignee_id || ""} onChange={e => run(() => api.patch(`/admin/legal-consults/${r.id}`, { assignee_id: e.target.value }), "Assigned")} data-testid="lc-assignee">
          <option value="">Unassigned</option>{d.team.map(t => <option key={t.id} value={t.id}>{t.name || t.email}</option>)}</select></label>
      {open && (
        <div className="rounded-xl border border-[#EDEDF0] p-3 space-y-2">
          <div className="text-xs font-bold text-slate-500 uppercase">{r.status === "confirmed" ? "Change confirmed slot" : "Confirm date and time"}</div>
          <div className="flex gap-2"><input type="date" className="input-field" value={slot.date} onChange={e => setSlot({ ...slot, date: e.target.value })} data-testid="lc-confirm-date" />
            <input className="input-field" placeholder="e.g. 4:30 pm" value={slot.time} onChange={e => setSlot({ ...slot, time: e.target.value })} data-testid="lc-confirm-time" /></div>
          <button disabled={!slot.date || !slot.time.trim()} onClick={() => run(() => api.post(`/admin/legal-consults/${r.id}/confirm`, slot), "Confirmed — artist notified")} className="btn-primary text-sm disabled:opacity-40" data-testid="lc-confirm-btn">Confirm slot</button>
        </div>
      )}
      {r.status === "confirmed" && <button onClick={() => run(() => api.post(`/admin/legal-consults/${r.id}/complete`), "Marked completed")} className="btn-outline text-sm" data-testid="lc-complete-btn">Mark completed</button>}
      {open && (
        <div className="rounded-xl border border-red-100 bg-red-50/40 p-3 space-y-2">
          <div className="text-xs font-bold text-red-700 uppercase">Cancel and refund {r.credits_charged} credits</div>
          <input className="input-field" placeholder="Reason the artist will see" value={reason} onChange={e => setReason(e.target.value)} data-testid="lc-cancel-reason" />
          <button disabled={!reason.trim()} onClick={() => window.confirm(`Cancel and return ${r.credits_charged} credits to ${r.artist_name}?`) && run(() => api.post(`/admin/legal-consults/${r.id}/cancel-refund`, { reason }), "Cancelled and refunded")} className="text-sm font-bold text-red-700 disabled:opacity-40" data-testid="lc-cancel-btn">Cancel and refund</button>
        </div>
      )}
      <div>
        <div className="text-xs font-bold text-slate-500 uppercase mb-1">Internal notes</div>
        <div className="space-y-1 mb-2 max-h-40 overflow-y-auto">{(r.notes || []).map((n, i) => <div key={i} className="text-xs bg-slate-50 rounded p-2"><b>{n.by}</b> · {n.at?.slice(0, 16).replace("T", " ")}: {n.text}</div>)}</div>
        <div className="flex gap-2"><input className="input-field" value={note} onChange={e => setNote(e.target.value)} placeholder="Add a note" data-testid="lc-note-input" />
          <button disabled={!note.trim()} onClick={() => run(() => api.patch(`/admin/legal-consults/${r.id}`, { note }), "Note added")} className="btn-primary text-sm disabled:opacity-40" data-testid="lc-note-add">Add</button></div>
      </div>
    </div>
  );
}

export default function LegalConsultations() {
  const [d, setD] = useState(null);
  const [status, setStatus] = useState("");
  const [sel, setSel] = useState(null);
  const [err, setErr] = useState("");
  const load = () => api.get(`/admin/legal-consults${status ? `?status=${status}` : ""}`).then(r => setD(r.data)).catch(e => setErr(formatErr(e.response?.data?.detail)));
  useEffect(() => { load(); }, [status]); // eslint-disable-line
  const cur = d?.items.find(x => x.id === sel);
  return (
    <div className="p-6 md:p-8 max-w-7xl" data-testid="legal-consults-page">
      <h1 className="text-3xl font-heading font-extrabold text-slate-900">Legal Consultations</h1>
      <p className="text-sm text-slate-500 mt-1 mb-4">Connect to a Lawyer bookings. Artists state a preference; confirm the actual slot here.</p>
      {err && <div className="text-red-600 text-sm" data-testid="legal-consults-error">{err}</div>}
      <div className="flex gap-2 mb-4 flex-wrap">{["", ...(d?.statuses || [])].map(s => <button key={s || "all"} onClick={() => setStatus(s)} className={`text-xs px-3 py-1.5 rounded-full font-bold ${status === s ? "bg-slate-900 text-white" : "bg-white border border-[#EDEDF0] text-slate-600"}`} data-testid={`lc-filter-${s || "all"}`}>{s ? `${CONSULT_STATUS[s].label} (${d.counts[s]})` : "All"}</button>)}</div>
      {d && (
        <div className="grid xl:grid-cols-[1fr_400px] gap-5 items-start">
          <div className="card overflow-x-auto">
            <table className="w-full text-sm">
              <thead><tr className="text-left bg-slate-50 text-slate-500">{["Booked", "Artist", "Topic", "Preferred", "Language", "Credits", "Status", "Assigned"].map(h => <th key={h} className="px-3 py-2">{h}</th>)}</tr></thead>
              <tbody>
                {d.items.length === 0 && <tr><td colSpan={8} className="px-4 py-8 text-center text-slate-400" data-testid="legal-consults-empty">No bookings yet.</td></tr>}
                {d.items.map(r => (
                  <tr key={r.id} onClick={() => setSel(r.id)} className={`border-t border-slate-100 cursor-pointer hover:bg-pink-50/40 ${sel === r.id ? "bg-pink-50/60" : ""}`} data-testid={`lc-row-${r.id}`}>
                    <td className="px-3 py-2 whitespace-nowrap">{r.created_at.slice(0, 10)}</td>
                    <td className="px-3 py-2">{r.artist_name} <PersonLink id={r.artist_id} label="→" testid={`lc-row-artist-${r.id}`} /><div className="text-xs text-slate-400">{r.phone}</div></td>
                    <td className="px-3 py-2">{r.topic}{r.document && !r.document.deleted_at ? " 📎" : ""}</td>
                    <td className="px-3 py-2 whitespace-nowrap">{r.preferred_date} · {r.preferred_time}</td>
                    <td className="px-3 py-2">{r.language}</td><td className="px-3 py-2">{r.credits_charged}</td>
                    <td className="px-3 py-2 whitespace-nowrap"><span className={`text-[10px] font-bold px-2 py-1 rounded-full ${CONSULT_STATUS[r.status]?.cls}`}>{CONSULT_STATUS[r.status]?.label}</span>
                      {r.overdue && <span className="ml-1 inline-flex items-center gap-1 text-[10px] font-bold text-red-700" data-testid={`lc-overdue-${r.id}`}><AlertTriangle className="w-3 h-3" />3+ working days</span>}</td>
                    <td className="px-3 py-2 text-xs">{r.assignee_name || "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {cur ? <Detail key={cur.id + cur.status} r={cur} d={d} onSaved={load} /> : <div className="card p-5 text-sm text-slate-400">Select a booking to see details.</div>}
        </div>
      )}
    </div>
  );
}
