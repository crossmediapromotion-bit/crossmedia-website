import { useEffect, useState } from "react";
import { toast } from "sonner";
import api from "@/lib/api";

const STATUS = { requested: "Requested", in_progress: "In progress", delivered: "Delivered" };

async function openFile(r) {
  try {
    const res = await api.get(`/admin/distribution/report-requests/${r.id}/file`, { responseType: "blob" });
    const a = document.createElement("a"); a.href = URL.createObjectURL(res.data); a.download = r.file_name || "report"; a.click(); URL.revokeObjectURL(a.href);
  } catch { toast.error("Could not open the file"); }
}

function Rules() {
  const [r, setR] = useState(null);
  useEffect(() => { api.get("/admin/distribution/report-rules").then(x => setR(x.data)); }, []);
  if (!r) return null;
  const save = async () => { try { setR((await api.put("/admin/distribution/report-rules", { lock_months: +r.lock_months, repeat_days: +r.repeat_days })).data); toast.success("Saved"); } catch (e) { toast.error(e.response?.data?.detail || "Failed"); } };
  return (
    <div className="card p-4 mb-6 flex flex-wrap items-end gap-4 text-sm" data-testid="dist-report-rules">
      <label>Months after go-live before a report can be requested<input type="number" className="input-field w-24 mt-1" value={r.lock_months} onChange={e => setR({ ...r, lock_months: e.target.value })} data-testid="dist-rules-months" /></label>
      <label>Days before the next request after delivery<input type="number" className="input-field w-24 mt-1" value={r.repeat_days} onChange={e => setR({ ...r, repeat_days: e.target.value })} data-testid="dist-rules-days" /></label>
      <button onClick={save} className="btn-primary text-xs" data-testid="dist-rules-save">Save</button>
    </div>
  );
}

function Row({ r, team, onDone }) {
  const [notes, setNotes] = useState(r.notes || "");
  const patch = async (body) => { try { await api.patch(`/admin/distribution/report-requests/${r.id}`, body); toast.success("Updated"); onDone(); } catch (e) { toast.error(e.response?.data?.detail || "Failed"); } };
  const upload = async (file) => {
    if (!file) return;
    const fd = new FormData(); fd.append("file", file);
    try { await api.post(`/admin/distribution/report-requests/${r.id}/file`, fd, { headers: { "Content-Type": "multipart/form-data" } }); toast.success("Delivered — artist notified"); onDone(); }
    catch (e) { toast.error(e.response?.data?.detail || "Upload failed"); }
  };
  return (
    <tr className="border-t border-slate-100 align-top" data-testid={`drq-${r.id}`}>
      <td className="py-3 pr-3"><b>{r.artist_name}</b></td>
      <td className="pr-3">{r.song_title}<div className="text-xs text-slate-500">Live {r.live_date || "—"}</div></td>
      <td className="pr-3 whitespace-nowrap">{r.requested_at?.slice(0, 10)}</td>
      <td className="pr-3">{r.status === "delivered" ? <b className="text-emerald-700">Delivered</b> :
        <select className="input-field text-xs w-auto" value={r.status} onChange={e => patch({ status: e.target.value })} data-testid={`drq-status-${r.id}`}>{["requested", "in_progress"].map(s => <option key={s} value={s}>{STATUS[s]}</option>)}</select>}</td>
      <td className="pr-3"><select className="input-field text-xs w-auto" value={r.assignee_id || ""} onChange={e => patch({ assignee_id: e.target.value })} data-testid={`drq-assignee-${r.id}`}><option value="">Unassigned</option>{team.map(t => <option key={t.id} value={t.id}>{t.name}</option>)}</select></td>
      <td className="pr-3"><textarea rows={2} className="input-field text-xs w-48" value={notes} onChange={e => setNotes(e.target.value)} onBlur={() => notes !== (r.notes || "") && patch({ notes })} data-testid={`drq-notes-${r.id}`} /></td>
      <td>{r.file_name && <button onClick={() => openFile(r)} className="text-xs text-pink-600 font-semibold block mb-1" data-testid={`drq-file-${r.id}`}>{r.file_name}</button>}
        <label className="btn-outline text-xs cursor-pointer">{r.file_name ? "Replace file" : "Upload report"}<input type="file" accept=".pdf,.xlsx,.xls,.csv" className="hidden" onChange={e => upload(e.target.files?.[0])} data-testid={`drq-upload-${r.id}`} /></label></td>
    </tr>
  );
}

export default function DistributionReports() {
  const [rows, setRows] = useState(null);
  const [team, setTeam] = useState([]);
  const load = () => api.get("/admin/distribution/report-requests").then(r => setRows(r.data));
  useEffect(() => { load(); api.get("/admin/distribution/report-team").then(r => setTeam(r.data)).catch(() => {}); }, []);
  return (
    <div className="p-4 md:p-8" data-testid="admin-dist-reports">
      <h1 className="text-3xl font-heading font-extrabold text-slate-900 mb-1">Distribution Reports</h1>
      <p className="text-sm text-slate-500 mb-5">Artists request a report for a released song. Prepare it from what our distribution partner provides and upload it here — the artist is notified and can download it from that song.</p>
      <Rules />
      {!rows ? <div className="text-slate-400">Loading…</div> : rows.length === 0 ? <div className="card p-8 text-center text-slate-400">No report requests yet.</div> : (
        <div className="card p-4 overflow-x-auto"><table className="w-full text-sm">
          <thead><tr className="text-left text-xs uppercase text-slate-500"><th className="pb-2">Artist</th><th>Song</th><th>Requested</th><th>Status</th><th>Assigned</th><th>Notes</th><th>Report file</th></tr></thead>
          <tbody>{rows.map(r => <Row key={r.id} r={r} team={team} onDone={load} />)}</tbody>
        </table></div>
      )}
    </div>
  );
}
