import { useEffect, useState } from "react";
import { useRowOpen } from "@/components/admin/useRowOpen";
import { toast } from "sonner";
import api, { formatErr } from "@/lib/api";
import { PersonLink } from "@/components/admin/ContactActions";

const F = [["percent", "Re-draft percentage (%)"], ["creator_share", "Creator share (%)"], ["company_share", "Company share (%)"], ["max_paid", "Maximum paid re-drafts per draft"], ["window_days", "Re-draft delivery window (days)"]];

function Settings() {
  const [s, setS] = useState(null);
  useEffect(() => { api.get("/admin/redraft-settings").then(r => setS(r.data)); }, []);
  if (!s) return null;
  const err = (e) => toast.error(formatErr(e.response?.data?.detail));
  const saveR = () => api.put("/admin/redraft-settings", Object.fromEntries(F.map(([k]) => [k, Number(s.redraft[k])]))).then(() => toast.success("Saved — applies to future re-drafts only")).catch(err);
  return (
    <div className="grid md:grid-cols-2 gap-4">
      <div className="card p-5 space-y-3">
        <h2 className="font-heading font-bold">Re-draft pricing</h2>
        {F.map(([k, l]) => <label key={k} className="text-sm block"><span className="block text-xs font-semibold text-slate-600 mb-1">{l}</span><input className="input-field" inputMode="decimal" value={s.redraft[k]} onChange={e => setS({ ...s, redraft: { ...s.redraft, [k]: e.target.value } })} data-testid={`rd-set-${k}`} /></label>)}
        <button onClick={saveR} className="btn-primary" data-testid="rd-settings-save">Save</button>
      </div>
    </div>
  );
}

function Queue() {
  const rowOpen = useRowOpen();
  const [rows, setRows] = useState([]);
  const load = () => api.get("/admin/redrafts").then(r => setRows(r.data));
  useEffect(() => { load(); }, []);
  const extend = async (r) => {
    const days = window.prompt("Extend by how many days? (once only)", "2"); if (!days) return;
    const note = window.prompt("Note (required)"); if (!note) return;
    try { await api.post(`/admin/redrafts/${r.id}/extend`, { days: Number(days), note }); toast.success("Extended"); load(); } catch (e) { toast.error(formatErr(e.response?.data?.detail)); }
  };
  return (
    <div className="card p-5 overflow-x-auto">
      <table className="w-full text-sm">
        <thead><tr className="text-left text-slate-500 border-b border-slate-100"><th className="py-2">Campaign</th><th>Credits</th><th>Creator gets</th><th>Status</th><th>Time left</th><th>More time?</th><th></th></tr></thead>
        <tbody>{rows.map(r => { const row = rowOpen(`/admin/campaigns/${r.campaign_id}`); return (
          <tr key={r.id} {...row} className={`${row.className} border-b border-slate-50 ${r.hours_left !== null && r.hours_left < 24 ? "bg-amber-50/60" : ""}`} data-testid={`rd-row-${r.id}`}>
            <td className="py-2">{r.campaign_name}<div className="flex gap-3"><PersonLink id={r.creator_user_id || r.influencer_id} label="Creator →" testid={`rd-creator-${r.id}`} /><PersonLink id={r.artist_id} label="Artist →" testid={`rd-artist-${r.id}`} /></div></td><td className="font-mono">{r.credits}</td><td className="font-mono">{r.creator_credits} (₹{r.creator_inr})</td>
            <td>{r.status.replace(/_/g, " ")}</td><td>{r.hours_left !== null ? `${r.hours_left}h` : "—"}</td>
            <td className="text-xs">{r.extension_request?.reason || ""}</td>
            <td>{r.hours_left !== null && !r.extended && <button onClick={() => extend(r)} className="text-pink-600 text-xs underline" data-testid={`rd-extend-${r.id}`}>Extend</button>}</td>
          </tr>); })}</tbody>
      </table>
      {rows.length === 0 && <p className="text-sm text-slate-400 py-6 text-center">No paid re-drafts yet.</p>}
    </div>
  );
}

export default function AdminRedrafts() {
  return (
    <div className="p-8 space-y-6" data-testid="admin-redrafts-page">
      <h1 className="text-3xl font-heading font-extrabold text-slate-900">Re-drafts</h1>
      <Queue />
      <Settings />
    </div>
  );
}
