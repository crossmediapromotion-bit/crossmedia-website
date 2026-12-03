import { useEffect, useState } from "react";
import api from "@/lib/api";
import { toast } from "sonner";
import { Upload, PlusCircle, Film, PlayCircle, ExternalLink } from "lucide-react";
import { CreatorRedrafts } from "@/components/creator/Redrafts";
import { PromoStages, LivePostForm } from "@/components/promo/PromoParts";
import { uploadDraftMedia, ProgressLine, DRAFT_ACCEPT_ATTR } from "@/lib/draftUpload";
import { Assignments } from "@/components/creator/Assignments";

const STATUS_LABEL = {
  pending_review: "Pending Review",
  edit_requested: "Edit Requested",
  revised: "Revised Submitted",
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

export default function CreatorDrafts() {
  const [campaigns, setCampaigns] = useState([]);
  const [drafts, setDrafts] = useState([]);
  const [form, setForm] = useState({ campaign_id: "", media_url: "", poster_url: "", content_type: "Instagram Reel", duration: "", note: "" });
  const [uploading, setUploading] = useState(false);
  const [prog, setProg] = useState(null);
  const [upErr, setUpErr] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [revising, setRevising] = useState(null);
  const [revForm, setRevForm] = useState({ media_url: "", poster_url: "", duration: "", note: "" });

  const [cancelled, setCancelled] = useState([]);
  const load = async () => {
    const [c, d, x] = await Promise.all([
      api.get("/creator/campaigns-list"),
      api.get("/creator/campaign-drafts"),
      api.get("/creator/cancelled-promos"),
    ]);
    setCampaigns(c.data); setDrafts(d.data); setCancelled(x.data);
  };
  useEffect(() => { load(); }, []);

  const upload = async (file, setter) => {
    if (!file) return;
    setUploading(true); setUpErr(""); setProg({ pct: 0, secondsLeft: null });
    setter(prev => ({ ...prev, media_url: "", poster_url: "" }));
    try {
      const data = await uploadDraftMedia(file, "/creator/upload/draft-media", setProg);
      setter(prev => ({ ...prev, media_url: data.url, poster_url: data.poster_url || "" }));
      toast.success("Uploaded — now press Submit to send it to the artist");
    } catch (e) { setUpErr(e.message); toast.error(e.message); }
    finally { setUploading(false); setProg(null); }
  };

  const submit = async (e) => {
    e.preventDefault();
    if (!form.campaign_id || !form.media_url) { toast.error("Pick a campaign and upload media"); return; }
    setSubmitting(true);
    try {
      const row = campaigns.find(c => c.key === form.campaign_id);
      await api.post("/creator/campaign-drafts", { ...form, campaign_id: row?.id || form.campaign_id, channel_id: row?.channel_id ?? null });
      toast.success("Draft sent to the artist");
      setForm({ campaign_id: "", media_url: "", poster_url: "", content_type: "Instagram Reel", duration: "", note: "" });
      load();
    } catch (err) { toast.error(err.response?.data?.detail || "Failed"); }
    finally { setSubmitting(false); }
  };

  const submitRevised = async (e) => {
    e.preventDefault();
    if (!revForm.media_url) { toast.error("Upload the revised file"); return; }
    try {
      await api.post(`/creator/campaign-drafts/${revising.id}/revised`, revForm);
      toast.success("Revised draft sent");
      setRevising(null);
      setRevForm({ media_url: "", poster_url: "", duration: "", note: "" });
      load();
    } catch (err) { toast.error(err.response?.data?.detail || "Failed"); }
  };

  return (
    <div className="p-8">
      <div className="mb-6">
        <h1 className="text-3xl font-heading font-extrabold text-slate-900">My Drafts</h1>
        <p className="text-slate-500">Upload your content directly — artists get notified the moment you submit.</p>
      </div>
      <CreatorRedrafts />
      <Assignments rows={campaigns} onChange={load} />
      {cancelled.map(c => (
        <div key={c.id} className="rounded-2xl border border-slate-200 bg-slate-50 p-4 mb-3 text-sm" data-testid={`creator-cancelled-${c.id}`}>
          <span className="text-[10px] font-bold uppercase tracking-widest bg-slate-800 text-white rounded px-2 py-0.5 mr-2">Cancelled</span>
          <b>{c.song}</b> — {c.reason}. Uploads are closed for this promo.
        </div>
      ))}

      {/* Upload form */}
      <form onSubmit={submit} className="card p-6 mb-8 space-y-4" data-testid="creator-draft-form">
        <div className="flex items-center gap-2 font-heading font-bold text-slate-900"><PlusCircle className="w-5 h-5 text-pink-600" /> Submit a New Draft</div>
        <div className="grid md:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-semibold text-slate-500 mb-1">Campaign *</label>
            <select className="input-field w-full" value={form.campaign_id} onChange={e => setForm({ ...form, campaign_id: e.target.value })} data-testid="creator-draft-campaign">
              <option value="">Pick an active campaign…</option>
              {campaigns.filter(c => c.draft_required && c.accepted && !c.has_submission).map(c => <option key={c.key || c.id} value={c.key || c.id}>{c.song_name || "(untitled)"} — {c.artist_name}{c.platform ? ` · ${c.platform}` : ""}</option>)}
            </select>
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-500 mb-1">Content Type</label>
            <select className="input-field w-full" value={form.content_type} onChange={e => setForm({ ...form, content_type: e.target.value })}>
              <option>Instagram Reel</option><option>Instagram Post</option><option>Instagram Story</option>
              <option>YouTube Video</option><option>YouTube Short</option><option>Other</option>
            </select>
          </div>
        </div>
        <div className="grid md:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-semibold text-slate-500 mb-1">Duration (e.g. 0:30)</label>
            <input className="input-field w-full" value={form.duration} onChange={e => setForm({ ...form, duration: e.target.value })} />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-500 mb-1">Your Draft (video/image)</label>
            <label className="inline-flex items-center gap-2 btn-outline cursor-pointer text-xs w-full justify-center" data-testid="creator-draft-upload">
              <Upload className="w-4 h-4" /> {uploading ? "Uploading…" : (form.media_url ? "Change file" : "Upload file")}
              <input type="file" hidden accept={DRAFT_ACCEPT_ATTR} onChange={e => upload(e.target.files[0], setForm)} data-testid="creator-draft-file" />
            </label>
            <ProgressLine p={prog} testid="creator-draft-progress" />
            {upErr && <div className="text-xs text-red-600 mt-1" data-testid="creator-draft-error">{upErr}</div>}
            <div className="text-[11px] text-slate-400 mt-1">MP4, MOV, M4V, WEBM, MKV, AVI, 3GP, PDF, DOC, DOCX, JPG, PNG or HEIC · up to 250 MB</div>
          </div>
        </div>
        {form.media_url && <a href={form.media_url} target="_blank" rel="noreferrer" className="text-xs text-pink-600 underline">Preview media ↗</a>}
        <textarea className="input-field w-full min-h-[70px]" placeholder="Optional note for the artist" value={form.note} onChange={e => setForm({ ...form, note: e.target.value })} />
        <button disabled={submitting} className="btn-primary" data-testid="creator-draft-submit">{submitting ? "Sending…" : "Send Draft to Artist"}</button>
      </form>

      {/* Drafts list */}
      <div className="card p-6">
        <h2 className="font-heading font-bold text-lg text-slate-900 mb-4">Your Submissions ({drafts.length})</h2>
        {drafts.length === 0 && <div className="text-sm text-slate-400 py-8 text-center">No drafts yet — upload your first one above.</div>}
        <div className="space-y-3">
          {drafts.map(d => {
            const v = d.versions?.find(x => x.version === d.current_version) || d.versions?.[d.versions.length - 1];
            const lastFeedback = d.feedback_thread?.[d.feedback_thread.length - 1];
            return (
              <div key={d.id} className="border border-slate-100 rounded-xl p-4 flex items-start gap-4" data-testid={`creator-draft-row-${d.id}`}>
                <a href={v?.media_url} target="_blank" rel="noreferrer" className="relative w-20 h-28 rounded-lg bg-slate-900 overflow-hidden shrink-0 group">
                  {v?.poster_url ? <img src={v.poster_url} className="w-full h-full object-cover" alt="" /> : <video src={v?.media_url} className="w-full h-full object-cover" muted preload="metadata" />}
                  <div className="absolute inset-0 flex items-center justify-center bg-black/25 group-hover:bg-black/40"><PlayCircle className="w-6 h-6 text-white/90" /></div>
                  {v?.duration && <div className="absolute bottom-1 right-1 text-[10px] bg-black/60 text-white px-1.5 py-0.5 rounded">{v.duration}</div>}
                </a>
                <div className="flex-1 min-w-0">
                  <div className="font-heading font-bold text-slate-900">{d.campaign_name} <span className="text-xs text-slate-400 font-normal">· {d.artist_name}</span></div>
                  <div className="text-xs text-slate-500">{d.no_draft ? `${d.content_type} · Posted directly — no draft` : `${d.content_type} · v${d.current_version}`} · Submitted {timeAgo(v?.submitted_at || d.submitted_at)}</div>
                  {lastFeedback && d.status === "edit_requested" && (
                    <div className="mt-2 p-2 rounded bg-rose-50 text-xs text-rose-800"><b>{lastFeedback.from_role === "team" ? "Our team" : "Artist feedback"}:</b> {lastFeedback.message}</div>
                  )}
                  <PromoStages stage={d.stage} testid={`creator-stage-${d.id}`} />
                  <div className="text-xs text-slate-600 mt-1" data-testid={`creator-next-${d.id}`}>{d.next_step}</div>
                  {d.auto_approved && d.status === "approved" && <div className="text-xs text-emerald-700 mt-1">Your draft is cleared to post. The artist did not respond within 24 hours, so you may go ahead and post this promo.</div>}
                  {d.live?.url && <a href={d.live.url} target="_blank" rel="noreferrer" className="text-xs text-pink-600 underline">Your live post</a>}
                  <LivePostForm draft={d} onDone={load} />
                </div>
                <div className="flex flex-col items-end gap-2">
                  <span className={`text-xs font-bold px-2.5 py-1 rounded-full ${STATUS_STYLES[d.status]}`} data-testid={`creator-draft-status-${d.id}`}>{d.no_draft ? "Posted directly" : STATUS_LABEL[d.status]}</span>
                  {d.status === "edit_requested" && (
                    <button className="btn-primary text-xs" onClick={() => setRevising(d)} data-testid={`creator-upload-revised-${d.id}`}><Film className="w-3 h-3" /> Upload Revised</button>
                  )}
                  {v?.media_url && <a href={v.media_url} target="_blank" rel="noreferrer" className="text-xs text-slate-500 hover:text-pink-600 flex items-center gap-1">Open <ExternalLink className="w-3 h-3" /></a>}
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Revised modal */}
      {revising && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 flex items-center justify-center p-4" onClick={() => setRevising(null)}>
          <form onClick={e => e.stopPropagation()} onSubmit={submitRevised} className="bg-white rounded-2xl max-w-lg w-full p-6 space-y-4" data-testid="creator-revised-modal">
            <div className="font-heading font-bold text-lg">Upload Revised Draft</div>
            <div className="text-sm text-slate-500">For <b>{revising.campaign_name}</b></div>
            {revising.feedback_thread?.length > 0 && (
              <div className="p-2 rounded bg-rose-50 text-xs text-rose-800">
                <b>Artist asked:</b> {revising.feedback_thread[revising.feedback_thread.length - 1].message}
              </div>
            )}
            <label className="inline-flex items-center gap-2 btn-outline cursor-pointer text-xs">
              <Upload className="w-4 h-4" /> {uploading ? "Uploading…" : (revForm.media_url ? "Change file" : "Upload file")}
              <input type="file" hidden accept={DRAFT_ACCEPT_ATTR} onChange={e => upload(e.target.files[0], setRevForm)} data-testid="creator-redraft-file" />
            </label>
            <ProgressLine p={prog} testid="creator-redraft-progress" />
            {upErr && <div className="text-xs text-red-600" data-testid="creator-redraft-error">{upErr}</div>}
            <input className="input-field w-full" placeholder="Duration (e.g. 0:30)" value={revForm.duration} onChange={e => setRevForm({ ...revForm, duration: e.target.value })} />
            <textarea className="input-field w-full min-h-[70px]" placeholder="Notes for the artist" value={revForm.note} onChange={e => setRevForm({ ...revForm, note: e.target.value })} />
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setRevising(null)} className="btn-outline text-xs">Cancel</button>
              <button className="btn-primary text-xs">Send Revised</button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
