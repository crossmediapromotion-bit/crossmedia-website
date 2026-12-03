import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import api from "@/lib/api";
import { fmtK } from "@/lib/counts";
import { CreatorAvatar } from "@/components/creator/CreatorAvatar";
import { toast } from "sonner";
import { Instagram, Youtube, ExternalLink, MoreVertical, PlayCircle, CheckCircle2, X, MessageSquareWarning, ArrowRight } from "lucide-react";
import { PromoStages, ReviewCountdown, ArtistPromoExtras } from "@/components/promo/PromoParts";

const STATUS_LABEL = {
  pending_review: "Pending Review",
  edit_requested: "Edit Requested",
  revised: "Revised Draft Submitted",
  approved: "Approved ✓",
};
const STATUS_STYLES = {
  pending_review: "bg-amber-100 text-amber-800",
  edit_requested: "bg-rose-100 text-rose-800",
  revised: "bg-indigo-100 text-indigo-800",
  approved: "bg-emerald-100 text-emerald-800",
};

function timeAgo(iso) {
  if (!iso) return "";
  const s = Math.max(1, Math.floor((Date.now() - new Date(iso).getTime()) / 1000));
  if (s < 60) return `${s}s ago`;
  const m = Math.floor(s / 60); if (m < 60) return `${m}m ago`;
  const h = Math.floor(m / 60); if (h < 24) return `${h}h ago`;
  const d = Math.floor(h / 24); return `${d}d ago`;
}

export function DraftCard({ draft, editCost, onChange }) {
  const [showEdit, setShowEdit] = useState(false);
  const [kind, setKind] = useState("guidelines");
  const [quote, setQuote] = useState(null);
  const [feedback, setFeedback] = useState("");
  const [showMenu, setShowMenu] = useState(false);
  const [showHistory, setShowHistory] = useState(false);
  const [busy, setBusy] = useState(false);
  const currentVersion = draft.versions?.find(v => v.version === draft.current_version) || draft.versions?.[draft.versions.length - 1];
  const inf = draft.influencer || {};
  const platform = (inf.platform || "instagram").toLowerCase();
  const PlatformIcon = platform.includes("youtube") ? Youtube : Instagram;

  const approve = async () => {
    setBusy(true);
    try { await api.post(`/artist/campaign-drafts/${draft.id}/approve`); toast.success("Approved"); onChange(); }
    catch (e) { toast.error(e.response?.data?.detail || "Failed"); }
    finally { setBusy(false); }
  };

  const pickTake = async () => {
    setKind("different_take");
    if (!quote) {
      try { await api.post(`/artist/campaign-drafts/${draft.id}/request-edit`, { feedback: feedback || "quote", kind: "different_take", confirm: false }); }
      catch (e) { setQuote(e.response?.status === 402 ? e.response.data.detail : (e.response?.data?.detail || "Could not price this re-draft")); }
    }
  };

  const submitEdit = async () => {
    if (!feedback.trim()) { toast.error("Please describe what needs to change"); return; }
    setBusy(true);
    try {
      const { data } = await api.post(`/artist/campaign-drafts/${draft.id}/request-edit`, { feedback, kind, confirm: kind === "different_take" });
      toast.success(data.charged ? `Re-draft requested (${data.charged} credits held until you approve it)` : "Sent — the creator will recreate it free of charge");
      setShowEdit(false); setFeedback(""); setKind("guidelines"); setQuote(null); onChange();
    } catch (e) {
      toast.error(e.response?.data?.detail || "Failed");
    } finally { setBusy(false); }
  };

  return (
    <div className="border border-slate-100 rounded-2xl p-5 hover:border-pink-200 hover:shadow-sm transition" data-testid={`draft-card-${draft.id}`}>
      <div className="flex items-start gap-5 flex-wrap md:flex-nowrap">
        {/* LEFT — influencer */}
        <div className="flex items-center gap-3 min-w-[220px] md:w-56">
          <CreatorAvatar name={inf.name} src={inf.photo_url || inf.profile_image} size={56} className="ring-2 ring-white shadow" />
          <div className="min-w-0">
            <div className="flex items-center gap-1 font-heading font-bold text-slate-900 truncate">
              {inf.name || "Creator"}
              {inf.verified && <CheckCircle2 className="w-4 h-4 text-blue-500 shrink-0" />}
            </div>
            <div className="text-xs text-slate-500 flex items-center gap-1"><PlatformIcon className="w-3 h-3" /> @{inf.handle || inf.instagram || ""}</div>
            <div className="text-xs text-slate-500">{inf.followers ? `${fmtK(inf.followers)} followers` : ""}</div>
            <a href={inf.profile_url || `https://instagram.com/${inf.handle || inf.instagram || ""}`} target="_blank" rel="noreferrer" className="text-xs text-pink-600 font-bold flex items-center gap-1 mt-0.5">View Profile <ExternalLink className="w-3 h-3" /></a>
          </div>
        </div>

        {/* MIDDLE — draft preview */}
        <div className="flex items-center gap-3 flex-1 min-w-[280px]">
          <a href={currentVersion?.media_url} target="_blank" rel="noreferrer" className="relative w-28 h-40 rounded-lg bg-slate-900 overflow-hidden shrink-0 group" data-testid={`draft-media-${draft.id}`}>
            {currentVersion?.poster_url ? (
              <img src={currentVersion.poster_url} className="w-full h-full object-cover" alt="" />
            ) : (
              <video src={currentVersion?.media_url} className="w-full h-full object-cover" muted preload="metadata" />
            )}
            <div className="absolute inset-0 flex items-center justify-center bg-black/30 group-hover:bg-black/40">
              <PlayCircle className="w-8 h-8 text-white/90" />
            </div>
            {currentVersion?.duration && <div className="absolute bottom-1 right-1 text-[10px] bg-black/60 text-white px-1.5 py-0.5 rounded">{currentVersion.duration}</div>}
          </a>
          <div className="min-w-0">
            <div className="font-heading font-bold text-slate-900 truncate">{draft.campaign_name}</div>
            <div className="text-xs text-slate-500">{draft.content_type} · v{draft.current_version}</div>
            <div className="text-xs text-slate-400 mt-1">Submitted {timeAgo(currentVersion?.submitted_at || draft.submitted_at)}</div>
            <PromoStages stage={draft.stage} testid={`draft-stage-${draft.id}`} />
            <ReviewCountdown draft={draft} />
            <div className="text-[11px] text-slate-500 mt-1">
              {draft.additional_edits ? <>Paid re-drafts: <b>{draft.additional_edits}</b></> : draft.auto_approved ? <>Free re-draft window has passed — a different take is paid</> : <>Changes for not following the brief are always free</>}
            </div>
          </div>
        </div>

        {/* RIGHT — status + actions */}
        <div className="flex flex-col items-end gap-2 md:min-w-[190px]">
          <span className={`text-xs font-bold px-2.5 py-1 rounded-full ${STATUS_STYLES[draft.status]}`} data-testid={`draft-status-${draft.id}`}>{STATUS_LABEL[draft.status]}</span>
          <ArtistPromoExtras draft={draft} onChange={onChange} />
          {draft.redraft_overdue && draft.additional_edits > 0 && (
            <button onClick={async () => { if (!window.confirm("Cancel the paid re-draft? The credits come back to your wallet.")) return; try { const { data } = await api.post(`/artist/campaign-drafts/${draft.id}/cancel-redraft`); toast.success(`${data.credits} credits are back in your wallet`); onChange?.(); } catch (e) { toast.error(e.response?.data?.detail || "Failed"); } }}
              className="btn-outline text-xs" data-testid={`draft-cancel-redraft-${draft.id}`}>Cancel paid re-draft</button>
          )}
          {draft.status === "approved" && draft.auto_approved && !draft.live && (
            <button onClick={() => { setShowEdit(true); pickTake(); }} className="btn-outline text-xs" data-testid={`draft-paid-redraft-${draft.id}`}>Ask for a different take (paid)</button>
          )}
          {draft.status !== "approved" && draft.status !== "edit_requested" && (
            <div className="flex gap-2 items-center">
              <button onClick={() => setShowEdit(true)} disabled={busy} className="btn-outline text-xs" data-testid={`draft-edit-${draft.id}`}>
                <MessageSquareWarning className="w-3 h-3" /> Request changes
              </button>
              <button onClick={approve} disabled={busy} className="btn-primary text-xs" data-testid={`draft-approve-${draft.id}`}>
                <CheckCircle2 className="w-3 h-3" /> Approve
              </button>
              <div className="relative">
                <button onClick={() => setShowMenu(s => !s)} className="p-2 rounded hover:bg-slate-100" data-testid={`draft-menu-${draft.id}`}><MoreVertical className="w-4 h-4 text-slate-500" /></button>
                {showMenu && (
                  <div className="absolute right-0 top-8 bg-white border border-slate-100 rounded-lg shadow-lg z-10 w-48 py-1 text-sm" onMouseLeave={() => setShowMenu(false)}>
                    <button onClick={() => { setShowHistory(true); setShowMenu(false); }} className="block w-full text-left px-3 py-2 hover:bg-slate-50">View version history</button>
                    <a href={currentVersion?.media_url} target="_blank" rel="noreferrer" className="block px-3 py-2 hover:bg-slate-50">Open media</a>
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Feedback thread teaser */}
      {draft.feedback_thread?.length > 0 && (
        <div className="mt-3 pl-4 border-l-2 border-pink-200 text-xs text-slate-600 space-y-0.5">
          {draft.feedback_thread.slice(-2).map((f, i) => (
            <div key={i}>You (v{f.version}): {f.message}</div>
          ))}
        </div>
      )}

      {/* Edit modal */}
      {showEdit && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 flex items-center justify-center p-4" onClick={() => setShowEdit(false)}>
          <div onClick={e => e.stopPropagation()} className="bg-white rounded-2xl max-w-md w-full p-6 space-y-4" data-testid={`draft-edit-modal-${draft.id}`}>
            <div className="flex items-start justify-between">
              <div>
                <div className="font-heading font-bold text-lg">Request changes</div>
                <div className="text-sm text-slate-600 mt-1">Choose one:</div>
              </div>
              <button onClick={() => setShowEdit(false)} className="text-slate-400 hover:text-slate-700"><X className="w-4 h-4" /></button>
            </div>
            {!(draft.status === "approved" && draft.auto_approved) && <label className={`flex gap-3 p-3 rounded-xl border cursor-pointer ${kind === "guidelines" ? "border-pink-400 bg-pink-50/40" : "border-[#EDEDF0]"}`}>
              <input type="radio" name={`kind-${draft.id}`} checked={kind === "guidelines"} onChange={() => setKind("guidelines")} data-testid={`draft-kind-guidelines-${draft.id}`} />
              <span className="text-sm"><b>Not as per the guidelines — please recreate it</b><br /><span className="text-emerald-700 font-semibold">Free.</span> The creator redoes it because the brief wasn't followed.</span>
            </label>}
            <label className={`flex gap-3 p-3 rounded-xl border cursor-pointer ${kind === "different_take" ? "border-pink-400 bg-pink-50/40" : "border-[#EDEDF0]"}`}>
              <input type="radio" name={`kind-${draft.id}`} checked={kind === "different_take"} onChange={pickTake} data-testid={`draft-kind-take-${draft.id}`} />
              <span className="text-sm"><b>I want a different take</b><br />Paid — a share of this creator's original cost, paid to the creator when you approve the new draft.</span>
            </label>
            {kind === "different_take" && quote && <div className="text-sm font-semibold text-slate-900 bg-slate-50 rounded-lg p-3" data-testid={`draft-redraft-quote-${draft.id}`}>{quote}</div>}
            <textarea className="input-field w-full min-h-[120px]" placeholder="Tell the creator exactly what to change…" value={feedback} onChange={e => setFeedback(e.target.value)} data-testid={`draft-edit-feedback-${draft.id}`} />
            <div className="flex justify-end gap-2">
              <button onClick={() => setShowEdit(false)} className="btn-outline text-xs">Cancel</button>
              <button onClick={submitEdit} disabled={busy} className="btn-primary text-xs disabled:opacity-60" data-testid={`draft-edit-submit-${draft.id}`}>
                {kind === "different_take" ? "Confirm and pay" : "Send free recreate request"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* History modal */}
      {showHistory && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 flex items-center justify-center p-4" onClick={() => setShowHistory(false)}>
          <div onClick={e => e.stopPropagation()} className="bg-white rounded-2xl max-w-lg w-full p-6 space-y-4">
            <div className="flex items-start justify-between">
              <div className="font-heading font-bold text-lg">Version History</div>
              <button onClick={() => setShowHistory(false)}><X className="w-4 h-4 text-slate-400" /></button>
            </div>
            <div className="space-y-3 max-h-[60vh] overflow-y-auto">
              {draft.versions?.map(v => (
                <div key={v.version} className="border border-slate-100 rounded-lg p-3">
                  <div className="flex justify-between items-center">
                    <div className="font-semibold text-slate-900">Version {v.version}</div>
                    <a href={v.media_url} target="_blank" rel="noreferrer" className="text-xs text-pink-600">Open ↗</a>
                  </div>
                  <div className="text-xs text-slate-500">{timeAgo(v.submitted_at)}</div>
                  {v.note && <div className="text-xs text-slate-600 mt-1">Note: {v.note}</div>}
                  {draft.feedback_thread?.filter(f => f.version === v.version).map((f, i) => (
                    <div key={i} className="text-xs text-slate-700 mt-1 pl-2 border-l-2 border-pink-200">Artist: {f.message}</div>
                  ))}
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

