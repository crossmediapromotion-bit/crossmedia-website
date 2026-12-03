import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import api, { formatErr } from "@/lib/api";

const LABEL = { accepted: "Accepted — not delivered yet", draft_submitted: "Draft submitted", posted: "Posted — live link submitted", cancelled: "Cancelled", unavailable: "Creator unavailable — credits returned to your wallet" };

export function CampaignCreators({ cid, onChange }) {
  const nav = useNavigate();
  const [rows, setRows] = useState([]);
  const load = useCallback(() => api.get(`/artist/campaigns/${cid}/creators`).then(r => setRows(r.data)).catch(() => {}), [cid]);
  useEffect(() => { load(); }, [load]);
  if (!rows.length) return null;
  const cancel = async (a) => {
    if (!window.confirm(`Cancel ${a.creator}? The credits for this creator go back to your wallet.`)) return;
    try { await api.post(`/artist/campaigns/${cid}/assignments/${a.id}/cancel`); toast.success("Cancelled. Credits returned to your wallet."); load(); onChange?.(); }
    catch (e) { toast.error(formatErr(e.response?.data?.detail)); load(); }
  };
  return (
    <div className="card p-5 mb-6" data-testid="campaign-creators">
      <div className="font-heading font-bold text-slate-900 mb-3">Creators on this campaign</div>
      <div className="divide-y divide-slate-100">
        {rows.map(a => (
          <div key={a.id} className="py-3 flex items-center justify-between gap-3 flex-wrap" data-testid={`cc-row-${a.id}`}>
            <div><div className="font-semibold text-slate-900">{a.creator}{a.platform && <span className="ml-2 text-xs font-medium text-slate-500" data-testid={`cc-platform-${a.id}`}>{a.platform}</span>}</div>
              <div className="text-xs text-slate-500" data-testid={`cc-status-${a.id}`}>{LABEL[a.status] || a.status}{a.accepted_at ? ` · accepted ${a.accepted_at.slice(0, 10)}` : ""}</div></div>
            <div className="flex gap-2">
              {a.can_cancel && <button onClick={() => cancel(a)} className="btn-outline text-xs" data-testid={`cc-cancel-${a.id}`}>Cancel this creator</button>}
              {["cancelled", "unavailable"].includes(a.status) && !a.replaced && <button onClick={() => nav(`/artist/influencer-marketing?replace=${cid}&slot=${a.id}`)} className="btn-primary text-xs" data-testid={`cc-replace-${a.id}`}>Choose another creator</button>}
              {a.replaced && <span className="text-xs text-slate-500">Replaced</span>}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

export function ReplaceBanner({ cid, slot }) {
  const [camp, setCamp] = useState(null);
  useEffect(() => { api.get(`/campaigns/${cid}`).then(r => setCamp(r.data)).catch(() => {}); }, [cid]);
  if (!camp) return null;
  const b = camp.brief || {};
  return (
    <div className="rounded-2xl bg-[#FDEBF1] p-4 mb-4 text-sm" data-testid="replace-banner">
      <b>Choosing a replacement for {b.song_name}.</b> The song, brief{b.song_file_url || b.song_link ? ", audio" : ""} and references from your campaign carry over — pick one creator below.
      <div className="text-xs text-slate-600 mt-1" data-testid="replace-brief">{[b.genre, (b.notes || b.description || "").slice(0, 160)].filter(Boolean).join(" · ")}</div>
    </div>
  );
}

