import { useState } from "react";
import { toast } from "sonner";
import { FileEdit, Send } from "lucide-react";
import api, { formatErr } from "@/lib/api";

export function ModeBadge({ draft, testid }) {
  return draft
    ? <span className="inline-flex items-center gap-1 text-xs font-bold px-2.5 py-1 rounded-full bg-indigo-100 text-indigo-800" data-testid={testid}><FileEdit className="w-3 h-3" />Draft required before posting</span>
    : <span className="inline-flex items-center gap-1 text-xs font-bold px-2.5 py-1 rounded-full bg-emerald-100 text-emerald-800" data-testid={testid}><Send className="w-3 h-3" />Post directly — no draft needed</span>;
}

function DirectPost({ row, onDone }) {
  const [url, setUrl] = useState("");
  const [at, setAt] = useState("");
  const [busy, setBusy] = useState(false);
  const send = async () => {
    setBusy(true);
    try { await api.post(`/creator/campaigns/${row.id}/post-direct`, { url, posted_at: new Date(at).toISOString(), channel_id: row.channel_id }); toast.success("Live link sent to our team"); onDone(); }
    catch (e) { toast.error(formatErr(e.response?.data?.detail)); }
    finally { setBusy(false); }
  };
  return (
    <div className="mt-2 space-y-2" data-testid={`direct-post-${row.key}`}>
      <div className="text-xs text-slate-600">Post within 3 days of accepting, then paste the live link within 24 hours of posting.</div>
      <input className="input-field text-sm" placeholder="https://www.instagram.com/reel/…" value={url} onChange={e => setUrl(e.target.value)} data-testid={`direct-url-${row.key}`} />
      <label className="block text-xs text-slate-500">When did you post it?
        <input type="datetime-local" className="input-field text-sm mt-1" value={at} onChange={e => setAt(e.target.value)} data-testid={`direct-at-${row.key}`} /></label>
      <button onClick={send} disabled={busy || !url.trim() || !at} className="btn-primary text-xs disabled:opacity-40" data-testid={`direct-submit-${row.key}`}>{busy ? "Checking…" : "Submit live link"}</button>
    </div>
  );
}

export const DECLINE_REASONS = [["not_available", "Not available right now"], ["not_my_content", "Does not suit my content"], ["rate_too_low", "Rate too low"], ["not_this_song", "I do not want to promote this song"]];

export function DeclinePicker({ onSend, testid }) {
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  if (!open) return <button onClick={() => setOpen(true)} className="btn-outline text-xs" data-testid={`${testid}-open`}>Decline</button>;
  return (
    <span className="inline-flex gap-2 flex-wrap items-center" data-testid={testid}>
      <select className="input-field !py-1 !text-xs !w-60" value={reason} onChange={e => setReason(e.target.value)} data-testid={`${testid}-reason`}>
        <option value="">Why are you declining?</option>{DECLINE_REASONS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
      </select>
      <button disabled={!reason} onClick={() => onSend(reason)} className="text-xs font-bold px-3 py-1.5 rounded-full bg-rose-600 text-white disabled:bg-slate-200 disabled:text-slate-400" data-testid={`${testid}-send`}>Confirm decline</button>
      <button onClick={() => setOpen(false)} className="text-xs text-slate-500">Keep it</button>
    </span>
  );
}

export function Assignments({ rows, onChange }) {
  const open = rows.filter(r => !r.has_submission);
  if (!open.length) return null;
  const accept = async (r) => {
    try { await api.post(`/creator/campaigns/${r.id}/accept`); toast.success("Brief accepted — your 3 days start now"); onChange(); }
    catch (e) { toast.error(formatErr(e.response?.data?.detail)); }
  };
  const decline = async (r, reason) => {
    try { await api.post(`/creator/campaigns/${r.id}/decline`, { reason }); toast.success("Declined. Thanks for telling us quickly — this does not count against you."); onChange(); }
    catch (e) { toast.error(formatErr(e.response?.data?.detail)); }
  };
  return (
    <div className="card p-6 mb-8" data-testid="creator-assignments">
      <h2 className="font-heading font-bold text-lg text-slate-900 mb-3">Assigned to you</h2>
      <div className="space-y-3">
        {open.map(r => (
          <div key={r.key} className="border border-slate-100 rounded-xl p-4" data-testid={`assignment-${r.key}`}>
            <div className="flex items-start justify-between gap-3 flex-wrap">
              <div><div className="font-heading font-bold">{r.song_name || "(untitled)"}</div><div className="text-xs text-slate-500">{r.artist_name}{r.platform ? ` · ${r.platform}` : ""}</div></div>
              <ModeBadge draft={r.draft_required} testid={`assignment-mode-${r.key}`} />
            </div>
            {r.my_note && <div className="mt-2 p-2 rounded bg-amber-50 text-xs text-amber-900" data-testid={`assignment-note-${r.key}`}><b>Note for you from the artist:</b> {r.my_note}</div>}
            {!r.accepted && <div className="flex gap-2 flex-wrap items-center mt-3"><button onClick={() => accept(r)} className="btn-primary text-xs" data-testid={`assignment-accept-${r.key}`}>Accept brief</button><DeclinePicker onSend={(reason) => decline(r, reason)} testid={`assignment-decline-${r.key}`} /></div>}
            {r.accepted && r.draft_required && <div className="text-xs text-slate-600 mt-2">Upload your draft below within 3 days of accepting. Do not post until the artist approves it.</div>}
            {r.accepted && !r.draft_required && <DirectPost row={r} onDone={onChange} />}
          </div>
        ))}
      </div>
    </div>
  );
}
