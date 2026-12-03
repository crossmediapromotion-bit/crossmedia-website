import { useEffect, useState } from "react";
import { toast } from "sonner";
import { ExternalLink, Clock } from "lucide-react";
import api, { formatErr } from "@/lib/api";

const STAGES = [["assigned", "Assigned"], ["accepted", "Accepted"], ["draft_submitted", "Draft submitted"], ["draft_approved", "Draft approved"], ["posted", "Posted"], ["verified", "Verified"]];

export function PromoStages({ stage, testid }) {
  const idx = STAGES.findIndex(s => s[0] === stage);
  return (
    <ol className="flex flex-wrap gap-1 mt-2" data-testid={testid}>
      {STAGES.map(([k, l], i) => (
        <li key={k} className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${i < idx ? "bg-emerald-50 text-emerald-700" : i === idx ? "cm-gradient text-white" : "bg-slate-100 text-slate-400"}`} data-testid={`${testid}-${k}`}>{l}</li>
      ))}
    </ol>
  );
}

const left = (iso) => {
  const ms = new Date(iso).getTime() - Date.now();
  if (ms <= 0) return "0h 0m";
  const h = Math.floor(ms / 3600000), m = Math.floor((ms % 3600000) / 60000);
  return `${h}h ${m}m`;
};

export function ReviewCountdown({ draft }) {
  const [, tick] = useState(0);
  useEffect(() => { const t = setInterval(() => tick(x => x + 1), 30000); return () => clearInterval(t); }, []);
  if (!draft.review_due_at || !["pending_review", "revised"].includes(draft.status)) return null;
  return (
    <div className="mt-2 rounded-lg bg-amber-50 border border-amber-200 p-2 text-[11px] text-amber-900 max-w-xs" data-testid={`draft-countdown-${draft.id}`}>
      <div className="font-bold flex items-center gap-1"><Clock className="w-3 h-3" /> {left(draft.review_due_at)} left to review</div>
      Review within 24 hours. If we do not hear from you, the creator will be cleared to post this draft.
    </div>
  );
}

export function ArtistPromoExtras({ draft, onChange }) {
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  const canClaim = draft.claim_open_until && new Date(draft.claim_open_until) > new Date() && !draft.claim;
  const send = async () => {
    try { await api.post(`/artist/campaign-drafts/${draft.id}/claim`, { reason }); toast.success("Claim sent. A Manager will review it."); setOpen(false); onChange(); }
    catch (e) { toast.error(formatErr(e.response?.data?.detail)); }
  };
  return (
    <div className="text-[11px] text-slate-600 space-y-1 text-right">
      {draft.auto_approved && <div className="text-slate-500" data-testid={`draft-auto-${draft.id}`}>Approved automatically — no response within 24 hours. A different take is a paid re-draft.</div>}
      {draft.live?.url && <a href={draft.live.url} target="_blank" rel="noreferrer" className="text-pink-600 font-bold inline-flex items-center gap-1" data-testid={`draft-live-${draft.id}`}>View live post <ExternalLink className="w-3 h-3" /></a>}
      {draft.claim && <div data-testid={`draft-claim-status-${draft.id}`}>Brief-violation claim: <b>{draft.claim.status}</b></div>}
      {canClaim && !open && <button onClick={() => setOpen(true)} className="text-xs text-slate-500 underline" data-testid={`draft-claim-${draft.id}`}>The creator ignored the brief</button>}
      {open && (
        <div className="space-y-1">
          <textarea className="input-field text-xs" rows={2} placeholder="What in the brief was ignored?" value={reason} onChange={e => setReason(e.target.value)} data-testid={`draft-claim-reason-${draft.id}`} />
          <button onClick={send} disabled={!reason.trim()} className="btn-primary text-xs disabled:opacity-40" data-testid={`draft-claim-send-${draft.id}`}>Send claim</button>
        </div>
      )}
    </div>
  );
}

export function LivePostForm({ draft, onDone }) {
  const [url, setUrl] = useState("");
  const [posted, setPosted] = useState("");
  const [busy, setBusy] = useState(false);
  const live = draft.live || {};
  if (draft.status !== "approved" || ["pending", "verified"].includes(live.status)) return null;
  const send = async () => {
    setBusy(true);
    try { await api.post(`/creator/promos/${draft.id}/live`, { url, posted_at: new Date(posted).toISOString() }); toast.success("Live link sent to our team"); onDone(); }
    catch (e) { toast.error(formatErr(e.response?.data?.detail)); }
    finally { setBusy(false); }
  };
  return (
    <div className="mt-3 rounded-xl border border-[#EDEDF0] p-3 space-y-2" data-testid={`live-form-${draft.id}`}>
      <div className="text-xs font-bold text-slate-700">Posted it? Paste the live post link within 24 hours of posting.</div>
      <input className="input-field text-sm" placeholder="https://www.instagram.com/reel/…" value={url} onChange={e => setUrl(e.target.value)} data-testid={`live-url-${draft.id}`} />
      <label className="block text-xs text-slate-500">When did you post it?
        <input type="datetime-local" className="input-field text-sm mt-1" value={posted} onChange={e => setPosted(e.target.value)} data-testid={`live-posted-${draft.id}`} /></label>
      <button onClick={send} disabled={busy || !url.trim() || !posted} className="btn-primary text-xs disabled:opacity-40" data-testid={`live-submit-${draft.id}`}>{busy ? "Checking…" : "Submit live link"}</button>
    </div>
  );
}
